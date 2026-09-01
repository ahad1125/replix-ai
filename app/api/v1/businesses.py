from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.business import Business
from app.schemas.business import BusinessCreate, BusinessRead
from app.services.business_service import BusinessService
from app.api.deps import get_current_business

router = APIRouter()

@router.post('',response_model=BusinessRead, status_code=status.HTTP_201_CREATED)
async def create_business(
    payload: BusinessCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = BusinessService(db)
    business = await service.create_business(
        owner_id=current_user.id,
        name=payload.name,
        slug=payload.slug,
        phone_number=payload.phone_number,
        currency=payload.currency
    )
    return business

@router.get('/me', response_model=BusinessRead)
async def get_my_current_business(business: Business = Depends(get_current_business)):
    return business
