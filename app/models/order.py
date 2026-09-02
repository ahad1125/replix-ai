import uuid
import enum
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime, ForeignKey, Enum, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

class OrderStatus(str, enum.Enum):
    new = 'NEW'
    confirmed = 'CONFIRMED'
    preparing = 'PREPARING'
    ready = 'READY'
    out_for_delivery = 'OUT_FOR_DELIVERY'
    delivered = 'DELIVERED'
    cancelled = 'CANCELLED'
    
class PaymentStatus(str, enum.Enum):
    pending = 'PENDING'
    paid = 'PAID'
    failed = 'FAILED'
    
class Order(Base):
    __tablename__='orders'
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('businesses.id',ondelete='CASCADE',),index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('customers.id',ondelete='RESTRICT',),index=True)
    
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    tax: Mapped[float] = mapped_column(Numeric(10,2), default=0)
    delivery_fee: Mapped[float] = mapped_column(Numeric(10, 2),default=0)
    discount: Mapped[float] = mapped_column(Numeric(10, 2),default=0)
    total: Mapped[float] = mapped_column(Numeric(10, 2),nullable=False)
    
    status: Mapped[OrderStatus] = mapped_column(Enum(OrderStatus), default=OrderStatus.new, index= True)
    payment_status: Mapped[PaymentStatus] = mapped_column(Enum(PaymentStatus), default=PaymentStatus.pending)
    
    delivery_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now()) 
    
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    