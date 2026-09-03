import uuid
import pytest
import httpx
import redis.asyncio as redis

BASE_URL = "http://127.0.0.1:8000/api/v1"
REDIS_URL = "redis://localhost:6379/0"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


async def setup_business(client: httpx.AsyncClient, label: str):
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
    headers["X-Business-Id"] = r.json()["id"]
    return headers, r.json()["id"]


@pytest.mark.asyncio
async def test_product_list_cache_and_invalidation():
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers, business_id = await setup_business(client, "CacheBiz")

        # --- First call: cache miss, populates cache ---
        r = await client.get("/products?page=1&page_size=20", headers=headers)
        assert r.status_code == 200, r.text

        keys_v1 = await redis_client.keys(f"product:list:{business_id}:v1:*")
        assert len(keys_v1) >= 1, "Expected a v1 cache key after first GET"

        # --- Second call: should be a cache hit (same v1 key, no new key created) ---
        r = await client.get("/products?page=1&page_size=20", headers=headers)
        assert r.status_code == 200, r.text
        keys_v1_after = await redis_client.keys(f"product:list:{business_id}:v1:*")
        assert len(keys_v1_after) == len(keys_v1), "Cache key count should not grow on cache hit"

        # --- Create a product: should bump the version counter ---
        r = await client.post("/products", json={
            "name": "Zinger Burger",
            "price": 450.00,
            "is_available": True,
            "inventory": 10,
        }, headers=headers)
        assert r.status_code == 201, r.text

        version = await redis_client.get(f"product:list:version:{business_id}")
        assert version == "2", f"Expected version to bump to 2, got {version}"

        # --- Next list call should create a v2 key, not reuse v1 ---
        r = await client.get("/products?page=1&page_size=20", headers=headers)
        assert r.status_code == 200, r.text
        keys_v2 = await redis_client.keys(f"product:list:{business_id}:v2:*")
        assert len(keys_v2) >= 1, "Expected a new v2 cache key after invalidation"

        # --- Confirm the returned data actually reflects the new product ---
        body = r.json()
        assert body["total"] == 1
        assert body["items"][0]["name"] == "Zinger Burger"

        print("\n✅ Cache-aside + version-based invalidation working correctly.")

    await redis_client.aclose()