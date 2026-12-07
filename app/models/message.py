import uuid
import enum
from datetime import datetime
from sqlalchemy import String, Text, DateTime, ForeignKey, Enum, Index, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class MessageDirection(str, enum.Enum):
    inbound = "inbound"
    outbound = "outbound"


class MessageSenderType(str, enum.Enum):
    customer = "customer"
    bot = "bot"
    staff = "staff"
    system = "system"


class MessageType(str, enum.Enum):
    text = "text"
    interactive = "interactive"
    location = "location"
    image = "image"
    audio = "audio"
    document = "document"
    unsupported = "unsupported"


class MessageDeliveryStatus(str, enum.Enum):
    queued = "queued"
    sent = "sent"
    delivered = "delivered"
    read = "read"
    failed = "failed"


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        # Permanent DB-level duplicate guard — survives Redis restarts
        Index("uq_msg_business_wa_id", "business_id", "wa_message_id", unique=True,
              postgresql_where="wa_message_id IS NOT NULL"),
        Index("ix_msg_conversation_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )

    direction: Mapped[MessageDirection] = mapped_column(
        Enum(MessageDirection), nullable=False
    )
    sender_type: Mapped[MessageSenderType] = mapped_column(
        Enum(MessageSenderType), nullable=False
    )
    msg_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType), default=MessageType.text, nullable=False
    )

    # Plain text body of the message (for display)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Full raw WhatsApp payload stored for debugging / re-processing
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # WhatsApp's own message ID — used for duplicate detection & status updates
    wa_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    delivery_status: Mapped[MessageDeliveryStatus] = mapped_column(
        Enum(MessageDeliveryStatus), default=MessageDeliveryStatus.queued, nullable=False
    )
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")

