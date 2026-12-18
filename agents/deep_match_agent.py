import threading

from config.settings import settings
from llms.gemini import get_gemini_llm, get_gemini_model_id
from models.structured_outputs import DeepMatchOutput

_deep_match_model = None
_deep_match_lock = threading.Lock()


def get_deep_match_model():
    global _deep_match_model
    with _deep_match_lock:
        if _deep_match_model is None:
            base = get_gemini_llm(
                model_name=settings.DEEP_MATCH_MODEL,
                max_tokens=settings.DEEP_MATCH_MAX_TOKENS,
            )
            _deep_match_model = base.with_structured_output(DeepMatchOutput)
        return _deep_match_model


def get_deep_match_model_id() -> int:
    return get_gemini_model_id(settings.DEEP_MATCH_MODEL)
