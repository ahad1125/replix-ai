import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.business import Business

class BusinessRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
        
    
    async def get_by_id(self, business_id: uuid.UUID) -> Business | None:
        result = await self.db.execute(select(Business).where(Business.id == business_id ))
        return result.scalar_one_or_none()
    
    async def get_by_slug(self, slug: str) -> Business | None:
        result = await self.db.execute(select(Business).where(Business.slug == slug))
        return result.scalar_one_or_none()
    
    async def create(self, name: str, slug: str, phone_number: str | None, currency: str) -> Business:
        business = Business(name=name, slug=slug, phone_number=phone_number, currency=currency)
        self.db.add(business)
        await self.db.flush()
        await self.db.refresh(business)
        return business