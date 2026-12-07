import uuid
import httpx
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import encrypt_secret
from app.core.exceptions import AppError
from app.models.business import Business
from app.models.business_membership import RoleEnum
from app.models.businness_setting import BusinessSetting
from app.repositories.business_repository import BusinessRepository
from app.repositories.membership_repository import MembershipRepository
from app.repositories.user_repository import UserRepository


class BusinessService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.business_repo = BusinessRepository(db)
        self.membership_repo = MembershipRepository(db)
        self.user_repo = UserRepository(db)

    async def create_business(
        self,
        owner_id: uuid.UUID,
        name: str,
        slug: str,
        phone_number: str | None,
        currency: str,
        description: str | None = None,
        address: str | None = None,
    ) -> Business:
        existing_memberships = await self.membership_repo.list_for_user(owner_id)
        if existing_memberships:
            raise AppError(
                "Each user can only create/belong to one business",
                status_code=status.HTTP_409_CONFLICT,
            )

        existing = await self.business_repo.get_by_slug(slug=slug)
        if existing:
            raise AppError("Business slug already taken", status_code=status.HTTP_409_CONFLICT)

        business = await self.business_repo.create(
            name=name,
            phone_number=phone_number,
            slug=slug,
            currency=currency,
            description=description,
            address=address,
        )
        await self.membership_repo.create(
            user_id=owner_id, business_id=business.id, role=RoleEnum.owner
        )
        self.db.add(BusinessSetting(business_id=business.id))
        await self.db.commit()
        await self.db.refresh(business)
        return business

    async def list_businesses(self, user_id: uuid.UUID) -> list[Business]:
        return await self.business_repo.list_for_user(user_id)

    async def get_business(self, user_id: uuid.UUID, business_id: uuid.UUID) -> Business:
        membership = await self.membership_repo.get_membership(user_id, business_id)
        if membership is None:
            raise AppError("You do not have access to this business", status_code=status.HTTP_403_FORBIDDEN)
        business = await self.business_repo.get_by_id(business_id)
        if business is None:
            raise AppError("Business not found", status_code=status.HTTP_404_NOT_FOUND)
        return business

    async def update_business(self, user_id: uuid.UUID, business_id: uuid.UUID, **fields) -> Business:
        business = await self.get_business(user_id, business_id)
        updated = await self.business_repo.update(business, **fields)
        await self.db.commit()
        return updated

    async def get_settings(self, business_id: uuid.UUID) -> BusinessSetting:
        setting = await self.db.get(BusinessSetting, business_id)
        if setting is None:
            setting = BusinessSetting(business_id=business_id)
            self.db.add(setting)
            await self.db.commit()
            await self.db.refresh(setting)
        return setting

    async def update_settings(self, business_id: uuid.UUID, **fields) -> BusinessSetting:
        from app.services.audit_service import AuditService

        setting = await self.get_settings(business_id)
        changed = {k: v for k, v in fields.items() if v is not None}
        for key, value in changed.items():
            setattr(setting, key, value)
        await AuditService(self.db).log(
            business_id, None, "business_settings.updated", "business_setting", business_id,
            {k: str(v) for k, v in changed.items()},
        )
        await self.db.commit()
        await self.db.refresh(setting)
        return setting

    async def connect_whatsapp(
        self,
        business_id: uuid.UUID,
        access_token: str,
        phone_number_id: str,
        business_account_id: str,
    ) -> Business:
        url = f"https://graph.facebook.com/v21.0/{phone_number_id}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers={"Authorization": f"Bearer {access_token}"})
                if resp.status_code != 200:
                    raise AppError(
                        "Invalid WhatsApp credentials or phone_number_id",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )
        except httpx.HTTPError:
            raise AppError(
                "Could not verify WhatsApp credentials with Meta Graph API",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        business = await self.business_repo.get_by_id(business_id)
        if business is None:
            raise AppError("Business not found", status_code=status.HTTP_404_NOT_FOUND)

        business.whatsapp_phone_number_id = phone_number_id
        business.whatsapp_business_account_id = business_account_id
        business.whatsapp_access_token_enc = encrypt_secret(access_token)
        await self.db.commit()
        await self.db.refresh(business)
        return business

    async def invite_staff(
        self, business_id: uuid.UUID, email: str, role: RoleEnum
    ) -> dict:
        if role == RoleEnum.owner:
            raise AppError("Cannot assign owner role via staff invite", status_code=status.HTTP_400_BAD_REQUEST)

        user = await self.user_repo.get_by_email(email)
        if user is None:
            raise AppError("User with this email not found", status_code=status.HTTP_404_NOT_FOUND)

        existing = await self.membership_repo.get_membership(user.id, business_id)
        if existing:
            raise AppError("User is already a member of this business", status_code=status.HTTP_409_CONFLICT)

        membership = await self.membership_repo.create(user.id, business_id, role)
        await self.db.commit()
        return {
            "user_id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": membership.role,
            "created_at": membership.created_at,
        }

    async def list_staff(self, business_id: uuid.UUID) -> list[dict]:
        rows = await self.membership_repo.list_for_business(business_id)
        return [
            {
                "user_id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "role": membership.role,
                "created_at": membership.created_at,
            }
            for membership, user in rows
        ]

    async def update_staff_role(
        self, business_id: uuid.UUID, target_user_id: uuid.UUID, new_role: RoleEnum
    ) -> dict:
        membership = await self.membership_repo.get_membership(target_user_id, business_id)
        if membership is None:
            raise AppError("Staff member not found", status_code=status.HTTP_404_NOT_FOUND)
        if membership.role == RoleEnum.owner:
            raise AppError("Owner role cannot be modified", status_code=status.HTTP_403_FORBIDDEN)
        if new_role == RoleEnum.owner:
            raise AppError("Cannot promote member to owner", status_code=status.HTTP_400_BAD_REQUEST)

        old_role = membership.role.value
        membership.role = new_role
        from app.services.audit_service import AuditService

        await AuditService(self.db).log(
            business_id, None, "staff.role_updated", "business_membership", target_user_id,
            {"from_role": old_role, "to_role": new_role.value},
        )
        await self.db.commit()
        user = await self.user_repo.get_by_id(target_user_id)
        return {
            "user_id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": membership.role,
            "created_at": membership.created_at,
        }

    async def remove_staff(self, business_id: uuid.UUID, target_user_id: uuid.UUID) -> None:
        membership = await self.membership_repo.get_membership(target_user_id, business_id)
        if membership is None:
            raise AppError("Staff member not found", status_code=status.HTTP_404_NOT_FOUND)
        if membership.role == RoleEnum.owner:
            raise AppError("Owner cannot be removed from the business", status_code=status.HTTP_403_FORBIDDEN)

        await self.membership_repo.delete(membership)
        await self.db.commit()
