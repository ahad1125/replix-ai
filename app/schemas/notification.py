import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from app.models.notifications import NotificationType, NotificationStatus ,NotificationChannel

class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    type: NotificationType
    channel: NotificationChannel
    status: NotificationStatus
    title: str
    message: str
    read_at: datetime | None
    sent_at: datetime | None
    created_at: datetime 