import uuid
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import CacheClient
from app.core.exceptions import AppError
from app.models.notifications import NotificationType
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.product import ProductRead
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService

PRODUCT_LIST_TTL = 300


class ProductService:
    def __init__(self, db: AsyncSession, cache: CacheClient):
        self.db = db
        self.product_repo = ProductRepository(db)
        self.category_repo = CategoryRepository(db)
        self.cache = cache

    async def create_product(self, business_id: uuid.UUID, **data):
        if data.get("category_id"):
            category = await self.category_repo.get_by_id(business_id, data["category_id"])
            if category is None:
                raise AppError("Category not found.", status_code=status.HTTP_404_NOT_FOUND)

        product = await self.product_repo.create(business_id=business_id, **data)
        await AuditService(self.db).log(
            business_id, None, "product.created", "product", product.id, {"name": product.name}
        )
        await self.db.commit()
        await self._invalidate_list_cache(business_id)
        return product

    async def get_product(self, business_id: uuid.UUID, product_id: uuid.UUID):
        product = await self.product_repo.get_by_id(business_id, product_id)
        if product is None:
            raise AppError("Product not found", status_code=status.HTTP_404_NOT_FOUND)
        return product

    async def list_products(self, business_id: uuid.UUID, page: int, page_size: int):
        version = await self._get_list_version(business_id)
        cache_key = f"product:list:{business_id}:v{version}:{page}:{page_size}"

        cached = await self.cache.get_json(cache_key)
        if cached is not None:
            return [ProductRead(**item) for item in cached["items"]], cached["total"]

        items, total = await self.product_repo.list_for_business(business_id, page, page_size)
        result = [ProductRead.model_validate(p) for p in items]

        await self.cache.set_json(
            cache_key,
            {
                "items": [p.model_dump(mode="json") for p in result],
                "total": total,
            },
            ttl_seconds=PRODUCT_LIST_TTL,
        )
        return result, total

    async def update_product(self, business_id: uuid.UUID, product_id: uuid.UUID, **data):
        product = await self.get_product(business_id, product_id)
        if data.get("category_id"):
            category = await self.category_repo.get_by_id(business_id, data["category_id"])
            if category is None:
                raise AppError("Category not found", status_code=status.HTTP_404_NOT_FOUND)
        updated = await self.product_repo.update(product, **data)
        await AuditService(self.db).log(
            business_id, None, "product.updated", "product", updated.id,
            {k: str(v) for k, v in data.items() if v is not None},
        )
        await self.db.commit()
        await self._invalidate_list_cache(business_id)
        return updated

    async def adjust_stock(self, business_id: uuid.UUID, product_id: uuid.UUID, delta: int, reason: str):
        product = await self.get_product(business_id, product_id)
        new_qty = product.inventory + delta
        if new_qty < 0:
            raise AppError("Inventory cannot go below 0", status_code=status.HTTP_400_BAD_REQUEST)

        product.inventory = new_qty
        await self.db.commit()
        await self.db.refresh(product)
        await self.db.refresh(product, attribute_names=["variants"])
        await self._invalidate_list_cache(business_id)

        if product.inventory <= product.low_stock_threshold:
            await NotificationService(self.db).notify_owners_and_managers(
                business_id=business_id,
                type=NotificationType.low_stock,
                title="Low Stock Warning",
                message=f"'{product.name}' has only {product.inventory} units left ({reason}).",
            )
        return product

    async def delete_product(self, business_id: uuid.UUID, product_id: uuid.UUID):
        product = await self.get_product(business_id, product_id)
        await self.product_repo.delete(product)
        await AuditService(self.db).log(
            business_id, None, "product.deleted", "product", product.id, {"name": product.name}
        )
        await self.db.commit()
        await self._invalidate_list_cache(business_id)

    async def _get_list_version(self, business_id: uuid.UUID) -> int:
        key = f"product:list:version:{business_id}"
        raw = await self.cache.get_raw(key)
        if raw is None:
            await self.cache.set_raw(key, "1")
            return 1
        return int(raw)

    async def _invalidate_list_cache(self, business_id: uuid.UUID) -> None:
        await self.cache.incr(f"product:list:version:{business_id}")
