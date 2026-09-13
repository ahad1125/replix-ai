import uuid
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.faq import FAQ
from app.repositories.faq_repository import FAQRepository
from app.core.exceptions import AppError

class FAQService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.faq_repo = FAQRepository(db)
        
    async def create_faq(self, business_id: uuid.UUID, question: str, answer: str) -> FAQ:
        faq = FAQ(
            business_id=business_id,
            question=question,
            answer=answer
        )
        created = await self.faq_repo.create(faq)
        await self.db.commit()
        return created
    
    async def list_faqs(self, business_id: uuid.UUID) -> list[FAQ]:
        return await self.faq_repo.get_all_for_business(business_id)
    
    async def get_faq(self, business_id: uuid.UUID, faq_id: uuid.UUID) -> FAQ:
        faq = await self.faq_repo.get_by_id(business_id, faq_id)
        if faq is None:
            raise AppError(
                "FAQ not found",
                status_code=status.HTTP_404_NOT_FOUND
            )
        return faq
    
    async def update_faq(self, business_id: uuid.UUID, faq_id: uuid.UUID, question: str | None, answer: str | None ,is_active: bool | None,) ->  FAQ:
        faq = await self.get_faq(business_id, faq_id)
        if question is not None:
            faq.question = question
        if answer is not None:
            faq.answer = answer
        if is_active is not None:
            faq.is_active = is_active
        await self.db.commit()
        await self.db.refresh(faq)
        return faq
    
    async def delete_faq(self, business_id: uuid.UUID, faq_id: uuid.UUID) -> None:
        faq = await self.get_faq(business_id, faq_id)
        await self.faq_repo.delete(faq)
        await self.db.commit()