import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, field_validator
from app.core.phone import normalize_phone


class CustomerCreate(BaseModel):
    phone_number: str
    name: str | None = None
    email: str | None = None
    address: str | None = None
    notes: str | None = None

    @field_validator("phone_number")
    @classmethod
    def validate_and_normalize_phone(cls, v: str) -> str:
        normalized = normalize_phone(v)
        if not normalized or len(normalized) < 7:
            raise ValueError("Invalid phone number")
        return normalized


class CustomerUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    address: str | None = None
    notes: str | None = None
    is_blocked: bool | None = None


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    phone_number: str
    name: str | None
    email: str | None
    address: str | None
    notes: str | None
    is_blocked: bool = False
    total_orders: int = 0
    total_spent: Decimal = Decimal("0.00")
    last_order_date: datetime | None = None
    created_at: datetime | None
    updated_at: datetime | None
