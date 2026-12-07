from pydantic import BaseModel, ConfigDict, Field
import uuid
from datetime import datetime

class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    
    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str
    metadata: dict | None = Field(default=None, validation_alias="metadata_")
    ip_address: str | None
    created_at: datetime