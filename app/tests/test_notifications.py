import uuid
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


def unique_phone() -> str:
    return f"03{uuid.uuid4().int % 10**9:09d}"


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
    assert r.status_code == 201, r.text
    headers["X-Business-Id"] = r.json()["id"]
    return headers


async def create_product(client: httpx.AsyncClient, headers: dict, name: str, price: float, inventory: int):
    r = await client.post("/products", json={
        "name": name,
        "price": price,
        "is_available": True,
        "inventory": inventory,
    }, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def create_customer(client: httpx.AsyncClient, headers: dict):
    r = await client.post("/customers", json={
        "phone_number": unique_phone(),
        "name": "Test Customer",
    }, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.asyncio
async def test_new_order_and_low_stock_notifications():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "NotifyBiz")
        customer = await create_customer(client, headers)

        # inventory=6, ordering 2 -> remaining=4, which is <= LOW_STOCK_THRESHOLD (5)
        product = await create_product(client, headers, "Zinger Burger", price=450.00, inventory=6)

        r = await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 2}],
        }, headers=headers)
        assert r.status_code == 201, r.text

        # --- Confirm both NEW_ORDER and LOW_STOCK notifications were created ---
        r = await client.get("/notifications?page=1&page_size=20", headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total"] >= 2, f"Expected at least 2 notifications, got {body['total']}"

        types_found = {n["type"] for n in body["items"]}
        assert "NEW_ORDER" in types_found, f"Expected NEW_ORDER notification, got types: {types_found}"
        assert "LOW_STOCK" in types_found, f"Expected LOW_STOCK notification, got types: {types_found}"

        # All notifications should start as PENDING or SENT (not read yet)
        for n in body["items"]:
            assert n["status"] != "READ", "Newly created notifications should not already be marked read"
            assert n["read_at"] is None

        print("\n✅ New order correctly triggers both NEW_ORDER and LOW_STOCK notifications.")


@pytest.mark.asyncio
async def test_new_order_without_low_stock_only_creates_new_order_notification():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "NoLowStockBiz")
        customer = await create_customer(client, headers)

        # inventory=100, ordering 1 -> remaining=99, well above threshold
        product = await create_product(client, headers, "Coke", price=100.00, inventory=100)

        r = await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 1}],
        }, headers=headers)
        assert r.status_code == 201, r.text

        r = await client.get("/notifications?page=1&page_size=20", headers=headers)
        body = r.json()
        types_found = [n["type"] for n in body["items"]]

        assert "NEW_ORDER" in types_found
        assert "LOW_STOCK" not in types_found, "Should not trigger low stock when inventory stays well above threshold"

        print("\n✅ Low stock notification correctly skipped when inventory is sufficient.")


@pytest.mark.asyncio
async def test_mark_single_notification_read():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "MarkReadBiz")
        customer = await create_customer(client, headers)
        product = await create_product(client, headers, "Fries", price=250.00, inventory=50)

        await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 1}],
        }, headers=headers)

        r = await client.get("/notifications?page=1&page_size=20", headers=headers)
        notification_id = r.json()["items"][0]["id"]

        r = await client.patch(f"/notifications/{notification_id}/read", headers=headers)
        assert r.status_code == 200, r.text
        updated = r.json()
        assert updated["status"] == "READ"
        assert updated["read_at"] is not None

        print("\n✅ Marking a single notification as read works correctly.")


@pytest.mark.asyncio
async def test_mark_all_notifications_read():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "MarkAllReadBiz")
        customer = await create_customer(client, headers)
        # Low inventory to guarantee at least 2 notifications (NEW_ORDER + LOW_STOCK) in one order
        product = await create_product(client, headers, "Seasonal Special", price=300.00, inventory=3)

        await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 1}],
        }, headers=headers)

        r = await client.get("/notifications?page=1&page_size=20", headers=headers)
        total_before = r.json()["total"]
        assert total_before >= 2

        r = await client.patch("/notifications/read-all", headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["marked_read"] == total_before

        # Confirm all are now READ
        r = await client.get("/notifications?page=1&page_size=20", headers=headers)
        for n in r.json()["items"]:
            assert n["status"] == "READ"
            assert n["read_at"] is not None

        print("\n✅ Mark-all-read correctly updates every notification in one call.")


@pytest.mark.asyncio
async def test_notification_tenant_isolation():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers_a = await setup_business(client, "NotifTenantA")
        headers_b = await setup_business(client, "NotifTenantB")

        customer_a = await create_customer(client, headers_a)
        product_a = await create_product(client, headers_a, "A-Only Item", price=200.00, inventory=50)

        await client.post("/orders", json={
            "customer_id": customer_a["id"],
            "items": [{"product_id": product_a["id"], "quantity": 1}],
        }, headers=headers_a)

        r = await client.get("/notifications?page=1&page_size=20", headers=headers_a)
        notification_a_id = r.json()["items"][0]["id"]

        # Business B should see zero notifications (none of A's leaked into their business)
        r = await client.get("/notifications?page=1&page_size=20", headers=headers_b)
        assert r.status_code == 200, r.text
        assert r.json()["total"] == 0, "Business B should not see Business A's notifications"

        # Business B trying to mark Business A's notification as read -> 404
        r = await client.patch(f"/notifications/{notification_a_id}/read", headers=headers_b)
        assert r.status_code == 404, f"Expected 404, got {r.status_code}: {r.text}"

        print("\n✅ Notification tenant isolation enforced correctly.")