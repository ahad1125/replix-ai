import logging
from fastapi import APIRouter, status, Depends,Query, HTTPException, Request, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import json

from app.api.deps import get_db, get_idempotency_guard
from app.core.whatsapp_security import verify_whatsapp_signature
from app.core.idempotency import IdempotencyGuard
from app.models.business import Business
from app.services.customer_service import CustomerService
from app.services.ai_service import AIService
from app.tasks.whatsapp_tasks import send_whatsapp_message_task


from app.repositories.order_repository import OrderRepository
from app.repositories.customer_repository import CustomerRepository

from app.core.config import settings

logger = logging.getLogger("app.webhooks.whatsapp")

router = APIRouter()


@router.get('/whatsapp')
async def verify_whatsapp_webhook(
    hub_mode: str = Query(..., alias="hub.mode"),
    hub_verify_token: str = Query(..., alias="hub.verify_token"),
    hub_challenge: str = Query(..., alias="hub.challenge")
):
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        logger.info("Whatsapp webhook verification succeeded")
        return int(hub_challenge)
    
    logger.warning("Whatsapp webhook verification failed: token mismatch")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verification failed")

from app.tasks.whatsapp_tasks import process_whatsapp_incoming_message_task


@router.post("/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None, alias = "X-Hub-Signature-256"),
    db: AsyncSession = Depends(get_db)
):
    raw_body = await request.body()
    
    if not verify_whatsapp_signature(raw_body, x_hub_signature_256):
        logger.warning("Whatsapp webhook signature verification failed")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid Signature")
    
    payload = json.loads(raw_body)
    
    try: 
        entry = payload["entry"][0]
        change = entry["changes"][0]
        value = change["value"]
    except (KeyError, IndexError):
        logger.warning(f"Unexpected whatsapp webhook payload shape: {payload}")
        return {"status": "ignored"}
    
    messages = value.get("messages")
    if not messages:
        return {"status": "ignored"}
    
    incoming_phone_number_id = value["metadata"]["phone_number_id"]
    message = messages[0]
    message_id = message["id"]
    customer_phone = messages["from"]
    
    result = await db.execute(
        select(Business).where(
            Business.whatsapp_phone_number_id == incoming_phone_number_id
        )
    )
    business = result.scalar_one_or_none()
    
    if business is None:
        logger.warning(f"No business found for Whatsapp phone_number_id: {incoming_phone_number_id}")
        return {"status": "ignored"}
    
    process_whatsapp_incoming_message_task.delay(
        business_id_str=str(business.id),
        customer_phone=customer_phone,
        message_id=message_id,
        msg_type=message.get("type", "unknown"),
        message_data=message,
    )
    
    return {"status": "received"}

