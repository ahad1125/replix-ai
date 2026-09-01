import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict

class CustomerCreate(BaseModel):
    phone_number: str
    name: str | None = None
    email: str | None = None
    address: str | None = None
    notes: str | None = None
    
class CustomerUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    address: str | None = None
    notes: str | None = None
    
class CustomerRead(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    phone_number: str
    name: str | None
    email: str | None
    address: str | None
    notes: str | None
    created_at: datetime | None
    updated_at: datetime | None
