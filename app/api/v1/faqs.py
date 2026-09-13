# app/api/v1/faqs.py
import uuid
from fastapi import APIRouter, Depends, status
from app.api.deps import get_current_business, get_faq_service
from app.models.business import Business
from app.schemas.faq import FAQCreate, FAQUpdate, FAQResponse
from app.services.faq_service import FAQService

router = APIRouter()


@router.post('', response_model=FAQResponse, status_code=status.HTTP_201_CREATED)
async def create_faq(
    payload: FAQCreate,
    business: Business = Depends(get_current_business),
    service: FAQService = Depends(get_faq_service)
):
    faq = await service.create_faq(
        business_id=business.id,
        question=payload.question,
        answer=payload.answer,
    )
    return faq


@router.get('')
async def list_faqs(
    business: Business = Depends(get_current_business),
    service: FAQService = Depends(get_faq_service)
):
    faqs = await service.list_faqs(business.id)
    return [FAQResponse.model_validate(f) for f in faqs]


@router.get('/{faq_id}', response_model=FAQResponse)
async def get_faq(
    faq_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    service: FAQService = Depends(get_faq_service)
):
    return await service.get_faq(business.id, faq_id)


@router.patch('/{faq_id}', response_model=FAQResponse)
async def update_faq(
    faq_id: uuid.UUID,
    payload: FAQUpdate,
    business: Business = Depends(get_current_business),
    service: FAQService = Depends(get_faq_service)
):
    data = payload.model_dump(exclude_unset=True)
    return await service.update_faq(
        business_id=business.id,
        faq_id=faq_id,
        question=data.get('question'),
        answer=data.get('answer'),
        is_active=data.get('is_active'),
    )


@router.delete('/{faq_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_faq(
    faq_id: uuid.UUID,
    business: Business = Depends(get_current_business),
    service: FAQService = Depends(get_faq_service)
):
    await service.delete_faq(business.id, faq_id)