from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException
from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError

from config.settings import settings
from database.operations.auth import (
    create_user,
    get_user_by_email,
    get_user_by_id,
    mark_email_verified,
    update_user_password,
)
from database.operations.auth_otps import (
    consume_otp,
    create_otp,
    get_latest_active_otp,
    get_latest_otp_created_at,
    increment_otp_attempts,
    invalidate_active_otps,
    otp_expiry,
    utc_now,
)
from database.operations.auth_sessions import (
    create_auth_session,
    get_auth_session,
    revoke_all_user_sessions,
    revoke_auth_session,
    update_session_last_used,
)
from utils.email import EmailDeliveryError, send_otp_email
from utils.jwt import create_access_token, create_refresh_token
from utils.token_hash import hash_otp, hash_token, verify_otp_hash

logger = logging.getLogger(__name__)
password_hash = PasswordHash.recommended()

OTP_PURPOSE_EMAIL_VERIFY = "email_verify"
OTP_PURPOSE_PASSWORD_RESET = "password_reset"


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _validate_password(password: str) -> None:
    if len(password) < settings.PASSWORD_MIN_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Password must be at least {settings.PASSWORD_MIN_LENGTH} characters long.",
        )
    if len(password) > settings.PASSWORD_MAX_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Password must be at most {settings.PASSWORD_MAX_LENGTH} characters long.",
        )


