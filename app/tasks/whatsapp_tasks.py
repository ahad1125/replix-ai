import logging
from app.core.celery_app import celery_app
from app.integrations.whatsapp.client import send_text_message

logger = logging.getLogger("app.tasks.whatsapp")

@celery_app.task(
    name="tasks.send_whatsapp_message",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=10,
    time_limit=15,
)
def send_whatsapp_message_task(to: str, message: str) -> None:
    logger.info(f"Sending Whatsapp message to {to}")
    send_text_message(to, message)