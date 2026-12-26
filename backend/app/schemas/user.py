"""Auth and profile schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    preferred_language: str = "en-IN"
    daily_reading_goal: int = Field(default=20, ge=1, le=480)

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be empty")
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    preferred_language: Optional[str] = None
    daily_reading_goal: Optional[int] = Field(default=None, ge=1, le=480)
    preferred_reading_duration: Optional[int] = Field(default=None, ge=1, le=480)
    profile_picture: Optional[str] = None
    reading_interests: Optional[List[str]] = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    preferred_language: str
    daily_reading_goal: int
    preferred_reading_duration: int
    reading_interests: List[str] = []
    profile_picture: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=128)
