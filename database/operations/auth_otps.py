from datetime import datetime, timedelta, timezone

from database.db import engine, text


def invalidate_active_otps(*, email: str, purpose: str) -> None:
    query = text(
        """
        UPDATE auth_otps
        SET consumed_at = CURRENT_TIMESTAMP
        WHERE lower(email) = lower(:email)
          AND purpose = :purpose
          AND consumed_at IS NULL
          AND expires_at > CURRENT_TIMESTAMP
        """
    )
    with engine.begin() as conn:
        conn.execute(query, {"email": email, "purpose": purpose})


def create_otp(
    *,
    user_id: int | None,
    email: str,
    purpose: str,
    otp_hash: str,
    expires_at: datetime,
    max_attempts: int,
) -> int:
    query = text(
        """
        INSERT INTO auth_otps (
            user_id,
            email,
            purpose,
            otp_hash,
            expires_at,
            max_attempts,
            last_sent_at
        )
        VALUES (
            :user_id,
            :email,
            :purpose,
            :otp_hash,
            :expires_at,
            :max_attempts,
            CURRENT_TIMESTAMP
        )
        RETURNING otp_id
        """
    )
    with engine.begin() as conn:
        result = conn.execute(
            query,
            {
                "user_id": user_id,
                "email": email,
                "purpose": purpose,
                "otp_hash": otp_hash,
                "expires_at": expires_at,
                "max_attempts": max_attempts,
            },
        )
        return int(result.scalar_one())


def get_latest_active_otp(*, email: str, purpose: str):
    query = text(
        """
        SELECT
            otp_id,
            user_id,
            email,
            purpose,
            otp_hash,
            expires_at,
            consumed_at,
            attempt_count,
            max_attempts,
            last_sent_at,
            created_at
        FROM auth_otps
        WHERE lower(email) = lower(:email)
          AND purpose = :purpose
          AND consumed_at IS NULL
        ORDER BY created_at DESC
        LIMIT 1
        """
    )
    with engine.begin() as conn:
        result = conn.execute(query, {"email": email, "purpose": purpose})
        return result.mappings().first()


def increment_otp_attempts(*, otp_id: int) -> None:
    query = text(
        """
        UPDATE auth_otps
        SET attempt_count = attempt_count + 1
        WHERE otp_id = :otp_id
        """
    )
    with engine.begin() as conn:
        conn.execute(query, {"otp_id": otp_id})


def consume_otp(*, otp_id: int) -> None:
    query = text(
        """
        UPDATE auth_otps
        SET consumed_at = CURRENT_TIMESTAMP
        WHERE otp_id = :otp_id
          AND consumed_at IS NULL
        """
    )
    with engine.begin() as conn:
        conn.execute(query, {"otp_id": otp_id})


def get_latest_otp_created_at(*, email: str, purpose: str):
    query = text(
        """
        SELECT created_at
        FROM auth_otps
        WHERE lower(email) = lower(:email)
          AND purpose = :purpose
        ORDER BY created_at DESC
        LIMIT 1
        """
    )
    with engine.begin() as conn:
        result = conn.execute(query, {"email": email, "purpose": purpose})
        row = result.first()
        return row[0] if row else None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def otp_expiry(*, minutes: int) -> datetime:
    return utc_now() + timedelta(minutes=minutes)
