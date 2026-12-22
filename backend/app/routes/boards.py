import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal,get_db
from app.boilerplate import create_boilerplate_zip, generate_boilerplate
from app.board_edits import BoardEdit, EditConflict, apply_board_edits
from app.models.boards import Board
from app.models.board_members import BoardMember
from app.models.chat_messages import ChatMessage
from app.models.users import User
from app.realtime import ACTIVITY_EVENTS, manager
from app.schemas.boards import (
    BoardCreate,
    BoardDetail,
    BoardMemberAdd,
    BoardMemberRead,
    BoardMemberRoleUpdate,
    BoardRead,
    BoardUpdate,
    ChatMessageCreate,
    ChatMessageRead,
    BoilerplateCreate,
    BoilerplateRead,
)
from app.core.dependencies import get_current_user, get_current_user_ws

router = APIRouter(tags=["boards"])
CHAT_HISTORY_LIMIT = 100
logger = logging.getLogger(__name__)


async def locked_board(db: AsyncSession, board_id: UUID) -> Board | None:
    return await db.scalar(select(Board).where(Board.id == board_id).with_for_update())


async def member_for(db: AsyncSession, board_id: UUID, user_id: UUID) -> BoardMember | None:
    return await db.scalar(select(BoardMember).where(
        BoardMember.board_id == board_id, BoardMember.user_id == user_id
    ))


def live_snapshot(board: Board) -> dict:
    return {
        "revision": board.revision,
        "document": board.document if board.live_document is None else board.live_document,
    }


async def publish_event(board_id: UUID, event: dict, sender: WebSocket | None = None) -> None:
    await manager.broadcast(board_id, event, sender=sender)
    try:
        await manager.publish(board_id, event)
    except Exception:
        logger.exception("Could not deliver board event to other workers")


def board_read(board: Board, member_role: str) -> BoardRead:
    return BoardRead.model_validate(board).model_copy(update={"member_role": member_role})


@router.post("/boards", response_model=BoardRead, status_code=201)
async def create_board(
    payload: BoardCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> Board:

    board = Board(
        name=payload.name,
        document=payload.document,
        owner_id=user.id,
    )

    db.add(board)

    # Generate board.id before creating BoardMember
    await db.flush()

    board_member = BoardMember(
        board_id=board.id,
        user_id=user.id,
        role="owner",
    )

    db.add(board_member)

    await db.commit()
    await db.refresh(board)

    return board_read(board, "owner")


@router.get("/boards", response_model=list[BoardRead])
async def list_boards(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> list[BoardRead]:
    result = await db.execute(
        select(Board, BoardMember.role)
        .join(BoardMember)
        .where(BoardMember.user_id == user.id)
    )
    return [board_read(board, role) for board, role in result.all()]


@router.get("/boards/{board_id}", response_model=BoardDetail)
async def get_board(board_id: UUID, db: AsyncSession = Depends(get_db),user=Depends(get_current_user)) -> BoardDetail:
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    board = await db.get(Board, board_id)
    board_member = await db.scalar(select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id))
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")
    if not board_member:
        raise HTTPException(status_code=403, detail="Access denied")
    return BoardDetail.model_validate(board).model_copy(update={"member_role": board_member.role})


@router.patch("/boards/{board_id}", response_model=BoardRead)
async def update_board(board_id: UUID, payload: BoardUpdate, db: AsyncSession = Depends(get_db),user=Depends(get_current_user)) -> Board:
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    board = await locked_board(db, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")
    board_member = await db.scalar(select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id))
    if not board_member or board_member.role not in {"owner", "editor"}:
        raise HTTPException(status_code=403, detail="Access denied")
    if payload.revision != board.revision:
        raise HTTPException(status_code=409, detail="This board has a newer revision")
    if payload.name is not None:
        board.name = payload.name
    if payload.document is not None:
        board.document = payload.document
        board.live_document = None
    board.revision += 1
    event = {
        "type": "document:saved", "name": board.name,
        "save_id": payload.save_id, **live_snapshot(board),
    }
    await db.flush()
    await db.refresh(board)
    result = board_read(board, board_member.role)
    await db.commit()
    await publish_event(board_id, event)
    return result


@router.delete("/boards/{board_id}", status_code=204)
async def delete_board(board_id: UUID, db: AsyncSession = Depends(get_db),user=Depends(get_current_user)) -> None:
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    board = await locked_board(db, board_id)
    board_member = await db.scalar(select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id))
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")
    if not board_member or board_member.role != "owner":
        raise HTTPException(status_code=403, detail="Access denied")
    await db.delete(board)
    await db.commit()
    await manager.revoke_board(board_id)
    await publish_event(board_id, {"type": "board:deleted"})


@router.post("/boards/{board_id}/boilerplate", response_model=BoilerplateRead)
async def create_boilerplate(
    board_id: UUID,
    payload: BoilerplateCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> dict:
    board = await db.get(Board, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")
    board_member = await db.scalar(
        select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id)
    )
    if not board_member or board_member.role not in {"owner", "editor"}:
        raise HTTPException(status_code=403, detail="Access denied")
    try:
        return generate_boilerplate(payload.name or board.name, payload.document or board.document)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=f"Invalid architecture document: {error}") from error


