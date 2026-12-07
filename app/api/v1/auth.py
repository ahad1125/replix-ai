from fastapi import APIRouter, Depends, status, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.user import UserCreate, UserRead
from app.schemas.auth import LoginRequest, TokenResponse, ChangePasswordRequest, ProfileUpdateRequest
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
async def login(payload: LoginRequest, request: Request, response: Response , db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    access_token = await service.authenticate(
        email=payload.email,
        password=payload.password,
        response=response,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return TokenResponse(access_token=access_token)

@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        from app.core.exceptions import AppError
        raise AppError("Missing refresh token cookie", status_code= status.HTTP_401_UNAUTHORIZED)
    
    service = AuthService(db)
    access_token = await service.refresh_token(
        raw_refresh_token=refresh_token,
        response=response,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return TokenResponse(access_token=access_token)

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    refresh_token = request.cookies.get("refresh_token")
    service = AuthService(db)
    await service.logout(refresh_token, response)
    
@router.get("/me", response_model=UserRead)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user
    
@router.patch("/me", response_model=UserRead)
async def update_profile(payload: ProfileUpdateRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    current_user.full_name = payload.full_name
    await db.commit()
    await db.refresh(current_user)
    return current_user

@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(payload: ChangePasswordRequest, response: Response, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    await service.change_password(current_user.id, payload.current_password, payload.new_password, response)
    