def _issue_tokens(
    *,
    user_id: int,
    device_name: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict:
    access_token = create_access_token(user_id)
    refresh_token, refresh_expires_at = create_refresh_token(user_id)
    create_auth_session(
        user_id=user_id,
        token_hash=hash_token(refresh_token),
        device_name=device_name,
        ip_address=ip_address,
        user_agent=user_agent,
        expires_at=refresh_expires_at,
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


def _generate_otp() -> str:
    # Numeric OTP for email delivery; generated with the secrets module.
    return "".join(str(secrets.randbelow(10)) for _ in range(settings.OTP_LENGTH))


def _enforce_resend_cooldown(*, email: str, purpose: str) -> None:
    last_created_at = get_latest_otp_created_at(email=email, purpose=purpose)
    if last_created_at is None:
        return
    if last_created_at.tzinfo is None:
        last_created_at = last_created_at.replace(tzinfo=timezone.utc)
    elapsed = utc_now() - last_created_at
    cooldown = timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
    if elapsed < cooldown:
        remaining = int((cooldown - elapsed).total_seconds()) + 1
        raise HTTPException(
            status_code=429,
            detail=f"Please wait {remaining} seconds before requesting another code.",
        )


def _send_purpose_otp(*, user_id: int | None, email: str, purpose: str) -> None:
    _enforce_resend_cooldown(email=email, purpose=purpose)
    invalidate_active_otps(email=email, purpose=purpose)

    otp = _generate_otp()
    create_otp(
        user_id=user_id,
        email=email,
        purpose=purpose,
        otp_hash=hash_otp(email=email, purpose=purpose, otp=otp, secret=settings.OTP_HASH_SECRET),
        expires_at=otp_expiry(minutes=settings.OTP_TTL_MINUTES),
        max_attempts=settings.OTP_MAX_ATTEMPTS,
    )
    send_otp_email(to_email=email, purpose=purpose, otp=otp, expires_minutes=settings.OTP_TTL_MINUTES)


def _get_valid_otp_or_error(*, email: str, purpose: str, otp: str):
    record = get_latest_active_otp(email=email, purpose=purpose)
    invalid_error = HTTPException(status_code=400, detail="Invalid or expired OTP code.")

    if not record:
        raise invalid_error

    expires_at = record["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utc_now():
        raise invalid_error

    if int(record["attempt_count"]) >= int(record["max_attempts"]):
        raise HTTPException(status_code=429, detail="Too many invalid OTP attempts. Request a new code.")

    if not verify_otp_hash(
        email=email,
        purpose=purpose,
        otp=otp,
        secret=settings.OTP_HASH_SECRET,
        expected_hash=record["otp_hash"],
    ):
        increment_otp_attempts(otp_id=int(record["otp_id"]))
        raise invalid_error

    return record


def register_user(*, name: str, email: str, password: str) -> dict:
    normalized_email = _normalize_email(email)
    clean_name = name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Name is required.")
    _validate_password(password)

    existing = get_user_by_email(normalized_email)
    if existing and existing["email_verified"]:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    try:
        if existing:
            user_id = int(existing["user_id"])
            update_user_password(user_id=user_id, password_hash=password_hash.hash(password))
        else:
            created = create_user(
                name=clean_name,
                email=normalized_email,
                password=password_hash.hash(password),
                email_verified=False,
            )
            user_id = int(created["user_id"])
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc

    try:
        _send_purpose_otp(user_id=user_id, email=normalized_email, purpose=OTP_PURPOSE_EMAIL_VERIFY)
    except EmailDeliveryError as exc:
        logger.warning("OTP email delivery failed during registration")
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "message": "Registration successful. Please verify your email with the OTP code sent to you.",
        "success": True,
        "email_verification_required": True,
    }


def verify_email(*, email: str, otp: str) -> dict:
    normalized_email = _normalize_email(email)
    record = _get_valid_otp_or_error(email=normalized_email, purpose=OTP_PURPOSE_EMAIL_VERIFY, otp=otp.strip())

    user = get_user_by_email(normalized_email)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP code.")

    mark_email_verified(user_id=int(user["user_id"]))
    consume_otp(otp_id=int(record["otp_id"]))
    invalidate_active_otps(email=normalized_email, purpose=OTP_PURPOSE_EMAIL_VERIFY)

    return {"message": "Email verified successfully. You can now log in.", "success": True}


def resend_verification_otp(*, email: str) -> dict:
    normalized_email = _normalize_email(email)
    user = get_user_by_email(normalized_email)
    generic = {
        "message": "If an unverified account exists for this email, a new verification code has been sent.",
        "success": True,
    }

    if not user or user["email_verified"]:
        return generic

    try:
        _send_purpose_otp(user_id=int(user["user_id"]), email=normalized_email, purpose=OTP_PURPOSE_EMAIL_VERIFY)
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return generic


def login_user(
    *,
    email: str,
    password: str,
    device_name: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict:
    normalized_email = _normalize_email(email)
    user = get_user_by_email(normalized_email)
    invalid_credentials = HTTPException(status_code=401, detail="Invalid email or password.")

    if not user or not user["password"]:
        raise invalid_credentials

    if not password_hash.verify(password, user["password"]):
        raise invalid_credentials

    if not user["email_verified"]:
        raise HTTPException(
            status_code=403,
            detail="Email is not verified. Please verify your email before logging in.",
        )

    tokens = _issue_tokens(
        user_id=int(user["user_id"]),
        device_name=device_name,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return {"message": "Login successful.", "success": True, **tokens}


def refresh_access_token(*, refresh_token: str) -> dict:
    token_hash_value = hash_token(refresh_token)
    session = get_auth_session(token_hash_value)
    invalid_refresh = HTTPException(status_code=401, detail="Invalid or expired refresh token.")

    if not session:
        raise invalid_refresh
    if session["revoked_at"] is not None:
        raise invalid_refresh

    expires_at = session["expires_at"]
    if expires_at is None:
        raise invalid_refresh
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utc_now():
        raise invalid_refresh

    try:
        payload = jwt.decode(refresh_token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise invalid_refresh from exc
    except jwt.InvalidTokenError as exc:
        raise invalid_refresh from exc

    if payload.get("type") != "refresh" or payload.get("sub") is None:
        raise invalid_refresh

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise invalid_refresh from exc

    if user_id != int(session["user_id"]):
        raise invalid_refresh

    user = get_user_by_id(user_id)
    if not user:
        raise invalid_refresh

    update_session_last_used(int(session["session_id"]))
    # Rotate refresh token: revoke current session and issue a new pair.
    revoke_auth_session(int(session["session_id"]))
    tokens = _issue_tokens(user_id=user_id)
    return {"message": "Token refreshed.", "success": True, **tokens}


def logout(*, refresh_token: str) -> dict:
    session = get_auth_session(hash_token(refresh_token))
    if session:
        revoke_auth_session(int(session["session_id"]))
    return {"message": "Logged out.", "success": True}


def forgot_password(*, email: str) -> dict:
    normalized_email = _normalize_email(email)
    generic = {
        "message": "If an account exists for this email, a password reset code has been sent.",
        "success": True,
    }

    user = get_user_by_email(normalized_email)
    if not user or not user["email_verified"]:
        return generic

    try:
        _send_purpose_otp(
            user_id=int(user["user_id"]),
            email=normalized_email,
            purpose=OTP_PURPOSE_PASSWORD_RESET,
        )
    except EmailDeliveryError:
        # Keep response generic to avoid account enumeration and email-provider probing.
        logger.warning("Password reset OTP email delivery failed")
        return generic

    return generic


def reset_password(*, email: str, otp: str, new_password: str) -> dict:
    normalized_email = _normalize_email(email)
    _validate_password(new_password)
    invalid_error = HTTPException(status_code=400, detail="Invalid or expired OTP code.")

    record = _get_valid_otp_or_error(email=normalized_email, purpose=OTP_PURPOSE_PASSWORD_RESET, otp=otp.strip())
    user = get_user_by_email(normalized_email)
    if not user:
        raise invalid_error

    update_user_password(user_id=int(user["user_id"]), password_hash=password_hash.hash(new_password))
    consume_otp(otp_id=int(record["otp_id"]))
    invalidate_active_otps(email=normalized_email, purpose=OTP_PURPOSE_PASSWORD_RESET)
    # Revoke existing sessions so a stolen refresh token can't survive password reset.
    revoke_all_user_sessions(int(user["user_id"]))

    return {"message": "Password reset successful. Please log in with your new password.", "success": True}


def get_current_user_payload(*, token: str) -> dict:
    credentials_error = HTTPException(status_code=401, detail="Invalid or expired access token.")
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=401, detail="Access token expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise credentials_error from exc

    if payload.get("type") != "access" or payload.get("sub") is None:
        raise credentials_error

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise credentials_error from exc

    user = get_user_by_id(user_id)
    if not user:
        raise credentials_error
    return {"user_id": user_id, "email": user["email"], "email_verified": bool(user["email_verified"])}


def get_current_user_id(*, token: str) -> int:
    return int(get_current_user_payload(token=token)["user_id"])