@router.post("/boards/{board_id}/boilerplate/download")
async def download_boilerplate(
    board_id: UUID,
    payload: BoilerplateCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> StreamingResponse:
    board = await db.get(Board, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")
    board_member = await db.scalar(
        select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id)
    )
    if not board_member:
        raise HTTPException(status_code=403, detail="Access denied")
    is_viewer = board_member.role == "viewer"
    document = board.document if is_viewer else payload.document or board.document
    project_name = board.name if is_viewer else payload.name or board.name
    try:
        project_name, archive = create_boilerplate_zip(project_name, document)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=f"Invalid architecture document: {error}") from error
    return StreamingResponse(
        archive,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{project_name}-boilerplate.zip"'},
    )

@router.post("/boards/{board_id}/members", status_code=201)
async def add_board_member(
    board_id: UUID,
    payload: BoardMemberAdd,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user)
) -> None:
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    board = await db.get(Board, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")
    
    # Check if the current user is the owner of the board
    board_member = await db.scalar(select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id))
    if not board_member or board_member.role != "owner":
        raise HTTPException(status_code=403, detail="Access denied")
    
    target_user = await db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if not target_user:
        raise HTTPException(status_code=404, detail="No user found with this email address")

    # Check if the user to be added is already a member
    existing_member = await db.scalar(
        select(BoardMember).where(
            BoardMember.board_id == board_id,
            BoardMember.user_id == target_user.id,
        )
    )
    if existing_member:
        raise HTTPException(status_code=400, detail="User is already a member of the board")
    
    new_member = BoardMember(board_id=board_id, user_id=target_user.id, role=payload.role)
    db.add(new_member)
    await db.commit()
    await manager.broadcast(board_id, {"type": "members:changed"})
    await manager.publish(board_id, {"type": "members:changed"})


@router.get("/boards/{board_id}/members", response_model=list[BoardMemberRead])
async def list_board_members(
    board_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> list[BoardMemberRead]:
    current_member = await db.scalar(
        select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id)
    )
    if not current_member:
        raise HTTPException(status_code=403, detail="Access denied")

    result = await db.execute(
        select(BoardMember.user_id, User.username, BoardMember.role)
        .join(User, User.id == BoardMember.user_id)
        .where(BoardMember.board_id == board_id)
        .order_by(User.username)
    )
    active_user_ids = {active_user["user_id"] for active_user in await manager.shared_active_users(board_id)}
    return [
        BoardMemberRead(
            user_id=member_user_id,
            username=username,
            role=role,
            is_active=str(member_user_id) in active_user_ids,
        )
        for member_user_id, username, role in result.all()
    ]


@router.patch("/boards/{board_id}/members/{member_user_id}", status_code=204)
async def update_board_member_role(
    board_id: UUID,
    member_user_id: UUID,
    payload: BoardMemberRoleUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> None:
    if await locked_board(db, board_id) is None:
        raise HTTPException(status_code=404, detail="Board not found")
    current_member = await db.scalar(
        select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id)
    )
    if not current_member or current_member.role != "owner":
        raise HTTPException(status_code=403, detail="Only the board owner can change member roles")

    target_member = await db.scalar(
        select(BoardMember).where(
            BoardMember.board_id == board_id,
            BoardMember.user_id == member_user_id,
        )
    )
    if not target_member:
        raise HTTPException(status_code=404, detail="Board member not found")
    if target_member.role == "owner":
        raise HTTPException(status_code=400, detail="The board owner's role cannot be changed")

    target_member.role = payload.role
    await db.commit()
    await publish_event(board_id, {
        "type": "member:role_changed", "user_id": str(member_user_id), "role": payload.role,
    })
    await publish_event(board_id, {"type": "members:changed"})


@router.get("/boards/{board_id}/chat", response_model=list[ChatMessageRead])
async def list_board_chat(
    board_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> list[ChatMessageRead]:
    board_member = await db.scalar(
        select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id)
    )
    if not board_member:
        raise HTTPException(status_code=403, detail="Access denied")

    result = await db.execute(
        select(ChatMessage.id, ChatMessage.user_id, User.username, ChatMessage.content, ChatMessage.created_at)
        .join(User, User.id == ChatMessage.user_id)
        .where(ChatMessage.board_id == board_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(CHAT_HISTORY_LIMIT)
    )
    messages = [
        ChatMessageRead(
            id=message_id,
            user_id=user_id,
            username=username,
            content=content,
            created_at=created_at,
        )
        for message_id, user_id, username, content, created_at in result.all()
    ]
    return list(reversed(messages))


@router.post("/boards/{board_id}/chat", response_model=ChatMessageRead, status_code=201)
async def create_board_chat_message(
    board_id: UUID,
    payload: ChatMessageCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> ChatMessageRead:
    board_member = await db.scalar(
        select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id)
    )
    if not board_member:
        raise HTTPException(status_code=403, detail="Access denied")

    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=422, detail="Message cannot be empty")

    chat_message = ChatMessage(board_id=board_id, user_id=user.id, content=content)
    db.add(chat_message)
    await db.commit()
    await db.refresh(chat_message)

    message = ChatMessageRead(
        id=chat_message.id,
        user_id=user.id,
        username=user.username,
        content=chat_message.content,
        created_at=chat_message.created_at,
    )
    event = {"type": "chat:message", "message": message.model_dump(mode="json")}
    await manager.broadcast(board_id, event)
    await manager.publish(board_id, event)
    return message


