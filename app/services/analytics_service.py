import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import CacheClient
from app.models.businness_setting import BusinessSetting
from app.models.customer import Customer
from app.models.notifications import Notification, NotificationStatus
from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem
from app.models.product import Product


class AnalyticsService:
    def __init__(self, db: AsyncSession, cache: CacheClient):
        self.db = db
        self.cache = cache

    async def _get_tz(self, business_id: uuid.UUID) -> ZoneInfo:
        setting = await self.db.get(BusinessSetting, business_id)
        tz_name = setting.timezone if setting else "Asia/Karachi"
        try:
            return ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            return ZoneInfo("Asia/Karachi")

    async def get_overview(self, business_id: uuid.UUID, user_id: uuid.UUID) -> dict:
        cache_key = f"analytics:overview:{business_id}"
        cached = await self.cache.get_json(cache_key)

        if cached is None:
            tz = await self._get_tz(business_id)
            now_local = datetime.now(tz)
            start_of_day = datetime.combine(now_local.date(), time.min, tzinfo=tz).astimezone(
                timezone.utc
            )

            order_stats = (
                await self.db.execute(
                    select(
                        func.coalesce(
                            func.sum(
                                case(
                                    (Order.status != OrderStatus.cancelled, Order.total),
                                    else_=Decimal("0.00"),
                                )
                            ),
                            Decimal("0.00"),
                        ),
                        func.count(
                            case(
                                (
                                    Order.status.in_(
                                        [
                                            OrderStatus.new,
                                            OrderStatus.confirmed,
                                            OrderStatus.preparing,
                                            OrderStatus.ready,
                                            OrderStatus.out_for_delivery,
                                        ]
                                    ),
                                    1,
                                )
                            )
                        ),
                        func.count(case((Order.status == OrderStatus.delivered, 1))),
                        func.count(case((Order.status == OrderStatus.cancelled, 1))),
                        func.count(case((Order.status != OrderStatus.cancelled, 1))),
                    ).where(Order.business_id == business_id, Order.created_at >= start_of_day)
                )
            ).one()

            revenue, pending_count, completed_count, cancelled_count, valid_count = order_stats
            aov = (revenue / valid_count) if valid_count else Decimal("0.00")

            new_customers = (
                await self.db.execute(
                    select(func.count())
                    .select_from(Customer)
                    .where(Customer.business_id == business_id, Customer.created_at >= start_of_day)
                )
            ).scalar_one()

            cached = {
                "today_revenue": str(Decimal(revenue).quantize(Decimal("0.01"))),
                "pending_orders": int(pending_count),
                "completed_orders": int(completed_count),
                "cancelled_orders": int(cancelled_count),
                "average_order_value": str(Decimal(aov).quantize(Decimal("0.01"))),
                "new_customers": int(new_customers),
            }
            await self.cache.set_json(cache_key, cached, ttl_seconds=45)

        unread_notifications = (
            await self.db.execute(
                select(func.count())
                .select_from(Notification)
                .where(
                    Notification.business_id == business_id,
                    Notification.user_id == user_id,
                    Notification.status != NotificationStatus.read,
                )
            )
        ).scalar_one()

        return {**cached, "unread_notifications": int(unread_notifications)}

    async def get_sales(
        self,
        business_id: uuid.UUID,
        granularity: str = "day",
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[dict]:
        if date_to is None:
            date_to = datetime.now(timezone.utc).date()
        if date_from is None:
            date_from = date_to - timedelta(days=30)

        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        bucket = func.date_trunc(granularity, Order.created_at).label("bucket")

        rows = (
            await self.db.execute(
                select(
                    bucket,
                    func.coalesce(func.sum(Order.total), Decimal("0.00")).label("revenue"),
                    func.count(Order.id).label("orders"),
                )
                .where(
                    Order.business_id == business_id,
                    Order.status != OrderStatus.cancelled,
                    Order.created_at >= start_dt,
                    Order.created_at <= end_dt,
                )
                .group_by(bucket)
                .order_by(bucket.asc())
            )
        ).all()

        return [
            {
                "period": row.bucket.isoformat(),
                "revenue": str(Decimal(row.revenue).quantize(Decimal("0.01"))),
                "orders": int(row.orders),
            }
            for row in rows
        ]

    async def get_products(self, business_id: uuid.UUID, limit: int = 10) -> dict:
        top_rows = (
            await self.db.execute(
                select(
                    OrderItem.product_id,
                    OrderItem.product_name,
                    func.sum(OrderItem.quantity).label("units_sold"),
                    func.coalesce(func.sum(OrderItem.line_total), Decimal("0.00")).label("revenue"),
                )
                .join(Order, OrderItem.order_id == Order.id)
                .where(Order.business_id == business_id, Order.status != OrderStatus.cancelled)
                .group_by(OrderItem.product_id, OrderItem.product_name)
                .order_by(func.sum(OrderItem.line_total).desc())
                .limit(limit)
            )
        ).all()

        low_stock_rows = (
            await self.db.execute(
                select(Product)
                .where(
                    Product.business_id == business_id,
                    Product.is_deleted.is_(False),
                    Product.inventory <= Product.low_stock_threshold,
                )
                .order_by(Product.inventory.asc())
            )
        ).scalars().all()

        return {
            "top_products": [
                {
                    "product_id": str(r.product_id),
                    "product_name": r.product_name,
                    "units_sold": int(r.units_sold),
                    "revenue": str(Decimal(r.revenue).quantize(Decimal("0.01"))),
                }
                for r in top_rows
            ],
            "low_stock_items": [
                {
                    "id": str(p.id),
                    "name": p.name,
                    "inventory": p.inventory,
                    "low_stock_threshold": p.low_stock_threshold,
                }
                for p in low_stock_rows
            ],
        }
