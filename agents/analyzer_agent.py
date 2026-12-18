import threading

from config.settings import settings
from llms.gemini import get_gemini_llm, get_gemini_model_id
from models.structured_outputs import CoreAnalysisOutput

_analyzer_model = None
_analyzer_lock = threading.Lock()


def get_analyzer_model():
    global _analyzer_model
    with _analyzer_lock:
        if _analyzer_model is None:
            base = get_gemini_llm(
                model_name=settings.ANALYZER_MODEL,
                max_tokens=settings.ANALYZE_MAX_TOKENS,
            )
            _analyzer_model = base.with_structured_output(CoreAnalysisOutput)
        return _analyzer_model


def get_analyzer_model_id() -> int:
    return get_gemini_model_id(settings.ANALYZER_MODEL)
