from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_business
from app.models.business import Business
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreate, CategoryRead
from app.services.category_service import CategoryService

router = APIRouter()

@router.post('', response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreate,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = CategoryService(db)
    return await service.create_category(business.id, payload.name)


@router.get('', response_model=list[CategoryRead])
async def list_categories(
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db)
):
    service = CategoryService(db)
    return await service.list_categories(business.id)