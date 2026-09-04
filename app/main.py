from fastapi import FastAPI, Request
from app.core.config import settings
from app.core.exceptions import AppError
from fastapi.responses import JSONResponse
from app.api.v1 import auth, businesses, products, categories, customers, orders, health
from app.core.logging import setup_logging
from app.core.middleware import RequestContextMiddleware

setup_logging()

app=FastAPI(title='Replix AI',version='0.1.0')

app.add_middleware(RequestContextMiddleware)

@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={'detail': exc.message})

app.include_router(auth.router, prefix="/api/v1/auth", tags=['auth'])

app.include_router(businesses.router, prefix='/api/v1/businesses', tags=['businesses'])

app.include_router(products.router, prefix='/api/v1/products', tags=['products'])

app.include_router(categories.router, prefix='/api/v1/categories', tags=['categories'])

app.include_router(customers.router, prefix='/api/v1/customers',tags=['customers'])

app.include_router(orders.router, prefix='/api/v1/orders', tags=['orders'])

app.include_router(health.router, prefix = "/health", tags=["health"])

# from app.tasks.tasks import ping_task

# @app.post('/test/celery-ping/')
# async def test_celery_ping(message: str = 'helle'):
#     task = ping_task.delay(message)
#     return {'task_id': task.id, 'status': 'queued'}

# @app.get('/test/celery-result/{task_id}')
# async def test_celery_result(task_id: str):
#     result = ping_task.AsyncResult(task_id)
#     return {'task_id': task_id, 'status': result.status, 'result': result.result}
                             



# 


# from app.tasks.tasks import ping_task, always_fail_task

# @app.post("/test/celery-fail")
# async def test_celery_fail():
#     task = always_fail_task.delay()
#     return {"task_id": task.id}


# from app.core.celery_app import celery_app

# @app.get("/test/celery-result/{task_id}")
# async def test_celery_result(task_id: str):
#     result = celery_app.AsyncResult(task_id)
#     return {"task_id": task_id, "status": result.status, "result": str(result.result)}