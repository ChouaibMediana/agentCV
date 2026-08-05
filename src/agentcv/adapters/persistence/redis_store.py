from __future__ import annotations

from datetime import date

import redis.asyncio as redis

from agentcv.config.settings import Settings, get_settings


class RedisQuotaStore:
    def __init__(self, client: redis.Redis) -> None:
        self.client = client

    @classmethod
    async def create(cls, settings: Settings | None = None) -> RedisQuotaStore:
        settings = settings or get_settings()
        client = redis.from_url(settings.redis_url, decode_responses=True)
        return cls(client)

    def _key(self) -> str:
        return f"agentcv:apply_quota:{date.today().isoformat()}"

    async def can_apply(self, daily_limit: int) -> bool:
        current = await self.client.get(self._key())
        return int(current or 0) < daily_limit

    async def increment_apply(self) -> int:
        key = self._key()
        value = await self.client.incr(key)
        await self.client.expire(key, 60 * 60 * 48)
        return int(value)


class RedisDedupCache:
    def __init__(self, client: redis.Redis) -> None:
        self.client = client

    @classmethod
    async def create(cls, settings: Settings | None = None) -> RedisDedupCache:
        settings = settings or get_settings()
        client = redis.from_url(settings.redis_url, decode_responses=True)
        return cls(client)

    async def is_duplicate(self, content_hash: str) -> bool:
        return bool(await self.client.sismember("agentcv:dedup", content_hash))

    async def remember(self, content_hash: str) -> None:
        await self.client.sadd("agentcv:dedup", content_hash)
