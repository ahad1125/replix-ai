import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_business, get_current_user, get_db
from app.models.business import Business
from app.models.notifications import NotificationType
from app.models.user import User
from app.schemas.notification import (
    NotificationPreferenceRead,
    NotificationPreferenceUpdate,
    NotificationRead,
)
from app.services.notification_service import NotificationService

router = APIRouter()


@router.get("")
async def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    type: NotificationType | None = Query(default=None),
    is_read: bool | None = Query(default=None),
    business: Business = Depends(get_current_business),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = NotificationService(db)
    items, total = await service.list_notifications(
        business.id, current_user.id, page, page_size, notif_type=type, is_read=is_read
    )
    return {
        "items": [NotificationRead.model_validate(p) for p in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/unread-count")
async def get_unread_count(
    business: Business = Depends(get_current_business),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    count = await NotificationService(db).get_unread_count(business.id, current_user.id)
    return {"unread_count": count}


@router.get("/preferences", response_model=NotificationPreferenceRead)
async def get_notification_preferences(
    business: Business = Depends(get_current_business),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await NotificationService(db).get_preferences(business.id, current_user.id)


@router.patch("/preferences", response_model=NotificationPreferenceRead)
async def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    business: Business = Depends(get_current_business),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await NotificationService(db).update_preferences(
        business.id, current_user.id, **payload.model_dump(exclude_unset=True)
    )


@router.patch("/{notification_id}/read", response_model=NotificationRead)
async def mark_notification_read(
    notification_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = NotificationService(db)
    return await service.mark_read(business.id, notification_id)


@router.patch("/read-all")
async def mark_all_notifications_read(
    business: Business = Depends(get_current_business),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = NotificationService(db)
    count = await service.mark_all_read(business.id, current_user.id)
    return {"marked_read": count}
