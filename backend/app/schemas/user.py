from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field

AutomationMode = Literal["approval", "automatic", "hybrid"]


class AutomationPreferences(BaseModel):
    mode: AutomationMode = "approval"
    auto_schedule_known_contacts: bool = False
    auto_schedule_internal_only: bool = True
    require_approval_for_external_invites: bool = True
    require_approval_for_cancellations: bool = True
    require_approval_for_reschedules: bool = True
    default_duration_minutes: int = Field(default=30, ge=10, le=480)
    default_platform: str = "Google Meet"
    working_hours_start: int = Field(default=9, ge=0, le=23)
    working_hours_end: int = Field(default=19, ge=1, le=24)
    buffer_minutes: int = Field(default=0, ge=0, le=60)
    trusted_domains: list[str] = Field(default_factory=list)
    notify_on_conflict: bool = True
    notify_on_detection: bool = True


class UserRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    timezone: str = "Asia/Kolkata"


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    timezone: Optional[str] = None
    automation: Optional[AutomationPreferences] = None


class UserResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    timezone: str = "Asia/Kolkata"
    automation: AutomationPreferences = Field(default_factory=AutomationPreferences)
    google_connected: bool = False
    created_at: datetime
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
