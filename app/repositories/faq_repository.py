import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.faq import FAQ

class FAQRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create(self, faq: FAQ) -> FAQ:
        self.db.add(faq)
        await self.db.flush()
        await self.db.refresh(faq)
        return faq
    
    async def get_by_id(self, business_id: uuid.UUID, faq_id: uuid.UUID) -> FAQ | None:
        result = await self.db.execute(
            select(FAQ).where(
                FAQ.id == faq_id,
                FAQ.business_id == business_id
            )
        )
        return result.scalar_one_or_none()
    
    async def get_all_for_business(self, business_id: uuid.UUID) -> list[FAQ]:
        result = await self.db.execute(
            select(FAQ).where(
                FAQ.business_id == business_id
            ).order_by(FAQ.question)
        )
        return list(result.scalars().all())
    
    async def get_all_active(self, business_id: uuid.UUID) -> list[FAQ]:
        result = await self.db.execute(
            select(FAQ).where(
                FAQ.business_id == business_id,
                FAQ.is_active.is_(True)
            )
        )
        return list(result.scalars().all())
    
    async def delete(self, faq: FAQ) -> None:
        await self.db.delete(faq)