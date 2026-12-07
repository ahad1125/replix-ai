import uuid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.audit_log import AuditLog

class AuditService:
    def __init__(self, db: AsyncSession):
        self.db = db
        
    async def log(
        self,
        business_id: uuid.UUID,
        user_id: uuid.UUID | None,
        action: str,
        resource_type: str,
        resource_id: str | uuid.UUID,
        metadata: dict | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        
        entry = AuditLog(
            business_id=business_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            metadata_=metadata,
            ip_address=ip_address,
        )
        self.db.add(entry)
        await self.db.flush()
        return entry
    
    async def list_logs(
        self,
        business_id:  uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        resource_type: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        filters = [AuditLog.business_id == business_id]
        if resource_type:
            filters.append(AuditLog.resource_type == resource_type)
            
        total = (
            await self.db.execute(select(func.count()).select_from(AuditLog).where(*filters))
        ).scalar_one()
        
        rows = (
            await self.db.execute(
                select(AuditLog).where(*filters).order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
            )
        ).scalars().all()
        
        return list(rows), int(total)
    
    
        