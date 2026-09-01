import uuid
import enum
from datetime import datetime
from sqlalchemy import String, DateTime, ForeignKey, func, Enum, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class RoleEnum(str, enum.Enum):
    owner = "owner"
    manager = "manager"
    staff = "staff"
    
    
class BusinessMembership(Base):
    __tablename__='business_memberships'
    __table_args__=(UniqueConstraint("user_id","business_id",name="uq_user_business"),)
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id",ondelete="CASCADE"),index=True)
    role: Mapped[RoleEnum] = mapped_column(Enum(RoleEnum),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())