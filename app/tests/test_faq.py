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


@pytest.mark.asyncio
async def test_faq_crud_and_tenant_isolation():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        headers_a = await setup_business(client, "FaqBizA")
        headers_b = await setup_business(client, "FaqBizB")

        # --- Create ---
        r = await client.post("/faqs", json={
            "question": "What are your delivery charges?",
            "answer": "Delivery charges are Rs. 100 within city limits.",
        }, headers=headers_a)
        assert r.status_code == 201, r.text
        faq = r.json()
        assert faq["is_active"] is True
        faq_id = faq["id"]

        # --- List (Business A sees it) ---
        r = await client.get("/faqs", headers=headers_a)
        assert r.status_code == 200, r.text
        assert any(f["id"] == faq_id for f in r.json())

        # --- Get by id ---
        r = await client.get(f"/faqs/{faq_id}", headers=headers_a)
        assert r.status_code == 200, r.text
        assert r.json()["question"] == "What are your delivery charges?"

        # --- Update ---
        r = await client.patch(f"/faqs/{faq_id}", json={
            "answer": "Delivery charges are Rs. 150 within city limits.",
        }, headers=headers_a)
        assert r.status_code == 200, r.text
        assert r.json()["answer"] == "Delivery charges are Rs. 150 within city limits."
        assert r.json()["question"] == "What are your delivery charges?"  # untouched

        # --- Tenant isolation: Business B cannot see or fetch Business A's FAQ ---
        r = await client.get("/faqs", headers=headers_b)
        assert r.status_code == 200, r.text
        assert all(f["id"] != faq_id for f in r.json()), "Business B should not see Business A's FAQ"

        r = await client.get(f"/faqs/{faq_id}", headers=headers_b)
        assert r.status_code == 404, f"Expected 404, got {r.status_code}: {r.text}"

        # --- Delete ---
        r = await client.delete(f"/faqs/{faq_id}", headers=headers_a)
        assert r.status_code == 204, r.text

        r = await client.get(f"/faqs/{faq_id}", headers=headers_a)
        assert r.status_code == 404, r.text

        print("\n✅ FAQ CRUD and tenant isolation all working correctly.")


@pytest.mark.asyncio
async def test_ai_faq_matches_and_returns_stored_answer_verbatim():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers = await setup_business(client, "FaqAiMatchBiz")
        phone = unique_phone()

        stored_answer = "We are open from 10 AM to 11 PM, seven days a week."
        r = await client.post("/faqs", json={
            "question": "What are your opening hours?",
            "answer": stored_answer,
        }, headers=headers)
        assert r.status_code == 201, r.text
        
        
        

        r = await client.post("/ai/chat", json={
            "message": "What are your opening hours?",
            "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        assert body["intent"] == "faq", f"Expected faq intent, got {body['intent']}"
        assert stored_answer in body["reply"], \
            f"Expected the exact stored answer to appear verbatim, got: {body['reply']}"

        print(f"\n✅ AI correctly matched FAQ and returned the stored answer verbatim.\nReply: {body['reply']}")


@pytest.mark.asyncio
async def test_ai_faq_fallback_on_unrelated_message():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers = await setup_business(client, "FaqAiNoMatchBiz")
        phone = unique_phone()

        # Seed an unrelated FAQ so we're testing "doesn't false-positive match", not "no FAQs at all"
        await client.post("/faqs", json={
            "question": "Do you accept cash on delivery?",
            "answer": "Yes, cash on delivery is available.",
        }, headers=headers)

        r = await client.post("/ai/chat", json={
            "message": "What is the airspeed velocity of an unladen swallow?",
            "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        # Should NOT return the unrelated cash-on-delivery answer
        assert "cash on delivery" not in body["reply"].lower(), \
            f"AI incorrectly matched an unrelated FAQ, got: {body['reply']}"

        print(f"\n✅ AI correctly avoided a false-positive FAQ match for an unrelated question.\nReply: {body['reply']} (intent: {body['intent']})")


        
        
@pytest.mark.asyncio
async def test_ai_faq_empty_state_fallback():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        headers = await setup_business(client, "FaqEmptyBiz")
        phone = unique_phone()

        r = await client.post("/ai/chat", json={
            "message": "What are your delivery charges?",
            "phone_number": phone,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()

        reply_lower = body["reply"].lower()
        assert any(word in reply_lower for word in [
            "don't have", "dont have", "not sure", "no information", "unable", "handy", "follow up"
        ]), f"Expected a graceful 'no info available' fallback, got: {body['reply']}"

        print(f"\n✅ AI correctly handled FAQ query with zero FAQs configured.\nReply: {body['reply']}")        