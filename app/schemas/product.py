import uuid
from decimal import Decimal
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class ProductCreate(BaseModel):
    name: str
    description: str | None = None
    price: Decimal = Field(gt=0)
    category_id: uuid.UUID | None = None
    is_available: bool = True
    inventory: int = Field(ge=0, default=0)
    
class ProductUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    price: Decimal | None = Field(default=None, gt=0)
    category_id: uuid.UUID | None = None
    inventory: int | None = Field(default=None, ge=0)
    is_available: bool | None = None
    
class ProductRead(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    name: str
    description: str | None
    price: Decimal
    category_id: uuid.UUID | None
    is_available: bool
    inventory: int
    created_at: datetime
    updated_at: datetime
        