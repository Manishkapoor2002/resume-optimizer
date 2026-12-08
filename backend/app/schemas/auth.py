"""Pydantic schemas for authentication, sessions, and signed downloads."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    """User account registration request."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        """Require a non-blank display name after trimming surrounding whitespace."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Full name is required.")
        return cleaned


class LoginRequest(BaseModel):
    """User account login request."""

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    """Public user profile returned to authenticated callers."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AuthSessionResponse(BaseModel):
    """Session bootstrap payload after login, register, or /me check."""

    user: UserResponse
    csrf_token: str
    access_token: str | None = None
    expires_at: datetime


class SignedUrlResponse(BaseModel):
    """Short-lived signed download/preview URLs for an owned export."""

    pdf_preview_url: str
    pdf_download_url: str
    markdown_download_url: str
    docx_download_url: str | None = None
    expires_in_seconds: int


class ForgotPasswordRequest(BaseModel):
    """Request a password reset link by email."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    """Anti-enumeration confirmation response for forgot-password requests."""

    message: str


class ResetPasswordRequest(BaseModel):
    """Complete a password reset using a single-use reset token."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=10, max_length=128)


class ResetPasswordResponse(BaseModel):
    """Confirmation after password reset and session revocation."""

    message: str
