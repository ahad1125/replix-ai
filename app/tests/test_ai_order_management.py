import uuid
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


def unique_phone() -> str:
    return f"03{uuid.uuid4().int % 10**9:09d}"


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

    products = {}
    for name, price, inventory in [
        ("Zinger Burger", 450.00, 20),
        ("Large Fries", 250.00, 30),
        ("Coke", 100.00, 50),
    ]:
        r = await client.post("/products", json={
            "name": name, "price": price, "inventory": inventory, "is_available": True,
        }, headers=headers)
        assert r.status_code == 201, r.text
        products[name] = r.json()

    return headers, products


@pytest.mark.asyncio
async def test_ai_modify_order_add_item():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiModAddBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "1 zinger burger please", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        order_id = r.json()["order_id"]
        assert order_id is not None

        r = await client.post("/ai/chat", json={
            "message": "add 1 large fries to my order", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "modify_order", f"Expected modify_order, got {body}"
        assert body["order_id"] == order_id, "Should modify the same active order"

        r = await client.get(f"/orders/{order_id}", headers=headers)
        order = r.json()
        assert len(order["items"]) == 2, f"Expected 2 items after add, got: {order['items']}"
        assert float(order["subtotal"]) == 700.00, order  # 450 + 250

        print(f"\n✅ AI correctly added an item to an existing order.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_modify_order_remove_item():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiModRemoveBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "1 zinger burger and 1 coke", "phone_number": phone,
        }, headers=headers)
        order_id = r.json()["order_id"]
        assert order_id is not None

        r = await client.post("/ai/chat", json={
            "message": "remove the coke from my order", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "modify_order"

        r = await client.get(f"/orders/{order_id}", headers=headers)
        order = r.json()
        assert len(order["items"]) == 1, f"Expected 1 item after removal, got: {order['items']}"
        assert order["items"][0]["product_name"] == "Zinger Burger"

        # Confirm coke inventory was restored (50 - 1 + 1 = 50)
        r = await client.get(f"/products/{products['Coke']['id']}", headers=headers)
        assert r.json()["inventory"] == 50, "Inventory should be restocked after removing item"

        print(f"\n✅ AI correctly removed an item and restocked inventory.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_modify_order_change_quantity():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiModQtyBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "2 zinger burgers", "phone_number": phone,
        }, headers=headers)
        order_id = r.json()["order_id"]
        assert order_id is not None

        r = await client.post("/ai/chat", json={
            "message": "make that 5 zinger burgers instead", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "modify_order"

        r = await client.get(f"/orders/{order_id}", headers=headers)
        order = r.json()
        assert order["items"][0]["quantity"] == 5, f"Expected quantity 5, got: {order['items']}"
        assert float(order["subtotal"]) == 2250.00, order  # 5 * 450

        print(f"\n✅ AI correctly changed item quantity.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_modify_order_no_active_order():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiModNoOrderBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "add 1 coke to my order", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "modify_order"
        assert body["order_id"] is None
        assert "couldn't find" in body["reply"].lower() or "active order" in body["reply"].lower()

        print(f"\n✅ AI correctly handled modify request with no active order.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_cancel_order():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiCancelBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "2 zinger burgers", "phone_number": phone,
        }, headers=headers)
        order_id = r.json()["order_id"]
        assert order_id is not None

        r = await client.post("/ai/chat", json={
            "message": "cancel my order", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "cancel_order"
        assert body["order_id"] == order_id

        r = await client.get(f"/orders/{order_id}", headers=headers)
        assert r.json()["status"] == "cancelled"

        # Confirm inventory restored (20 - 2 + 2 = 20)
        r = await client.get(f"/products/{products['Zinger Burger']['id']}", headers=headers)
        assert r.json()["inventory"] == 20, "Inventory should be fully restored after cancellation"

        print(f"\n✅ AI correctly cancelled order and restored inventory.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_cancel_order_no_active_order():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiCancelNoneBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "cancel my order", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "cancel_order"
        assert body["order_id"] is None
        assert "couldn't find" in body["reply"].lower()

        print(f"\n✅ AI correctly handled cancel request with no active order.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_track_order():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiTrackBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "1 zinger burger", "phone_number": phone,
        }, headers=headers)
        order_id = r.json()["order_id"]
        assert order_id is not None

        r = await client.post("/ai/chat", json={
            "message": "where is my order?", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "track_order"
        assert body["order_id"] == order_id
        assert "received" in body["reply"].lower() or "confirmation" in body["reply"].lower(), \
            f"Expected a NEW-status description, got: {body['reply']}"

        print(f"\n✅ AI correctly tracked an active order.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_track_order_falls_back_to_last_order_when_no_active():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiTrackLastBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "1 coke", "phone_number": phone,
        }, headers=headers)
        order_id = r.json()["order_id"]

        # Cancel it, so there's no "active" order anymore, only a past one
        await client.post("/ai/chat", json={"message": "cancel my order", "phone_number": phone}, headers=headers)

        r = await client.post("/ai/chat", json={
            "message": "where is my order?", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "track_order"
        assert body["order_id"] == order_id, "Should fall back to the last order even though it's cancelled"

        print(f"\n✅ AI correctly fell back to the last order when no active order exists.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_track_order_no_orders_at_all():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers, products = await setup_business_with_products(client, "AiTrackNoneBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "where is my order?", "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "track_order"
        assert body["order_id"] is None
        assert "couldn't find" in body["reply"].lower()

        print(f"\n✅ AI correctly handled tracking request with zero orders.\nReply: {body['reply']}")