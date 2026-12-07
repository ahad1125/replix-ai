import uuid
from datetime import datetime, timezone

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.conversation import Conversation, ConversationStatus, ConversationChannel
from app.models.message import Message, MessageDeliveryStatus


class ConversationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ── Conversation CRUD ─────────────────────────────────────────────────────

    async def get_by_id(self, business_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation | None:
        result = await self.db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.business_id == business_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_for_customer(
        self, business_id: uuid.UUID, customer_id: uuid.UUID,
        channel: ConversationChannel = ConversationChannel.whatsapp,
    ) -> Conversation | None:
        result = await self.db.execute(
            select(Conversation).where(
                Conversation.business_id == business_id,
                Conversation.customer_id == customer_id,
                Conversation.channel == channel,
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self, business_id: uuid.UUID, customer_id: uuid.UUID,
        channel: ConversationChannel = ConversationChannel.whatsapp,
    ) -> Conversation:
        conv = Conversation(
            business_id=business_id,
            customer_id=customer_id,
            channel=channel,
        )
        self.db.add(conv)
        await self.db.flush()
        await self.db.refresh(conv)
        return conv

    async def list_for_business(
        self,
        business_id: uuid.UUID,
        status: ConversationStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Conversation], int]:
        base = select(Conversation).where(Conversation.business_id == business_id)
        if status:
            base = base.where(Conversation.status == status)

        count_result = await self.db.execute(
            select(func.count()).select_from(base.subquery())
        )
        total = count_result.scalar_one()

        result = await self.db.execute(
            base.order_by(Conversation.last_message_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), total

    async def update_last_message_at(self, conversation_id: uuid.UUID, ts: datetime) -> None:
        await self.db.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(last_message_at=ts, updated_at=ts)
        )

    async def increment_unread(self, conversation_id: uuid.UUID) -> None:
        await self.db.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(unread_count=Conversation.unread_count + 1)
        )

    async def reset_unread(self, business_id: uuid.UUID, conversation_id: uuid.UUID) -> None:
        await self.db.execute(
            update(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.business_id == business_id,
            )
            .values(unread_count=0)
        )

    async def patch(self, conversation: Conversation, **fields) -> Conversation:
        for key, value in fields.items():
            if value is not None:
                setattr(conversation, key, value)
        await self.db.flush()
        await self.db.refresh(conversation)
        return conversation

    # ── Message CRUD ─────────────────────────────────────────────────────────

    async def create_message(self, message: Message) -> Message:
        self.db.add(message)
        await self.db.flush()
        await self.db.refresh(message)
        return message

    async def get_message_by_wa_id(
        self, business_id: uuid.UUID, wa_message_id: str
    ) -> Message | None:
        result = await self.db.execute(
            select(Message).where(
                Message.business_id == business_id,
                Message.wa_message_id == wa_message_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_messages(
        self,
        conversation_id: uuid.UUID,
        before_created_at: datetime | None = None,
        limit: int = 30,
    ) -> list[Message]:
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if before_created_at:
            stmt = stmt.where(Message.created_at < before_created_at)
        stmt = stmt.order_by(Message.created_at.desc()).limit(limit)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def update_delivery_status(
        self,
        business_id: uuid.UUID,
        wa_message_id: str,
        status: MessageDeliveryStatus,
        error_code: str | None = None,
    ) -> None:
        values: dict = {"delivery_status": status}
        if error_code:
            values["error_code"] = error_code
        await self.db.execute(
            update(Message)
            .where(
                Message.business_id == business_id,
                Message.wa_message_id == wa_message_id,
            )
            .values(**values)
        )

