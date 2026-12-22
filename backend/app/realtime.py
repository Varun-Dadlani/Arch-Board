from collections import defaultdict
from typing import Any
from uuid import UUID, uuid4
import asyncio
import json
import logging

from fastapi import WebSocket
from app.core.redis_client import redis
from app.database import SessionLocal
from app.models.board_members import BoardMember
from app.presence import HEARTBEAT_SECONDS, REDIS_TIMEOUT_SECONDS, PresenceStore
from redis.asyncio import Redis
from sqlalchemy import select

logger = logging.getLogger(__name__)
ACTIVITY_EVENTS = ("cursor:move", "selection:change")
 
class ConnectionManager:
    def __init__(self, redis: Redis) -> None:
        self.rooms: dict[UUID, set[WebSocket]] = defaultdict(set)
        self.connection_users: dict[UUID, dict[WebSocket, dict[str, str]]] = defaultdict(dict)

        self.redis = redis
        self.presence = PresenceStore(redis)
        self.presence_ready: dict[UUID, set[WebSocket]] = defaultdict(set)
        self.presence_tasks: dict[UUID, asyncio.Task] = {}
        self.presence_changes: dict[UUID, asyncio.Event] = {}

        self.instance_id = str(uuid4())
        self.subscriber_tasks: dict[UUID, asyncio.Task] = {}
        self.activity_pending: dict[UUID, dict[tuple[WebSocket, str], dict[str, Any]]] = {}
        self.activity_tasks: dict[UUID, asyncio.Task] = {}

    # -------------------------
    # WebSocket connections
    # -------------------------

    async def connect(
        self,
        board_id: UUID,
        websocket: WebSocket,
        user_id: UUID,
        username: str,
    ) -> tuple[list[dict[str, str]], bool]:
        await websocket.accept()

        was_empty = not self.rooms[board_id]
        was_user_online = any(
            connection_user["user_id"] == str(user_id)
            for connection_user in self.connection_users[board_id].values()
        )

        self.rooms[board_id].add(websocket)
        self.connection_users[board_id][websocket] = {
            "user_id": str(user_id),
            "username": username,
        }

        if was_empty:
            self.subscriber_tasks[board_id] = asyncio.create_task(
                self.subscribe_to_board(board_id)
            )

        return self.active_users(board_id), not was_user_online

    def active_users(self, board_id: UUID) -> list[dict[str, str]]:
        users: dict[str, dict[str, str]] = {}
        for connection_user in self.connection_users.get(board_id, {}).values():
            users[connection_user["user_id"]] = connection_user
        return list(users.values())

    async def shared_active_users(self, board_id: UUID) -> list[dict[str, str]]:
        try:
            return await self.presence.snapshot(board_id)
        except Exception:
            logger.exception("Could not read shared presence")
            return self.active_users(board_id)

    def start_presence(self, board_id: UUID, websocket: WebSocket) -> None:
        if websocket not in self.rooms.get(board_id, ()):
            return
        self.presence_ready[board_id].add(websocket)
        changed = self.presence_changes.setdefault(board_id, asyncio.Event())
        changed.set()
        if board_id not in self.presence_tasks:
            self.presence_tasks[board_id] = asyncio.create_task(self.track_presence(board_id, changed))

    async def track_presence(self, board_id: UUID, changed: asyncio.Event) -> None:
        previous_local = None
        delivered = {}
        try:
            while True:
                changed.clear()
                ready = self.presence_ready.get(board_id, ())
                connections = self.connection_users.get(board_id, {})
                local = {connections[socket]["user_id"]: connections[socket] for socket in ready}
                users = list(local.values())
                try:
                    users = await self.presence.snapshot(board_id, self.instance_id, users)
                    if local != previous_local:
                        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
                            await self.publish(board_id, {"type": "presence:changed"})
                        previous_local = local
                except Exception:
                    logger.exception("Could not synchronize shared presence")

                signature = frozenset(user["user_id"] for user in users)
                targets = {
                    socket: connections[socket]["user_id"] for socket in ready
                    if socket in connections and delivered.get(socket) != signature
                }
                if targets:
                    roles = await self.member_roles(board_id, set(targets.values()))
                    if roles is not None:
                        await self.deliver(board_id, {"type": "presence:snapshot", "users": users}, targets, roles)
                        delivered.update({socket: signature for socket in targets if socket in ready})
                delivered = {socket: value for socket, value in delivered.items() if socket in ready}
                if not self.presence_ready.get(board_id) and not changed.is_set():
                    return
                try:
                    await asyncio.wait_for(changed.wait(), timeout=HEARTBEAT_SECONDS)
                except TimeoutError:
                    pass
        finally:
            self.presence_tasks.pop(board_id, None)
            self.presence_changes.pop(board_id, None)

    def disconnect(
        self,
        board_id: UUID,
        websocket: WebSocket,
    ) -> dict[str, str] | None:
        connection_user = self.connection_users.get(board_id, {}).pop(websocket, None)
        ready = self.presence_ready.get(board_id)
        if ready is not None and websocket in ready:
            ready.remove(websocket)
            self.presence_changes[board_id].set()
            if not ready:
                self.presence_ready.pop(board_id, None)
        self.rooms[board_id].discard(websocket)
        user_left = connection_user and not any(
            active_user["user_id"] == connection_user["user_id"]
            for active_user in self.connection_users.get(board_id, {}).values()
        )

        if not self.rooms[board_id]:
            self.rooms.pop(board_id, None)
            self.connection_users.pop(board_id, None)

            task = self.subscriber_tasks.pop(board_id, None)

            if task:
                if task is not asyncio.current_task():
                    task.cancel()

        return connection_user if user_left else None

    async def revoke_user(self, board_id: UUID, user_id: str) -> dict[str, str] | None:
        connections = [
            websocket
            for websocket, connection_user in self.connection_users.get(board_id, {}).items()
            if connection_user["user_id"] == user_id
        ]
        user_left = None

        for websocket in connections:
            user_left = self.disconnect(board_id, websocket) or user_left
            try:
                await websocket.close(code=1008, reason="Board access was removed")
            except Exception:
                pass

        return user_left

    async def revoke_board(self, board_id: UUID) -> None:
        for connection in tuple(self.rooms.get(board_id, ())):
            self.disconnect(board_id, connection)
            try:
                await connection.close(code=1008, reason="Board was deleted")
            except RuntimeError:
                pass

    async def broadcast(
        self,
        board_id: UUID,
        message: dict[str, Any],
        sender: WebSocket | None = None,
    ) -> None:
        recipients = self.recipients(board_id, sender)
        if recipients:
            await self.deliver(board_id, message, recipients, await self.member_roles(board_id, set(recipients.values())))

    def recipients(self, board_id: UUID, sender: WebSocket | None = None) -> dict[WebSocket, str]:
        return {
            connection: member["user_id"]
            for connection, member in self.connection_users.get(board_id, {}).items()
            if connection is not sender
        }

    async def member_roles(self, board_id: UUID, user_ids: set[str]) -> dict[str, str] | None:
        # A worker may miss a Redis revocation event. Check the audience against
        # PostgreSQL before delivering board data rather than trusting the room.
        try:
            async with SessionLocal() as db:
                result = await db.execute(select(BoardMember.user_id, BoardMember.role).where(
                    BoardMember.board_id == board_id,
                    BoardMember.user_id.in_({UUID(user_id) for user_id in user_ids}),
                ))
                return {str(user_id): role for user_id, role in result}
        except Exception:
            logger.exception("Could not verify board event permissions")
            return None

    async def deliver(
        self,
        board_id: UUID,
        message: dict[str, Any],
        recipients: dict[WebSocket, str],
        roles: dict[str, str] | None,
        sender: WebSocket | None = None,
    ) -> None:
        if roles is None:
            return

        stale: list[WebSocket] = []
        for user_id in set(recipients.values()) - roles.keys():
            await self.revoke_user(board_id, user_id)
        for connection, user_id in recipients.items():
            if connection is sender or user_id not in roles or connection not in self.rooms.get(board_id, ()):
                continue
            try:
                await connection.send_json(message)

            except Exception:
                stale.append(connection)

        for connection in stale:
            self.disconnect(board_id, connection)

    def queue_activity(self, board_id: UUID, sender: WebSocket, message: dict[str, Any]) -> None:
        pending = self.activity_pending.setdefault(board_id, {})
        pending[sender, message["type"]] = message
        if board_id not in self.activity_tasks:
            self.activity_tasks[board_id] = asyncio.create_task(self.flush_activity(board_id))

    async def flush_activity(self, board_id: UUID) -> None:
        try:
            while pending := self.activity_pending.get(board_id):
                # Freeze the batch before checking permissions. Events that
                # arrive during the lookup get coalesced into the next batch.
                del self.activity_pending[board_id]
                recipients = self.recipients(board_id)
                if not recipients:
                    return
                roles = await self.member_roles(board_id, set(recipients.values()))
                if roles is None:
                    continue
                remote = []
                for (sender, _), message in pending.items():
                    user_id = recipients.get(sender)
                    if user_id is None or sender not in self.rooms.get(board_id, ()):
                        continue
                    role = roles.get(user_id)
                    if role is None:
                        await self.revoke_user(board_id, user_id)
                    elif role not in {"owner", "editor"}:
                        try:
                            await sender.send_json({"type": "error", "message": "Viewers cannot send board events"})
                        except RuntimeError:
                            self.disconnect(board_id, sender)
                    else:
                        await self.deliver(board_id, message, recipients, roles, sender=sender)
                        remote.append({"user_id": user_id, "event": message})
                if remote:
                    try:
                        await self.publish(board_id, {"type": "activity:batch", "events": remote})
                    except Exception:
                        logger.exception("Could not relay board activity")
        finally:
            self.activity_pending.pop(board_id, None)
            self.activity_tasks.pop(board_id, None)

    async def relay_activity(self, board_id: UUID, events: list[dict[str, Any]]) -> None:
        recipients = self.recipients(board_id)
        if not recipients:
            return
        roles = await self.member_roles(
            board_id, set(recipients.values()) | {item["user_id"] for item in events},
        )
        if roles is None:
            return
        for item in events:
            if roles.get(item["user_id"]) in {"owner", "editor"}:
                await self.deliver(board_id, item["event"], recipients, roles)

    # -------------------------
    # Redis Pub/Sub
    # -------------------------

    async def publish(
        self,
        board_id: UUID,
        message: dict[str, Any],
    ) -> None:
        channel = f"archboard:board:{board_id}"

        payload = {
            "instance_id": self.instance_id,
            "message": message,
        }

        await self.redis.publish(
            channel,
            json.dumps(payload),
        )

    async def subscribe_to_board(
        self,
        board_id: UUID,
    ) -> None:
        channel = f"archboard:board:{board_id}"

        pubsub = self.redis.pubsub()

        await pubsub.subscribe(channel)

        print(f"Subscribed to Redis channel: {channel}")

        try:
            async for item in pubsub.listen():

                if item["type"] != "message":
                    continue

                payload = json.loads(item["data"])

                # Ignore messages published by this same
                # FastAPI instance because local broadcast
                # already handled them.
                if payload["instance_id"] == self.instance_id:
                    continue

                message = payload["message"]

                if message.get("type") == "presence:changed":
                    changed = self.presence_changes.get(board_id)
                    if changed is not None:
                        changed.set()
                    continue

                if message.get("type") == "activity:batch":
                    await self.relay_activity(board_id, message["events"])
                    continue

                if message.get("type") == "board:deleted":
                    await self.revoke_board(board_id)
                    return

                if message.get("type") == "member:removed":
                    await self.revoke_user(board_id, message["user_id"])
                    await self.broadcast(board_id, {"type": "members:changed"})
                    if not self.rooms.get(board_id):
                        return
                    continue

                await self.broadcast(
                    board_id,
                    message,
                )

        except asyncio.CancelledError:

            print(f"Stopped Redis subscription: {channel}")

        finally:

            await pubsub.unsubscribe(channel)
            await pubsub.close()

manager=ConnectionManager(redis)
