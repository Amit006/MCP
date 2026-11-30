from datetime import datetime, timedelta, timezone
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.auth.models import Token
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# In production replace with a real user store (DB)
_FAKE_USERS: dict[str, str] = {}  # username -> hashed_password


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


async def create_refresh_token(data: dict[str, Any], redis_client: aioredis.Redis) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    to_encode["exp"] = expire
    token = jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    ttl = settings.refresh_token_expire_days * 86400
    await redis_client.setex(f"refresh:{token}", ttl, data.get("sub", ""))
    return token


def register_user(username: str, password: str) -> None:
    _FAKE_USERS[username] = hash_password(password)


@router.post("/token", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    hashed = _FAKE_USERS.get(form_data.username)
    if not hashed or not verify_password(form_data.password, hashed):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect credentials")
    access = create_access_token({"sub": form_data.username})
    if not settings.redis_enabled:
        return Token(access_token=access, refresh_token="redis-disabled")
    redis_client = aioredis.from_url(settings.redis_url)
    refresh = await create_refresh_token({"sub": form_data.username}, redis_client)
    return Token(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=Token)
async def refresh(refresh_token: str):
    payload = decode_token(refresh_token)
    redis_client = aioredis.from_url(settings.redis_url)
    stored = await redis_client.get(f"refresh:{refresh_token}")
    if not stored:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")
    username = payload["sub"]
    access = create_access_token({"sub": username})
    new_refresh = await create_refresh_token({"sub": username}, redis_client)
    await redis_client.delete(f"refresh:{refresh_token}")
    return Token(access_token=access, refresh_token=new_refresh)


@router.post("/revoke")
async def revoke(refresh_token: str):
    redis_client = aioredis.from_url(settings.redis_url)
    await redis_client.delete(f"refresh:{refresh_token}")
    return {"detail": "Token revoked"}
