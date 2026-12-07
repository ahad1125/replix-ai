import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from app.models.notifications import NotificationChannel, NotificationStatus, NotificationType


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: NotificationType
    channel: NotificationChannel
    status: NotificationStatus
    title: str
    message: str
    data: dict | None = None
    attempts: int = 0
    last_error: str | None = None
    read_at: datetime | None
    sent_at: datetime | None
    created_at: datetime


class NotificationPreferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    new_order_enabled: bool
    low_stock_enabled: bool
    message_failed_enabled: bool
    daily_summary_enabled: bool


class NotificationPreferenceUpdate(BaseModel):
    new_order_enabled: bool | None = None
    low_stock_enabled: bool | None = None
    message_failed_enabled: bool | None = None
    daily_summary_enabled: bool | None = None
