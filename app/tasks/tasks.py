import time
from app.core.celery_app import celery_app

@celery_app.task(name='tasks.ping')
def ping_task(message: str) -> str:
    time.sleep(2)
    return f"pong: {message}"