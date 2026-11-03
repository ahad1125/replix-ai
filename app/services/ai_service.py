import json
import uuid
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.integrations.ai.gemini_client import generate_structured
from app.schemas.ai import IntentClassification, Intent, ChatResponse, OrderExtraction, OrderModificationItem, OrderItemExtraction, OrderModificationExtraction
from app.repositories.product_repository import ProductRepository
from app.repositories.category_repository import CategoryRepository
from app.core.exceptions import AppError

from google.genai.errors import ClientError

from app.models.notifications import NotificationType
from app.services.notification_service import NotificationService

from app.repositories.order_repository import OrderRepository
from app.services.customer_service import CustomerService
from app.services.order_service import OrderService

from app.models.order import OrderStatus
from decimal import Decimal

from app.repositories.faq_repository import FAQRepository

logger = logging.getLogger("app.ai")

INTENT_SYSTEM_PROMPT = """You are an intent classifier for a business's WhatsApp ordering assistant.
Classify the customer's message into exactly one intent:

- menu_query: asking what's on the menu / what products are available in general
- product_question: asking about a SPECIFIC named product (price, description)
- availability_check: asking if a SPECIFIC named product is in stock/available
- create_order: the customer wants to place a NEW order for one or more specific products with quantities
- modify_order: the customer wants to change an order they already placed (add item, remove item, change quantity)
- cancel_order: the customer wants to cancel an order they already placed
- track_order: the customer is asking about the status/whereabouts of an order they already placed
- faq: asking about business info (hours, delivery, payment methods)
- unknown: anything that doesn't clearly fit the above

If the message mentions a specific product by name (for product_question or availability_check only),
extract it into product_name. For create_order and modify_order, do NOT extract product_name here —
those details are extracted separately by a dedicated step.

Respond only in the given JSON schema."""

ORDER_EXTRACTION_SYSTEM_PROMPT = """You are extracting order details from a customer's message.
The customer wants to place an order. Extract every distinct product they mentioned and how many
of each they want. If no quantity is mentioned for an item, assume quantity 1.
Respond only in the given JSON schema."""

ORDER_MODIFICATION_SYSTEM_PROMPT = """You are extracting order modification requests from a customer's message.
The customer wants to change an existing order. For each change, classify the action as one of:
- add_item: customer wants to add a new product
- remove_item: customer wants to remove a product entirely
- change_quantity: customer wants to change how many of a product they already ordered

Extract quantity only for add_item and change_quantity. Leave it null for remove_item.
Respond only in the given JSON schema."""

FAQ_MATCH_THRESHOLD = 0.3

PRODUCT_MATCH_THRESHOLD = 0.4

ACTIVE_STATUSES = [
    OrderStatus.new,
    OrderStatus.confirmed,
    OrderStatus.preparing,
    OrderStatus.ready,
    OrderStatus.out_for_delivery
]

STATUS_DESCRIPTIONS = {
    OrderStatus.new: "received and awaiting confirmation",
    OrderStatus.confirmed: "confirmed and will be prepared soon",
    OrderStatus.preparing: "being prepared",
    OrderStatus.ready: "ready",
    OrderStatus.out_for_delivery: "out for delivery"
}

