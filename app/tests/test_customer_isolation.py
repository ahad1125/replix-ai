import uuid
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


def unique_phone() -> str:
    return f"03{uuid.uuid4().int % 10**9:09d}"


@pytest.mark.asyncio
async def test_customer_crud_and_isolation():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:

        # --- Setup: User A + Business A ---
        email_a = unique_email("usera")
        await client.post("/auth/register", json={
            "email": email_a, "password": "Passw0rd!23", "full_name": "User A"
        })
        r = await client.post("/auth/login", json={"email": email_a, "password": "Passw0rd!23"})
        token_a = r.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        r = await client.post("/businesses", json={
            "name": "Burger House", "slug": f"burger-house-{uuid.uuid4().hex[:6]}",
            "phone_number": "03001234567", "currency": "PKR"
        }, headers=headers_a)
        business_a_id = r.json()["id"]
        headers_a["X-Business-Id"] = business_a_id

        # --- Setup: User B + Business B ---
        email_b = unique_email("userb")
        await client.post("/auth/register", json={
            "email": email_b, "password": "Passw0rd!23", "full_name": "User B"
        })
        r = await client.post("/auth/login", json={"email": email_b, "password": "Passw0rd!23"})
        token_b = r.json()["access_token"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        r = await client.post("/businesses", json={
            "name": "Sana's Bakery", "slug": f"sanas-bakery-{uuid.uuid4().hex[:6]}",
            "phone_number": "03007654321", "currency": "PKR"
        }, headers=headers_b)
        business_b_id = r.json()["id"]
        headers_b["X-Business-Id"] = business_b_id

        # --- Create customer under Business A ---
        phone = unique_phone()
        r = await client.post("/customers", json={
            "phone_number": phone,
            "name": "Ahmed",
        }, headers=headers_a)
        assert r.status_code == 201, r.text
        customer_a_id = r.json()["id"]

        # --- Duplicate phone number under same business -> 409 ---
        r = await client.post("/customers", json={
            "phone_number": phone,
            "name": "Ahmed Duplicate",
        }, headers=headers_a)
        assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"

        # --- Same phone number under a DIFFERENT business -> should succeed ---
        r = await client.post("/customers", json={
            "phone_number": phone,
            "name": "Same Number Different Business",
        }, headers=headers_b)
        assert r.status_code == 201, r.text

        # --- List customers ---
        r = await client.get("/customers?page=1&page_size=20", headers=headers_a)
        assert r.status_code == 200, r.text
        body = r.json()
        assert "items" in body and "total" in body
        assert body["total"] >= 1

        # --- Cross-tenant fetch: User B tries Customer A's id -> must 404 ---
        r = await client.get(f"/customers/{customer_a_id}", headers=headers_b)
        assert r.status_code == 404, f"Expected 404, got {r.status_code}: {r.text}"

        # --- Partial update ---
        r = await client.patch(f"/customers/{customer_a_id}", json={
            "address": "123 Main St, Lahore"
        }, headers=headers_a)
        assert r.status_code == 200, r.text
        updated = r.json()
        assert updated["address"] == "123 Main St, Lahore"
        assert updated["name"] == "Ahmed"  # untouched

    print("\n✅ All customer CRUD + tenant-isolation checks passed.")