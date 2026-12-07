import time
import uuid
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from app.core.logging import request_id_ctx, user_id_ctx, business_id_ctx

logger = logging.getLogger("app.requests")

class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())
        request_id_ctx.set(request_id)
        
        user_id_ctx.set("-")
        business_id_ctx.set("-")
        
        
        start = time.monotonic()
        
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(f"{request.method} {request.url.path} failed")
            raise
        
        duration_ms = round((time.monotonic() - start) * 1000,2)
        logger.info(
            f"{request.method} {request.url.path} completed",
            extra={'status_code': response.status_code, "duration_ms": duration_ms}
        )
        
        response.headers['X-Request-Id'] = request_id
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        return response