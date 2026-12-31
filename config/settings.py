import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    APP_ENV: str = "development"
    APP_NAME: str = "Resume Analyzer API"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    DB_ECHO: bool = False

    GOOGLE_API_KEY: str = ""
    MISTRAL_API_KEY: str = ""
    NVIDIA_API_KEY: str = ""

    # Cloudinary: prefer CLOUDINARY_URL; the three parts remain supported.
    CLOUDINARY_URL: str = ""
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""

    DATABASE_URL: str = "sqlite:///resume_agent.db"
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 300
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Email / OTP auth
    EMAIL_ENABLED: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "no-reply@example.com"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    EMAIL_DEV_LOG_OTP: bool = True

    OTP_LENGTH: int = 6
    OTP_TTL_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_HASH_SECRET: str = ""

    PASSWORD_MIN_LENGTH: int = 8
    PASSWORD_MAX_LENGTH: int = 128

    # AI operations. Analyze is the fast path; Deep Match is opt-in.
    ANALYZER_MODEL: str = "gemini-3.1-flash-lite"
    DEEP_MATCH_MODEL: str = "gemini-3.1-flash-lite"
    REWRITE_MODEL: str = "gemini-3.1-flash-lite"

    # ANALYZER_MODEL: str = "mistral-medium"
    # DEEP_MATCH_MODEL: str = "mistral-medium"
    # REWRITE_MODEL: str = "mistral-medium"


    AI_TEMPERATURE: float = 0.3
    AI_TIMEOUT_SECONDS: int = 120
    AI_MAX_RETRIES: int = 2
    ANALYZE_MAX_TOKENS: int = 2048
    DEEP_MATCH_MAX_TOKENS: int = 4096
    REWRITE_MAX_TOKENS: int = 8192

    # Career coach + RAG. EMBEDDING_MODEL must produce EMBEDDING_DIMENSIONS
    # vectors to match vector(768) in the kb_chunks table.
    CHAT_MODEL: str = "gemini-3.1-flash-lite"
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    CHAT_CLASSIFIER_MAX_TOKENS: int = 128
    CHAT_MAX_TOKENS: int = 512
    CHAT_RESUME_MAX_CHARS: int = 4000
    CHAT_HISTORY_MESSAGES: int = 12
    CHAT_RATE_LIMIT_PER_HOUR: int = 30
    RAG_TOP_K: int = 4
    RAG_MIN_SIMILARITY: float = 0.35

    # Credit-only accounting. Every account starts unlimited; costs are used
    # for internal reporting and for any future metered entitlement.
    DEFAULT_CREDIT_ENTITLEMENT: str = "unlimited"
    DEFAULT_CREDIT_BALANCE: int = 0
    ANALYZE_CREDIT_COST: int = 1
    DEEP_MATCH_CREDIT_COST: int = 2
    REWRITE_CREDIT_COST: int = 1
    CHAT_CREDIT_COST: int = 1
    GEMINI_INPUT_COST_PER_1M_TOKENS: float | None = None
    GEMINI_OUTPUT_COST_PER_1M_TOKENS: float | None = None

    # Job search scheduler
    SCHEDULER_INTERVAL_HOURS: int = 6

    # Job board scrapers
    SCRAPER_REQUEST_TIMEOUT: float = 30.0
    SCRAPER_USER_AGENT: str = "Mozilla/5.0 (compatible; ExamCVJobFinder/1.0)"
    SCRAPER_RATE_LIMIT_PER_DOMAIN: float = 1.0
    SCRAPER_BASE_DELAY: float = 1.0
    SCRAPER_MAX_DELAY: float = 30.0
    SCRAPER_MAX_RETRIES: int = 3

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_security_settings(self):
        if not self.JWT_SECRET_KEY.strip():
            raise ValueError("JWT_SECRET_KEY is required. Set it in the backend .env file.")
        if not self.OTP_HASH_SECRET.strip():
            # Fallback keeps local setup simple, but production should set a separate secret.
            self.OTP_HASH_SECRET = self.JWT_SECRET_KEY
        return self

    @property
    def cors_origins(self) -> list[str]:
        return _split_csv(self.CORS_ORIGINS)

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @property
    def credit_costs(self) -> dict[str, int]:
        return {
            "analyze": self.ANALYZE_CREDIT_COST,
            "deep_match": self.DEEP_MATCH_CREDIT_COST,
            "rewrite": self.REWRITE_CREDIT_COST,
            "chat": self.CHAT_CREDIT_COST,
        }

    def estimate_ai_cost(self, input_tokens: int, output_tokens: int) -> float | None:
        """Return internal estimated cost, or None when no rates are configured."""
        if (
            self.GEMINI_INPUT_COST_PER_1M_TOKENS is None
            or self.GEMINI_OUTPUT_COST_PER_1M_TOKENS is None
        ):
            return None
        return round(
            input_tokens * self.GEMINI_INPUT_COST_PER_1M_TOKENS / 1_000_000
            + output_tokens * self.GEMINI_OUTPUT_COST_PER_1M_TOKENS / 1_000_000,
            6,
        )


settings = Settings()

# LangChain LLM providers read API keys from os.environ, so mirror the
# centralized settings into the process environment.
for _key in (
    "GOOGLE_API_KEY",
    "MISTRAL_API_KEY",
    "NVIDIA_API_KEY",
    "CLOUDINARY_URL",
    "JWT_SECRET_KEY",
):
    _value = getattr(settings, _key, "")
    if _value:
        os.environ.setdefault(_key, str(_value))