class AIService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.product_repo = ProductRepository(db)
        self.category_repo = CategoryRepository(db)
        self.order_repo = OrderRepository(db)
        self.customer_service = CustomerService(db)
        self.faq_repo = FAQRepository(db)
        self.order_service = OrderService(db)
        
        ## GEMINI CALLS
                               
    async def _classify_intent(self, message: str) -> IntentClassification:
        
        
        try:
            raw = await generate_structured(
            system_instructions=INTENT_SYSTEM_PROMPT,
            user_message=message,
            response_schema=IntentClassification,
        )
        except ClientError as e:
            if "RESOURCE_EXHAUSTED" in str(e) or "429" in str(e):
                logger.warning("Gemini quota exhausted during intent classification")
                return IntentClassification(intent=Intent.unknown, product_name=None, confidence=0.0)
            logger.exception("Gemini API error during intent classification")
            return IntentClassification(intent=Intent.unknown, product_name=None, confidence=0.0)
        try:
            data = json.loads(raw)
            return IntentClassification.model_validate(data)
        except Exception:
            logger.exception(f"Failed to parse gemini intent response: {raw}")
            return IntentClassification(intent=Intent.unknown, product_name=None, confidence=0.0)
    
    async def _extract_order_items(self, message: str) -> OrderExtraction | None:
        
        try:
            raw = await generate_structured(
            system_instructions=ORDER_EXTRACTION_SYSTEM_PROMPT,
            user_message=message,
            response_schema=OrderExtraction,
        ) 
        except ClientError:
            logger.warning("Gemini call failed during extraction (quota or API error)")
            return None
             
        try:
            return OrderExtraction.model_validate(json.loads(raw))
        except Exception:
            logger.exception(f"Failed to parse Gemini order extraction response: {raw}")
            return None
        
    async def _extract_modification(self, message: str) -> OrderModificationExtraction | None:
            
        try:    
            raw = await generate_structured(
            system_instructions=ORDER_MODIFICATION_SYSTEM_PROMPT,
            user_message=message,
            response_schema=OrderModificationExtraction,
        )   
        except ClientError:
            logger.warning("Gemini call failed during order modification")
            return None
             
        try:
            return OrderModificationExtraction.model_validate(json.loads(raw))
        except Exception:
            logger.exception(f"Failed to parse Gemini order extraction response: {raw}")
            return None
        
        
## -------------------ROUTER / HANDLER-----------------------------
        
    async def handle_message(self, business_id: uuid.UUID, phone_number: str, message: str) -> ChatResponse:
        classification = await self._classify_intent(message)
        
        if classification.intent == Intent.menu_query:
            return await self._handle_menu_query(business_id)
        
        if classification.intent == Intent.product_question:
            return await self._handle_product_question(business_id, classification.product_name)
        
        if classification.intent == Intent.availability_check:
            return await self._handle_availability_check(business_id, classification.product_name)
            
        if classification.intent == Intent.create_order:
            return await self._handle_create_order(business_id, phone_number, message)   
        
        if classification.intent == Intent.modify_order:
            return await self._handle_modify_order(business_id, phone_number, message)
        
        if classification.intent == Intent.cancel_order:
            return await self._handle_cancel_order(business_id, phone_number, message)
        
        if classification.intent == Intent.track_order:
            return await self._handle_track_order(business_id, phone_number)
        
        if classification.intent == Intent.faq:
            return await self._handle_faq(business_id, message)
        
        return ChatResponse(
            reply="I'm not able to answer that yet, but I've noted your question for the business.",
            intent=classification.intent
        )
        
    async def _handle_faq(self, business_id: uuid.UUID, message: str) -> ChatResponse:
        faqs = await self.faq_repo.get_all_active(business_id)
        
        best_faq = None
        best_score = 0.0
        
        if faqs:
            best_faq, best_score = self._find_best_faq_match(message, faqs)
            
        
        
        # if not faqs:
        #     return ChatResponse(
        #         reply="I dont have that information handy , a staff member will follow up with you",
        #         intent=Intent.faq
        #     )
        # best_faq, best_score = self._find_best_faq_match(message, faqs)
        
        if best_faq is not None and best_score >= FAQ_MATCH_THRESHOLD:
            return ChatResponse(
                reply=best_faq.answer,
                intent=Intent.faq
            )
            
            
        
        notification_service = NotificationService(self.db) 
        await notification_service.notify_owners_and_managers(business_id=business_id, type=NotificationType.ai_processing_failed,
                                                              title="Unanswered Customer Question",
                                                              message=f"A customer asked: {message} - no FAQ was found.")
        
        return ChatResponse(
            reply="I don't have that information handy. I've let the team know and someone will follow up with you shortly.",
            intent=Intent.faq,
        )

        
        
            
        
    def _find_best_faq_match(self, message: str, faqs: list ):
        message_words = set(message.lower().split())
        best_faq = None
        best_score = 0.0
        
        for faq in faqs:
            question_words = set(faq.question.lower().split())
            if not question_words:
                continue
            overlap = message_words & question_words
            union = message_words | question_words
            score = len(overlap) / len(union) if union else 0.0
            if score > best_score:
                best_score = score
                best_faq = faq
                
        return best_faq, best_score
