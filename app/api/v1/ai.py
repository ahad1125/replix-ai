from fastapi import APIRouter, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_business
from app.models.business import Business
from app.schemas.ai import ChatResponse, ChatRequest
from app.services.ai_service import AIService
from app.core.rate_limiter import rate_limit, daily_usage_limit

router = APIRouter()


@router.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[
        Depends(rate_limit(max_requests=30, window_seconds=60, key_prefix="ai_chat")),
        Depends(daily_usage_limit(max_requests=30, key_prefix="ai_chat_daily")),
    ],
)
async def ai_chat(
    payload: ChatRequest,
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    service = AIService(db)
    return await service.handle_message(business.id, payload.phone_number, payload.message)             