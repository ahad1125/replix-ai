import json
from typing import Any
import redis.asyncio as redis

class CacheClient:
    def __init__(self, client: redis.Redis):
        self._client = client
        
    async def get_json(self, key: str) -> Any | None:
        raw = await self._client.get(key)
        return json.loads(raw) if raw else None
    
    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
        await self._client.set(key, json.dumps(value), ex=ttl_seconds)
        
    async def delete(self, key: str) -> None:
        await self._client.delete(key)
        
    async def incr(self, key: str) -> int:
        return await self._client.incr(key)
    
    async def get_raw(self, key: str) -> str | None:
        return await self._client.get(key)
    
    async def expire(self, key: str, seconds: int) -> None:
        await self._client.expire(key, seconds)
        
    async def set_raw(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        await self._client.set(key, value, ex=ttl_seconds)
    