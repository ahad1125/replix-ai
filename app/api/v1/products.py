import uuid
from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_current_business, get_product_service, require_role
from app.models.business import Business
from app.models.business_membership import RoleEnum
from app.models.user import User
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate, StockAdjustRequest
from app.services.product_service import ProductService

router = APIRouter()


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager])),
    service: ProductService = Depends(get_product_service),
):
    return await service.create_product(business_id=business.id, **payload.model_dump())


@router.get("")
async def list_products(
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    business: Business = Depends(get_current_business),
    service: ProductService = Depends(get_product_service),
):
    items, total = await service.list_products(business.id, page, page_size)
    return {
        "items": [ProductRead.model_validate(p) for p in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    service: ProductService = Depends(get_product_service),
):
    return await service.get_product(business.id, product_id)


@router.patch("/{product_id}", response_model=ProductRead)
async def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdate,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager])),
    service: ProductService = Depends(get_product_service),
):
    return await service.update_product(
        business.id, product_id, **payload.model_dump(exclude_unset=True)
    )


@router.post("/{product_id}/adjust-stock", response_model=ProductRead)
async def adjust_product_stock(
    product_id: uuid.UUID,
    payload: StockAdjustRequest,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager])),
    service: ProductService = Depends(get_product_service),
):
    return await service.adjust_stock(business.id, product_id, payload.delta, payload.reason)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager])),
    service: ProductService = Depends(get_product_service),
):
    await service.delete_product(business.id, product_id)
