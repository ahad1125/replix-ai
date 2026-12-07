import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_business, get_current_user
from app.models.business import Business
from app.models.user import User
from app.models.conversation import ConversationStatus
from app.schemas.conversation import ConversationRead, MessageRead, StaffReplyRequest, ConversationUpdateRequest
from app.services.conversation_service import ConversationService

router = APIRouter()

@router.get("", response_model=dict)
async def list_conversations(
    status: ConversationStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = ConversationService(db)
    items, total = await service.conv_repo.list_for_business(business.id, status=status, page=page, page_size=page_size)
    
    return {
        "items": [ConversationRead.model_validate(c) for c in items],
        "total": total,
        "page": page,
        "page_size": page_size, 
    }
    
@router.get("/{id}", response_model=ConversationRead)
async def get_conversation(
    id: uuid.UUID,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = ConversationService(db)
    conv = await service.conv_repo.get_by_id(business.id, id)
    if not conv:
        from app.core.exceptions import AppError
        raise AppError("Conversation not found", status_code=status.HTTP_404_NOT_FOUND)
    return conv

@router.get("/{id}/messages", response_model=list[MessageRead])
async def get_messages(
    id: uuid.UUID,
    before: datetime | None = None,
    limit: int = Query(50, ge=1, le=100),
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = ConversationService(db)
    conv = await service.conv_repo.get_by_id(business.id, id)
    if not conv:
        from app.core.exceptions import AppError
        raise AppError('Conversations not found', status_code=status.HTTP_404_NOT_FOUND)
    messages = await service.conv_repo.list_messages(id, before_created_at=before, limit=limit)
    
    return [MessageRead.model_validate(c) for c in messages]

@router.post("/{id}/messages", response_model=MessageRead, status_code=status.HTTP_201_CREATED)
async def send_staff_reply(
    id: uuid.UUID,
    payload: StaffReplyRequest,
    business: Business = Depends(get_current_business),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ConversationService(db)
    msg = await service.send_staff_reply(business.id, id, payload.message, current_user.id)
    return MessageRead.model_validate(msg)

@router.patch("/{id}", response_model=ConversationRead)
async def update_conversation(
    id: uuid.UUID,
    payload: ConversationUpdateRequest,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = ConversationService(db)
    conv = await service.conv_repo.get_by_id(business.id, id)
    if not conv:
        from app.core.exceptions import AppError
        raise AppError("Conversation not found", status_code=status.HTTP_404_NOT_FOUND)
    if payload.bot_enabled is not None:
        conv.bot_enabled = payload.bot_enabled
    if payload.status is not None:
        conv.status = payload.status
    await db.commit()
    await db.refresh(conv)
    return conv

@router.patch("/{id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_conversation_read(
    id: uuid.UUID,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = ConversationService(db)
    await service.conv_repo.reset_unread(business.id, id)
    await db.commit()