"""Authentication: register, login, profile, password reset."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.models.user import PasswordResetToken, User, UserPreferences
from app.schemas.user import (
    PasswordResetConfirm,
    PasswordResetRequest,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        preferred_language=payload.preferred_language,
        daily_reading_goal=payload.daily_reading_goal,
        preferred_reading_duration=payload.daily_reading_goal,
    )
    db.add(user)
    await db.flush()
    db.add(UserPreferences(user_id=user.id))
    await db.commit()
    await db.refresh(user)

    logger.info("Registered user %s", user.email)
    token = create_access_token(str(user.id), {"email": user.email})
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="This account is disabled"
        )

    token = create_access_token(str(user.id), {"email": user.email})
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/password/forgot", status_code=status.HTTP_200_OK)
async def forgot_password(payload: PasswordResetRequest, db: AsyncSession = Depends(get_db)):
    """Always returns 200 so the endpoint cannot be used to enumerate accounts."""
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if user is None:
        return {"message": "If that email is registered, a reset link has been sent."}

    token = secrets.token_urlsafe(32)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token=token,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    await db.commit()

    # No SMTP configured in this environment: surface the link in dev only.
    if settings.debug:
        logger.warning("Password reset token for %s: %s", user.email, token)
        return {
            "message": "Reset link generated.",
            "dev_reset_token": token,
            "dev_reset_url": f"/reset-password?token={token}",
        }
    return {"message": "If that email is registered, a reset link has been sent."}


@router.post("/password/reset", status_code=status.HTTP_200_OK)
async def reset_password(payload: PasswordResetConfirm, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token == payload.token,
            PasswordResetToken.used.is_(False),
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=400, detail="This reset link is invalid")

    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This reset link has expired")

    user = await db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Account no longer exists")

    user.hashed_password = hash_password(payload.password)
    row.used = True
    await db.commit()

    logger.info("Password reset completed for %s", user.email)
    return {"message": "Password updated. You can now sign in."}
