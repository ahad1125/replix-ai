from fastapi import Depends, HTTPException, status ,Header
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from jose import JWTError
import uuid

from app.services.faq_service import FAQService

from app.db.session import AsyncSessionLocal
from app.core.security import decode_token
from app.repositories.user_repository import UserRepository
from app.repositories.business_repository import BusinessRepository
from app.repositories.membership_repository import MembershipRepository
from app.models.user import User
from app.models.business import Business
from app.models.business_membership import RoleEnum

import redis.asyncio as redis
from app.core.cache import CacheClient
from app.core.redis import get_redis

from app.core.logging import user_id_ctx
from app.core.logging import business_id_ctx
from app.core.idempotency import IdempotencyGuard

from app.services.product_service import ProductService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
        
async def get_current_user(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)) -> User:
    credentials_error = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Could not validate credentials")
    
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise credentials_error
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_error
        
    except JWTError:
        raise credentials_error
    
    user = await UserRepository(db).get_by_id(uuid.UUID(user_id))
    if user is None:
        raise credentials_error
    user_id_ctx.set(str(user.id))
    return user

async def get_current_business(
    x_business_id: str = Header(...,alias='X-Business-Id'),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Business:
    try:
        business_id = uuid.UUID(x_business_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Invalid business id')
    
    membership = await MembershipRepository(db).get_membership(current_user.id, business_id)
    
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='You do not have access to this business'
        )
    
    business = await BusinessRepository(db).get_by_id(business_id)
    
    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Business not found'
        )
    business_id_ctx.set(str(business.id))
    return business
            
async def get_cache_client(client: redis.Redis = Depends(get_redis)) -> CacheClient:
    return CacheClient(client)

async def get_product_service(
    db: AsyncSession = Depends(get_db),
    cache: CacheClient = Depends(get_cache_client),
) -> ProductService:
    return ProductService(db, cache)


async def get_idempotency_guard(cache: CacheClient = Depends(get_cache_client)) -> IdempotencyGuard:
    return IdempotencyGuard(cache)

async def get_faq_service(db: AsyncSession = Depends(get_db) ) -> FAQService:
    return FAQService(db)


def require_role(allowed_roles: list[RoleEnum]):
    async def dependency(
        business: Business = Depends(get_current_business),
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        membership = await MembershipRepository(db).get_membership(current_user.id, business.id)
        if membership is None or membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return current_user
    return dependency