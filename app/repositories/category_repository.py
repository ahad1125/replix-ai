import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.product_categories import ProductCategory

class CategoryRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
        
    async def create(self, business_id: uuid.UUID, name: str) -> ProductCategory:
        category = ProductCategory(business_id=business_id, name=name)
        self.db.add(category)
        await self.db.flush()
        await self.db.refresh(category)
        return category
    
    async def list_for_business(self, business_id: uuid.UUID) -> list[ProductCategory]:
        result = await self.db.execute(
            select(ProductCategory).where(ProductCategory.business_id == business_id)
        )
        return list(result.scalars().all())
        
    async def get_by_id(self, business_id: uuid.UUID, category_id: uuid.UUID) -> ProductCategory | None:
        result = await self.db.execute(
            select(ProductCategory).where(
                ProductCategory.business_id == business_id,
                ProductCategory.id == category_id,
            )
        )
        return result.scalar_one_or_none()