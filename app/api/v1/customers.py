import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_business, require_role
from app.models.business import Business
from app.models.business_membership import RoleEnum
from app.models.user import User
from app.schemas.customer import CustomerCreate, CustomerRead, CustomerUpdate
from app.services.customer_service import CustomerService

router = APIRouter()

_staff_roles = [RoleEnum.owner, RoleEnum.manager, RoleEnum.staff]
_manager_roles = [RoleEnum.owner, RoleEnum.manager]


@router.post('', response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreate,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role(_manager_roles)),
    db: AsyncSession = Depends(get_db),
):
    service = CustomerService(db)
    return await service.create_customer(business.id, **payload.model_dump())


@router.get('')
async def list_customers(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role(_staff_roles)),
    db: AsyncSession = Depends(get_db),
):
    service = CustomerService(db)
    items, total = await service.list_customers(business.id, page, page_size)
    return {
        'items': [CustomerRead.model_validate(c) for c in items],
        'total': total,
        'page': page,
        'page_size': page_size,
    }


@router.get('/{customer_id}', response_model=CustomerRead)
async def get_customer(
    customer_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role(_staff_roles)),
    db: AsyncSession = Depends(get_db),
):
    service = CustomerService(db)
    return await service.get_customer(business.id, customer_id)


@router.patch('/{customer_id}', response_model=CustomerRead)
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role(_manager_roles)),
    db: AsyncSession = Depends(get_db),
):
    service = CustomerService(db)
    return await service.update_customer(business.id, customer_id, **payload.model_dump(exclude_unset=True))
