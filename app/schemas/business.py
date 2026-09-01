import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict

class BusinessCreate(BaseModel):
    name: str
    slug: str
    phone_number: str | None = None
    currency: str = 'PKR'
    

class BusinessRead(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    name: str
    slug: str
    phone_number: str | None
    currency: str
    created_at: datetime