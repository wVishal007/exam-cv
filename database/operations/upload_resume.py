from sqlalchemy.engine import Connection

from database.db import engine, text


def insert_resume(
    conn: Connection,
    *,
    user_id: int,
    raw_text: str,
    file_name: str,
) -> int:
    """Insert a resume row on an existing connection and return its id."""
    query = text("""
        INSERT INTO resumes (user_id, raw_text, file_name)
        VALUES (:user_id, :raw_text, :file_name)
        RETURNING resume_id
    """)
    result = conn.execute(
        query,
        {"user_id": user_id, "raw_text": raw_text, "file_name": file_name},
    )
    return int(result.scalar_one())


def upload_resume(user_id: int, raw_text: str, file_name: str) -> int:
    """Insert a standalone resume row (kept for callers outside the flow)."""
    with engine.begin() as conn:
        return insert_resume(
            conn,
            user_id=user_id,
            raw_text=raw_text,
            file_name=file_name,
        )
