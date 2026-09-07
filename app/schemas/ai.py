from enum import Enum
from pydantic import BaseModel, Field

class Intent(str, Enum):
    menu_query = "menu_query"
    product_question = "product_question"
    availability_check = "availability_check"
    faq = "faq"
    unknown = "unknown"
    
class IntentClassification(BaseModel):
    intent: Intent
    product_name: str | None = Field(
        default=None,
        description="The specific product the customer is asking about, if any.Null if question is general (e.g 'what's on the menu').",        
    )
    confidence : float = Field(ge=0, le=1, description="Model's confidence in this classification, 0 to 1")
    
    
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    
class ChatResponse(BaseModel):
    reply: str
    intent: Intent