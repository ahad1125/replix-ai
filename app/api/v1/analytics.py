from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_cache_client, get_current_business, get_db, require_role
from app.core.cache import CacheClient
from app.models.business import Business
from app.models.business_membership import RoleEnum
from app.models.user import User
from app.services.analytics_service import AnalyticsService


router = APIRouter()

_manager_roles = [RoleEnum.owner, RoleEnum.manager]


@router.get("/overview")
async def analytics_overview(
    business: Business = Depends(get_current_business),
    current_user: User = Depends(require_role(_manager_roles)),
    db: AsyncSession = Depends(get_db),
    cache: CacheClient = Depends(get_cache_client),
):
    return await AnalyticsService(db, cache).get_overview(business.id, current_user.id)

@router.get("/products")
async def analytics_products(
    limit: int = Query(default=10, ge=1, le=50),
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role(_manager_roles)),
    db: AsyncSession = Depends(get_db),
    cache: CacheClient = Depends(get_cache_client),
):
    return await AnalyticsService(db, cache).get_products(business.id, limit)

@router.get("/sales")
async def analytics_sales(
    granularity: Literal["day", "week", "month"] = Query(default="day"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role(_manager_roles)),
    db: AsyncSession = Depends(get_db),
    cache: CacheClient = Depends(get_cache_client),
):
    return await AnalyticsService(db, cache).get_sales(business.id, granularity, date_from, date_to)