import uuid
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.product import Product

class ProductRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
        
    async def create(self, business_id: uuid.UUID, **kwargs) -> Product:
        product = Product(business_id=business_id, **kwargs)
        self.db.add(product)
        await self.db.flush()
        await self.db.refresh(product)
        return product
    
    async def get_by_id(self, business_id: uuid.UUID, product_id: uuid.UUID) -> Product | None:
        result = await self.db.execute(
            select(Product).where(
                Product.id == product_id,
                Product.business_id == business_id,
            )
        )
        return result.scalar_one_or_none()
    
    async def list_for_business(
        self, business_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Product],int]:
        count_result = await self.db.execute(
            select(func.count()).select_from(Product).where(
                Product.business_id == business_id
            )
        )
        total = count_result.scalar_one()
        
        result = await self.db.execute(
            select(Product).where(
                Product.business_id == business_id
            ).offset((page-1)*page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()),total
    
    async def update(self, product: Product, **fields) -> Product:
        for key, value in fields.items():
            if value is not None:
                setattr(product, key, value)
        await self.db.flush()
        await self.db.refresh(product)
        return product
    
    async def delete(self, product: Product) -> None:
        await self.db.delete(product)
        await self.db.flush()