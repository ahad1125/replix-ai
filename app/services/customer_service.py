import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.customer_repository import CustomerRepository
from app.core.exceptions import AppError
from app.core.phone import normalize_phone
from fastapi import status

class CustomerService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.customer_repo = CustomerRepository(db)
        
    async def create_customer(self, business_id: uuid.UUID, phone_number: str, **data):
        phone_number = normalize_phone(phone_number)
        existing = await self.customer_repo.get_by_phone(business_id,phone_number)
        if existing:
            raise AppError('Customer with this phone number already exists', status_code=status.HTTP_409_CONFLICT)
        
        customer = await self.customer_repo.create(business_id, phone_number, **data)
        await self.db.commit()
        return customer
    
    async def get_or_create_by_phone(self, business_id: uuid.UUID, phone_number: str, name: str | None = None):
        """
        Used by WhatsApp webhook processing (Phase 8) to auto-create/find a customer
        from an incoming message, without failing if they already exist.
        """
        phone_number = normalize_phone(phone_number)
        customer = await self.customer_repo.get_by_phone(business_id, phone_number)
        if customer:
            return customer
        
        customer = await self.customer_repo.create(business_id, phone_number, name=name)
        await self.db.commit()
        return customer
    
    async def get_customer(self, business_id: uuid.UUID, customer_id: uuid.UUID):
        customer = await self.customer_repo.get_by_id(business_id, customer_id)
        if customer is None:
            raise AppError('Customer not found', status_code=status.HTTP_404_NOT_FOUND)
        stats = await self.customer_repo.get_order_stats(business_id, customer_id)
        customer.total_orders = stats["total_orders"]
        customer.total_spent = stats["total_spent"]
        customer.last_order_date = stats["last_order_date"]
        return customer
    
    async def list_customers(self, business_id: uuid.UUID, page: int, page_size: int ):
        return await self.customer_repo.list_for_business(business_id, page, page_size)
    
    async def update_customer(self, business_id: uuid.UUID, customer_id: uuid.UUID, **data):
        customer = await self.get_customer(business_id, customer_id)
        updated = await self.customer_repo.update(customer, **data)
        await self.db.commit()
        return updated