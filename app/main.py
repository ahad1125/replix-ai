from fastapi import FastAPI, Request
from app.core.config import settings
from app.core.exceptions import AppError
from fastapi.responses import JSONResponse
from app.api.v1 import auth, businesses, products, categories, customers, orders

app=FastAPI(title='Replix AI',version='0.1.0')


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={'detail': exc.message})

app.include_router(auth.router, prefix="/api/v1/auth", tags=['auth'])

app.include_router(businesses.router, prefix='/api/v1/businesses', tags=['businesses'])

app.include_router(products.router, prefix='/api/v1/products', tags=['products'])

app.include_router(categories.router, prefix='/api/v1/categories', tags=['categories'])

app.include_router(customers.router, prefix='/api/v1/customers',tags=['customers'])

app.include_router(orders.router, prefix='/api/v1/orders', tags=['orders'])

@app.get('/health')
async def health():
    return {'status':'healthy','environment':settings.environment}

