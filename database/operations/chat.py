"""Chat persistence. Every read and delete is scoped by user_id."""

import json

from database.db import engine, text


class ChatSessionNotFoundError(LookupError):
    """Raised when a session does not exist or does not belong to the user."""


def session_belongs_to(session_id: int, user_id: int) -> bool:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT 1 FROM chat_sessions WHERE session_id = :s AND user_id = :u"),
            {"s": session_id, "u": user_id},
        ).first() is not None


def count_recent_user_messages(user_id: int) -> int:
    with engine.connect() as conn:
        return conn.execute(
            text("""
                SELECT COUNT(*) FROM chat_messages m
                JOIN chat_sessions s ON s.session_id = m.session_id
                WHERE s.user_id = :u AND m.role = 'user'
                  AND m.created_at > CURRENT_TIMESTAMP - INTERVAL '1 hour'
            """),
            {"u": user_id},
        ).scalar_one()


def get_messages(session_id: int, user_id: int, limit: int = 100) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT m.message_id, m.role, m.content, m.verdict, m.sources, m.created_at
                FROM chat_messages m
                JOIN chat_sessions s ON s.session_id = m.session_id
                WHERE s.session_id = :s AND s.user_id = :u
                ORDER BY m.message_id DESC
                LIMIT :n
            """),
            {"s": session_id, "u": user_id, "n": limit},
        ).mappings().all()
    return [dict(row) for row in reversed(rows)]


def list_sessions(user_id: int) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT session_id, title, created_at, updated_at
                FROM chat_sessions WHERE user_id = :u
                ORDER BY updated_at DESC LIMIT 100
            """),
            {"u": user_id},
        ).mappings().all()
    return [dict(row) for row in rows]


def delete_session(session_id: int, user_id: int) -> bool:
    with engine.begin() as conn:
        return conn.execute(
            text("DELETE FROM chat_sessions WHERE session_id = :s AND user_id = :u"),
            {"s": session_id, "u": user_id},
        ).rowcount > 0


def save_exchange(
    *,
    user_id: int,
    session_id: int | None,
    message: str,
    answer: str,
    verdict: str,
    sources: list[dict],
) -> int:
    """Store both turns atomically, creating the session on the first message."""
    with engine.begin() as conn:
        if session_id is None:
            session_id = conn.execute(
                text("""
                    INSERT INTO chat_sessions (user_id, title)
                    VALUES (:u, :t) RETURNING session_id
                """),
                {"u": user_id, "t": message[:60]},
            ).scalar_one()
        else:
            # Lock and verify ownership inside the write transaction so a
            # deleted or foreign session cannot receive messages after the
            # route's initial check.
            owned = conn.execute(
                text("""
                    SELECT 1 FROM chat_sessions
                    WHERE session_id = :s AND user_id = :u
                    FOR UPDATE
                """),
                {"s": session_id, "u": user_id},
            ).first()
            if owned is None:
                raise ChatSessionNotFoundError("Chat session not found.")
            conn.execute(
                text("""
                    UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP
                    WHERE session_id = :s AND user_id = :u
                """),
                {"s": session_id, "u": user_id},
            )
        insert = text("""
            INSERT INTO chat_messages (session_id, role, content, verdict, sources)
            VALUES (:s, :r, :c, :v, CAST(:src AS jsonb))
        """)
        conn.execute(insert, {"s": session_id, "r": "user", "c": message,
                              "v": verdict, "src": "[]"})
        conn.execute(insert, {"s": session_id, "r": "assistant", "c": answer,
                              "v": verdict, "src": json.dumps(sources)})
    return int(session_id)


def get_resume_text(user_id: int, resume_id: int) -> str | None:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT raw_text FROM resumes WHERE resume_id = :r AND user_id = :u"),
            {"r": resume_id, "u": user_id},
        ).scalar_one_or_none()
