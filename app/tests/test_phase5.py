import uuid
import pytest
import httpx
import redis.asyncio as redis

from app.core.config import settings

BASE_URL = "http://127.0.0.1:8000/api/v1"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


async def setup_business(client: httpx.AsyncClient, label: str):
    """Registers a user, logs in, creates a business. Returns headers dict with auth + business id."""
    email = unique_email(label)
    await client.post("/auth/register", json={
        "email": email, "password": "Passw0rd!23", "full_name": label
    })
    r = await client.post("/auth/login", json={"email": email, "password": "Passw0rd!23"})
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r = await client.post("/businesses", json={
        "name": f"{label} Business",
        "slug": f"{label.lower()}-{uuid.uuid4().hex[:6]}",
        "phone_number": "03001234567",
        "currency": "PKR",
    }, headers=headers)
    assert r.status_code == 201, r.text
    headers["X-Business-Id"] = r.json()["id"]
    return headers


async def create_product(client: httpx.AsyncClient, headers: dict, name: str, price: float, inventory: int = 10):
    r = await client.post("/products", json={
        "name": name,
        "description": f"{name} description",
        "price": price,
        "is_available": True,
        "inventory": inventory,
    }, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def get_redis_client() -> redis.Redis:
    return redis.from_url(settings.redis_url, decode_responses=True)


# ---------- Caching ----------

@pytest.mark.asyncio
async def test_product_list_cache_hit_returns_same_data():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "CacheBiz")
        await create_product(client, headers, "Zinger Burger", price=450.00)

        first = await client.get("/products?page=1", headers=headers)
        second = await client.get("/products?page=1", headers=headers)

        assert first.status_code == 200, first.text
        assert second.status_code == 200, second.text
        assert first.json() == second.json()

        print("\n✅ Product list cache hit returns identical data.")


@pytest.mark.asyncio
async def test_product_cache_invalidates_on_create():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "InvalBiz")
        business_id = headers["X-Business-Id"]
        rds = get_redis_client()

        # Populate cache with an initial list call
        await client.get("/products?page=1", headers=headers)
        version_before = await rds.get(f"product:list:version:{business_id}")

        await create_product(client, headers, "New Item", price=100.00)

        version_after = await rds.get(f"product:list:version:{business_id}")
        await rds.aclose()

        assert int(version_after or 1) > int(version_before or 1), (
            f"Expected version bump, got before={version_before}, after={version_after}"
        )

        print("\n✅ Product list cache version bumped after create.")


@pytest.mark.asyncio
async def test_product_list_reflects_fresh_data_after_update():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "FreshBiz")
        product = await create_product(client, headers, "Old Name", price=200.00)

        await client.get("/products?page=1", headers=headers)  # populate cache

        r = await client.patch(f"/products/{product['id']}", json={"name": "Updated Name"}, headers=headers)
        assert r.status_code == 200, r.text

        resp = await client.get("/products?page=1", headers=headers)
        names = [item["name"] for item in resp.json()["items"]]
        assert "Updated Name" in names
        assert "Old Name" not in names

        print("\n✅ Product list reflects fresh data after update (cache invalidated).")


# ---------- Rate limiting ----------

@pytest.mark.asyncio
async def test_login_rate_limit_returns_429_after_threshold():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        # Clear any leftover rate-limit counter from previous runs so this test is deterministic
        rds = get_redis_client()
        await rds.delete("ratelimit:login:127.0.0.1")
        await rds.aclose()

        payload = {"email": "nonexistent@example.com", "password": "wrongpass"}

        responses = []
        for _ in range(6):
            resp = await client.post("/auth/login", json=payload)
            responses.append(resp.status_code)

        assert responses[:5] == [401] * 5, responses
        assert responses[5] == 429, responses

        print("\n✅ Login rate limit returns 429 after 5 failed attempts.")


@pytest.mark.asyncio
async def test_login_rate_limit_resets_after_window():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        rds = get_redis_client()
        key = "ratelimit:login:127.0.0.1"
        await rds.delete(key)

        payload = {"email": "nonexistent@example.com", "password": "wrongpass"}

        for _ in range(5):
            await client.post("/auth/login", json=payload)

        # Manually expire the window instead of sleeping 60s in the test
        await rds.delete(key)
        await rds.aclose()

        resp = await client.post("/auth/login", json=payload)
        assert resp.status_code == 401, resp.text  # not 429 — window reset

        print("\n✅ Login rate limit resets after window clears.")


# ---------- Celery retry (unit-level, no live worker needed) ----------

def test_ping_task_has_retry_configuration():
    from app.tasks.tasks import ping_task

    assert ping_task.max_retries == 3
    assert ping_task.autoretry_for == (Exception,)