from typing import Any, TypedDict


class agentState(TypedDict, total=False):
    data: str
    guidelines: str
    job_description: str
    has_job_description: bool
    scope: int
    resume_format: int

    format: str
    format_rules: str

    ats_score: int
    max_ats_score: int
    latex_code: str
    feedback: str
    suggestions: str

    job_vs_resume_analysis: str
    analysis_match_score: int
    key_strengths: list[str]
    high_priority_issues: list[str]
    medium_priority_issues: list[str]
    low_priority_issues: list[str]

    # A validated prior analysis lets Rewrite skip the Analyze model call.
    reused_analysis: dict[str, Any]
    analysis_reused: bool

    # One entry per LangChain model invocation, used for ai_usage_events.
    ai_usage: list[dict[str, Any]]

    # Populated by the standalone Deep Match node.
    deep_match: dict[str, Any]

    rewrite_changes_summary: str
    rewrite_improvements_made: list[str]
