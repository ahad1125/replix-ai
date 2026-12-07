from fastapi import APIRouter, Depends, Query

from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_business, get_db, require_role
from app.models.business import Business
from app.models.business_membership import RoleEnum
from app.models.user import User
from app.services.audit_service import AuditService
from app.schemas.audit_logs import AuditLogRead

router = APIRouter()

@router.get("")
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    resource_type: str | None = Query(default=None),
    business: Business = Depends(get_current_business),
    _: User = Depends(require_role([RoleEnum.owner])),
    db: AsyncSession = Depends(get_db),
):
    items, total = await AuditService(db).list_logs(business.id, page, page_size, resource_type)
    
    return {
        "items": [AuditLogRead.model_validate(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }