import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_business, get_current_user, get_db, require_role
from app.models.business import Business
from app.models.business_membership import RoleEnum
from app.models.user import User
from app.schemas.business import (
    BusinessCreate,
    BusinessRead,
    BusinessSettingRead,
    BusinessSettingUpdate,
    BusinessUpdate,
    StaffInviteRequest,
    StaffMemberRead,
    StaffRoleUpdateRequest,
    WhatsAppConnectRequest,
)
from app.services.business_service import BusinessService

router = APIRouter()


@router.post("", response_model=BusinessRead, status_code=status.HTTP_201_CREATED)
async def create_business(
    payload: BusinessCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).create_business(
        owner_id=current_user.id,
        name=payload.name,
        slug=payload.slug,
        phone_number=payload.phone_number,
        currency=payload.currency,
        description=payload.description,
        address=payload.address,
    )


@router.get("", response_model=list[BusinessRead])
async def list_businesses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).list_businesses(current_user.id)


@router.get("/me", response_model=BusinessRead)
async def get_my_current_business(business: Business = Depends(get_current_business)):
    return business


@router.get("/{business_id}", response_model=BusinessRead)
async def get_business(
    business_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).get_business(current_user.id, business_id)


@router.patch("/{business_id}", response_model=BusinessRead)
async def update_business(
    business_id: uuid.UUID,
    payload: BusinessUpdate,
    current_user: User = Depends(require_role([RoleEnum.owner])),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).update_business(
        current_user.id, business_id, **payload.model_dump(exclude_unset=True)
    )


@router.get("/{business_id}/settings", response_model=BusinessSettingRead)
async def get_business_settings(
    business_id: uuid.UUID,
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager])),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).get_settings(business_id)


@router.patch("/{business_id}/settings", response_model=BusinessSettingRead)
async def update_business_settings(
    business_id: uuid.UUID,
    payload: BusinessSettingUpdate,
    _: User = Depends(require_role([RoleEnum.owner])),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).update_settings(
        business_id, **payload.model_dump(exclude_unset=True)
    )


@router.post("/{business_id}/whatsapp/connect", response_model=BusinessRead)
async def connect_whatsapp(
    business_id: uuid.UUID,
    payload: WhatsAppConnectRequest,
    _: User = Depends(require_role([RoleEnum.owner])),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).connect_whatsapp(
        business_id=business_id,
        access_token=payload.access_token,
        phone_number_id=payload.phone_number_id,
        business_account_id=payload.business_account_id,
    )


@router.post("/{business_id}/staff", response_model=StaffMemberRead, status_code=status.HTTP_201_CREATED)
async def invite_staff(
    business_id: uuid.UUID,
    payload: StaffInviteRequest,
    _: User = Depends(require_role([RoleEnum.owner])),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).invite_staff(business_id, payload.email, payload.role)


@router.get("/{business_id}/staff", response_model=list[StaffMemberRead])
async def list_staff(
    business_id: uuid.UUID,
    _: User = Depends(require_role([RoleEnum.owner, RoleEnum.manager])),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).list_staff(business_id)


@router.patch("/{business_id}/staff/{user_id}", response_model=StaffMemberRead)
async def update_staff_role(
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: StaffRoleUpdateRequest,
    _: User = Depends(require_role([RoleEnum.owner])),
    db: AsyncSession = Depends(get_db),
):
    return await BusinessService(db).update_staff_role(business_id, user_id, payload.role)


@router.delete("/{business_id}/staff/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_staff(
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    _: User = Depends(require_role([RoleEnum.owner])),
    db: AsyncSession = Depends(get_db),
):
    await BusinessService(db).remove_staff(business_id, user_id)
