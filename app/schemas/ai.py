from enum import Enum
from pydantic import BaseModel, Field


class Intent(str, Enum):
    greeting = "greeting"
    menu_query = "menu_query"
    product_question = "product_question"
    availability_check = "availability_check"
    create_order = "create_order"
    modify_order = "modify_order"
    cancel_order = "cancel_order"
    track_order = "track_order"
    faq = "faq"
    delivery_info = "delivery_info"
    business_hours = "business_hours"
    human_handoff_request = "human_handoff_request"
    thanks_or_small_talk = "thanks_or_small_talk"
    unknown = "unknown"


class ModificationAction(str, Enum):
    add_item = "add_item"
    remove_item = "remove_item"
    change_quantity = "change_quantity"


class OrderModificationItem(BaseModel):
    action: ModificationAction
    product_name: str
    quantity: int | None = Field(
        default=None,
        description="Required for add_item and change_quantity, Null for remove item",
    )


class OrderModificationExtraction(BaseModel):
    modifications: list[OrderModificationItem] = Field(min_length=1)


class IntentClassification(BaseModel):
    intent: Intent
    product_name: str | None = Field(
        default=None,
        description=(
            "The specific product the customer is asking about, if any. "
            "Null if question is general (e.g 'what's on the menu')."
        ),
    )
    confidence: float = Field(
        ge=0, le=1, description="Model's confidence in this classification, 0 to 1"
    )


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    phone_number: str = Field(min_length=5, max_length=50)


class ChatResponse(BaseModel):
    reply: str
    intent: Intent
    order_id: str | None = None
    buttons: list[dict] | None = None


class OrderItemExtraction(BaseModel):
    product_name: str = Field(description="The name of the product the customer wants to order")
    quantity: int = Field(gt=0, description="How many of this product the customer wants")


class OrderExtraction(BaseModel):
    items: list[OrderItemExtraction] = Field(min_length=1)
