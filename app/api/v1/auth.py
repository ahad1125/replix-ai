from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db
from app.schemas.user import UserCreate, UserRead
from app.schemas.auth import LoginRequest, TokenResponse, RefreshRequest
from app.services.auth_service import AuthService

from app.core.rate_limiter import rate_limit

MAX_REQUEST = 20
WINDOW_SECONDS = 60


router = APIRouter()

@router.post('/register', response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(payload: UserCreate, db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    user = await service.register(email=payload.email, password=payload.password, full_name=payload.full_name)
    return user

@router.post('/login', response_model=TokenResponse, dependencies=[Depends(rate_limit(max_requests=MAX_REQUEST, window_seconds=WINDOW_SECONDS, key_prefix="login"))])
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    access_token, refresh_token = await service.authenticate(payload.email, payload.password)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)

@router.post('/refresh', response_model=TokenResponse)
async def refresh(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    access_token, refresh_token = await service.refresh(payload.refresh_token)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)