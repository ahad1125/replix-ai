import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.businness_setting import BusinessSetting
from app.models.notifications import NotificationType
from app.models.order import Order, OrderStatus, PaymentStatus
from app.models.order_item import OrderItem
from app.repositories.customer_repository import CustomerRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService


VALID_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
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
        self.notification_service = NotificationService(db)

    async def _ensure_business_open(self, business_id: uuid.UUID) -> BusinessSetting | None:
        setting = await self.db.get(BusinessSetting, business_id)
        if setting is None:
            return None
        if not setting.accepting_orders:
            raise AppError(setting.closed_message, status_code=status.HTTP_409_CONFLICT)

        try:
            tz = ZoneInfo(setting.timezone)
        except ZoneInfoNotFoundError:
            tz = ZoneInfo("Asia/Karachi")

        now_local = datetime.now(tz)
        day_name = now_local.strftime("%A").lower()
        day_hours = (setting.opening_hours or {}).get(day_name)
        if isinstance(day_hours, dict):
            if day_hours.get("closed"):
                raise AppError(setting.closed_message, status_code=status.HTTP_409_CONFLICT)
            open_time = day_hours.get("open", "00:00")
            close_time = day_hours.get("close", "23:59")
            current_hhmm = now_local.strftime("%H:%M")
            if not (open_time <= current_hhmm <= close_time):
                raise AppError(setting.closed_message, status_code=status.HTTP_409_CONFLICT)

        return setting

    async def create_order(
        self,
        business_id: uuid.UUID,
        customer_id: uuid.UUID,
        items: list[dict],
        delivery_address: str | None,
        delivery_fee: Decimal,
        discount: Decimal,
        tax: Decimal,
        created_by_user_id: uuid.UUID | None = None,
    ) -> Order:
        customer = await self.customer_repo.get_by_id(business_id, customer_id)
        if customer is None:
            raise AppError("Customer not found", status_code=status.HTTP_404_NOT_FOUND)

        setting = await self._ensure_business_open(business_id)

        product_ids = [item["product_id"] for item in items]
        locked_products = await self.product_repo.get_many_for_update(business_id, product_ids)

        order_items: list[OrderItem] = []
        subtotal = Decimal("0")
        low_stock_products: list[tuple[str, int]] = []

        for item in items:
            product = locked_products.get(item["product_id"])
            if product is None:
                raise AppError(
                    f"Product {item['product_id']} not found", status_code=status.HTTP_404_NOT_FOUND
                )

            if not product.is_available:
                raise AppError(
                    f"Product {product.name} is not available right now",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if product.inventory < item["quantity"]:
                raise AppError(
                    f"Insufficient stock for {product.name}. Available {product.inventory} only.",
                    status_code=status.HTTP_409_CONFLICT,
                )

            line_total = product.price * item["quantity"]
            subtotal += line_total

            order_items.append(
                OrderItem(
                    product_id=product.id,
                    product_name=product.name,
                    unit_price=product.price,
                    quantity=item["quantity"],
                    line_total=line_total,
                )
            )

            product.inventory -= item["quantity"]
            if product.inventory <= product.low_stock_threshold:
                low_stock_products.append((product.name, product.inventory))

        if setting and setting.minimum_order_amount and subtotal < setting.minimum_order_amount:
            raise AppError(
                f"Minimum order amount is {setting.minimum_order_amount}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        total = subtotal + tax + delivery_fee - discount
        if total < 0:
            raise AppError("Order total cannot be negative", status_code=status.HTTP_400_BAD_REQUEST)

        order_number = await self.order_repo.next_order_number(business_id)

        order = Order(
            business_id=business_id,
            customer_id=customer_id,
            order_number=order_number,
            subtotal=subtotal,
            tax=tax,
            delivery_fee=delivery_fee,
            discount=discount,
            total=total,
            delivery_address=delivery_address,
        )

        created_order = await self.order_repo.create(order, order_items)
        await self.order_repo.record_event(
            order_id=created_order.id,
            from_status=None,
            to_status=OrderStatus.new,
            changed_by_user_id=created_by_user_id,
        )
        await self.db.commit()
        await self.db.refresh(created_order)
        await self.db.refresh(created_order, attribute_names=["items", "events"])

        await self.notification_service.notify_owners_and_managers(
            business_id=business_id,
            type=NotificationType.new_order,
            title=f"New Order #{created_order.order_number} Received",
            message=f"A new order totaling {total} has been placed.",
        )

        for product_name, remaining in low_stock_products:
            await self.notification_service.notify_owners_and_managers(
                business_id=business_id,
                type=NotificationType.low_stock,
                title="Low Stock Warning",
                message=f"'{product_name}' has only {remaining} units left.",
            )

        return created_order

    async def get_order(self, business_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = await self.order_repo.get_by_id(business_id=business_id, order_id=order_id)
        if order is None:
            raise AppError("Order not found", status_code=status.HTTP_404_NOT_FOUND)
        return order

    async def list_orders(
        self,
        business_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        order_status: OrderStatus | None = None,
        customer_id: uuid.UUID | None = None,
        payment_status: PaymentStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
    ):
        return await self.order_repo.list_for_business(
            business_id=business_id,
            page=page,
            page_size=page_size,
            status=order_status,
            customer_id=customer_id,
            payment_status=payment_status,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )

    async def update_status(
        self,
        business_id: uuid.UUID,
        order_id: uuid.UUID,
        new_status: OrderStatus,
        changed_by_user_id: uuid.UUID | None = None,
    ) -> Order:
        order = await self.get_order(business_id, order_id)

        if new_status == OrderStatus.cancelled and order.status == OrderStatus.cancelled:
            return order

        allowed_next = VALID_TRANSITIONS.get(order.status, set())
        if new_status not in allowed_next:
            raise AppError(
                f"Cannot transition from {order.status.value} to {new_status.value}",
                status_code=status.HTTP_409_CONFLICT,
            )

        prev_status = order.status

        if new_status == OrderStatus.cancelled:
            product_ids = [item.product_id for item in order.items]
            locked_products = await self.product_repo.get_many_for_update(business_id, product_ids)
            for item in order.items:
                product = locked_products.get(item.product_id)
                if product:
                    product.inventory += item.quantity

        updated = await self.order_repo.update_status(order, new_status)
        await self.order_repo.record_event(
            order_id=order.id,
            from_status=prev_status,
            to_status=new_status,
            changed_by_user_id=changed_by_user_id,
        )
        if new_status == OrderStatus.cancelled:
            await AuditService(self.db).log(
                business_id,
                changed_by_user_id,
                "order.cancelled",
                "order",
                order.id,
                {"order_number": order.order_number, "from_status": prev_status.value},
            )
        await self.db.commit()
        await self.db.refresh(updated)
        await self.db.refresh(updated, attribute_names=["items", "events"])

        customer = await self.customer_repo.get_by_id(business_id, order.customer_id)

        status_notif_map = {
            OrderStatus.confirmed: NotificationType.order_confirmed,
            OrderStatus.preparing: NotificationType.order_preparing,
            OrderStatus.ready: NotificationType.order_ready,
            OrderStatus.out_for_delivery: NotificationType.order_out_for_delivery,
            OrderStatus.delivered: NotificationType.order_delivered,
            OrderStatus.cancelled: NotificationType.order_cancelled,
        }

        if customer and customer.phone_number:
            status_text = {
                OrderStatus.confirmed: "confirmed and being prepared soon",
                OrderStatus.preparing: "currently being prepared 👨‍🍳",
                OrderStatus.ready: "ready for pickup / handover 🛍️",
                OrderStatus.out_for_delivery: "out for delivery 🛵",
                OrderStatus.delivered: "delivered! Thank you for ordering with us 🎉",
                OrderStatus.cancelled: "cancelled ❌",
            }.get(new_status, new_status.value)

            await self.notification_service.send_whatsapp_notification(
                business_id=business_id,
                customer_id=customer.id,
                phone_number=customer.phone_number,
                notif_type=status_notif_map.get(new_status, NotificationType.order_confirmed),
                title=f"Order #{order.order_number} {new_status.value}",
                message=f"Update on your order #{order.order_number}: It is {status_text}.",
                data={"order_id": str(order.id), "order_number": order.order_number, "status": new_status.value},
            )

        from app.core.websocket_manager import manager

        await manager.broadcast(
            str(business_id),
            event="order.status_changed",
            data={
                "order_id": str(order.id),
                "order_number": order.order_number,
                "from_status": prev_status.value,
                "to_status": new_status.value,
            },
        )

        return updated

    async def update_payment_status(
        self, business_id: uuid.UUID, order_id: uuid.UUID, payment_status: PaymentStatus
    ) -> Order:
        order = await self.get_order(business_id, order_id)
        order.payment_status = payment_status
        await self.db.commit()
        await self.db.refresh(order)
        await self.db.refresh(order, attribute_names=["items", "events"])
        return order

    async def update_order_items(
        self, business_id: uuid.UUID, order_id: uuid.UUID, modifications: list[dict]
    ) -> Order:
        order = await self.get_order(business_id, order_id)

        if order.status not in {OrderStatus.new, OrderStatus.confirmed}:
            raise AppError(
                f"Order cannot be modified once it is {order.status.value}",
                status_code=status.HTTP_409_CONFLICT,
            )

        product_ids = [mod["product_id"] for mod in modifications]
        locked_products = await self.product_repo.get_many_for_update(business_id, product_ids)

        items_by_product = {item.product_id: item for item in order.items}
        low_stock_products: list[tuple[str, int]] = []

        for mod in modifications:
            product = locked_products.get(mod["product_id"])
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
                    raise AppError(
                        f"Insufficient stock for {product.name}. Available {product.inventory} only.",
                        status_code=status.HTTP_409_CONFLICT,
                    )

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
                        line_total=product.price * qty,
                    )
                    order.items.append(new_item)
                    items_by_product[product.id] = new_item

                product.inventory -= qty

            elif mod["action"] == "remove_item":
                if not existing_item:
                    raise AppError(f"{product.name} is not in your order", status_code=status.HTTP_404_NOT_FOUND)
                product.inventory += existing_item.quantity
                order.items.remove(existing_item)
                del items_by_product[product.id]

            elif mod["action"] == "change_quantity":
                if not existing_item:
                    raise AppError(f"{product.name} is not in your order", status_code=status.HTTP_404_NOT_FOUND)
                new_qty = mod["quantity"]
                if not new_qty or new_qty <= 0:
                    raise AppError("Quantity must be a positive number", status_code=status.HTTP_400_BAD_REQUEST)
                delta = new_qty - existing_item.quantity

                if delta > 0 and product.inventory < delta:
                    raise AppError(
                        f"Insufficient stock for {product.name}. Available {product.inventory} only.",
                        status_code=status.HTTP_409_CONFLICT,
                    )
                product.inventory -= delta
                existing_item.quantity = new_qty
                existing_item.line_total = existing_item.unit_price * new_qty

            if product.inventory <= product.low_stock_threshold:
                low_stock_products.append((product.name, product.inventory))

        if not order.items:
            raise AppError("Order must have at least one item", status_code=status.HTTP_400_BAD_REQUEST)

        order.subtotal = sum((item.line_total for item in order.items), Decimal("0"))
        order.total = order.subtotal + order.tax + order.delivery_fee - order.discount

        await self.db.commit()
        await self.db.refresh(order)
        await self.db.refresh(order, attribute_names=["items", "events"])

        for product_name, remaining in low_stock_products:
            await self.notification_service.notify_owners_and_managers(
                business_id=business_id,
                type=NotificationType.low_stock,
                title="Low Stock Warning",
                message=f"'{product_name}' has only {remaining} units remaining.",
            )

        return order
