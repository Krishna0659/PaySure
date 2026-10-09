import uuid
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator
from app.models.user import UserRole
from typing import Literal
from pydantic import ConfigDict


# ─── Base ───────────────────────────────────────────────────
class UserBase(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=20)
    role: UserRole = UserRole.freelancer
    is_onboarded: bool = False


# ─── Create (Registration) ──────────────────────────────────
class UserCreate(UserBase):
    role: Literal[UserRole.client, UserRole.freelancer] = UserRole.freelancer
    # Legacy service API; Clerk HTTP authentication never uses this password.
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def bcrypt_byte_limit(cls, value):
        if len(value.encode("utf-8")) > 72 or "\x00" in value:
            raise ValueError(
                "Password must be at most 72 UTF-8 bytes and contain no NUL"
            )
        return value


# Profile writes cannot set identity, roles, activation or onboarding flags.
class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("full_name")
    @classmethod
    def name_not_null(cls, value):
        if value is None or not value.strip():
            raise ValueError("full_name must not be null or blank")
        return value


class OnboardingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=255, pattern=r"\S")
    phone: str | None = Field(default=None, max_length=20)
    role: Literal[UserRole.client, UserRole.freelancer]


class AdminUserUpdate(UserUpdate):
    # Role elevation is intentionally absent; bootstrap is a local audited command.
    is_active: bool | None = None

    @field_validator("is_active")
    @classmethod
    def active_not_null(cls, value):
        if value is None:
            raise ValueError("is_active must not be null")
        return value


# ─── Response (what API returns) ────────────────────────────
class UserResponse(UserBase):
    id: uuid.UUID
    clerk_id: str | None = None
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ─── Short version for nesting inside other responses ───────
class UserShort(BaseModel):
    id: uuid.UUID
    full_name: str
    email: EmailStr
    role: UserRole

    model_config = {"from_attributes": True}
