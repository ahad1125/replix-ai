from fastapi import Depends, HTTPException, Request, status
from app.api.deps import get_cache_client
from app.core.cache import CacheClient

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