#-------------------CREATE ORDER-----------------------    
 
    async def _handle_create_order(self, business_id: uuid.UUID, phone_number: str, message: str) -> ChatResponse:
        extraction = await self._extract_order_items(message)
        if extraction is None or not extraction.items:
            return ChatResponse(
                reply="Sorry, I couldn't understand what you'd like to order. Could you rephrase?",
                intent=Intent.create_order
            )
            
        resolved_items: list[dict] = []
        unresolved_names: list[str] = []
        matched_summaries: list[str] = []
        
        for items in extraction.items:
            product = await self._find_product_by_name(business_id, items.product_name)
            if product is None:
                unresolved_names.append(items.product_name)
                continue
            resolved_items.append({"product_id": product.id, "quantity": items.quantity})
            matched_summaries.append(f"{items.quantity}x {product.name}")
            
        if unresolved_names:
            names = ", ".join(unresolved_names)
            return ChatResponse(
                reply=f"Sorry, we don't have the following on our menu: {names}. "
                    f"Could you check the item name and try again?",
                intent=Intent.create_order
            )
                
        customer = await self.customer_service.get_or_create_by_phone(business_id, phone_number)
        
        try:
            order = await self.order_service.create_order(
                business_id=business_id,
                customer_id=customer.id,
                items=resolved_items,
                delivery_address=None,
                delivery_fee=Decimal("0"),
                discount=Decimal("0"),
                tax=Decimal("0"),
            )
        except AppError as e:
            return ChatResponse(
                reply=f"Sorry, I could not place your order : {e.message}",
                intent=Intent.create_order
            )
            
        item_summary = ", ".join(matched_summaries)
        reply = f"Your order for {item_summary} has been placed! Total: Rs. {order.total}"
        
        return ChatResponse(
            reply=reply,
            intent=Intent.create_order, 
            order_id=str(order.id),
            buttons=[
                {"id": "track_order", "title": "Track Order"},
                {"id": "cancel_order", "title": "Cancel Order"}
            ]
        )

    async def _handle_modify_order(self, business_id: uuid.UUID, phone_number: str, message: str) -> ChatResponse:
        customer = await self.customer_service.get_or_create_by_phone(business_id, phone_number)
        order = await self.order_repo.get_latest_active_order(business_id, customer.id)
        
        if order is None:
            return ChatResponse(
                reply="I couldn't find an active order for you to modify",
                intent=Intent.modify_order,
            )
        extraction = await self._extract_modification(message)
        if extraction is None or not extraction.modifications:
            return ChatResponse(
                reply="Sorry, I couln't understand what you'd like to change. Could you rephrase?",
                intent=Intent.modify_order,
            )
        resolved_mods: list[dict] = []
        unresolved_names: list[str] = []
        
        for mod in extraction.modifications:
            product = await self._find_product_by_name(business_id, mod.product_name)
            if product is None:
                unresolved_names.append(mod.product_name)
                continue
            resolved_mods.append({
                "action": mod.action,
                "product_id": product.id,
                "quantity": mod.quantity,
            })
            
        if unresolved_names:
            names = ", ".join(unresolved_names)
            return ChatResponse(
                reply=f"Sorry, we don't have: {names}.Could you check the item name?",
                intent=Intent.modify_order,
            )
        
        try:
            updated_order = await self.order_service.update_order_items(
                order_id=order.id,
                business_id=business_id,
                modifications=resolved_mods,
            )
        except AppError as e:
            return ChatResponse(
                reply=f"Sorry, I couldn't update your order: {e.message}",
                intent=Intent.modify_order,
            )
        
        
                
        item_lines = ", ".join(f"{item.quantity}x {item.product_name}" for item in updated_order.items)
        return ChatResponse(
            reply=f"Your order has been updated. Current order: {item_lines}. New total: Rs. {updated_order.total}",
            intent=Intent.modify_order,
            order_id=str(updated_order.id),
        )

        
        return ChatResponse(
            reply=f"Your order has been updated. New total: Rs. {updated_order.total}",
            intent=Intent.modify_order,
            order_id=str(updated_order.id),
        )
            
