from fastapi import Depends, HTTPException, Request, status
from app.api.deps import get_cache_client
from app.core.cache import CacheClient
from app.api.deps import get_current_user

from datetime import datetime, timezone


def daily_usage_limit(max_requests: int, key_prefix: str):
    
    async def dependency(
        current_user = Depends(get_current_user),
        cache: CacheClient = Depends(get_cache_client)
    ):
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        key = f"ratelimit:{key_prefix}:{current_user.id}:{today}"
        
        current = await cache.incr(key)
        
        if current == 1:
            
            seconds_until_midnight_utc = _seconds_until_utc_midnight()
            await cache.expire(key, seconds_until_midnight_utc)
        
        if current > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demo AI usage limit reached. Please try again tomorrow."
            )
    return dependency
    
def _seconds_until_utc_midnight() -> int:
    now = datetime.now(timezone.utc)
    tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = tomorrow.replace(day=tomorrow.day + 1) if now.hour or now.minute or now.second else tommorow
    return max(int((tomorrow - now).total_seconds()), 1)

def rate_limit(max_requests: int, window_seconds: int, key_prefix: str):
    
    
    async def dependency(
        request: Request,
        cache: CacheClient = Depends(get_cache_client),
    ):
        identifier = request.client.host
        key = f"ratelimit:{key_prefix}:{identifier}"
        
        current = await cache.incr(key)
        if current == 1:
            await cache.expire(key, window_seconds)
            
        if current > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests.Try again shortly"
            )
        
    return dependency
    

def rate_limit_by_user(max_requests: int, window_seconds: int, key_prefix: str):
    
    async def dependency(
        request: Request,
        cache: CacheClient = Depends(get_cache_client),
    ):
        
        user_id = getattr(request.state, "user_id", None) or request.client.host
        key = f"ratelimit:{key_prefix}:{user_id}"
        
        current = await cache.incr(key)
        if current == 1:
            await cache.expire(key, window_seconds)
            
        if current > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Usage limit reached. Try again later."
            )
        
    return dependency