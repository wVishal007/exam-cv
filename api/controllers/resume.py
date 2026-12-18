import logging

from fastapi import HTTPException

from data.compact_guidelines import (
    COMPACT_ANALYSIS_GUIDELINES,
    COMPACT_REWRITE_GUIDELINES,
)
from data.guidelines import guidelines
from graphs.nodes import TruncatedOutputError, deep_match, has_job_description
from graphs.resume_workflow import workflow

logger = logging.getLogger(__name__)

DEFAULT_JOB_DESCRIPTION = "no job description provided so analyze resume and tailor it as job market"


def _normalized_job_description(job_description: str | None) -> str:
    if not has_job_description(job_description):
        return DEFAULT_JOB_DESCRIPTION
    return job_description.strip()


def _base_result(response: dict) -> dict:
    return {
        "ats_score": response["ats_score"],
        "feedback": response["feedback"],
        "job_vs_resume_analysis": response["job_vs_resume_analysis"],
        "suggestions": response["suggestions"],
        "analysis_match_score": response["analysis_match_score"],
        "ai_usage": response.get("ai_usage", []),
        "analysis_reused": bool(response.get("analysis_reused")),
    }


def analyze_resume(data: str, job_description: str) -> dict:
    try:
        response = workflow.invoke(
            {
                "data": data,
                "guidelines": COMPACT_ANALYSIS_GUIDELINES,
                "job_description": _normalized_job_description(job_description),
                "has_job_description": has_job_description(job_description),
                "scope": 1,
            }
        )
    except TruncatedOutputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Resume analysis workflow failed")
        raise HTTPException(status_code=500, detail="Resume analysis failed.") from exc

    return {
        **_base_result(response),
        "has_job_description": has_job_description(job_description),
    }


def deep_match_resume(data: str, job_description: str) -> dict:
    if not has_job_description(job_description):
        raise HTTPException(
            status_code=400,
            detail="A job description is required for Deep Match.",
        )

    try:
        result = deep_match(
            {
                "data": data,
                "guidelines": guidelines,
                "job_description": job_description.strip(),
                "has_job_description": True,
                "ai_usage": [],
            }
        )
    except TruncatedOutputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Deep Match workflow failed")
        raise HTTPException(status_code=500, detail="Deep Match failed.") from exc

    return {
        "has_job_description": True,
        **result["deep_match"],
        "ai_usage": result["ai_usage"],
    }


def rewrite_resume(
    data: str,
    job_description: str,
    resume_format: int,
    analysis: dict | None = None,
) -> dict:
    try:
        response = workflow.invoke(
            {
                "data": data,
                "guidelines": COMPACT_REWRITE_GUIDELINES,
                "job_description": _normalized_job_description(job_description),
                "has_job_description": has_job_description(job_description),
                "scope": 2,
                "resume_format": resume_format,
                "reused_analysis": analysis,
            }
        )
    except TruncatedOutputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Resume rewrite workflow failed")
        raise HTTPException(status_code=500, detail="Resume rewrite failed.") from exc

    return {
        **_base_result(response),
        "has_job_description": has_job_description(job_description),
        "latex_code": response["latex_code"],
    }
