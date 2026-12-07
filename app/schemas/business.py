import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from app.models.business_membership import RoleEnum


class BusinessCreate(BaseModel):
    name: str
    slug: str
    phone_number: str | None = None
    currency: str = "PKR"
    description: str | None = None
    address: str | None = None


class BusinessUpdate(BaseModel):
    name: str | None = None
    phone_number: str | None = None
    currency: str | None = None
    description: str | None = None
    logo_url: str | None = None
    address: str | None = None


class BusinessRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    phone_number: str | None
    currency: str
    description: str | None
    logo_url: str | None
    address: str | None
    whatsapp_phone_number_id: str | None
    created_at: datetime


class BusinessSettingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    business_id: uuid.UUID
    opening_hours: dict
    timezone: str
    delivery_areas: list
    delivery_charge: Decimal
    minimum_order_amount: Decimal
    tax_percent: Decimal
    cash_on_delivery_enabled: bool
    accepting_orders: bool
    ai_enabled: bool
    greeting_message: str
    closed_message: str


class BusinessSettingUpdate(BaseModel):
    opening_hours: dict | None = None
    timezone: str | None = None
    delivery_areas: list | None = None
    delivery_charge: Decimal | None = Field(default=None, ge=0)
    minimum_order_amount: Decimal | None = Field(default=None, ge=0)
    tax_percent: Decimal | None = Field(default=None, ge=0, le=100)
    cash_on_delivery_enabled: bool | None = None
    accepting_orders: bool | None = None
    ai_enabled: bool | None = None
    greeting_message: str | None = None
    closed_message: str | None = None


class WhatsAppConnectRequest(BaseModel):
    access_token: str
    phone_number_id: str
    business_account_id: str


class StaffInviteRequest(BaseModel):
    email: EmailStr
    role: RoleEnum = RoleEnum.staff


class StaffRoleUpdateRequest(BaseModel):
    role: RoleEnum


class StaffMemberRead(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: RoleEnum
    created_at: datetime
