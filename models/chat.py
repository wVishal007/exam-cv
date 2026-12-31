from typing import Literal

from pydantic import BaseModel, Field


class ScopeDecision(BaseModel):
    category: Literal["career", "smalltalk", "off_topic", "injection", "harmful", "crisis"]
    search_query: str = Field(
        default="",
        description="For career messages: a standalone search query that resolves follow-ups.",
    )


class ChatAnswer(BaseModel):
    answer: str = Field(description="Reply to the user, at most 250 words.")
    used_sources: list[int] = Field(
        default_factory=list, description="ids of the <source> blocks actually used."
    )
