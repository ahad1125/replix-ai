import uuid
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"


@pytest.mark.asyncio
async def test_login_rate_limit_returns_429_after_threshold():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        email = f"ratelimit_{uuid.uuid4().hex[:8]}@test.com"

        statuses = []
        for _ in range(6):
            r = await client.post("/auth/login", json={
                "email": email,
                "password": "wrong-password",
            })
            statuses.append(r.status_code)

        # First 5 attempts: wrong credentials -> 401
        assert statuses[:5] == [401] * 5, f"Expected first 5 to be 401, got {statuses[:5]}"

        # 6th attempt: rate limit should kick in -> 429
        assert statuses[5] == 429, f"Expected 6th attempt to be 429, got {statuses[5]}"

        print("\n✅ Login rate limiting correctly blocks after 5 requests/minute.")