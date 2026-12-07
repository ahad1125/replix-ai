import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

DEFAULT_OPENING_HOURS = {
    day: {"open": "00:00", "close": "23:59", "closed": False}
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
}


class BusinessSetting(Base):
    __tablename__ = "business_settings"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), primary_key=True
    )
    opening_hours: Mapped[dict] = mapped_column(
        JSONB, default=lambda: dict(DEFAULT_OPENING_HOURS), nullable=False
    )
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi", nullable=False)
    delivery_areas: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    delivery_charge: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("0.00"), nullable=False
    )
    minimum_order_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("0.00"), nullable=False
    )
    tax_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.00"), nullable=False
    )
    cash_on_delivery_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    accepting_orders: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    greeting_message: Mapped[str] = mapped_column(
        Text, default="Welcome! How can we help you today?", nullable=False
    )
    closed_message: Mapped[str] = mapped_column(
        Text, default="We are currently closed. Please check back during our opening hours.", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
