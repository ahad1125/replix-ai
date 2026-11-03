import uuid
from datetime import datetime, timezone
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.notifications import Notification, NotificationStatus

class NotificationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
        
    async def create(self, notification: Notification) -> Notification:
        self.db.add(notification)
        await self.db.flush()
        await self.db.refresh(notification)
        return notification
    
    async def list_for_user(
        self, business_id: uuid.UUID, user_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Notification],int]:
        base_filter = (
            Notification.business_id == business_id,
            Notification.user_id == user_id,
        )
        count_result = await self.db.execute(
            select(func.count()).select_from(Notification).where(*base_filter)
        )
        total = count_result.scalar_one()
        
        result = await self.db.execute(
            select(Notification).where(
                *base_filter
            ).order_by(
                Notification.created_at.desc()
            ).offset(
                (page - 1) * page_size
            ).limit(page_size)
        )
        return list(result.scalars().all()), total
    
    async def get_by_id(self, business_id: uuid.UUID, notification_id: uuid.UUID) -> Notification | None:
        result = await self.db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.business_id ==  business_id,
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
            update(Notification).where(
                Notification.business_id == business_id,
                Notification.user_id == user_id, 
                Notification.status != NotificationStatus.read
            ).values(
                status=NotificationStatus.read, read_at=datetime.now(timezone.utc)
            )
        )
        return result.rowcount
    
    async def mark_sent(self, notification: Notification) -> Notification:
        notification.status = NotificationStatus.sent
        notification.sent_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(notification)
        return notification
    
    async def mark_failed(self, notification: Notification) -> Notification:
        notification.status = NotificationStatus.failed
        notification.sent_at = datetime.now(timezone.utc)
        await self.db.flush
        await self.db.refresh(notification)
        return notification
    
        