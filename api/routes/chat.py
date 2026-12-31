import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from api.routes.auth import get_current_user
from chatbot.service import ChatModelError, generate_reply
from config.settings import settings
from database.operations import chat as chat_db
from guardrails import rules
from services.credits import commit_operation, fail_operation, reserve_credit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: int | None = None
    resume_id: int | None = None

    @field_validator("message")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message is empty.")
        return value


def _release_failed(reservation, *, usage: list[dict] | None = None) -> None:
    if reservation is None:
        return
    try:
        fail_operation(
            reservation,
            reason="chat failed",
            usage=usage or (),
            fallback_model_name=settings.CHAT_MODEL,
        )
    except Exception:
        logger.exception("Could not release chat reservation")


# Plain `def` routes: FastAPI runs them in a thread pool, so blocking model and
# database calls do not stall the event loop.
@router.post("")
def chat(data: ChatRequest, user_id: int = Depends(get_current_user)):
    if data.session_id is not None and not chat_db.session_belongs_to(data.session_id, user_id):
        raise HTTPException(status_code=404, detail="Chat session not found.")

    blocked = rules.check_input(data.message)
    # A crisis message is never rate limited or charged.
    if not (blocked and blocked[0] == "crisis"):
        if chat_db.count_recent_user_messages(user_id) >= settings.CHAT_RATE_LIMIT_PER_HOUR:
            raise HTTPException(status_code=429, detail="Hourly chat limit reached. Try again later.")

    resume_text = ""
    if data.resume_id is not None:
        resume_text = chat_db.get_resume_text(user_id, data.resume_id)
        if resume_text is None:
            raise HTTPException(status_code=404, detail="Resume not found.")

    history = []
    if data.session_id is not None:
        history = chat_db.get_messages(
            data.session_id, user_id, limit=settings.CHAT_HISTORY_MESSAGES
        )
        history = [m for m in history if m["verdict"] == "ok"]

    reservation = None if blocked else reserve_credit(user_id, "chat")
    usage: list[dict] = []
    try:
        result = generate_reply(data.message, history, resume_text)
        usage = result.usage
        session_id = chat_db.save_exchange(
            user_id=user_id,
            session_id=data.session_id,
            message=rules.redact_pii(data.message),
            answer=result.answer,
            verdict=result.verdict,
            sources=result.sources,
        )
    except ChatModelError as exc:
        logger.exception("Chat model failed")
        _release_failed(reservation, usage=exc.usage)
        raise HTTPException(status_code=502, detail="The assistant is unavailable right now.") from exc
    except chat_db.ChatSessionNotFoundError as exc:
        _release_failed(reservation, usage=usage)
        raise HTTPException(status_code=404, detail="Chat session not found.") from exc
    except Exception as exc:
        logger.exception("Chat failed")
        _release_failed(reservation, usage=usage)
        raise HTTPException(status_code=502, detail="The assistant is unavailable right now.") from exc

    if reservation:
        try:
            commit_operation(reservation, usage=usage, fallback_model_name=settings.CHAT_MODEL)
        except Exception:
            logger.exception("Could not record chat usage")

    return {"session_id": session_id, "answer": result.answer,
            "verdict": result.verdict, "sources": result.sources}


@router.get("/sessions")
def sessions(user_id: int = Depends(get_current_user)):
    return chat_db.list_sessions(user_id)


@router.get("/sessions/{session_id}/messages")
def messages(session_id: int, user_id: int = Depends(get_current_user)):
    if not chat_db.session_belongs_to(session_id, user_id):
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return chat_db.get_messages(session_id, user_id)


@router.delete("/sessions/{session_id}", status_code=204)
def remove_session(session_id: int, user_id: int = Depends(get_current_user)):
    if not chat_db.delete_session(session_id, user_id):
        raise HTTPException(status_code=404, detail="Chat session not found.")
