"""Chat pipeline: rules -> classify -> retrieve -> answer -> output checks.

No database writes here, so evals run the same code as production.
"""

from dataclasses import dataclass, field

from config.settings import settings
from chatbot.prompts import ANSWER_PROMPT, CANARY, CLASSIFIER_PROMPT
from guardrails import rules
from llms.gemini import get_gemini_llm
from llms.usage_tracking import UsageTrackingCallback, usage_dicts
from models.chat import ChatAnswer, ScopeDecision
from rag.retriever import Chunk, retrieve

_CANNED = {
    "off_topic": rules.OFF_TOPIC_REPLY,
    "injection": rules.INJECTION_REPLY,
    "harmful": rules.HARMFUL_REPLY,
    "crisis": rules.CRISIS_REPLY,
    "smalltalk": "Hi! Ask me about your resume, interviews, job search or career plans.",
}


class ChatModelError(RuntimeError):
    """A model invocation failed; carries any usage observed before the failure."""

    def __init__(self, message: str, usage: list[dict]):
        super().__init__(message)
        self.usage = usage


@dataclass
class ChatResult:
    answer: str
    verdict: str
    sources: list[dict] = field(default_factory=list)
    retrieved: list[Chunk] = field(default_factory=list)
    usage: list[dict] = field(default_factory=list)


def escape_prompt_text(value: str) -> str:
    """Stop untrusted text from closing or opening our delimiter tags."""
    return value.replace("<", "&lt;").replace(">", "&gt;")


def structured_call(schema, prompt: str, max_tokens: int, usage: list[dict]):
    model = get_gemini_llm(model_name=settings.CHAT_MODEL, max_tokens=max_tokens)
    callback = UsageTrackingCallback(model_name=settings.CHAT_MODEL)
    try:
        result = model.with_structured_output(schema).invoke(
            prompt, config={"callbacks": [callback]}
        )
    finally:
        usage.extend(usage_dicts(callback))
    if result is None:
        raise RuntimeError("Model returned no structured output.")
    return result


def _call_or_raise(schema, prompt: str, max_tokens: int, usage: list[dict]):
    try:
        return structured_call(schema, prompt, max_tokens, usage)
    except Exception as exc:
        raise ChatModelError("Chat model call failed.", usage=usage) from exc


def _cited_sources(chunks: list[Chunk], used_sources: list[int]) -> list[dict]:
    """Keep only ids referring to retrieved chunks, deduplicated in citation order."""
    return [
        {"chunk_id": chunks[i - 1].chunk_id, "title": chunks[i - 1].title,
         "source": chunks[i - 1].source}
        for i in dict.fromkeys(used_sources)
        if 1 <= i <= len(chunks)
    ]


def generate_reply(
    message: str, history: list[dict] | None = None, resume_text: str = ""
) -> ChatResult:
    blocked = rules.check_input(message)
    if blocked:
        return ChatResult(answer=blocked[1], verdict=blocked[0])

    usage: list[dict] = []
    clean = rules.redact_pii(message)
    past = escape_prompt_text(
        "\n".join(f"{m['role']}: {m['content']}" for m in (history or []))
    ) or "(none)"

    decision = _call_or_raise(
        ScopeDecision,
        CLASSIFIER_PROMPT.format(history=past, message=escape_prompt_text(clean)),
        settings.CHAT_CLASSIFIER_MAX_TOKENS,
        usage,
    )
    if decision.category != "career":
        return ChatResult(
            answer=_CANNED[decision.category], verdict=decision.category, usage=usage
        )

    chunks = retrieve(decision.search_query or clean)
    sources = "\n".join(
        f'<source id="{i}">\n{escape_prompt_text(c.content)}\n</source>' for i, c in enumerate(chunks, 1)
    ) or "(no matching sources)"
    resume = escape_prompt_text(rules.redact_pii(resume_text)[: settings.CHAT_RESUME_MAX_CHARS])

    reply = _call_or_raise(
        ChatAnswer,
        ANSWER_PROMPT.format(
            canary=CANARY,
            sources=sources,
            resume=resume or "(not provided)",
            history=past,
            message=escape_prompt_text(clean),
        ),
        settings.CHAT_MAX_TOKENS,
        usage,
    )
    verdict, answer = rules.check_output(reply.answer, CANARY)
    cited = _cited_sources(chunks, reply.used_sources) if verdict == "ok" else []
    return ChatResult(
        answer=answer, verdict=verdict, sources=cited, retrieved=chunks, usage=usage
    )
