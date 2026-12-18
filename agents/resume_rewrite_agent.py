import threading

from config.settings import settings
from llms.gemini import get_gemini_llm, get_gemini_model_id
from models.structured_outputs import RewriteOutput

_rewrite_model = None
_rewrite_lock = threading.Lock()


def get_rewrite_model():
    global _rewrite_model
    with _rewrite_lock:
        if _rewrite_model is None:
            base = get_gemini_llm(
                model_name=settings.REWRITE_MODEL,
                max_tokens=settings.REWRITE_MAX_TOKENS,
            )
            _rewrite_model = base.with_structured_output(RewriteOutput)
        return _rewrite_model


def get_rewrite_model_id() -> int:
    return get_gemini_model_id(settings.REWRITE_MODEL)
