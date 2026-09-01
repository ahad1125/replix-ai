import uuid
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


@pytest.mark.asyncio
async def test_product_tenant_isolation():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:

        # --- Setup: User A + Business A ---
        email_a = unique_email("usera")
        r = await client.post("/auth/register", json={
            "email": email_a, "password": "Passw0rd!23", "full_name": "User A"
        })
        assert r.status_code == 201, r.text

        r = await client.post("/auth/login", json={"email": email_a, "password": "Passw0rd!23"})
        assert r.status_code == 200, r.text
        token_a = r.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        r = await client.post("/businesses", json={
            "name": "Burger House", "slug": f"burger-house-{uuid.uuid4().hex[:6]}",
            "phone_number": "03001234567", "currency": "PKR"
        }, headers=headers_a)
        assert r.status_code == 201, r.text
        business_a_id = r.json()["id"]
        headers_a["X-Business-Id"] = business_a_id

        # --- Setup: User B + Business B ---
        email_b = unique_email("userb")
        r = await client.post("/auth/register", json={
            "email": email_b, "password": "Passw0rd!23", "full_name": "User B"
        })
        assert r.status_code == 201, r.text

        r = await client.post("/auth/login", json={"email": email_b, "password": "Passw0rd!23"})
        token_b = r.json()["access_token"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        r = await client.post("/businesses", json={
            "name": "Sana's Bakery", "slug": f"sanas-bakery-{uuid.uuid4().hex[:6]}",
            "phone_number": "03007654321", "currency": "PKR"
        }, headers=headers_b)
        assert r.status_code == 201, r.text
        business_b_id = r.json()["id"]
        headers_b["X-Business-Id"] = business_b_id

        # --- Create category under Business A ---
        r = await client.post("/categories", json={"name": "Burgers"}, headers=headers_a)
        assert r.status_code == 201, r.text
        category_a_id = r.json()["id"]

        # --- Create product under Business A ---
        r = await client.post("/products", json={
            "name": "Zinger Burger",
            "description": "Crispy fried chicken burger",
            "price": 450.00,
            "category_id": category_a_id,
            "is_available": True,
            "inventory": 25,
        }, headers=headers_a)
        assert r.status_code == 201, r.text
        product_a_id = r.json()["id"]

        # --- List products, check pagination shape ---
        r = await client.get("/products?page=1&page_size=20", headers=headers_a)
        assert r.status_code == 200, r.text
        body = r.json()
        assert "items" in body and "total" in body and "page" in body and "page_size" in body
        assert body["total"] >= 1

        # --- Cross-tenant fetch: User B tries Product A's id -> must 404 ---
        r = await client.get(f"/products/{product_a_id}", headers=headers_b)
        assert r.status_code == 404, f"Expected 404, got {r.status_code}: {r.text}"

        # --- Partial update: only price changes ---
        r = await client.patch(f"/products/{product_a_id}", json={"price": 500.00}, headers=headers_a)
        assert r.status_code == 200, r.text
        updated = r.json()
        assert float(updated["price"]) == 500.00
        assert updated["name"] == "Zinger Burger"
        assert updated["inventory"] == 25

        # --- Delete, then confirm gone ---
        r = await client.delete(f"/products/{product_a_id}", headers=headers_a)
        assert r.status_code == 204, r.text

        r = await client.get(f"/products/{product_a_id}", headers=headers_a)
        assert r.status_code == 404, r.text

        # --- Bonus: cross-tenant access with random UUID -> 403 not 404 ---
        r = await client.get("/businesses/me", headers={
            "Authorization": f"Bearer {token_a}",
            "X-Business-Id": "11111111-1111-1111-1111-111111111111",
        })
        assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"

    print("\n✅ All product tenant-isolation checks passed.")