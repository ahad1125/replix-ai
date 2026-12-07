import json
import logging
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_cache_client, get_db
from app.core.cache import CacheClient
from app.core.config import settings
from app.core.phone import normalize_phone
from app.core.whatsapp_security import verify_whatsapp_signature
from app.models.business import Business
from app.tasks.whatsapp_tasks import (
    process_whatsapp_incoming_message_task,
    process_whatsapp_status_update_task,
)

logger = logging.getLogger("app.webhooks.whatsapp")

router = APIRouter()

WA_PHONE_RATE_LIMIT = 20
WA_PHONE_RATE_WINDOW = 60


@router.get("/whatsapp")
async def verify_whatsapp_webhook(
    hub_mode: str = Query(..., alias="hub.mode"),
    hub_verify_token: str = Query(..., alias="hub.verify_token"),
    hub_challenge: str = Query(..., alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        logger.info("Whatsapp webhook verification succeeded")
        return int(hub_challenge)

    logger.warning("Whatsapp webhook verification failed: token mismatch")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verification failed")


@router.post("/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    db: AsyncSession = Depends(get_db),
    cache: CacheClient = Depends(get_cache_client),
):
    raw_body = await request.body()

    if not verify_whatsapp_signature(raw_body, x_hub_signature_256):
        logger.warning("Whatsapp webhook signature verification failed")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid Signature")

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload")

    entries = payload.get("entry") or []
    if not isinstance(entries, list) or not entries:
        return {"status": "ignored"}

    dispatched_messages = 0
    dispatched_statuses = 0

    for entry in entries:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            metadata = value.get("metadata") or {}
            incoming_phone_number_id = metadata.get("phone_number_id")
            if not incoming_phone_number_id:
                continue

            result = await db.execute(
                select(Business).where(
                    Business.whatsapp_phone_number_id == incoming_phone_number_id
                )
            )
            business = result.scalar_one_or_none()
            if business is None:
                logger.warning(
                    f"No business found for Whatsapp phone_number_id: {incoming_phone_number_id}"
                )
                continue

            for status_item in value.get("statuses") or []:
                process_whatsapp_status_update_task.delay(
                    business_id_str=str(business.id),
                    status_data=status_item,
                )
                dispatched_statuses += 1

            for message in value.get("messages") or []:
                message_id = message.get("id")
                raw_from = message.get("from")
                if not message_id or not raw_from:
                    continue

                customer_phone = normalize_phone(raw_from)
                rl_key = f"ratelimit:wa_phone:{business.id}:{customer_phone}"
                count = await cache.incr(rl_key)
                if count == 1:
                    await cache.expire(rl_key, WA_PHONE_RATE_WINDOW)
                if count > WA_PHONE_RATE_LIMIT:
                    logger.warning(
                        f"Per-phone WhatsApp rate limit exceeded for {customer_phone}"
                    )
                    continue

                process_whatsapp_incoming_message_task.delay(
                    business_id_str=str(business.id),
                    customer_phone=customer_phone,
                    message_id=message_id,
                    msg_type=message.get("type", "unknown"),
                    message_data=message,
                )
                dispatched_messages += 1

    if dispatched_messages == 0 and dispatched_statuses == 0:
        return {"status": "ignored"}

    return {
        "status": "received",
        "messages": dispatched_messages,
        "statuses": dispatched_statuses,
    }
