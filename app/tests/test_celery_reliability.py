import asyncio
import pytest
import httpx

BASE_URL = "http://127.0.0.1:8000"


@pytest.mark.asyncio
async def test_task_retries_then_fails():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        r = await client.post("/test/celery-fail")
        assert r.status_code == 200, r.text
        task_id = r.json()["task_id"]

        # Poll for up to ~15 seconds (task retries twice at 1s intervals, plus execution time)
        final_status = None
        for _ in range(30):
            r = await client.get(f"/test/celery-result/{task_id}")
            status = r.json()["status"]
            if status in ("SUCCESS", "FAILURE"):
                final_status = status
                break
            await asyncio.sleep(0.5)

        assert final_status == "FAILURE", f"Expected eventual FAILURE, got {final_status}"
        print(f"\n✅ Task correctly retried and ended in FAILURE after exhausting retries.")