import uuid
import logging
from datetime import datetime, timezone

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.conversation import Conversation, ConversationStatus, ConversationChannel
from app.models.message import Message, MessageDirection, MessageSenderType, MessageType, MessageDeliveryStatus
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.customer_repository import CustomerRepository
from app.services.customer_service import CustomerService

logger = logging.getLogger("app.conversation")

# Mapping from WhatsApp msg_type strings to our internal enum
_WA_TYPE_MAP: dict[str, MessageType] = {
    "text": MessageType.text,
    "interactive": MessageType.interactive,
    "location": MessageType.location,
    "image": MessageType.image,
    "audio": MessageType.audio,
    "document": MessageType.document,
}


def _extract_body(msg_type: str, message_data: dict) -> str | None:
    """Best-effort body text extraction for display purposes."""
    if msg_type == "text":
        return message_data.get("text", {}).get("body")
    if msg_type == "interactive":
        interactive = message_data.get("interactive", {})
        itype = interactive.get("type")
        if itype == "button_reply":
            return interactive.get("button_reply", {}).get("title")
        if itype == "list_reply":
            return interactive.get("list_reply", {}).get("title")
    if msg_type == "location":
        loc = message_data.get("location", {})
        lat = loc.get("latitude")
        lng = loc.get("longitude")
        return loc.get("name") or loc.get("address") or f"Location ({lat}, {lng})"
    return None


class ConversationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.conv_repo = ConversationRepository(db)
        self.customer_repo = CustomerRepository(db)

    async def get_or_create_conversation(
        self, business_id: uuid.UUID, customer_phone: str
    ) -> Conversation:
        # Auto-create customer if first contact
        customer = await CustomerService(self.db).get_or_create_by_phone(business_id, customer_phone)

        existing = await self.conv_repo.get_for_customer(business_id, customer.id)
        if existing:
            return existing

        conv = await self.conv_repo.create(business_id, customer.id)
        await self.db.flush()
        return conv

    async def persist_inbound_message(
        self,
        conversation_id: uuid.UUID,
        business_id: uuid.UUID,
        wa_message_id: str,
        msg_type: str,
        message_data: dict,
    ) -> Message:
        # Prevent duplicate persistence (secondary DB guard)
        existing = await self.conv_repo.get_message_by_wa_id(business_id, wa_message_id)
        if existing:
            logger.info(f"Skipping duplicate inbound message wa_id={wa_message_id}")
            return existing

        now = datetime.now(timezone.utc)
        body = _extract_body(msg_type, message_data)
        internal_type = _WA_TYPE_MAP.get(msg_type, MessageType.unsupported)

        msg = Message(
            conversation_id=conversation_id,
            business_id=business_id,
            direction=MessageDirection.inbound,
            sender_type=MessageSenderType.customer,
            msg_type=internal_type,
            body=body,
            payload=message_data,
            wa_message_id=wa_message_id,
            delivery_status=MessageDeliveryStatus.delivered,  # We received it
        )
        created = await self.conv_repo.create_message(msg)
        await self.conv_repo.update_last_message_at(conversation_id, now)
        await self.conv_repo.increment_unread(conversation_id)
        await self.db.flush()
        return created

    async def persist_outbound_message(
        self,
        conversation_id: uuid.UUID,
        business_id: uuid.UUID,
        body: str,
        sender_type: str = "bot",
        wa_message_id: str | None = None,
    ) -> Message:
        now = datetime.now(timezone.utc)
        sender = MessageSenderType(sender_type)

        msg = Message(
            conversation_id=conversation_id,
            business_id=business_id,
            direction=MessageDirection.outbound,
            sender_type=sender,
            msg_type=MessageType.text,
            body=body,
            wa_message_id=wa_message_id,
            delivery_status=MessageDeliveryStatus.queued,
        )
        created = await self.conv_repo.create_message(msg)
        await self.conv_repo.update_last_message_at(conversation_id, now)
        await self.db.flush()
        return created

    async def list_conversations(
        self,
        business_id: uuid.UUID,
        status: ConversationStatus | None,
        page: int,
        page_size: int,
    ):
        return await self.conv_repo.list_for_business(business_id, status, page, page_size)

    async def get_conversation(
        self, business_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> Conversation:
        conv = await self.conv_repo.get_by_id(business_id, conversation_id)
        if conv is None:
            raise AppError("Conversation not found", status_code=status.HTTP_404_NOT_FOUND)
        return conv

    async def get_messages(
        self,
        business_id: uuid.UUID,
        conversation_id: uuid.UUID,
        before_created_at: datetime | None,
        limit: int,
    ) -> list[Message]:
        # Verify conversation belongs to this business
        await self.get_conversation(business_id, conversation_id)
        return await self.conv_repo.list_messages(conversation_id, before_created_at, limit)

    async def send_staff_reply(
        self,
        business_id: uuid.UUID,
        conversation_id: uuid.UUID,
        body: str,
        staff_user_id: uuid.UUID,
    ) -> Message:
        conv = await self.get_conversation(business_id, conversation_id)

        if conv.last_message_at is not None:
            elapsed = (datetime.now(timezone.utc) - conv.last_message_at).total_seconds()
            if elapsed > 24 * 3600:
                raise AppError(
                    "24-hour WhatsApp service window has expired. A pre-approved template message is required.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )

        # Persist outbound staff message
        msg = await self.persist_outbound_message(
            conversation_id=conversation_id,
            business_id=business_id,
            body=body,
            sender_type="staff",
        )
        await self.db.commit()

        # Get customer phone for WhatsApp dispatch
        customer = await self.customer_repo.get_by_id(business_id, conv.customer_id)
        if customer and customer.phone_number:
            from app.tasks.whatsapp_tasks import send_whatsapp_message_task
            send_whatsapp_message_task.delay(customer.phone_number, body)

        return msg

    async def update_conversation(
        self,
        business_id: uuid.UUID,
        conversation_id: uuid.UUID,
        conv_status: ConversationStatus | None = None,
        bot_enabled: bool | None = None,
    ) -> Conversation:
        conv = await self.get_conversation(business_id, conversation_id)
        updates: dict = {}
        if conv_status is not None:
            updates["status"] = conv_status
        if bot_enabled is not None:
            updates["bot_enabled"] = bot_enabled
        updated = await self.conv_repo.patch(conv, **updates)
        await self.db.commit()
        return updated

    async def mark_read(
        self, business_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> Conversation:
        await self.get_conversation(business_id, conversation_id)
        await self.conv_repo.reset_unread(business_id, conversation_id)
        await self.db.commit()
        conv = await self.conv_repo.get_by_id(business_id, conversation_id)
        return conv

