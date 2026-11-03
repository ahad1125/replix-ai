import uuid
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem

class OrderRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
        
    async def create(self, order: Order, items: list[OrderItem]) -> Order:
        self.db.add(order)
        await self.db.flush()
        
        for item in items:
            item.order_id = order.id
            self.db.add(item)
            
        await self.db.flush()
        await self.db.refresh(order, attribute_names=['items'])
        return order
    
    async def get_by_id(self, business_id: uuid.UUID, order_id: uuid.UUID) -> Order | None:
        result = await self.db.execute(
            select(Order).options(
                selectinload(Order.items)
            ).where(
                Order.id == order_id,
                Order.business_id == business_id
            )
        )
        return result.scalar_one_or_none()
    
    async def list_for_business(
        self, business_id: uuid.UUID, page: int = 1, page_size: int = 20,
    ) -> tuple[list[Order], int]:
        count_result = await self.db.execute(
            select(func.count()).select_from(Order).where(
                Order.business_id == business_id
            )
        )
        total = count_result.scalar_one()
        
        result = await self.db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(
                Order.business_id == business_id
            ).offset((page - 1) * page_size)
            .limit(page_size)
        )
        
        return list(result.scalars().all()), total
    
    async def update_status(self, order: Order, new_status: OrderStatus) -> Order:
        order.status = new_status
        await self.db.flush()
        await self.db.refresh(order)
        return order
    
    async def get_latest_active_order(self, business_id: uuid.UUID, customer_id: uuid.UUID) -> Order:
        
        stmt = (
            select(Order).where(
                Order.business_id == business_id,
                Order.customer_id == customer_id,
                Order.status.not_in([OrderStatus.delivered, OrderStatus.cancelled]),
            ).order_by(
                Order.created_at.desc()
            ).limit(1)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_latest_order(self, business_id: uuid.UUID, customer_id: uuid.UUID):
        stmt = (
            select(Order).where(
                Order.business_id == business_id,
                Order.customer_id == customer_id
            ).order_by(Order.created_at.desc())
            .limit(1)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_all_active_orders(self, business_id: uuid.UUID, customer_id: uuid.UUID) -> list[Order]:
        smtm = (
            select(Order).where(
                Order.business_id == business_id,
                Order.customer_id == customer_id,
                Order.status.not_in([OrderStatus.delivered, OrderStatus.cancelled])
                
            ).order_by(Order.created_at.desc())
            
            
        )
        
        result = await self.db.execute(smtm)
        return list(result.scalars().all())
        