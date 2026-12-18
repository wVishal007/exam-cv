import threading

from langchain_google_genai import ChatGoogleGenerativeAI

from config.settings import settings
from database.operations.llm_models import get_or_create_model
from models.classes import BaseLLM

PROVIDER = "google-ai-studio"

_gemini_models: dict[tuple[str, int], ChatGoogleGenerativeAI] = {}
_model_lock = threading.Lock()

gemini = BaseLLM(model=None, name=settings.ANALYZER_MODEL, provider=PROVIDER)


def get_gemini_llm(
    *,
    model_name: str | None = None,
    max_tokens: int | None = None,
):
    """Return a cached model, creating it at most once per configuration."""
    name = model_name or settings.ANALYZER_MODEL
    tokens = max_tokens or settings.ANALYZE_MAX_TOKENS
    key = (name, tokens)

    with _model_lock:
        if key not in _gemini_models:
            if not settings.GOOGLE_API_KEY:
                raise RuntimeError("GOOGLE_API_KEY is required for resume analysis/rewrite.")
            _gemini_models[key] = ChatGoogleGenerativeAI(
                model=name,
                api_key=settings.GOOGLE_API_KEY,
                temperature=settings.AI_TEMPERATURE,
                max_tokens=tokens,
                timeout=settings.AI_TIMEOUT_SECONDS,
                max_retries=settings.AI_MAX_RETRIES,
            )
        model = _gemini_models[key]
        if name == settings.ANALYZER_MODEL and tokens == settings.ANALYZE_MAX_TOKENS:
            gemini.name = name
            gemini.model = model
        return model


def get_gemini_model_id(model_name: str) -> int:
    """Resolve a provider model id without relying on mutable global state."""
    return get_or_create_model(provider=PROVIDER, name=model_name)
