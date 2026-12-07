import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from jose import JWTError, jwt
from app.core.config import settings
import bcrypt
from starlette.concurrency import run_in_threadpool

# pwd_context= CryptContext(schemes=['bcrypt'], deprecated='auto')


def _hash_password_sync(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def _verify_password_sync(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))

async def hash_password(password: str) -> str:
    return await run_in_threadpool(_hash_password_sync, password)

async def verify_password(plain_password: str, hashed_password: str) -> bool:
    return await run_in_threadpool(_verify_password_sync, plain_password, hashed_password)
    
    
def create_access_token(subject: str, extra_claims: dict[str,Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        'sub': subject,
        'exp': expire,
        'iat': now,
        'jti': str(uuid.uuid4()),
        'type': 'access',
        }
    
    if extra_claims:
        payload.update(extra_claims)
        
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)

def create_refresh_token(subject: str) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        'sub': subject,
        "exp": expire,
        'iat': now,
        'jti': str(uuid.uuid4()),
        "type": "refresh"
        }
    
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)

def decode_token(token: str) -> dict[str,Any]:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        raise