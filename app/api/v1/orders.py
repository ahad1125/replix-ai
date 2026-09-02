import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_business
from app.models.business import Business
from app.schemas.order import OrderCreate, OrderRead, OrderStatusUpdate
from app.services.order_service import OrderService

router = APIRouter()

@router.post('', response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = OrderService(db)
    order = await service.create_order(
        business_id=business.id,
        customer_id=payload.customer_id,
        items=[item.model_dump() for item in payload.items],
        delivery_address=payload.delivery_address,
        delivery_fee=payload.delivery_fee,
        discount=payload.discount,
        tax=payload.tax
    )
    return order

@router.get('')
async def list_orders(
    page: int = Query(default=1,ge=1),
    page_size: int = Query(default=20, ge=1,le=100),
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = OrderService(db)
    items, total = await service.list_orders(business.id,page, page_size)
    return {
        'items': [OrderRead.model_validate(p) for p in items],
        'total': total,
        'page': page,
        'page_size': page_size,
    }
    
@router.get('/{order_id}', response_model=OrderRead)
async def get_order(
    order_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = OrderService(db)
    return await service.get_order(business.id, order_id)

@router.patch('/{order_id}/status', response_model=OrderRead)
async def update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdate,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = OrderService(db)
    return await service.update_status(business.id, order_id, payload.status)