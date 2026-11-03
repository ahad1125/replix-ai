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
from app.services.notification_service import NotificationService
from app.models.notifications import NotificationType



VALID_TRANSITIONS: dict[OrderStatus, set[OrderStatus]]={
    OrderStatus.new: {OrderStatus.confirmed, OrderStatus.cancelled},
    OrderStatus.confirmed: {OrderStatus.preparing, OrderStatus.cancelled},
    OrderStatus.preparing: {OrderStatus.ready, OrderStatus.cancelled},
    OrderStatus.ready: {OrderStatus.out_for_delivery, OrderStatus.cancelled},
    OrderStatus.out_for_delivery: {OrderStatus.delivered},
    OrderStatus.delivered: set(),
    OrderStatus.cancelled: set(),
}

LOW_STOCK_THRESHOLD = 5


class OrderService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.order_repo = OrderRepository(db)
        self.product_repo = ProductRepository(db)
        self.customer_repo = CustomerRepository(db)
        self.notification_service = NotificationService(db)
        
    async def create_order(
        self, business_id: uuid.UUID, customer_id: uuid.UUID, items: list[dict],
        delivery_address: str | None, delivery_fee: Decimal, discount: Decimal, tax: Decimal
    ) -> Order:
        customer = await self.customer_repo.get_by_id(business_id, customer_id)
        if customer is None:
            raise AppError('Customer not found',status_code=status.HTTP_404_NOT_FOUND)
        
        order_items : list[OrderItem] = []
        subtotal = Decimal('0')
        low_stock_product = []
        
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
            
            if product.inventory <= LOW_STOCK_THRESHOLD:
                low_stock_product.append((product.name,product.inventory))
        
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
        
        await self.notification_service.notify_owners_and_managers(
            business_id=business_id,
            type=NotificationType.new_order,
            title="New Order Received",
            message=f"A new order totaling {total} has been placed."
        )
        
        for product_name, remaining in low_stock_product:
            await self.notification_service.notify_owners_and_managers(
                business_id=business_id,
                type=NotificationType.low_stock,
                title="Low Stock Warning",
                message=f"'{product_name}' has only {remaining} units left."
            )
        
        return created_order
    
    async def get_order(self, business_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = await self.order_repo.get_by_id(business_id=business_id, order_id=order_id)
        if order is None:
            raise AppError('Order not found', status_code=status.HTTP_404_NOT_FOUND)
        return order
    
    async def list_orders(self, business_id: uuid.UUID, page: int, page_size: int):
        return await self.order_repo.list_for_business(business_id, page, page_size)
    
    async def update_status(self, business_id: uuid.UUID, order_id: uuid.UUID, new_status: OrderStatus) -> Order:
        order = await self.get_order(business_id, order_id)
        
        allowed_next = VALID_TRANSITIONS.get(order.status, set())
        if new_status not in allowed_next:
            raise AppError(f"Cannot transition from {order.status.value} to {new_status.value}",status_code=status.HTTP_409_CONFLICT)
        
        if new_status == OrderStatus.cancelled:
            for item in order.items:
                product = await self.product_repo.get_by_id(business_id, item.product_id)
                if product:
                    product.inventory += item.quantity
        
        updated = await self.order_repo.update_status(order, new_status)
        await self.db.commit()
        # 
        # return updated
        
        customer = await self.customer_repo.get_by_id(business_id, order.customer_id)
        from app.tasks.whatsapp_tasks import send_whatsapp_message_task
        if customer and customer.phone_number:
            short_ref = str(order.id).split("-")[-1][-6:].upper()
            status_text = {
                OrderStatus.confirmed: "confirmed and being prepared soon",
                OrderStatus.preparing: "currently being prepared 👨‍🍳",
                OrderStatus.ready: "ready for pickup / handover 🛍️",
                OrderStatus.out_for_delivery: "out for delivery 🛵",
                OrderStatus.delivered: "delivered! Thank you for ordering with us 🎉",
                OrderStatus.cancelled: "cancelled ❌",
            }.get(new_status, new_status.value)
            
            send_whatsapp_message_task.delay(
                customer.phone_number,
                f"Update on your order #{short_ref}: It is {status_text}."
            )
        
        return updated
            
    
    async def update_order_items(self, business_id: uuid.UUID, order_id: uuid.UUID, modifications: list[dict]) -> Order:
        order = await self.get_order(business_id, order_id)
        
        if order.status not in {OrderStatus.new, OrderStatus.confirmed}:
            raise AppError(
                f"Order cannot be modified once it is {order.status.value}",
                status_code=status.HTTP_409_CONFLICT,
            )
        
        items_by_product = {item.product_id: item for item in order.items}
        low_stock_products: list[tuple[str, int]] = []
        
        for mod in modifications:
            product = await self.product_repo.get_by_id(business_id, mod["product_id"])
            if product is None:
                raise AppError("Product not found", status_code=status.HTTP_404_NOT_FOUND)
            
            existing_item = items_by_product.get(product.id)
            
            if mod["action"] == "add_item":
                qty = mod["quantity"] or 1
                if qty <= 0:
                    raise AppError("Quantity must be a positive number", status_code=status.HTTP_400_BAD_REQUEST)
                if not product.is_available:
                    raise AppError(f"{product.name} is not available right now", status_code=status.HTTP_409_CONFLICT)
                if product.inventory < qty:
                    raise AppError(f"Insufficient stock for {product.name}.Available {product.inventory} only.", status_code=status.HTTP_409_CONFLICT)
            
                if existing_item:
                    existing_item.quantity += qty
                    existing_item.line_total = existing_item.unit_price * existing_item.quantity
                else:
                    new_item = OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        product_name=product.name,
                        unit_price=product.price,
                        quantity=qty,
                        line_total=product.price * qty
                    )
                    order.items.append(new_item)
                    items_by_product[product.id] = new_item
                    
                product.inventory -= qty
                
            elif mod["action"] == "remove_item":
                if not existing_item:
                    raise AppError(
                        f"{product.name} is not in your order",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                product.inventory += existing_item.quantity
                order.items.remove(existing_item)
                del items_by_product[product.id]
                
                
            elif mod["action"] == "change_quantity":
                if not existing_item:
                    raise AppError(
                        f"{product.name} is not in your order",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                new_qty = mod["quantity"]
                if not new_qty or new_qty <= 0:
                    raise AppError(
                        "Quantity must be a positive nummber",
                        status_code=status.HTTP_400_BAD_REQUEST
                    )
                delta = new_qty - existing_item.quantity
                
                if delta > 0 and product.inventory < delta:
                    raise AppError(
                        f"Insufficient stock for {product.name}. Available {product.inventory} only.",
                        status_code=status.HTTP_409_CONFLICT
                        )
                product.inventory -= delta
                existing_item.quantity = new_qty
                existing_item.line_total = existing_item.unit_price * new_qty
                
            if product.inventory <= LOW_STOCK_THRESHOLD:
                low_stock_products.append((product.name, product.inventory))
                
        if not order.items:
            raise AppError("Order must have atleast one item",status_code=status.HTTP_400_BAD_REQUEST)
            
        order.subtotal = sum(item.line_total for item in order.items)
        order.total = order.subtotal + order.tax + order.delivery_fee - order.discount
        
        await self.db.commit()
        await self.db.refresh(order ,attribute_names=["items"])
        
        for product_name, remaining in low_stock_products:
            await self.notification_service.notify_owners_and_managers(
                business_id=business_id,
                type=NotificationType.low_stock,
                title="Low Stock Warning",
                message=f"'{product_name}' has only {remaining} units remaining."
            )
            
        return order