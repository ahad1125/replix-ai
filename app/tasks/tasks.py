import asyncio
import logging
import time
from datetime import datetime, time as dt_time, timezone
from decimal import Decimal
from sqlalchemy import func, select

from app.core.celery_app import celery_app
from app.db.session import AsyncSessionLocal
from app.models.business import Business
from app.models.notifications import (
    Notification,
    NotificationChannel,
    NotificationStatus,
    NotificationType,
)
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.services.notification_service import NotificationService

logger = logging.getLogger("app.tasks.scheduled")


@celery_app.task(
    name="tasks.ping",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=10,
    time_limit=15,
)
def ping_task(message: str) -> str:
    time.sleep(2)
    return f"pong: {message}"


@celery_app.task(
    name="tasks.always_fail",
    autoretry_for=(Exception,),
    retry_backoff=False,
    retry_jitter=False,
    max_retries=2,
    soft_time_limit=10,
    time_limit=15,
)
def always_fail_task() -> None:
    raise ValueError("intentional failure for automated retry test")


@celery_app.task(name="tasks.daily_business_summary", soft_time_limit=60)
def daily_business_summary_task() -> None:
    asyncio.run(_daily_summary_async())


async def _daily_summary_async() -> None:
    start_of_day = datetime.combine(datetime.now(timezone.utc).date(), dt_time.min, tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        businesses = (await db.execute(select(Business))).scalars().all()
        notif_service = NotificationService(db)
        for biz in businesses:
            total_rev, total_orders = (
                await db.execute(
                    select(
                        func.coalesce(func.sum(Order.total), Decimal("0.00")),
                        func.count(Order.id),
                    ).where(
                        Order.business_id == biz.id,
                        Order.status != OrderStatus.cancelled,
                        Order.created_at >= start_of_day,
                    )
                )
            ).one()
            await notif_service.notify_owners_and_managers(
                business_id=biz.id,
                type=NotificationType.daily_summary,
                title="Daily Business Summary",
                message=f"Today: {int(total_orders)} orders totaling Rs. {Decimal(total_rev).quantize(Decimal('0.01'))}.",
            )


@celery_app.task(name="tasks.retry_failed_notifications", soft_time_limit=60)
def retry_failed_notifications_task() -> None:
    asyncio.run(_retry_failed_notifications_async())


async def _retry_failed_notifications_async() -> None:
    from app.models.customer import Customer
    from app.tasks.whatsapp_tasks import send_whatsapp_message_task

    async with AsyncSessionLocal() as db:
        failed = (
            await db.execute(
                select(Notification).where(
                    Notification.channel == NotificationChannel.whatsapp,
                    Notification.status == NotificationStatus.failed,
                    Notification.attempts < 3,
                ).limit(50)
            )
        ).scalars().all()

        for notif in failed:
            if not notif.customer_id:
                continue
            customer = await db.get(Customer, notif.customer_id)
            if not customer or not customer.phone_number:
                continue
            notif.attempts += 1
            try:
                send_whatsapp_message_task.delay(
                    customer.phone_number,
                    notif.message,
                    idempotency_key=f"notif:{notif.id}:a{notif.attempts}",
                )
                notif.status = NotificationStatus.sent
                notif.sent_at = datetime.now(timezone.utc)
                notif.last_error = None
            except Exception as exc:
                notif.last_error = str(exc)
        await db.commit()


@celery_app.task(name="tasks.cleanup_expired_keys", soft_time_limit=30)
def cleanup_expired_keys_task() -> None:
    logger.info("Periodic cleanup check completed (Redis TTL keys auto-expire)")


@celery_app.task(name="tasks.low_stock_scan", soft_time_limit=60)
def low_stock_scan_task() -> None:
    asyncio.run(_low_stock_scan_async())


async def _low_stock_scan_async() -> None:
    async with AsyncSessionLocal() as db:
        low_products = (
            await db.execute(
                select(Product).where(
                    Product.is_deleted.is_(False),
                    Product.inventory <= Product.low_stock_threshold,
                )
            )
        ).scalars().all()
        notif_service = NotificationService(db)
        for p in low_products:
            await notif_service.notify_owners_and_managers(
                business_id=p.business_id,
                type=NotificationType.low_stock,
                title="Low Stock Scan Alert",
                message=f"'{p.name}' has {p.inventory} units left (threshold: {p.low_stock_threshold}).",
            )
