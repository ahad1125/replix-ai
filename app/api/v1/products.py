import uuid
from fastapi import APIRouter, Depends , Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_business
from app.models.business import Business
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate
from app.services.product_service import ProductService

router = APIRouter()

@router.post('', response_model=ProductRead, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate, 
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = ProductService(db)
    product = await service.create_product(business_id=business.id, **payload.model_dump())
    return product

@router.get('')
async def list_products(
    page: int = Query(default=1,ge=1, le=1000),
    page_size: int = Query(default=20, ge= 1, le=100),
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = ProductService(db)
    items, total = await service.list_products(business.id, page, page_size)
    return {
        'items': [ProductRead.model_validate(p) for p in items],
        'total': total,
        'page': page, 
        'page_size': page_size,
    }
    

@router.get('/{product_id}', response_model=ProductRead)
async def get_product(
    product_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = ProductService(db)
    return await service.get_product(business.id, product_id)

@router.patch('/{product_id}', response_model=ProductRead)
async def update_product(
    product_id: uuid.UUID, 
    payload: ProductUpdate,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = ProductService(db)
    return await service.update_product(business.id, product_id, **payload.model_dump(exclude_unset=True))

@router.delete('/{product_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = ProductService(db)
    await service.delete_product(business.id, product_id)