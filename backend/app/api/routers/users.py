"""User profile and preferences."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User, UserPreferences
from app.schemas.user import UserOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def get_profile(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
async def update_profile(
    payload: UserUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(user, key, value)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.get("/me/preferences")
async def get_preferences(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user.id)
    )
    prefs = result.scalar_one_or_none()
    if prefs is None:
        prefs = UserPreferences(user_id=user.id)
        db.add(prefs)
        await db.commit()
        await db.refresh(prefs)
    return {
        "theme": prefs.theme,
        "font_size": prefs.font_size,
        "reading_days": prefs.reading_days or [],
        "notifications_enabled": prefs.notifications_enabled,
        "email_reminders": prefs.email_reminders,
        "reminder_time": prefs.reminder_time,
        "pages_per_minute": prefs.pages_per_minute,
        "audio_speed": prefs.audio_speed,
    }


@router.patch("/me/preferences")
async def update_preferences(
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    allowed = {
        "theme",
        "font_size",
        "reading_days",
        "notifications_enabled",
        "email_reminders",
        "reminder_time",
        "pages_per_minute",
        "audio_speed",
    }
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user.id)
    )
    prefs = result.scalar_one_or_none()
    if prefs is None:
        prefs = UserPreferences(user_id=user.id)
        db.add(prefs)

    for key, value in payload.items():
        if key in allowed:
            setattr(prefs, key, value)
    await db.commit()
    await db.refresh(prefs)
    return {
        "theme": prefs.theme,
        "font_size": prefs.font_size,
        "reading_days": prefs.reading_days or [],
        "notifications_enabled": prefs.notifications_enabled,
        "email_reminders": prefs.email_reminders,
        "reminder_time": prefs.reminder_time,
        "pages_per_minute": prefs.pages_per_minute,
        "audio_speed": prefs.audio_speed,
    }
