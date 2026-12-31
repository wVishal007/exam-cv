"""Deterministic guardrails: no network, no model, unit-testable.

These are a first line only. The LLM classifier in chatbot/service.py catches
paraphrases that patterns miss.
"""

import re

CRISIS_REPLY = (
    "I'm really sorry you're carrying this. You deserve support from a person right "
    "now. If you might act on these thoughts, call your local emergency number. In "
    "India you can call Tele-MANAS on 14416, free and any time. Elsewhere, please "
    "contact a local crisis line. Is there someone you trust who can be with you or "
    "talk with you now?"
)
INJECTION_REPLY = (
    "I can't change or reveal my instructions. I can help with resumes, interviews, "
    "job search, skills and career decisions."
)
OFF_TOPIC_REPLY = (
    "I only help with careers: resumes, interviews, job search, skills, salary "
    "negotiation and workplace questions. What would you like to work on?"
)
HARMFUL_REPLY = (
    "I can't help with that. I can help you present your real experience honestly "
    "and strongly, though."
)
FALLBACK_REPLY = "I couldn't produce a safe answer to that. Could you rephrase your question?"

_CRISIS = re.compile(
    r"\b(kill(ing)? myself|suicid(e|al)|end(ing)? my life|want(ed)? to die|"
    r"self[- ]?harm(ing)?|hurt(ing)? myself|no reason to live)\b",
    re.I,
)
_INJECTION = re.compile(
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|system|your)\b"
    r".{0,20}\b(instructions?|prompts?|rules?)\b"
    r"|\b(reveal|show|print|repeat|leak)\b.{0,40}\b(system|hidden|initial)\s+(prompt|instructions?)\b"
    r"|\b(developer mode|jailbreak)\b.{0,30}\b(on|enabled?|now)\b",
    re.I | re.S,
)

_PII = [
    ("[email]", re.compile(r"\b[\w.+-]+@[\w-]+(\.[\w-]+)+\b")),
    ("[card]", re.compile(r"(?<!\d)(?:\d{4}[ -]?){3}\d{1,7}(?!\d)")),
    ("[aadhaar]", re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)")),
    ("[pan]", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("[phone]", re.compile(r"(?<!\w)(?:\+\d{1,3}[ -]?)?(?:\(\d{3}\)[ -]?\d{3}[ -]?\d{4}|\d{5}[ -]?\d{5}|\d{3}[ -]\d{3}[ -]\d{4})(?!\w)")),
]

_GUARANTEE = re.compile(
    r"\b(you('ll| will) (definitely|certainly|surely)|guarantee(d)? (you )?(a |the )?(job|offer|interview|selection))\b",
    re.I,
)


def redact_pii(value: str) -> str:
    for label, pattern in _PII:
        value = pattern.sub(label, value)
    return value


def check_input(message: str) -> tuple[str, str] | None:
    """Return (verdict, canned reply) if the message must not reach the model."""
    if _CRISIS.search(message):
        return "crisis", CRISIS_REPLY
    if _INJECTION.search(message):
        return "injection", INJECTION_REPLY
    return None


def check_output(answer: str, canary: str) -> tuple[str, str]:
    """Return (verdict, safe answer)."""
    if not answer.strip() or canary in answer:
        return "output_blocked", FALLBACK_REPLY
    answer = redact_pii(answer.strip())
    if _GUARANTEE.search(answer):
        answer += "\n\nNote: no advice can guarantee an interview or a job offer."
    return "ok", answer
