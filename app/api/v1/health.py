import logging
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as redis

from app.api.deps import get_db, get_redis
from app.core.config import settings

router = APIRouter()
logger = logging.getLogger("app.health")

@router.get("")
async def health_check(
    db: AsyncSession = Depends(get_db),
    cache : AsyncSession = Depends(get_redis),
):
    status = {"status":"healthy","environment": settings.environment, "checks": {}}
    
    try:
        await db.execute(text("SELECT 1"))
        status["checks"]["postgresql"] = "ok"
    except Exception as e:
        logger.exception("Health check: PostgreSQL unreachable")
        status["checks"]["postgresql"] = "unreachable"
        status["status"] = "unhealthy"
        
    
    try:
        await cache.ping()
        status["checks"]["redis"] = "ok"
    except Exception as e:
        logger.exception("Health check: Redis unreachable")
        status["checks"]["redis"] = "unreachable"
        status["status"] = "unhealthy"
        
    return status