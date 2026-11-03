import logging
from app.core.celery_app import celery_app
from app.integrations.whatsapp.client import send_text_message, send_interactive_buttons, send_interactive_list
import asyncio
import uuid
from app.db.session import AsyncSessionLocal
from app.models.business import Business
from app.services.customer_service import CustomerService
from app.services.ai_service import AIService
from app.repositories.order_repository import OrderRepository
from app.repositories.customer_repository import CustomerRepository
from app.core.cache import CacheClient
from app.core.redis import redis_client
from app.core.idempotency import IdempotencyGuard

logger = logging.getLogger("app.tasks.whatsapp")

@celery_app.task(
    name="tasks.send_whatsapp_message",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=10,
    time_limit=15,
)
def send_whatsapp_message_task(to: str, message: str) -> None:
    logger.info(f"Sending Whatsapp message to {to}")
    send_text_message(to, message)
    
    
    
    
@celery_app.task(
    name="tasks.send_whatsapp_buttons",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
    soft_time_limit=10,
)
def send_whatsapp_buttons_task(
    to: str, 
    body_text: str,
    buttons: list[dict],
    header_text: str | None = None,
    footer_text: str | None = None,
) -> None:
    logger.info(f"Sending Whatsapp buttons to {to}")
    send_interactive_buttons(to, body_text, buttons, header_text, footer_text)
    
@celery_app.task(
    name="tasks.process_whatsapp_incoming_message",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    max_retries=3,
    soft_time_limit=30,
    time_limit=45,
)
def process_whatsapp_incoming_message_task(
    business_id_str: str,
    customer_phone: str,
    message_id: str,
    msg_type: str,
    message_data: dict,
) -> None:
    """
    Decoupled Celery task: executes customer lookup, location parsing, AI processing,
    and reply dispatching asynchronously in the background.
    """
    logger.info(f"Processing incoming Whatsapp message async : {message_id}")
    asyncio.run(
        _process_incoming_async(
            uuid.UUID(business_id_str),
            customer_phone,
            message_id,
            msg_type,
            message_data,
        )
    )
    
async def _process_incoming_async(
    business_id: uuid.UUID,
    customer_phone: str,
    message_id: str,
    msg_type: str,
    message_data: dict,
):
    async with AsyncSessionLocal() as db:
        business = await db.get(Business, business_id)
        if not business:
            return
        
        cache = CacheClient(redis_client)
        guard = IdempotencyGuard(cache)
        
        async def _execute():
            existing_customer = await CustomerRepository(db).get_by_phone(business_id, customer_phone)
            is_new_customer = existing_customer is None
            
            if msg_type == "location":
                loc = message_data.get("location", {})
                lat, lng = loc.get("latitude"), loc.get("longitude")
                
                address_name = loc.get("name") or loc.get("address") or f"Pin Location ({lat:.4f}, {lng:.4f})"
                
                customer = await CustomerService(db).get_or_create_by_phone(business_id, customer_phone)
                active_order = await OrderRepository(db).get_latest_active_order(business_id, customer.id)
                
                if active_order:
                    active_order.delivery_address = address_name
                    await db.commit()
                    reply_msg = f"📍 Location received! Saved delivery address: {address_name}"
                else:
                    reply_msg = f"📍 Location received ({address_name}). You don't have an active order right now, but I've saved your location for future orders!"
                
                send_whatsapp_message_task.delay(customer_phone, reply_msg)
                
                return {"handled": True}
            
            elif msg_type in ("text", "interactive"):
                if msg_type == "interactive":
                    interactive = message_data.get("interactive", {})
                    interactive_type = interactive.get("type")
            
                    if interactive_type == "button_reply":
                        text = interactive["button_reply"]["id"].replace("_", " ")
                    elif interactive_type == "list_reply":
                        text = interactive["list_reply"]["id"]
                    else:
                        text = "hello"
                else:
                    text = message_data.get("text", {}).get("body", "hello")
            
                await CustomerService(db).get_or_create_by_phone(business_id, customer_phone)
                ai_service = AIService(db)
                response = await ai_service.handle_message(business_id, customer_phone, text)
                reply_text = response.reply
            
                if is_new_customer:
                    reply_text = (
                        f"👋 Welcome to {business.name}! I'm your AI assistant — ask me about the menu, place an order, or ask any question.\n\n{reply_text}"
                    )
                if response.buttons:
                    send_whatsapp_buttons_task.delay(customer_phone, reply_text, response.buttons)
                else:
                    send_whatsapp_message_task.delay(customer_phone, reply_text)
                return {"handled": True}
            else:
                send_whatsapp_message_task.delay(
                    customer_phone,
                    "Sorry, I can only understand text messages, button clicks, and location pins right now!",
                )
                return {"handled": True}
        await guard.run_once(key=f"whatsapp:message:{message_id}", operation=_execute)
                
            
            
    
    
