import uuid
import pytest
from app.core.cache import CacheClient
from app.core.idempotency import IdempotencyGuard
import redis.asyncio as redis

REDIS_URL = "redis://localhost:6379/0"


@pytest.mark.asyncio
async def test_run_once_only_executes_operation_once():
    client = redis.from_url(REDIS_URL, decode_responses=True)
    cache = CacheClient(client)
    guard = IdempotencyGuard(cache)

    key = f"test:{uuid.uuid4().hex}"
    call_count = {"n": 0}

    async def fake_operation():
        call_count["n"] += 1
        return {"order_id": "abc123"}

    # First call: should actually execute
    result1 = await guard.run_once(key, fake_operation)
    assert result1 == {"order_id": "abc123"}
    assert call_count["n"] == 1

    # Second call, same key: should NOT execute again
    result2 = await guard.run_once(key, fake_operation)
    assert result2 == {"order_id": "abc123"}
    assert call_count["n"] == 1, "Operation should not run twice for the same idempotency key"

    await client.aclose()
    print("\n✅ Idempotency guard correctly prevents duplicate execution.")