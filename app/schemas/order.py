import uuid
from decimal import Decimal
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from app.models.order import OrderStatus, PaymentStatus

class OrderItemCreate(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(gt=0)
    
class OrderCreate(BaseModel):
    customer_id: uuid.UUID
    items: list[OrderItemCreate] = Field(min_length=1)
    delivery_address: str | None = None
    delivery_fee: Decimal = Field(default=Decimal('0'), ge=0)
    discount: Decimal = Field(default=Decimal('0'),ge=0)
    tax: Decimal = Field(default=Decimal('0'),ge=0)
    
class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal
    
class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    customer_id: uuid.UUID
    subtotal: Decimal
    tax: Decimal
    delivery_fee: Decimal
    discount: Decimal
    total: Decimal
    status: OrderStatus
    payment_status: PaymentStatus
    delivery_address: str | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemRead]
    
class OrderStatusUpdate(BaseModel):
    status: OrderStatus