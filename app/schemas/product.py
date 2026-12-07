import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class ProductVariantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    price_adjustment: Decimal


class ProductCreate(BaseModel):
    name: str
    description: str | None = None
    price: Decimal = Field(gt=0)
    category_id: uuid.UUID | None = None
    is_available: bool = True
    inventory: int = Field(ge=0, default=0)
    low_stock_threshold: int = Field(ge=0, default=5)


class ProductUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    price: Decimal | None = Field(default=None, gt=0)
    category_id: uuid.UUID | None = None
    inventory: int | None = Field(default=None, ge=0)
    low_stock_threshold: int | None = Field(default=None, ge=0)
    is_available: bool | None = None


class StockAdjustRequest(BaseModel):
    delta: int
    reason: str = Field(min_length=2, max_length=255)


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    price: Decimal
    category_id: uuid.UUID | None
    is_available: bool
    inventory: int
    low_stock_threshold: int
    variants: list[ProductVariantRead] = []
    created_at: datetime
    updated_at: datetime
