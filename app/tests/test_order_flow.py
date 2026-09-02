import uuid
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"


def unique_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


def unique_phone() -> str:
    return f"03{uuid.uuid4().int % 10**9:09d}"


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


async def create_product(client: httpx.AsyncClient, headers: dict, name: str, price: float, inventory: int):
    r = await client.post("/products", json={
        "name": name,
        "description": f"{name} description",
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
async def test_order_creation_pricing_and_inventory():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "OrderBiz")
        customer = await create_customer(client, headers)

        product = await create_product(client, headers, "Zinger Burger", price=450.00, inventory=10)

        # --- Create order: 2 zinger burgers ---
        r = await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 2}],
            "delivery_fee": 100,
            "tax": 0,
            "discount": 0,
        }, headers=headers)
        assert r.status_code == 201, r.text
        order = r.json()

        # --- Verify pricing math: subtotal = 450*2 = 900, total = 900 + 100 = 1000 ---
        assert float(order["subtotal"]) == 900.00, order
        assert float(order["total"]) == 1000.00, order
        assert order["status"] == "NEW"
        assert order["payment_status"] == "PENDING"
        assert len(order["items"]) == 1
        assert order["items"][0]["product_name"] == "Zinger Burger"
        assert float(order["items"][0]["unit_price"]) == 450.00
        assert order["items"][0]["quantity"] == 2
        assert float(order["items"][0]["line_total"]) == 900.00

        # --- Verify inventory was decremented: 10 - 2 = 8 ---
        r = await client.get(f"/products/{product['id']}", headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["inventory"] == 8

        print("\n✅ Order creation, pricing, and inventory decrement all correct.")


@pytest.mark.asyncio
async def test_order_rejects_insufficient_stock():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "StockBiz")
        customer = await create_customer(client, headers)

        product = await create_product(client, headers, "Limited Fries", price=250.00, inventory=3)

        # --- Try to order more than available stock ---
        r = await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 5}],
        }, headers=headers)
        assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"

        # --- Confirm inventory was NOT decremented (transaction rolled back) ---
        r = await client.get(f"/products/{product['id']}", headers=headers)
        assert r.json()["inventory"] == 3, "Inventory should be untouched after failed order"

        print("\n✅ Insufficient stock correctly rejected with no partial inventory change.")


@pytest.mark.asyncio
async def test_order_rejects_unavailable_product():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "UnavailBiz")
        customer = await create_customer(client, headers)

        product = await create_product(client, headers, "Seasonal Item", price=300.00, inventory=10)

        # Mark unavailable
        r = await client.patch(f"/products/{product['id']}", json={"is_available": False}, headers=headers)
        assert r.status_code == 200, r.text

        r = await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 1}],
        }, headers=headers)
        assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"

        print("\n✅ Unavailable product correctly rejected.")


@pytest.mark.asyncio
async def test_order_status_transitions():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers = await setup_business(client, "StatusBiz")
        customer = await create_customer(client, headers)
        product = await create_product(client, headers, "Coke", price=100.00, inventory=20)

        r = await client.post("/orders", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "quantity": 1}],
        }, headers=headers)
        assert r.status_code == 201, r.text
        order_id = r.json()["id"]

        # --- Invalid transition: NEW -> DELIVERED (skipping steps) ---
        r = await client.patch(f"/orders/{order_id}/status", json={"status": "DELIVERED"}, headers=headers)
        assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"

        # --- Valid transition: NEW -> CONFIRMED ---
        r = await client.patch(f"/orders/{order_id}/status", json={"status": "CONFIRMED"}, headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "CONFIRMED"

        # --- Valid transition: CONFIRMED -> PREPARING ---
        r = await client.patch(f"/orders/{order_id}/status", json={"status": "PREPARING"}, headers=headers)
        assert r.status_code == 200, r.text

        # --- Invalid transition: PREPARING -> CONFIRMED (backwards) ---
        r = await client.patch(f"/orders/{order_id}/status", json={"status": "CONFIRMED"}, headers=headers)
        assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"

        # --- Terminal state check: cancel from PREPARING should still work ---
        r = await client.patch(f"/orders/{order_id}/status", json={"status": "CANCELLED"}, headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "CANCELLED"

        # --- No transitions allowed out of CANCELLED ---
        r = await client.patch(f"/orders/{order_id}/status", json={"status": "CONFIRMED"}, headers=headers)
        assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"

        print("\n✅ Order status transition rules enforced correctly.")


@pytest.mark.asyncio
async def test_order_tenant_isolation():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers_a = await setup_business(client, "TenantA")
        headers_b = await setup_business(client, "TenantB")

        customer_a = await create_customer(client, headers_a)
        product_a = await create_product(client, headers_a, "A-Only Product", price=200.00, inventory=5)

        r = await client.post("/orders", json={
            "customer_id": customer_a["id"],
            "items": [{"product_id": product_a["id"], "quantity": 1}],
        }, headers=headers_a)
        assert r.status_code == 201, r.text
        order_a_id = r.json()["id"]

        # --- Business B tries to fetch Business A's order -> 404 ---
        r = await client.get(f"/orders/{order_a_id}", headers=headers_b)
        assert r.status_code == 404, f"Expected 404, got {r.status_code}: {r.text}"

        # --- Business B tries to create an order using Business A's product_id -> 404 ---
        customer_b = await create_customer(client, headers_b)
        r = await client.post("/orders", json={
            "customer_id": customer_b["id"],
            "items": [{"product_id": product_a["id"], "quantity": 1}],
        }, headers=headers_b)
        assert r.status_code == 404, f"Expected 404, got {r.status_code}: {r.text}"

        print("\n✅ Order tenant isolation enforced correctly.")