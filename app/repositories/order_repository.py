import uuid
from datetime import datetime
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.customer import Customer
from app.models.order import BusinessOrderCounter, Order, OrderEvent, OrderStatus, PaymentStatus
from app.models.order_item import OrderItem


class OrderRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def next_order_number(self, business_id: uuid.UUID) -> int:
        stmt = (
            select(BusinessOrderCounter)
            .where(BusinessOrderCounter.business_id == business_id)
            .with_for_update()
        )
        counter = (await self.db.execute(stmt)).scalar_one_or_none()
        if counter is None:
            counter = BusinessOrderCounter(business_id=business_id, last_order_number=1001)
            self.db.add(counter)
            await self.db.flush()
            return 1001
        counter.last_order_number += 1
        await self.db.flush()
        return counter.last_order_number

    async def record_event(
        self,
        order_id: uuid.UUID,
        from_status: OrderStatus | None,
        to_status: OrderStatus,
        changed_by_user_id: uuid.UUID | None = None,
    ) -> OrderEvent:
        event = OrderEvent(
            order_id=order_id,
            from_status=from_status,
            to_status=to_status,
            changed_by_user_id=changed_by_user_id,
        )
        self.db.add(event)
        await self.db.flush()
        return event

    async def create(self, order: Order, items: list[OrderItem]) -> Order:
        self.db.add(order)
        await self.db.flush()

        for item in items:
            item.order_id = order.id
            self.db.add(item)

        await self.db.flush()
        await self.db.refresh(order)
        await self.db.refresh(order, attribute_names=["items", "events"])
        return order

    async def get_by_id(self, business_id: uuid.UUID, order_id: uuid.UUID) -> Order | None:
        result = await self.db.execute(
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.events))
            .where(Order.id == order_id, Order.business_id == business_id)
        )
        return result.scalar_one_or_none()

    async def list_for_business(
        self,
        business_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        status: OrderStatus | None = None,
        customer_id: uuid.UUID | None = None,
        payment_status: PaymentStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
    ) -> tuple[list[Order], int]:
        base = select(Order).where(Order.business_id == business_id)
        if status is not None:
            base = base.where(Order.status == status)
        if customer_id is not None:
            base = base.where(Order.customer_id == customer_id)
        if payment_status is not None:
            base = base.where(Order.payment_status == payment_status)
        if date_from is not None:
            base = base.where(Order.created_at >= date_from)
        if date_to is not None:
            base = base.where(Order.created_at <= date_to)
        if search:
            base = base.join(Customer, Order.customer_id == Customer.id).where(
                or_(
                    cast(Order.order_number, String).ilike(f"%{search}%"),
                    Customer.phone_number.ilike(f"%{search}%"),
                )
            )

        total = (await self.db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()

        result = await self.db.execute(
            base.options(selectinload(Order.items), selectinload(Order.events))
            .order_by(Order.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), total

    async def update_status(self, order: Order, new_status: OrderStatus) -> Order:
        order.status = new_status
        await self.db.flush()
        await self.db.refresh(order)
        await self.db.refresh(order, attribute_names=["items", "events"])
        return order

    async def get_latest_active_order(self, business_id: uuid.UUID, customer_id: uuid.UUID) -> Order | None:
        stmt = (
            select(Order)
            .where(
                Order.business_id == business_id,
                Order.customer_id == customer_id,
                Order.status.not_in([OrderStatus.delivered, OrderStatus.cancelled]),
            )
            .order_by(Order.created_at.desc())
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_latest_order(self, business_id: uuid.UUID, customer_id: uuid.UUID) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.business_id == business_id, Order.customer_id == customer_id)
            .order_by(Order.created_at.desc())
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_all_active_orders(self, business_id: uuid.UUID, customer_id: uuid.UUID) -> list[Order]:
        stmt = (
            select(Order)
            .where(
                Order.business_id == business_id,
                Order.customer_id == customer_id,
                Order.status.not_in([OrderStatus.delivered, OrderStatus.cancelled]),
            )
            .order_by(Order.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())
