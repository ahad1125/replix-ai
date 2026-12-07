import uuid
from datetime import datetime, timezone
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.notifications import (
    Notification,
    NotificationPreference,
    NotificationStatus,
    NotificationType,
)


class NotificationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, notification: Notification) -> Notification:
        self.db.add(notification)
        await self.db.flush()
        await self.db.refresh(notification)
        return notification

    async def list_for_user(
        self,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        notif_type: NotificationType | None = None,
        is_read: bool | None = None,
    ) -> tuple[list[Notification], int]:
        filters = [
            Notification.business_id == business_id,
            Notification.user_id == user_id,
        ]
        if notif_type is not None:
            filters.append(Notification.type == notif_type)
        if is_read is True:
            filters.append(Notification.status == NotificationStatus.read)
        elif is_read is False:
            filters.append(Notification.status != NotificationStatus.read)

        total = (
            await self.db.execute(
                select(func.count()).select_from(Notification).where(*filters)
            )
        ).scalar_one()

        result = await self.db.execute(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), total

    async def unread_count(self, business_id: uuid.UUID, user_id: uuid.UUID) -> int:
        result = await self.db.execute(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.business_id == business_id,
                Notification.user_id == user_id,
                Notification.status != NotificationStatus.read,
            )
        )
        return int(result.scalar_one())

    async def get_by_id(
        self, business_id: uuid.UUID, notification_id: uuid.UUID
    ) -> Notification | None:
        result = await self.db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.business_id == business_id,
            )
        )
        return result.scalar_one_or_none()

    async def mark_read(self, notification: Notification) -> Notification:
        notification.status = NotificationStatus.read
        notification.read_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(notification)
        return notification

    async def mark_all_read(self, business_id: uuid.UUID, user_id: uuid.UUID) -> int:
        result = await self.db.execute(
            update(Notification)
            .where(
                Notification.business_id == business_id,
                Notification.user_id == user_id,
                Notification.status != NotificationStatus.read,
            )
            .values(status=NotificationStatus.read, read_at=datetime.now(timezone.utc))
        )
        return result.rowcount

    async def mark_sent(self, notification: Notification) -> Notification:
        notification.status = NotificationStatus.sent
        notification.sent_at = datetime.now(timezone.utc)
        notification.attempts += 1
        await self.db.flush()
        await self.db.refresh(notification)
        return notification

    async def mark_failed(self, notification: Notification, error: str | None = None) -> Notification:
        notification.status = NotificationStatus.failed
        notification.sent_at = datetime.now(timezone.utc)
        notification.attempts += 1
        if error:
            notification.last_error = error
        await self.db.flush()
        await self.db.refresh(notification)
        return notification

    async def get_or_create_preference(
        self, business_id: uuid.UUID, user_id: uuid.UUID
    ) -> NotificationPreference:
        result = await self.db.execute(
            select(NotificationPreference).where(
                NotificationPreference.business_id == business_id,
                NotificationPreference.user_id == user_id,
            )
        )
        pref = result.scalar_one_or_none()
        if pref is None:
            pref = NotificationPreference(business_id=business_id, user_id=user_id)
            self.db.add(pref)
            await self.db.flush()
            await self.db.refresh(pref)
        return pref

    async def update_preference(
        self, pref: NotificationPreference, **fields
    ) -> NotificationPreference:
        for key, value in fields.items():
            if value is not None:
                setattr(pref, key, value)
        await self.db.flush()
        await self.db.refresh(pref)
        return pref
