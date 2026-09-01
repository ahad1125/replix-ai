import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.business_membership import BusinessMembership, RoleEnum

class MembershipRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
        
    async def create(self, user_id: uuid.UUID, business_id: uuid.UUID, role: RoleEnum) -> BusinessMembership:
        membership = BusinessMembership(user_id=user_id, business_id=business_id, role=role)
        self.db.add(membership)
        await self.db.flush()
        await self.db.refresh(membership)
        return membership
    
    async def get_membership(self, user_id: uuid.UUID, business_id: uuid.UUID, ) -> BusinessMembership:
        result = await self.db.execute(
            select(BusinessMembership).where(
                BusinessMembership.user_id == user_id,
                BusinessMembership.business_id == business_id,
            )
        )
        return result.scalar_one_or_none()
    
    async def list_for_user(self, user_id: uuid.UUID) -> list[BusinessMembership]:
        result = await self.db.execute(
            select(BusinessMembership).where(BusinessMembership.user_id == user_id)
        )
        return list(result.scalars().all())