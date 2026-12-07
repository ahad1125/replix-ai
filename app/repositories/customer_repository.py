import uuid
from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.customer import Customer
from app.models.order import Order, OrderStatus


class CustomerRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, business_id: uuid.UUID, phone_number: str, **kwargs) -> Customer:
        customer = Customer(business_id=business_id, phone_number=phone_number, **kwargs)
        self.db.add(customer)
        await self.db.flush()
        await self.db.refresh(customer)
        return customer

    async def get_by_id(self, business_id: uuid.UUID, customer_id: uuid.UUID) -> Customer | None:
        result = await self.db.execute(
            select(Customer).where(Customer.id == customer_id, Customer.business_id == business_id)
        )
        return result.scalar_one_or_none()

    async def get_order_stats(self, business_id: uuid.UUID, customer_id: uuid.UUID) -> dict:
        stmt = select(
            func.count(Order.id),
            func.coalesce(func.sum(Order.total), Decimal("0.00")),
            func.max(Order.created_at),
        ).where(
            Order.business_id == business_id,
            Order.customer_id == customer_id,
            Order.status != OrderStatus.cancelled,
        )
        total_orders, total_spent, last_order_date = (await self.db.execute(stmt)).one()
        return {
            "total_orders": int(total_orders or 0),
            "total_spent": total_spent or Decimal("0.00"),
            "last_order_date": last_order_date,
        }

    async def get_by_phone(self, business_id: uuid.UUID, phone_number: str) -> Customer | None:
        result = await self.db.execute(
            select(Customer).where(
                Customer.business_id == business_id,
                Customer.phone_number == phone_number,
            )
        )
        return result.scalar_one_or_none()

    async def list_for_business(
        self, business_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Customer], int]:
        count_result = await self.db.execute(
            select(func.count()).select_from(Customer).where(Customer.business_id == business_id)
        )
        total = count_result.scalar_one()

        result = await self.db.execute(
            select(Customer)
            .where(Customer.business_id == business_id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), total

    async def update(self, customer: Customer, **fields) -> Customer:
        for key, value in fields.items():
            if value is not None:
                setattr(customer, key, value)
        await self.db.flush()
        await self.db.refresh(customer)
        return customer
