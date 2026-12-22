import asyncio
import json
from uuid import UUID

from redis.asyncio import Redis


HEARTBEAT_SECONDS = 10
LEASE_SECONDS = 30
REDIS_TIMEOUT_SECONDS = 2

# One room lease per worker. The worker's payload is deduplicated from its
# live sockets, so a user can have connections on several different workers.
_UPDATE_LEASE = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
local expired = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', now)
for _, worker in ipairs(expired) do
    redis.call('HDEL', KEYS[2], worker)
end
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)

if ARGV[1] ~= '' then
    if ARGV[2] == '[]' then
        redis.call('ZREM', KEYS[1], ARGV[1])
        redis.call('HDEL', KEYS[2], ARGV[1])
    else
        local ttl = tonumber(ARGV[3])
        redis.call('ZADD', KEYS[1], now + ttl * 1000, ARGV[1])
        redis.call('HSET', KEYS[2], ARGV[1], ARGV[2])
        redis.call('EXPIRE', KEYS[1], ttl)
        redis.call('EXPIRE', KEYS[2], ttl)
    end
end

return redis.call('HVALS', KEYS[2])
"""


class PresenceStore:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def snapshot(
        self, board_id: UUID, worker: str = "", users: list[dict[str, str]] | None = None,
    ) -> list[dict[str, str]]:
        key = f"archboard:presence:{{{board_id}}}"
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            leases = await self.redis.eval(
                _UPDATE_LEASE, 2, f"{key}:expires", f"{key}:workers",
                worker, json.dumps(users or []), LEASE_SECONDS,
            )
        online = {user["user_id"]: user for lease in leases for user in json.loads(lease)}
        return [online[user_id] for user_id in sorted(online)]
