import json
import uuid
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.integrations.ai.gemini_client import generate_structured
from app.schemas.ai import IntentClassification, Intent, ChatResponse
from app.repositories.product_repository import ProductRepository
from app.repositories.category_repository import CategoryRepository
from app.core.exceptions import AppError

logger = logging.getLogger("app.ai")

INTENT_SYSTEM_PROMPT = """ You are an intent classifier for a business's Whatsapp ordering assistant.
Classify the customer's message into exactly one intent:

- menu_query: asking what's on menu / what products are available in general
- product_question: asking about a SPECIFIC named product (price, description)
- availability_check: asking if a SPECIFIC named productis in stock/available
- faq: asking about business info (hours, delivery, payment methods)
- unknown: anything that doesn't clearly fit above

If the message mentions a specific product by name, extract it into product_name.

Respond only in the given JSON schema.


"""


class AIService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.product_repo = ProductRepository(db)
        self.category_repo = CategoryRepository(db)
        
    async def _classify_intent(self, message: str) -> IntentClassification:
        raw = await generate_structured(
            system_instructions=INTENT_SYSTEM_PROMPT,
            user_message=message,
            response_schema=IntentClassification,
        )
        try:
            data = json.loads(raw)
            return IntentClassification.model_validate(data)
        except Exception:
            logger.exception(f"Failed to parse gemini intent response: {raw}")
            return IntentClassification(intent=Intent.unknown, product_name=None, confidence=0.0)
        
    async def handle_message(self, business_id: uuid.UUID, message: str) -> ChatResponse:
        classification = await self._classify_intent(message)
        
        if classification.intent == Intent.menu_query:
            return await self._handle_menu_query(business_id)
        
        if classification.intent == Intent.product_question:
            return await self._handle_product_question(business_id, classification.product_name)
        
        if classification.intent == Intent.availability_check:
            return await self._handle_availability_check(business_id, classification.product_name)
            
        return ChatResponse(
            reply="I'm not able to answer that yet, but I've noted your question for the business.",
            intent=classification.intent
        )
        
    async def _handle_menu_query(self, business_id: uuid.UUID) -> ChatResponse:
        products, _ =await self.product_repo.list_for_business(business_id, page=1, page_size=50)
        available = [p for p in products if p.is_available]
        
        if not available:
            return ChatResponse(reply="We dont have any items available right now.",intent=Intent.menu_query)
        
        lines = [f"- {p.name}: Rs. {p.price}" for p in available]
        reply = "Here's our menu:\n" + "\n".join(lines)
        return ChatResponse(reply=reply, intent=Intent.menu_query)
    
    async def _handle_product_question(self, business_id: uuid.UUID, product_name: str | None) -> ChatResponse:
        if not product_name:
            return ChatResponse(reply="Which product would you like to know about?", intent=Intent.product_question)
        
        product = await self._find_product_by_name(business_id, product_name)
        if product is None:
            return ChatResponse(reply=f"Sorry, we dont have '{product_name}' on our menu.",intent=Intent.product_question)
        
        reply = f"{product.name} costs Rs. {product.price}"
        if product.description:
            reply += f" {product.description}"
        return ChatResponse(reply=reply, intent=Intent.product_question)
        
        
    async def _handle_availability_check(self, business_id: uuid.UUID, product_name: str | None) -> ChatResponse:
        if not product_name:
            return ChatResponse(reply="Which product would you like to check?", intent=Intent.availability_check)
        
        product = await  self._find_product_by_name(business_id, product_name)
        if product is None:
            return ChatResponse(reply=f"Sorry, we dont have '{product_name} on our menu.'", intent=Intent.availability_check)
        
        if product.is_available and product.inventory > 0:
            reply = f"Yes, {product.name} is available."
        else:
            reply = f"Sorry , {product.name} is currently unavailable."
        return ChatResponse(reply=reply, intent=Intent.availability_check)
        
    async def _find_product_by_name(self, business_id: uuid.UUID, name: str):
        products, _ = await self.product_repo.list_for_business(business_id, page=1, page_size=100)
        
        name_lower = name.lower().strip()
        
        for p in products:
            if p.name.lower() == name_lower:
                return p
            
        for p in products:
            if name_lower in p.name.lower() or p.name.lower() in name_lower:
                return p
            
        return None    