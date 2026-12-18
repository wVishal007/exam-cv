from database.db import engine, text


def get_user_by_email(email: str):
    query = text(
        """
        SELECT user_id, name, email, password, email_verified
        FROM users
        WHERE lower(email) = lower(:email)
        """
    )
    with engine.begin() as conn:
        result = conn.execute(query, {"email": email})
        return result.mappings().first()


def get_user_by_id(user_id: int):
    query = text(
        """
        SELECT user_id, name, email, email_verified
        FROM users
        WHERE user_id = :user_id
        """
    )
    with engine.begin() as conn:
        result = conn.execute(query, {"user_id": user_id})
        return result.mappings().first()


def create_user(name: str, email: str, password: str, *, email_verified: bool = False):
    query = text(
        """
        INSERT INTO users (name, email, password, email_verified, email_verified_at)
        VALUES (
            :name,
            :email,
            :password,
            :email_verified,
            CASE WHEN :email_verified THEN CURRENT_TIMESTAMP ELSE NULL END
        )
        RETURNING user_id, name, email, email_verified
        """
    )
    with engine.begin() as conn:
        result = conn.execute(
            query,
            {
                "name": name,
                "email": email,
                "password": password,
                "email_verified": email_verified,
            },
        )
        return result.mappings().one()


def mark_email_verified(*, user_id: int) -> None:
    query = text(
        """
        UPDATE users
        SET email_verified = TRUE,
            email_verified_at = COALESCE(email_verified_at, CURRENT_TIMESTAMP)
        WHERE user_id = :user_id
        """
    )
    with engine.begin() as conn:
        conn.execute(query, {"user_id": user_id})


def update_user_password(*, user_id: int, password_hash: str) -> None:
    query = text(
        """
        UPDATE users
        SET password = :password_hash
        WHERE user_id = :user_id
        """
    )
    with engine.begin() as conn:
        conn.execute(query, {"user_id": user_id, "password_hash": password_hash})
