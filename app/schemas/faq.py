import uuid
from pydantic import BaseModel, Field, ConfigDict

class FAQCreate(BaseModel):
    question: str = Field(min_length=3, max_length=255)
    answer: str = Field(min_length=1, max_length=2000)
    
class FAQUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=3, max_length=255)
    answer: str | None = Field(default=None, min_length=1, max_length=2000)
    is_active: bool | None = None
    
class FAQResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    
    id: uuid.UUID
    business_id: uuid.UUID
    question: str
    answer: str
    is_active: bool
    
    