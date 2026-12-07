import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.business import Business
from app.models.business_membership import BusinessMembership


class BusinessRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, business_id: uuid.UUID) -> Business | None:
        result = await self.db.execute(select(Business).where(Business.id == business_id))
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> Business | None:
        result = await self.db.execute(select(Business).where(Business.slug == slug))
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: uuid.UUID) -> list[Business]:
        result = await self.db.execute(
            select(Business)
            .join(BusinessMembership, Business.id == BusinessMembership.business_id)
            .where(BusinessMembership.user_id == user_id)
            .order_by(Business.created_at.desc())
        )
        return list(result.scalars().all())

    async def create(
        self,
        name: str,
        slug: str,
        phone_number: str | None,
        currency: str,
        description: str | None = None,
        address: str | None = None,
    ) -> Business:
        business = Business(
            name=name,
            slug=slug,
            phone_number=phone_number,
            currency=currency,
            description=description,
            address=address,
        )
        self.db.add(business)
        await self.db.flush()
        await self.db.refresh(business)
        return business

    async def update(self, business: Business, **fields) -> Business:
        for key, value in fields.items():
            if value is not None:
                setattr(business, key, value)
        await self.db.flush()
        await self.db.refresh(business)
        return business
