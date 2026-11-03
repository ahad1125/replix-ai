import json
import logging
from typing import Any, Awaitable, Callable
from app.core.cache import CacheClient

logger = logging.getLogger("app.idempotency")

COMPLETED_TTL = 60 * 60 * 24
PROCESSING_TTL = 30



class IdempotencyGuard:
    
    def __init__(self, cache: CacheClient):
        self.cache = cache
        
    async def already_processed(self, key: str) -> bool:
        existing = await self.cache.get_json(f"idempotency:{key}")
        return existing is not None and existing.get("status") == "done"

    
    async def run_once(self, key: str, operation: Callable[[], Awaitable[Any]]) -> Any:
        redis_key = f"idempotency:{key}"
        
        claimed = await self.cache._client.set(
            redis_key, json.dumps({"status": "processing"}), nx=True, ex=PROCESSING_TTL
        )
        
        if not claimed:
            
            logger.info(f"Idempotency: key already claimed, skipping - {key}")
            existing = await self.cache.get_json(redis_key)
            if existing and existing.get("status") == "done":
                return existing.get("result")

            return None

        try:
            result = await operation()
            await self.cache.set_json(
                redis_key, {"status": "done", "result": result},ttl_seconds=COMPLETED_TTL
            )
            return result
        except Exception:
            
            await self.cache.delete(redis_key)
            raise