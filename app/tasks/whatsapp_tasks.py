import asyncio
import logging
import uuid

from app.core.cache import CacheClient
from app.core.celery_app import celery_app
from app.core.idempotency import IdempotencyGuard
from app.core.phone import normalize_phone
from app.core.redis import redis_client
from app.db.session import AsyncSessionLocal
from app.integrations.whatsapp.client import send_interactive_buttons, send_text_message
from app.models.business import Business
from app.models.message import MessageDeliveryStatus
from app.models.notifications import NotificationType
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.order_repository import OrderRepository
from app.services.ai_service import AIService
from app.services.conversation_service import ConversationService
from app.services.notification_service import NotificationService

logger = logging.getLogger("app.tasks.whatsapp")


def _claim_send_slot(idempotency_key: str) -> bool:
    """Claims a 24h Redis slot for an outbound WhatsApp send. Returns False if already sent."""
    import redis

    from app.core.config import settings

    client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        return bool(client.set(f"wa_send:{idempotency_key}", "1", nx=True, ex=86400))
    finally:
        client.close()


def _release_send_slot(idempotency_key: str) -> None:
    """Releases the slot on failure so Celery retries can re-attempt delivery."""
    import redis

    from app.core.config import settings

    client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        client.delete(f"wa_send:{idempotency_key}")
    finally:
        client.close()


@celery_app.task(
    bind=True,
    name="tasks.send_whatsapp_message",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=10,
    time_limit=15,
)
def send_whatsapp_message_task(
    self, to: str, message: str, idempotency_key: str | None = None
) -> None:
    key = idempotency_key or f"task:{self.request.id}"
    if not _claim_send_slot(key):
        logger.info(f"Skipping duplicate WhatsApp message send (key={key})")
        return

    try:
        logger.info(f"Sending Whatsapp message to {to}")
        send_text_message(to, message)
    except Exception:
        _release_send_slot(key)
        raise


@celery_app.task(
    bind=True,
    name="tasks.send_whatsapp_buttons",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
    soft_time_limit=10,
)
def send_whatsapp_buttons_task(
    self,
    to: str,
    body_text: str,
    buttons: list[dict],
    header_text: str | None = None,
    footer_text: str | None = None,
    idempotency_key: str | None = None,
) -> None:
    key = idempotency_key or f"task:{self.request.id}"
    if not _claim_send_slot(key):
        logger.info(f"Skipping duplicate WhatsApp buttons send (key={key})")
        return

    try:
        logger.info(f"Sending Whatsapp buttons to {to}")
        send_interactive_buttons(to, body_text, buttons, header_text, footer_text)
    except Exception:
        _release_send_slot(key)
        raise


def _run_async_in_fresh_loop(coro_factory) -> None:
    """Run an async task function with a fresh NullPool DB engine and Redis client."""
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    import redis.asyncio as aioredis
    from app.core.config import settings
    from app.db.session import _connect_args, _db_url

    async def _isolated():
        local_engine = create_async_engine(
            _db_url, poolclass=NullPool, connect_args=_connect_args
        )
        local_session = async_sessionmaker(
            bind=local_engine, class_=AsyncSession, expire_on_commit=False
        )
        local_redis = aioredis.from_url(settings.redis_url, decode_responses=True)
        try:
            await coro_factory(local_session, local_redis)
        finally:
            await local_redis.aclose()
            await local_engine.dispose()

    try:
        asyncio.get_running_loop()
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(asyncio.run, _isolated()).result()
    except RuntimeError:
        asyncio.run(_isolated())


