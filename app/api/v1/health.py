import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as redis

from app.api.deps import get_db, get_redis
from app.core.celery_app import celery_app
from app.core.config import settings

router = APIRouter()
logger = logging.getLogger("app.health")


@router.get("")
async def health_check(
    db: AsyncSession = Depends(get_db),
    cache: redis.Redis = Depends(get_redis),
):
    result = {"status": "healthy", "environment": settings.environment, "checks": {}}

    try:
        await db.execute(text("SELECT 1"))
        result["checks"]["postgresql"] = "ok"
    except Exception:
        logger.exception("Health check: PostgreSQL unreachable")
        result["checks"]["postgresql"] = "unreachable"
        result["status"] = "unhealthy"

    try:
        await cache.ping()
        result["checks"]["redis"] = "ok"
    except Exception:
        logger.exception("Health check: Redis unreachable")
        result["checks"]["redis"] = "unreachable"
        result["status"] = "unhealthy"

    try:
        pong = celery_app.control.ping(timeout=0.5)
        result["checks"]["celery"] = "ok" if pong else "no_workers"
    except Exception:
        result["checks"]["celery"] = "unreachable"

    return result


@router.get("/ready")
async def readiness_probe(
    db: AsyncSession = Depends(get_db),
    cache: redis.Redis = Depends(get_redis),
):
    try:
        await db.execute(text("SELECT 1"))
        await cache.ping()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Dependencies not ready",
        )
    return {"status": "ready"}
