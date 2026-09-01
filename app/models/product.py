import uuid
from datetime import datetime
from sqlalchemy import String, Integer, Numeric, Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class Product(Base):
    __tablename__='products'
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('businesses.id',ondelete='CASCADE'),index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('product_categories.id',ondelete='SET NULL'),index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255),nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(String(1000),nullable=True)
    price: Mapped[float] = mapped_column(Numeric(10,2), nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    inventory: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())