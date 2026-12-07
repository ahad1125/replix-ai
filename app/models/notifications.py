import uuid
import enum
from datetime import datetime
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class NotificationType(str, enum.Enum):
    new_order = "NEW_ORDER"
    order_confirmed = "ORDER_CONFIRMED"
    order_preparing = "ORDER_PREPARING"
    order_ready = "ORDER_READY"
    order_out_for_delivery = "ORDER_OUT_FOR_DELIVERY"
    order_delivered = "ORDER_DELIVERED"
    order_cancelled = "ORDER_CANCELLED"
    low_stock = "LOW_STOCK"
    out_of_stock = "OUT_OF_STOCK"
    message_failed = "MESSAGE_FAILED"
    ai_processing_failed = "AI_PROCESSING_FAILED"
    daily_summary = "DAILY_SUMMARY"


class NotificationChannel(str, enum.Enum):
    dashboard = "DASHBOARD"
    whatsapp = "WHATSAPP"
    email = "EMAIL"
    push = "PUSH"


class NotificationStatus(str, enum.Enum):
    pending = "PENDING"
    processing = "PROCESSING"
    sent = "SENT"
    failed = "FAILED"
    read = "READ"


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=True, index=True
    )

    type: Mapped[NotificationType] = mapped_column(Enum(NotificationType), nullable=False, index=True)
    channel: Mapped[NotificationChannel] = mapped_column(Enum(NotificationChannel), nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        Enum(NotificationStatus), default=NotificationStatus.pending, index=True
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", "business_id", name="uq_notif_pref_user_business"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    new_order_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    low_stock_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    message_failed_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    daily_summary_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )