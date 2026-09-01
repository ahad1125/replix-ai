import uuid
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.product_repository import ProductRepository
from app.repositories.category_repository import CategoryRepository
from app.core.exceptions import AppError

class ProductService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.product_repo = ProductRepository(db)
        self.category_repo = CategoryRepository(db)
        
    async def create_product(self, business_id: uuid.UUID, **data):
        if data.get('category_id'):
            category = await self.category_repo.get_by_id(business_id, data['category_id'])
            if category is None:
                raise AppError('Category not found.',status_code=status.HTTP_404_NOT_FOUND)    

        product = await self.product_repo.create(business_id=business_id, **data)
        await self.db.commit()
        return product
    
    async def get_product(self, business_id: uuid.UUID, product_id: uuid.UUID):
        product = await self.product_repo.get_by_id(business_id, product_id)
        if product is None:
            raise AppError('Product not found', status_code=status.HTTP_404_NOT_FOUND)
        return product
    
    async def list_products(self, business_id: uuid.UUID, page: int, page_size: int ):
        return await self.product_repo.list_for_business(business_id, page, page_size)
    
    async def update_product(self, business_id: uuid.UUID, product_id: uuid.UUID, **data):
        product = await self.get_product(business_id, product_id)
        if data.get('category_id'):
            category = await self.category_repo.get_by_id(data['category_id'])
            if category is None:
                raise AppError('Category not found', status_code=status.HTTP_404_NOT_FOUND)
        updated = await self.product_repo.update(product, **data)
        await self.db.commit()
        return updated
    
    async def delete_product(self, business_id: uuid.UUID, product_id: uuid.UUID):
        product = await self.get_product(business_id, product_id)
        await self.product_repo.delete(product)
        await self.db.commit()
        