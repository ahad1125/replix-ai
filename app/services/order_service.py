import uuid
from fastapi import status
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem
from app.repositories.order_repository import OrderRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.product_repository import ProductRepository
from app.core.exceptions import AppError

VALID_TRANSACTIONS: dict[OrderStatus, set[OrderStatus]]={
    OrderStatus.new: {OrderStatus.confirmed, OrderStatus.cancelled},
    OrderStatus.confirmed: {OrderStatus.preparing, OrderStatus.cancelled},
    OrderStatus.preparing: {OrderStatus.ready, OrderStatus.cancelled},
    OrderStatus.ready: {OrderStatus.out_for_delivery, OrderStatus.cancelled},
    OrderStatus.out_for_delivery: {OrderStatus.delivered},
    OrderStatus.delivered: set(),
    OrderStatus.cancelled: set(),
}

class OrderService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.order_repo = OrderRepository(db)
        self.product_repo = ProductRepository(db)
        self.customer_repo = CustomerRepository(db)
        
    async def create_order(
        self, business_id: uuid.UUID, customer_id: uuid.UUID, items: list[dict],
        delivery_address: str | None, delivery_fee: Decimal, discount: Decimal, tax: Decimal
    ) -> Order:
        customer = await self.customer_repo.get_by_id(business_id, customer_id)
        if customer is None:
            raise AppError('Customer not found',status_code=status.HTTP_404_NOT_FOUND)
        
        order_items : list[OrderItem] = []
        subtotal = Decimal('0')
        
        for item in items:
            product = await self.product_repo.get_by_id(business_id, item['product_id'])
            if product is None:
                raise AppError(f"Product {item['product_id']} not found",status_code=status.HTTP_404_NOT_FOUND)
            
            if not product.is_available:
                raise AppError(f"Product {product.name} is not available right now", status_code=status.HTTP_409_CONFLICT)
            if product.inventory < item['quantity']:
                raise AppError(f"Insufficient stock for {product.name}.Available {product.inventory} only.",status_code=status.HTTP_409_CONFLICT)
            
            line_total = product.price * item['quantity']
            subtotal += line_total
            
            order_items.append(OrderItem(
                product_id=product.id,
                product_name=product.name,
                unit_price=product.price,
                quantity=item['quantity'],
                line_total=line_total,
            ))
            
            product.inventory -= item['quantity']
        
        total = subtotal + tax + delivery_fee - discount
        if total < 0:
            raise AppError('Order total cannot be negative', status_code=status.HTTP_400_BAD_REQUEST)
        
        order = Order(
            business_id=business_id,
            customer_id=customer_id,
            subtotal=subtotal,
            tax=tax,
            delivery_fee=delivery_fee,
            discount=discount,
            total=total,
            delivery_address=delivery_address
        )
        
        created_order = await self.order_repo.create(order, order_items)
        await self.db.commit()
        return created_order
    
    async def get_order(self, business_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = await self.order_repo.get_by_id(business_id=business_id, order_id=order_id)
        if order is None:
            raise AppError('Order not found', status_code=status.HTTP_404_NOT_FOUND)
        return order
    
    async def list_orders(self, business_id: uuid.UUID, page: int, page_size: int):
        return await self.order_repo.list_for_business(business_id, page, page_size)
    
    async def update_status(self, business_id: uuid.UUID, order_id: uuid.UUID, new_status: OrderStatus) -> OrderStatus:
        order = await self.get_order(business_id, order_id)
        
        allowed_next = VALID_TRANSACTIONS.get(order.status, set())
        if new_status not in allowed_next:
            raise AppError(f"Cannot transition from {order.status.value} to {new_status.value}",status_code=status.HTTP_409_CONFLICT)
        
        updated = await self.order_repo.update_status(order, new_status)
        await self.db.commit()
        return updated