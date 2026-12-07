from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

celery_app = Celery(
    "replix",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_ignore_result=True,
    result_expires=3600,
    worker_prefetch_multiplier=1,
    imports=["app.tasks.tasks", "app.tasks.whatsapp_tasks"],
    beat_schedule={
        "daily-business-summary": {
            "task": "tasks.daily_business_summary",
            "schedule": crontab(hour=23, minute=0),
        },
        "retry-failed-notifications": {
            "task": "tasks.retry_failed_notifications",
            "schedule": 300.0,
        },
        "cleanup-expired-keys": {
            "task": "tasks.cleanup_expired_keys",
            "schedule": 3600.0,
        },
        "low-stock-scan": {
            "task": "tasks.low_stock_scan",
            "schedule": 21600.0,
        },
    },
)

celery_app.autodiscover_tasks(["app.tasks"])
