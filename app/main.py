from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.exceptions import AppError
from fastapi.responses import JSONResponse
from app.api.v1 import (
    auth, businesses, products, categories, conversations, customers, orders, health, websocket,
    notifications, ai, faqs, webhooks, analytics, audit_logs
    )
from app.core.logging import setup_logging
from app.core.middleware import RequestContextMiddleware

from contextlib import asynccontextmanager
from app.core.websocket_manager import manager

@asynccontextmanager
async def lifeespan(app: FastAPI):
    await manager.start_listener()
    yield
    await manager.stop_listener()

setup_logging()




app=FastAPI(title='Replix AI',version='0.1.0', lifespan=lifeespan)

app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={'detail': exc.message})

app.include_router(auth.router, prefix="/api/v1/auth", tags=['auth'])

app.include_router(businesses.router, prefix='/api/v1/businesses', tags=['businesses'])

app.include_router(products.router, prefix='/api/v1/products', tags=['products'])

app.include_router(categories.router, prefix='/api/v1/categories', tags=['categories'])

app.include_router(customers.router, prefix='/api/v1/customers',tags=['customers'])

app.include_router(orders.router, prefix='/api/v1/orders', tags=['orders'])

app.include_router(conversations.router, prefix='/api/v1/conversations', tags=['conversations'])

app.include_router(health.router, prefix = "/health", tags=["health"])

app.include_router(websocket.router, tags=["websocket"])

app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["notifications"])

app.include_router(ai.router, prefix="/api/v1/ai" , tags=["ai"])

app.include_router(faqs.router, prefix="/api/v1/faqs", tags=["faqs"])

app.include_router(webhooks.router, prefix="/api/v1/webhooks", tags=["webhooks"])

app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["analytics"])

app.include_router(audit_logs.router, prefix="/api/v1/audit-logs", tags=["audit-logs"])
