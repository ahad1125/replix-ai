import uuid
from datetime import datetime, timezone
from fastapi import Response, status
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password, create_access_token , create_refresh_token, decode_token
from app.core.exceptions import AppError
from app.repositories.user_repository import UserRepository
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.models.user import User

from app.core.config import settings

UNIFIED_AUTH_ERROR = AppError(
    "Invalid email or password",
    status_code=status.HTTP_401_UNAUTHORIZED,
)

class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repo = UserRepository(db)
        self.rt_repo = RefreshTokenRepository(db)
        
    async def register(self, email: str, password: str, full_name: str) -> User:
        existing = await self.user_repo.get_by_email(email)
        if existing:
            raise AppError("Email already exists", status_code=status.HTTP_409_CONFLICT)
        hashed = await hash_password(password)
        user = await self.user_repo.create(email=email, hashed_password=hashed, full_name=full_name)
        
        await self.db.commit()
        return user
    
    async def authenticate(self, email: str, password: str, response: Response, user_agent: str | None = None, ip_address: str | None = None) -> str:
        user  =await self.user_repo.get_by_email(email)
        
        if not user or not await verify_password(password, user.hashed_password) or not user.is_active:
            raise UNIFIED_AUTH_ERROR
        
        access_token = create_access_token(subject=str(user.id))
        raw_refresh = create_refresh_token(subject=str(user.id))
        
        claims = decode_token(raw_refresh)
        expires_at = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)

        await self.rt_repo.create(
            user_id=user.id,
            raw_token=raw_refresh,
            jti=claims["jti"],
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )        
        await self.db.commit()
        
        # setting secure httponly cookie
        self._set_cookie(response, raw_refresh, expires_at)
        
        return access_token
    
    async def refresh_token(
        self, 
        raw_refresh_token: str,
        response: Response,
        user_agent: str | None = None,
        ip_address: str | None = None, 
    ) -> str:
        try:
            claims = decode_token(raw_refresh_token)
        except JWTError:
            raise AppError("Invalid refresh token", status_code=status.HTTP_401_UNAUTHORIZED)
        
        if claims.get("type") != "refresh":
            raise AppError("Invalid token type", status_code=status.HTTP_401_UNAUTHORIZED)
        
        jti = claims.get("jti")
        token_record = await self.rt_repo.get_by_jti(jti)
        
        if not token_record or token_record.is_expired:
            raise AppError("Refresh token expired or invalid", status_code=status.HTTP_401_UNAUTHORIZED)
        
        if token_record.is_revoked:
            await self.rt_repo.revoke_all_for_user(token_record.user_id)
            await self.db.commit()
            raise AppError("Security alert: token reuse detected.Please log in again", status_code=status.HTTP_401_UNAUTHORIZED)
        
        user = await self.user_repo.get_by_id(uuid.UUID(claims["sub"]))
        if not user or not user.is_active:
            raise UNIFIED_AUTH_ERROR
        
        # rotate: create fresh tokens
        
        new_access = create_access_token(subject=str(user.id))
        new_refresh = create_refresh_token(subject=str(user.id))
        new_claims = decode_token(new_refresh)
        new_expires_at = datetime.fromtimestamp(new_claims["exp"], tz= timezone.utc)

        await self.rt_repo.revoke(token_record, replaced_by=new_claims["jti"])        
        await self.rt_repo.create(
            user_id=user.id,
            raw_token=new_refresh,
            jti=new_claims["jti"],
            expires_at=new_expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        
        await self.db.commit()
        
        self._set_cookie(response, new_refresh, new_expires_at)
        
        return new_access
    
    async def logout(self, raw_refresh_token: str | None, response: Response) -> None:
        if raw_refresh_token:
            try:
                claims = decode_token(raw_refresh_token)
                token_record = await self.rt_repo.get_by_jti(claims.get("jti"))
                if token_record and not token_record.is_revoked:
                    await self.rt_repo.revoke(token_record)
                    await self.db.commit()
            except JWTError:
                pass
        
        self._clear_cookie(response)
        
    async def change_password(self, user_id: uuid.UUID, old_pass: str, new_pass: str, response: Response) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if not user or not await verify_password(old_pass, user.hashed_password):
            raise AppError("Current password incorrect", status_code=status.HTTP_400_BAD_REQUEST)
        
        user.hashed_password = await hash_password(new_pass)
        await self.rt_repo.revoke_all_for_user(user_id)
        await self.db.commit()
        self._clear_cookie(response)
        
            
    
    def _set_cookie(self, response: Response, token: str, expires_at: datetime) -> None:
        max_age = int((expires_at - datetime.now(timezone.utc)).total_seconds())
        
        is_prod = settings.environment == "production"
        
        
        response.set_cookie(
            key="refresh_token",
            value=token,
            httponly=True,
            secure=True,
            samesite="none" if is_prod else "lax",
            max_age=max_age,
            path="/api/v1/auth",
        )
        
    def _clear_cookie(self, response: Response) -> None:
        is_prod = settings.environment == "production"
        
        response.delete_cookie(
            key="refresh_token",
            path="/api/v1/auth",
            secure=True,
            samesite="none" if is_prod else "lax",
            )
        
        
    
