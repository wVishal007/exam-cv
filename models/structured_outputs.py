from typing import Literal

from pydantic import BaseModel, Field


class CoreAnalysisOutput(BaseModel):
    """Compact output for the fast Analyze path.

    Only fields consumed by the product UI or persisted in history are included.
    Detailed keyword analysis is deliberately deferred to Deep Match.
    """

    ats_score: int = Field(
        description="Overall ATS/readiness score of the resume (1-100).",
        ge=1,
        le=100,
    )
    feedback: str = Field(
        description="Short evidence-based assessment of the resume, at most 90 words."
    )
    suggestions: str = Field(
        description="Three to five concrete improvements, at most 90 words."
    )
    job_vs_resume_analysis: str = Field(
        description=(
            "Brief alignment summary, at most 60 words. When no job description "
            "is provided, state that no job matching was performed."
        )
    )
    analysis_match_score: int = Field(
        description="Match score (0-100). Use 0 when no job description was provided.",
        ge=0,
        le=100,
    )


# Kept as an alias so any existing caller importing AnalyzerOutput still works.
AnalyzerOutput = CoreAnalysisOutput


class DeepMatchOutput(BaseModel):
    """Detailed, opt-in job-description analysis returned without a detail table."""

    analysis_match_score: int = Field(
        description="Fit score against the job description (0-100).",
        ge=0,
        le=100,
    )
    job_analysis_feedback: str = Field(
        description="Detailed assessment of fit, with evidence from the resume."
    )
    matching_keywords: list[str] = Field(
        default_factory=list,
        description="Required or preferred terms clearly demonstrated in the resume.",
    )
    missing_keywords: list[str] = Field(
        default_factory=list,
        description="Important terms absent from the resume.",
    )
    weakly_demonstrated_keywords: list[str] = Field(
        default_factory=list,
        description="Terms present only in a skills list or without evidence.",
    )
    do_not_add_without_evidence: list[str] = Field(
        default_factory=list,
        description="Terms the candidate must not claim without genuine evidence.",
    )
    key_strengths: list[str] = Field(default_factory=list)
    high_priority_issues: list[str] = Field(default_factory=list)
    medium_priority_issues: list[str] = Field(default_factory=list)
    low_priority_issues: list[str] = Field(default_factory=list)
    recommended_positioning: str = Field(
        description="One short paragraph describing the strongest truthful positioning."
    )


class RewriteOutput(BaseModel):
    ats_score: int = Field(description="ATS score of the rewritten resume (1-100)", ge=1, le=100)
    latex_code: str = Field(description="Complete LaTeX source for the rewritten resume")
    changes_summary: str = Field(description="Summary of the key changes made")
    improvements_made: list[str] = Field(default_factory=list)


class CreditEntitlement(BaseModel):
    entitlement: Literal["unlimited", "metered"]
    available_credits: int | None = None
