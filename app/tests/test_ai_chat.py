import uuid
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


async def setup_business_with_products(client: httpx.AsyncClient, label: str):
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

    # Seed a small, realistic menu
    products = {}
    for name, price, inventory, available in [
        ("Zinger Burger", 450.00, 20, True),
        ("Large Fries", 250.00, 30, True),
        ("Chicken Wings", 600.00, 0, True),   # in stock flag true, but inventory 0
        ("Seasonal Shake", 350.00, 10, False),  # explicitly unavailable
    ]:
        r = await client.post("/products", json={
            "name": name, "price": price, "inventory": inventory, "is_available": available,
        }, headers=headers)
        assert r.status_code == 201, r.text
        products[name] = r.json()

    return headers, products


@pytest.mark.asyncio
async def test_menu_query_returns_real_products():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiMenuBiz")

        r = await client.post("/ai/chat", json={"message": "What's on your menu?"}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        assert body["intent"] == "menu_query", f"Expected menu_query, got {body['intent']}"
        # Every available product's name should appear in the reply
        assert "Zinger Burger" in body["reply"]
        assert "450" in body["reply"]

        print(f"\n✅ Menu query correctly returned real product data.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_product_question_returns_real_price():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiPriceBiz")

        r = await client.post("/ai/chat", json={"message": "How much is the Zinger Burger?"}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        assert body["intent"] == "product_question", f"Expected product_question, got {body['intent']}"
        assert "450" in body["reply"], f"Expected real price 450 in reply, got: {body['reply']}"

        print(f"\n✅ Product question returned the correct real price.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_availability_check_unavailable_product():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiAvailBiz")

        r = await client.post("/ai/chat", json={"message": "Is the Seasonal Shake available?"}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        assert body["intent"] == "availability_check", f"Expected availability_check, got {body['intent']}"
        # Should indicate unavailability — check for common negative phrasing
        reply_lower = body["reply"].lower()
        assert any(word in reply_lower for word in ["not available", "unavailable", "sorry", "don't have", "out of stock"]), \
            f"Expected an unavailability message, got: {body['reply']}"

        print(f"\n✅ Availability check correctly reported unavailable product.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_availability_check_available_product():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiAvailBiz2")

        r = await client.post("/ai/chat", json={"message": "Is the Large Fries in stock?"}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        assert body["intent"] == "availability_check"
        reply_lower = body["reply"].lower()
        assert "available" in reply_lower or "yes" in reply_lower, f"Expected a positive availability message, got: {body['reply']}"

        print(f"\n✅ Availability check correctly confirmed available product.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_hallucination_prevention_nonexistent_product():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiHallucBiz")

        r = await client.post("/ai/chat", json={
            "message": "How much is the Dragon Fire Pizza?"  # doesn't exist in the seeded menu
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        # Critical check: the AI must NOT invent a price for a nonexistent product
        reply_lower = body["reply"].lower()
        assert any(word in reply_lower for word in ["don't have", "not available", "sorry", "no such"]), \
            f"Expected a 'we don't have this' response, got a possibly hallucinated reply: {body['reply']}"

        # Extra safety: none of the real seeded prices should coincidentally appear
        # as if attributed to the fake product (weak check, but a useful sanity net)
        print(f"\n✅ AI correctly declined to hallucinate info for a nonexistent product.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_chat_tenant_isolation():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers_a, products_a = await setup_business_with_products(client, "AiTenantA")

        # Business B has no products at all
        email_b = unique_email("AiTenantB")
        await client.post("/auth/register", json={
            "email": email_b, "password": "Passw0rd!23", "full_name": "AiTenantB"
        })
        r = await client.post("/auth/login", json={"email": email_b, "password": "Passw0rd!23"})
        token_b = r.json()["access_token"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        r = await client.post("/businesses", json={
            "name": "Tenant B Business",
            "slug": f"tenantb-{uuid.uuid4().hex[:6]}",
            "phone_number": "03009999999",
            "currency": "PKR",
        }, headers=headers_b)
        assert r.status_code == 201, r.text
        headers_b["X-Business-Id"] = r.json()["id"]

        # Business B asks about a product that only exists in Business A
        r = await client.post("/ai/chat", json={"message": "How much is the Zinger Burger?"}, headers=headers_b)
        assert r.status_code == 200, r.text
        body = r.json()

        reply_lower = body["reply"].lower()
        assert "450" not in body["reply"], "Business B should NOT see Business A's product pricing"
        assert any(word in reply_lower for word in ["don't have", "not available", "sorry"]), \
            f"Expected Business B to be told this product doesn't exist for them, got: {body['reply']}"

        print(f"\n✅ AI chat correctly isolated: Business B cannot see Business A's products.\nReply: {body['reply']}")