# File: app/schemas/conversation.py

import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from app.models.conversation import ConversationStatus, ConversationChannel
from app.models.message import MessageDirection, MessageSenderType, MessageType, MessageDeliveryStatus


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    direction: MessageDirection
    sender_type: MessageSenderType
    msg_type: MessageType
    body: str | None
    wa_message_id: str | None
    delivery_status: MessageDeliveryStatus
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    customer_id: uuid.UUID
    channel: ConversationChannel
    status: ConversationStatus
    bot_enabled: bool
    unread_count: int
    last_message_at: datetime | None
    created_at: datetime


class StaffReplyRequest(BaseModel):
    message: str


class ConversationUpdateRequest(BaseModel):
    bot_enabled: bool | None = None
    status: ConversationStatus | None = None