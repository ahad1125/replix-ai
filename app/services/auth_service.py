from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token, decode_token
from app.repositories.user_repository import UserRepository
from app.core.exceptions import AppError

from jose import JWTError
import uuid
from fastapi import status

class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repo = UserRepository(db)
        
    async def register(self, email: str ,password: str, full_name: str):
        existing=await self.user_repo.get_by_email(email)
        if existing:
            raise AppError('Email already registered', status_code=status.HTTP_409_CONFLICT)
        
        user = await self.user_repo.create(
            email=email,
            hashed_password=hash_password(password),
            full_name=full_name,
        )
        await self.db.commit()
        return user
    
    async def authenticate(self, email: str, password: str):
        user = await self.user_repo.get_by_email(email)
        if not user or not verify_password(password, user.hashed_password):
            raise AppError('Invalid email or password', status_code=status.HTTP_401_UNAUTHORIZED)
        if not user.is_active:
            raise AppError("Account is inactive", status_code=status.HTTP_403_FORBIDDEN)
        
        access_token = create_access_token(subject=str(user.id))
        refresh_token = create_refresh_token(subject=str(user.id))
        return access_token, refresh_token
    
    async def refresh(self, refresh_token: str):
        try:
            payload = decode_token(refresh_token)
        except JWTError:
            raise AppError('Invalid refresh type', status_code=status.HTTP_401_UNAUTHORIZED)
        
        if payload.get('type') != 'refresh':
            raise AppError('Invalid token type', status_code=status.HTTP_401_UNAUTHORIZED)
        
        user_id = payload.get('sub')
        user = await self.user_repo.get_by_id(uuid.UUID(user_id))
        if user is None or not user.is_active:
            raise AppError("User not found or inactive", status_code=status.HTTP_401_UNAUTHORIZED)
        
        new_access_token = create_access_token(subject=str(user.id))
        new_refresh_token = create_refresh_token(subject=str(user.id))
        return new_access_token,new_refresh_token