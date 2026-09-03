import time
from app.core.celery_app import celery_app


@celery_app.task(
    name="tasks.ping",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=10,
    time_limit=15,
)
def ping_task(message: str) -> str:
    time.sleep(2)
    return f"pong: {message}"


@celery_app.task(
    name="tasks.always_fail",
    autoretry_for=(Exception,),
    retry_backoff=False,   # fixed 1s between retries, so the test finishes fast
    retry_jitter=False,
    max_retries=2,
    soft_time_limit=10,
    time_limit=15,
)
def always_fail_task() -> None:
    raise ValueError("intentional failure for automated retry test")