import logging
import uuid
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.websocket_manager import manager
from app.models.business_membership import BusinessMembership, RoleEnum
from app.models.notifications import (
    Notification,
    NotificationChannel,
    NotificationPreference,
    NotificationType,
)
from app.repositories.notification_repository import NotificationRepository

logger = logging.getLogger("app.notifications")

_PREF_FIELD_BY_TYPE: dict[NotificationType, str] = {
    NotificationType.new_order: "new_order_enabled",
    NotificationType.low_stock: "low_stock_enabled",
    NotificationType.out_of_stock: "low_stock_enabled",
    NotificationType.message_failed: "message_failed_enabled",
    NotificationType.daily_summary: "daily_summary_enabled",
}


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.notification_repo = NotificationRepository(db)

    async def _is_enabled_for_user(
        self, business_id: uuid.UUID, user_id: uuid.UUID, notif_type: NotificationType
    ) -> bool:
        field = _PREF_FIELD_BY_TYPE.get(notif_type)
        if not field:
            return True
        pref = await self.notification_repo.get_or_create_preference(business_id, user_id)
        return bool(getattr(pref, field, True))

    async def notify_business_users(
        self,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        type: NotificationType,
        title: str,
        message: str,
        data: dict | None = None,
    ) -> Notification | None:
        if not await self._is_enabled_for_user(business_id, user_id, type):
            await self.db.commit()
            return None

        notification = Notification(
            business_id=business_id,
            user_id=user_id,
            customer_id=None,
            type=type,
            channel=NotificationChannel.dashboard,
            title=title,
            message=message,
            data=data,
        )
        created = await self.notification_repo.create(notification)
        await self.db.commit()

        await manager.broadcast(
            str(business_id),
            event=f"notification.{type.value.lower()}",
            data={
                "id": str(created.id),
                "notification_type": type.value,
                "title": title,
                "message": message,
                "data": data,
            },
        )
        return created

    async def send_whatsapp_notification(
        self,
        business_id: uuid.UUID,
        customer_id: uuid.UUID,
        phone_number: str,
        notif_type: NotificationType,
        title: str,
        message: str,
        data: dict | None = None,
    ) -> Notification:
        notification = Notification(
            business_id=business_id,
            user_id=None,
            customer_id=customer_id,
            type=notif_type,
            channel=NotificationChannel.whatsapp,
            title=title,
            message=message,
            data=data,
        )
        created = await self.notification_repo.create(notification)
        try:
            from app.tasks.whatsapp_tasks import send_whatsapp_message_task

            send_whatsapp_message_task.delay(phone_number, message)
            await self.notification_repo.mark_sent(created)
        except Exception as exc:
            logger.warning(f"Failed to enqueue WhatsApp notification {created.id}: {exc}")
            await self.notification_repo.mark_failed(created, error=str(exc))

        await self.db.commit()
        return created

    async def list_notifications(
        self,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        page: int,
        page_size: int,
        notif_type: NotificationType | None = None,
        is_read: bool | None = None,
    ):
        return await self.notification_repo.list_for_user(
            business_id, user_id, page, page_size, notif_type=notif_type, is_read=is_read
        )

    async def get_unread_count(self, business_id: uuid.UUID, user_id: uuid.UUID) -> int:
        return await self.notification_repo.unread_count(business_id, user_id)

    async def get_preferences(
        self, business_id: uuid.UUID, user_id: uuid.UUID
    ) -> NotificationPreference:
        pref = await self.notification_repo.get_or_create_preference(business_id, user_id)
        await self.db.commit()
        return pref

    async def update_preferences(
        self, business_id: uuid.UUID, user_id: uuid.UUID, **fields
    ) -> NotificationPreference:
        pref = await self.notification_repo.get_or_create_preference(business_id, user_id)
        updated = await self.notification_repo.update_preference(pref, **fields)
        await self.db.commit()
        return updated

    async def mark_read(self, business_id: uuid.UUID, notification_id: uuid.UUID) -> Notification:
        notification = await self.notification_repo.get_by_id(business_id, notification_id)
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
                BusinessMembership.role.in_([RoleEnum.owner, RoleEnum.manager]),
            )
        )
        return [row[0] for row in result.all()]

    async def notify_owners_and_managers(
        self,
        business_id: uuid.UUID,
        type: NotificationType,
        title: str,
        message: str,
        data: dict | None = None,
    ) -> list[Notification]:
        recipient_ids = await self._get_owner_and_manager_ids(business_id)
        created = []
        for user_id in recipient_ids:
            notification = await self.notify_business_users(
                business_id, user_id, type, title, message, data=data
            )
            if notification is not None:
                created.append(notification)
        return created
