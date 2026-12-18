"""LangChain callback that captures model usage and truncation signals."""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

TRUNCATION_FINISH_REASONS = {"MAX_TOKENS", "MAX_OUTPUT_TOKENS", "LENGTH"}


def _read(value: Any, key: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(key)
    return getattr(value, key, None)


@dataclass
class ModelUsage:
    model_name: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int = 0
    api_attempts: int = 1
    api_failures: int = 0
    finish_reasons: list[str] = field(default_factory=list)
    error_message: str | None = None

    @property
    def truncated(self) -> bool:
        return any(
            str(reason).upper() in TRUNCATION_FINISH_REASONS
            for reason in self.finish_reasons
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_ms": self.latency_ms,
            "api_attempts": self.api_attempts,
            "api_failures": self.api_failures,
            "finish_reasons": list(self.finish_reasons),
            "truncated": self.truncated,
            "error_message": self.error_message,
        }


class UsageTrackingCallback(BaseCallbackHandler):
    """Collect one ModelUsage per successful or failed model invocation."""

    def __init__(self, model_name: str | None = None):
        super().__init__()
        self.model_name = model_name
        self.usage: list[ModelUsage] = []
        self._started_at: float | None = None

    def on_llm_start(self, *args: Any, **kwargs: Any) -> None:
        self._started_at = time.perf_counter()

    def _elapsed_ms(self) -> int:
        if self._started_at is None:
            return 0
        return int(round((time.perf_counter() - self._started_at) * 1000))

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        latency_ms = self._elapsed_ms()
        input_tokens: int | None = None
        output_tokens: int | None = None
        finish_reasons: list[str] = []

        for generations in getattr(response, "generations", []) or []:
            for generation in generations:
                message = getattr(generation, "message", None)
                metadata = _read(message, "usage_metadata")
                if metadata is not None:
                    prompt_tokens = _read(metadata, "input_tokens")
                    completion_tokens = _read(metadata, "output_tokens")
                    if prompt_tokens is None:
                        prompt_tokens = _read(metadata, "prompt_token_count")
                    if completion_tokens is None:
                        completion_tokens = _read(metadata, "candidates_token_count")
                    if prompt_tokens is not None:
                        input_tokens = (input_tokens or 0) + int(prompt_tokens)
                    if completion_tokens is not None:
                        output_tokens = (output_tokens or 0) + int(completion_tokens)

                info = _read(generation, "generation_info") or {}
                reason = _read(info, "finish_reason")
                if reason:
                    finish_reasons.append(str(reason))

        self.usage.append(
            ModelUsage(
                model_name=self.model_name,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                api_attempts=1,
                finish_reasons=finish_reasons,
            )
        )
        self._started_at = None

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        self.usage.append(
            ModelUsage(
                model_name=self.model_name,
                latency_ms=self._elapsed_ms(),
                api_attempts=1,
                api_failures=1,
                error_message=str(error)[:500],
            )
        )
        self._started_at = None


def usage_dicts(callback: UsageTrackingCallback) -> list[dict[str, Any]]:
    return [item.as_dict() for item in callback.usage]
