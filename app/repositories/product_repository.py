import uuid
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.product import Product


class ProductRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, business_id: uuid.UUID, **kwargs) -> Product:
        product = Product(business_id=business_id, **kwargs)
        self.db.add(product)
        await self.db.flush()
        await self.db.refresh(product)
        await self.db.refresh(product, attribute_names=["variants"])
        return product

    async def get_by_id(self, business_id: uuid.UUID, product_id: uuid.UUID) -> Product | None:
        result = await self.db.execute(
            select(Product)
            .options(selectinload(Product.variants))
            .where(
                Product.id == product_id,
                Product.business_id == business_id,
                Product.is_deleted.is_(False),
            )
        )
        return result.scalar_one_or_none()

    async def get_many_for_update(
        self, business_id: uuid.UUID, product_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, Product]:
        if not product_ids:
            return {}
        sorted_ids = sorted(set(product_ids), key=str)
        result = await self.db.execute(
            select(Product)
            .where(
                Product.business_id == business_id,
                Product.id.in_(sorted_ids),
                Product.is_deleted.is_(False),
            )
            .order_by(Product.id)
            .with_for_update()
        )
        return {p.id: p for p in result.scalars().all()}

    async def list_for_business(
        self, business_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Product], int]:
        base = select(Product).where(
            Product.business_id == business_id,
            Product.is_deleted.is_(False),
        )
        total = (await self.db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()

        result = await self.db.execute(
            base.options(selectinload(Product.variants))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), total

    async def update(self, product: Product, **fields) -> Product:
        for key, value in fields.items():
            if value is not None:
                setattr(product, key, value)
        await self.db.flush()
        await self.db.refresh(product)
        await self.db.refresh(product, attribute_names=["variants"])
        return product

    async def delete(self, product: Product) -> None:
        product.is_deleted = True
        product.is_available = False
        product.deleted_at = datetime.now(timezone.utc)
        await self.db.flush()
