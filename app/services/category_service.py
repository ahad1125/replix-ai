import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.category_repository import CategoryRepository

class CategoryService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.category_repo = CategoryRepository(db)
        
    async def create_category(self, business_id: uuid.UUID, name: str):
        category = await self.category_repo.create(business_id, name)
        await self.db.commit()
        return category
    
    async def list_categories(self, business_id: uuid.UUID):
        return await self.category_repo.list_for_business(business_id)
    