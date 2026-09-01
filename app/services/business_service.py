import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.business_repositories import BusinessRepository
from app.repositories.membership_repository import MembershipRepository
from app.models.business_membership import RoleEnum
from app.core.exceptions import AppError
from fastapi import status

class BusinessService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.business_repo = BusinessRepository(db)
        self.membership_repo = MembershipRepository(db)
        
    async def create_business(self,owner_id: uuid.UUID, name: str, slug: str, phone_number: str | None, currency: str):
        existing = await self.business_repo.get_by_slug(slug=slug)
        if existing:
            raise AppError('Business slug already taken', status_code=status.HTTP_409_CONFLICT)
        
        business = await self.business_repo.create(
            name=name, phone_number=phone_number, slug=slug, currency=currency
        )
        await self.membership_repo.create(
            
            user_id=owner_id, business_id=business.id, role=RoleEnum.owner
        )
        await self.db.commit()
        return business