#----------------CANCEL ORDER-------------------------

    async def _handle_cancel_order(self, business_id: uuid.UUID, phone_number: str, message: str = "") -> ChatResponse:
        customer = await self.customer_service.get_or_create_by_phone(business_id, phone_number)
        active_orders = await self.order_repo.get_all_active_orders(business_id, customer.id)
        
        if not active_orders:
            return ChatResponse(
                reply="I couldn't find any active orders to cancel.",
                intent=Intent.cancel_order,
            )
            
        target_order = None
        message_upper = message.upper()
        
        for order in active_orders:
            short_ref = self._short_order_ref(order.id)
            if short_ref in message_upper:
                target_order = order
                break
                
        if target_order or len(active_orders) == 1:
            order_to_cancel = target_order or active_orders[0]
            try:
                cancelled = await self.order_service.update_status(
                    business_id=business_id,
                    order_id=order_to_cancel.id,
                    new_status=OrderStatus.cancelled
                )
                short_ref = self._short_order_ref(cancelled.id)
                remaining_active = len(active_orders) - 1
                if remaining_active > 0:
                    reply = f"Order #{short_ref} has been cancelled. You have {remaining_active} more active order(s)."
                else:
                    reply = f"Order #{short_ref} has been cancelled."
                    
                return ChatResponse(
                    reply=reply,
                    intent=Intent.cancel_order,
                    order_id=str(cancelled.id),
                )
            except AppError as e:
                return ChatResponse(
                    reply=f"Sorry, I couldn't cancel order #{self._short_order_ref(order_to_cancel.id)}: {e.message}",
                    intent=Intent.cancel_order,
                )
                
        buttons = [
            {
                "id": f"cancel_{self._short_order_ref(o.id)}",
                "title": f"Cancel #{self._short_order_ref(o.id)}"
            }
            for o in active_orders[:3]
        ]
        
        refs_str = ", ".join(f"#{self._short_order_ref(o.id)}" for o in active_orders)
        return ChatResponse(
            reply=f"You have {len(active_orders)} active orders ({refs_str}). Which one would you like to cancel?",
            intent=Intent.cancel_order,
            buttons=buttons
        )
        
    async def _handle_track_order(self, business_id: uuid.UUID, phone_number: str) -> ChatResponse:
        customer = await self.customer_service.get_or_create_by_phone(business_id, phone_number)
        order = await self.order_repo.get_latest_active_order(business_id, customer.id)
        
        if order is None:
            order = await self.order_repo.get_latest_order(business_id, customer.id)
            
            if order is None:
                return ChatResponse(
                    reply="I couldn't find any orders for you.",
                    intent=Intent.track_order,
                )
            if order.status == OrderStatus.cancelled:
                return ChatResponse(
                    reply = f"Your latest order #{self._short_order_ref(order.id)} was cancelled",
                    intent=Intent.track_order,
                    order_id=str(order.id)
                )
            if order.status == OrderStatus.delivered:
                return ChatResponse(
                    reply=f"Your latest order #{self._short_order_ref(order.id)} has been delivered.",
                    intent=Intent.track_order,
                    order_id=str(order.id),
                )
        
        status_desc = STATUS_DESCRIPTIONS.get(order.status, order.status.value)
        
                
                
                
        reply = f"Your order #{self._short_order_ref(order.id)} is {status_desc}"

        return ChatResponse(
            reply=reply,
            intent=Intent.track_order,
            order_id=str(order.id)
        )
        
    
            
            
    async def _handle_menu_query(self, business_id: uuid.UUID) -> ChatResponse:
        products, _ = await self.product_repo.list_for_business(business_id, page=1, page_size=50)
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
        
        # 1. Exact match first
        for p in products:
            if p.name.lower() == name_lower:
                return p
            
        # 2. Singular stem match (only if ending in 's' and length > 3, e.g., "cheeseburgers" -> "cheeseburger")
        singular = name_lower[:-1] if (name_lower.endswith("s") and len(name_lower) > 3) else name_lower
        for p in products:
            p_lower = p.name.lower()
            if name_lower in p_lower or p_lower in name_lower or singular in p_lower:
                return p
            
        # 3. Word-overlap fallback
        name_words = set(singular.split())
        best_product = None
        best_score = 0.0
        
        for p in products:
            product_words = set(p.name.lower().split())
            if not product_words:
                continue
            overlap = name_words & product_words
            union = name_words | product_words
            score = len(overlap) / len(union) if union else 0.0
            if score > best_score:
                best_score = score
                best_product = p
        
        if best_score >= PRODUCT_MATCH_THRESHOLD:
            return best_product
            
        return None

    
    def _short_order_ref(self, order_id) -> str:
        return str(order_id).split("-")[-1][-6:].upper()