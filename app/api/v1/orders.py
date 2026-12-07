import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_business, get_db, get_idempotency_guard, require_role
from app.core.idempotency import IdempotencyGuard
from app.models.business import Business
from app.models.business_membership import RoleEnum
from app.models.order import OrderStatus, PaymentStatus
from app.models.user import User
from app.schemas.order import (
    OrderCreate,
    OrderModifyRequest,
    OrderRead,
    OrderStatusUpdate,
    PaymentStatusUpdate,
)
from app.services.order_service import OrderService

router = APIRouter()


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    business: Business = Depends(get_current_business),
    current_user: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager, RoleEnum.staff])),
    guard: IdempotencyGuard = Depends(get_idempotency_guard),
    db: AsyncSession = Depends(get_db),
):
    service = OrderService(db)

    async def _run():
        order = await service.create_order(
            business_id=business.id,
            customer_id=payload.customer_id,
            items=[item.model_dump() for item in payload.items],
            delivery_address=payload.delivery_address,
            delivery_fee=payload.delivery_fee,
            discount=payload.discount,
            tax=payload.tax,
            created_by_user_id=current_user.id,
        )
        return OrderRead.model_validate(order).model_dump(mode="json")

    if idempotency_key:
        return await guard.run_once(key=f"order:create:{business.id}:{idempotency_key}", operation=_run)
    return await _run()


@router.get("")
async def list_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    order_status: OrderStatus | None = Query(default=None, alias="status"),
    customer_id: uuid.UUID | None = None,
    payment_status: PaymentStatus | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager, RoleEnum.staff])),
    db: AsyncSession = Depends(get_db),
):
    service = OrderService(db)
    items, total = await service.list_orders(
        business_id=business.id,
        page=page,
        page_size=page_size,
        order_status=order_status,
        customer_id=customer_id,
        payment_status=payment_status,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )
    return {
        "items": [OrderRead.model_validate(o) for o in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{order_id}", response_model=OrderRead)
async def get_order(
    order_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager, RoleEnum.staff])),
    db: AsyncSession = Depends(get_db),
):
    return await OrderService(db).get_order(business.id, order_id)


@router.patch("/{order_id}", response_model=OrderRead)
async def modify_order(
    order_id: uuid.UUID,
    payload: OrderModifyRequest,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager, RoleEnum.staff])),
    db: AsyncSession = Depends(get_db),
):
    return await OrderService(db).update_order_items(
        business.id, order_id, [m.model_dump() for m in payload.modifications]
    )


@router.patch("/{order_id}/status", response_model=OrderRead)
async def update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdate,
    business: Business = Depends(get_current_business),
    current_user: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager, RoleEnum.staff])),
    db: AsyncSession = Depends(get_db),
):
    return await OrderService(db).update_status(
        business.id, order_id, payload.status, changed_by_user_id=current_user.id
    )


@router.patch("/{order_id}/payment", response_model=OrderRead)
async def update_payment_status(
    order_id: uuid.UUID,
    payload: PaymentStatusUpdate,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager, RoleEnum.staff])),
    db: AsyncSession = Depends(get_db),
):
    return await OrderService(db).update_payment_status(business.id, order_id, payload.payment_status)