def _run_in_isolated_loop(
    business_id: uuid.UUID,
    customer_phone: str,
    message_id: str,
    msg_type: str,
    message_data: dict,
) -> None:
    _run_async_in_fresh_loop(
        lambda session_factory, redis_conn: _process_incoming_async(
            business_id,
            customer_phone,
            message_id,
            msg_type,
            message_data,
            session_factory=session_factory,
            redis_conn=redis_conn,
        )
    )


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
    Decoupled Celery task: executes conversation/message persistence, location parsing,
    AI processing, and reply dispatching asynchronously in the background.
    """
    logger.info(f"Processing incoming Whatsapp message async : {message_id}")
    _run_in_isolated_loop(
        uuid.UUID(business_id_str),
        customer_phone,
        message_id,
        msg_type,
        message_data,
    )


async def _process_incoming_async(
    business_id: uuid.UUID,
    customer_phone: str,
    message_id: str,
    msg_type: str,
    message_data: dict,
    session_factory=AsyncSessionLocal,
    redis_conn=redis_client,
):
    normalized_phone = normalize_phone(customer_phone)

    async with session_factory() as db:
        business = await db.get(Business, business_id)
        if not business:
            return

        cache = CacheClient(redis_conn)
        guard = IdempotencyGuard(cache)

        async def _execute():
            existing_customer = await CustomerRepository(db).get_by_phone(business_id, normalized_phone)

            if existing_customer and existing_customer.is_blocked:
                logger.info(
                    f"Ignoring message from blocked customer {normalized_phone} for business {business_id}"
                )
                return {"handled": False, "blocked": True}

            is_new_customer = existing_customer is None

            conv_service = ConversationService(db)
            conv = await conv_service.get_or_create_conversation(business_id, normalized_phone)
            await conv_service.persist_inbound_message(
                conversation_id=conv.id,
                business_id=business_id,
                wa_message_id=message_id,
                msg_type=msg_type,
                message_data=message_data,
            )

            if not conv.bot_enabled:
                await db.commit()
                return {"handled": True, "bot_paused": True}

            if msg_type == "location":
                loc = message_data.get("location", {})
                lat, lng = loc.get("latitude"), loc.get("longitude")
                coords_label = (
                    f"Pin Location ({lat:.4f}, {lng:.4f})"
                    if isinstance(lat, (int, float)) and isinstance(lng, (int, float))
                    else "Pin Location"
                )
                address_name = loc.get("name") or loc.get("address") or coords_label

                active_order = await OrderRepository(db).get_latest_active_order(
                    business_id, conv.customer_id
                )
                if active_order:
                    active_order.delivery_address = address_name
                    reply_msg = f"📍 Location received! Saved delivery address: {address_name}"
                else:
                    reply_msg = (
                        f"📍 Location received ({address_name}). You don't have an active order right now, "
                        "but I've saved your location for future orders!"
                    )

                await conv_service.persist_outbound_message(
                    conversation_id=conv.id,
                    business_id=business_id,
                    body=reply_msg,
                    sender_type="bot",
                )
                await db.commit()
                send_whatsapp_message_task.delay(normalized_phone, reply_msg)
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

                ai_service = AIService(db, redis_conn=redis_conn)
                response = await ai_service.handle_message(business_id, normalized_phone, text)
                reply_text = response.reply

                if is_new_customer:
                    reply_text = (
                        f"👋 Welcome to {business.name}! I'm your AI assistant — ask me about the menu, "
                        f"place an order, or ask any question.\n\n{reply_text}"
                    )

                await conv_service.persist_outbound_message(
                    conversation_id=conv.id,
                    business_id=business_id,
                    body=reply_text,
                    sender_type="bot",
                )
                await db.commit()

                if response.buttons:
                    send_whatsapp_buttons_task.delay(normalized_phone, reply_text, response.buttons)
                else:
                    send_whatsapp_message_task.delay(normalized_phone, reply_text)
                return {"handled": True}

            else:
                unsupported_msg = (
                    "Sorry, I can only understand text messages, button clicks, and location pins right now!"
                )
                await conv_service.persist_outbound_message(
                    conversation_id=conv.id,
                    business_id=business_id,
                    body=unsupported_msg,
                    sender_type="bot",
                )
                await db.commit()
                send_whatsapp_message_task.delay(normalized_phone, unsupported_msg)
                return {"handled": True}

        await guard.run_once(key=f"whatsapp:message:{message_id}", operation=_execute)


@celery_app.task(
    name="tasks.process_whatsapp_status_update",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
    soft_time_limit=15,
    time_limit=20,
)
def process_whatsapp_status_update_task(business_id_str: str, status_data: dict) -> None:
    """Update Message.delivery_status from Meta WhatsApp status webhooks."""
    _run_async_in_fresh_loop(
        lambda session_factory, _redis: _process_status_async(
            uuid.UUID(business_id_str), status_data, session_factory=session_factory
        )
    )


async def _process_status_async(
    business_id: uuid.UUID,
    status_data: dict,
    session_factory=AsyncSessionLocal,
) -> None:
    wa_message_id = status_data.get("id")
    raw_status = (status_data.get("status") or "").lower()
    if not wa_message_id or raw_status not in ("sent", "delivered", "read", "failed"):
        return

    status_enum = MessageDeliveryStatus(raw_status)
    errors = status_data.get("errors") or []
    error_code = str(errors[0].get("code")) if errors and isinstance(errors[0], dict) else None

    async with session_factory() as db:
        repo = ConversationRepository(db)
        await repo.update_delivery_status(
            business_id=business_id,
            wa_message_id=wa_message_id,
            status=status_enum,
            error_code=error_code,
        )
        await db.commit()

        if status_enum == MessageDeliveryStatus.failed:
            await NotificationService(db).notify_owners_and_managers(
                business_id=business_id,
                type=NotificationType.message_failed,
                title="WhatsApp Message Failed",
                message=f"Outbound message {wa_message_id} failed (error: {error_code or 'unknown'}).",
                data={"wa_message_id": wa_message_id, "error_code": error_code},
            )
