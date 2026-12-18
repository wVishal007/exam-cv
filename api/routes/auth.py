from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field

from api.controllers.auth import (
    forgot_password,
    get_current_user_id,
    login_user,
    logout,
    refresh_access_token,
    register_user,
    resend_verification_otp,
    reset_password,
    verify_email,
)
from services.credits import get_account_credits

router = APIRouter()
security = HTTPBearer()


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=4, max_length=12)


class ResendOtpRequest(BaseModel):
    email: EmailStr


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=4, max_length=12)
    new_password: str = Field(min_length=1, max_length=256)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    return get_current_user_id(token=credentials.credentials)


@router.post("/auth/register", status_code=201)
def auth_register(data: RegisterRequest):
    return register_user(name=data.name, email=str(data.email), password=data.password)


# Backward-compatible alias used by existing frontend.
@router.post("/add/user", status_code=201)
def register_user_legacy(data: RegisterRequest):
    return register_user(name=data.name, email=str(data.email), password=data.password)


@router.post("/auth/verify-email")
def auth_verify_email(data: VerifyEmailRequest):
    return verify_email(email=str(data.email), otp=data.otp)


@router.post("/auth/resend-verification-otp")
def auth_resend_verification_otp(data: ResendOtpRequest):
    return resend_verification_otp(email=str(data.email))


@router.post("/auth/login")
def auth_login(data: LoginRequest):
    return login_user(email=str(data.email), password=data.password)


# Backward-compatible alias used by existing frontend.
@router.post("/login/user")
def login_user_legacy(data: LoginRequest):
    return login_user(email=str(data.email), password=data.password)


@router.post("/auth/refresh")
def auth_refresh(data: RefreshRequest):
    return refresh_access_token(refresh_token=data.refresh_token)


@router.post("/auth/logout")
def auth_logout(data: LogoutRequest):
    return logout(refresh_token=data.refresh_token)


@router.post("/auth/forgot-password")
def auth_forgot_password(data: ForgotPasswordRequest):
    return forgot_password(email=str(data.email))


@router.post("/auth/reset-password")
def auth_reset_password(data: ResetPasswordRequest):
    return reset_password(email=str(data.email), otp=data.otp, new_password=data.new_password)


def _profile_payload(user_id: int) -> dict:
    credits = get_account_credits(user_id)
    return {
        "user_id": user_id,
        "credit_entitlement": credits.credit_entitlement,
        "available_credits": credits.available_credits,
    }


@router.get("/auth/me")
def auth_me(user_id: int = Depends(get_current_user)):
    return _profile_payload(user_id)


# Backward-compatible alias used by existing frontend.
@router.get("/my/profile")
def profile(user_id: int = Depends(get_current_user)):
    return _profile_payload(user_id)