@router.delete("/boards/{board_id}/members/{member_user_id}", status_code=204)
async def remove_board_member(
    board_id: UUID,
    member_user_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
) -> None:
    if await locked_board(db, board_id) is None:
        raise HTTPException(status_code=404, detail="Board not found")
    current_member = await db.scalar(
        select(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user.id)
    )
    if not current_member or current_member.role != "owner":
        raise HTTPException(status_code=403, detail="Only the board owner can remove members")

    target_member = await db.scalar(
        select(BoardMember).where(
            BoardMember.board_id == board_id,
            BoardMember.user_id == member_user_id,
        )
    )
    if not target_member:
        raise HTTPException(status_code=404, detail="Board member not found")
    if target_member.role == "owner":
        raise HTTPException(status_code=400, detail="The board owner cannot be removed")

    await db.delete(target_member)
    await db.commit()

    await manager.revoke_user(board_id, str(member_user_id))
    await manager.broadcast(board_id, {"type": "members:changed"})
    await publish_event(
        board_id,
        {"type": "member:removed", "user_id": str(member_user_id)},
    )




@router.websocket("/ws/boards/{board_id}")
async def board_socket(websocket: WebSocket, board_id: UUID) -> None:
    async with SessionLocal() as db:
        user = await get_current_user_ws(websocket, db)
        member = await member_for(db, board_id, user.id) if user else None
        if member is None:
            await websocket.close(code=1008)
            return
        user_id, username = user.id, user.username

    await manager.connect(board_id, websocket, user_id, username)
    try:
        async with SessionLocal() as db:
            board = await db.get(Board, board_id)
            if board is None or await member_for(db, board_id, user_id) is None:
                await websocket.close(code=1008)
                return
            snapshot = {"type": "document:load", "name": board.name, **live_snapshot(board)}
        await websocket.send_json(snapshot)
        manager.start_presence(board_id, websocket)

        while True:
            try:
                message = await asyncio.wait_for(websocket.receive_json(), timeout=15)
            except asyncio.TimeoutError:
                # Also catch idle sockets that missed a revocation notification.
                async with SessionLocal() as db:
                    allowed = await member_for(db, board_id, user_id) is not None
                if not allowed:
                    await websocket.close(code=1008)
                    return
                continue
            except ValueError:
                await websocket.send_json({"type": "error", "message": "Invalid board event"})
                continue

            if not isinstance(message, dict):
                await websocket.send_json({"type": "error", "message": "Invalid board event"})
                continue

            event_type = message.get("type")
            if event_type in ACTIVITY_EVENTS:
                manager.queue_activity(board_id, websocket, message)
                continue
            async with SessionLocal() as db:
                is_document_edit = event_type in ("document:update", "document:edit")
                board = await locked_board(db, board_id) if is_document_edit else None
                member = await member_for(db, board_id, user_id)
                if member is None or (is_document_edit and board is None):
                    reply = None
                elif member.role not in {"owner", "editor"}:
                    reply = {"type": "error", "message": "Viewers cannot send board events"}
                elif is_document_edit:
                    revision = message.get("revision")
                    if event_type == "document:edit":
                        try:
                            document = apply_board_edits(live_snapshot(board)["document"], BoardEdit.model_validate(message))
                        except EditConflict:
                            reply = {"type": "document:conflict", "revision": board.revision}
                        except (ValueError, TypeError):
                            reply = {"type": "error", "message": "Invalid board edit"}
                        else:
                            reply = None
                    elif type(revision) is not int or not isinstance(message.get("document"), dict):
                        reply = {"type": "error", "message": "Board document and revision are required"}
                    elif revision != board.revision:
                        reply = {"type": "document:conflict", "revision": board.revision}
                    else:
                        document = message["document"]
                        reply = None
                    if reply is None:
                        board.live_document = document
                        board.revision += 1
                        event = {"type": "document:update", "name": board.name, **live_snapshot(board)}
                        reply = {"type": "document:ack", "revision": board.revision}
                        if event_type == "document:edit":
                            reply["name"] = board.name
                            reply.update(live_snapshot(board))
                        await db.commit()
                else:
                    reply = {"type": "error", "message": "Unsupported event"}

            if reply is None:
                await websocket.close(code=1008)
                return
            if reply.get("type") == "document:ack":
                try:
                    await websocket.send_json(reply)
                finally:
                    await publish_event(board_id, event, sender=websocket)
            else:
                await websocket.send_json(reply)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        manager.disconnect(board_id, websocket)
