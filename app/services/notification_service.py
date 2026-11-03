import uuid
from fastapi import status
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.notifications import Notification, NotificationStatus, NotificationType, NotificationChannel
from app.repositories.notification_repository import NotificationRepository
from app.core.exceptions import AppError
from app.core.websocket_manager import manager
from app.models.business_membership import BusinessMembership, RoleEnum
from sqlalchemy import select

logger = logging.getLogger("app.notifications")

class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.notification_repo = NotificationRepository(db)
        
    async def notify_business_users(
        self, business_id: uuid.UUID, user_id: uuid.UUID,
        type: NotificationType, title: str, message: str,
    ) -> Notification:
        notification = Notification(
            business_id=business_id,
            user_id=user_id,
            customer_id=None,
            type=type,
            channel=NotificationChannel.dashboard,
            title=title,
            message=message,
        )
        created = await self.notification_repo.create(notification)
        await self.db.commit()
        
        await manager.broadcast(str(business_id),{
            "type": "notification",
            "notification_type": type.value,
            "title": title,
            "message": message,
            "id": str(created.id),
        })
        
        return created
    
    async def list_notifications(self, business_id: uuid.UUID, user_id: uuid.UUID, page: int, page_size: int):
        return await self.notification_repo.list_for_user(business_id, user_id, page, page_size)
    
    async def mark_read(self, business_id: uuid.UUID, notification_id: uuid.UUID, ) -> Notification:
        notification = await self.notification_repo.get_by_id(business_id, notification_id, )
        if notification is None:
            raise AppError("Notification not found.", status_code=status.HTTP_404_NOT_FOUND)
        updated = await self.notification_repo.mark_read(notification)
        await self.db.commit()
        return updated
    
    async def mark_all_read(self, business_id: uuid.UUID, user_id: uuid.UUID) -> int:
        count = await self.notification_repo.mark_all_read(business_id, user_id)
        await self.db.commit()
        return count
    
    async def _get_owner_and_manager_ids(self, business_id: uuid.UUID) -> list[uuid.UUID]:
        result = await self.db.execute(
            select(BusinessMembership.user_id).where(
                BusinessMembership.business_id == business_id,
                BusinessMembership.role.in_([RoleEnum.owner, RoleEnum.manager])
            )
        )
        return [row[0] for row in result.all()]
    
    async def notify_owners_and_managers(
        self, business_id: uuid.UUID, type: NotificationType,
        title: str, message: str,
    ) -> list[Notification]:
        recipient_ids = await self._get_owner_and_manager_ids(business_id)
        created = []
        for user_id in recipient_ids:
            notification = await self.notify_business_users(business_id, user_id, type, title, message)
            created.append(notification)
        return created