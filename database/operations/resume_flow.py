"""Atomic database writes for the analyze and rewrite flows.

A failed artifact step must not leave a half-written upload or analysis in
history, so all rows for one request are inserted in a single transaction.
"""

from database.db import engine
from database.operations.generate_resume import insert_generated_resume
from database.operations.resume_analysis import insert_analysis
from database.operations.upload_resume import insert_resume


def _analysis_kwargs(analysis: dict) -> dict:
    return {
        "feedback": analysis["feedback"],
        "suggestions": analysis["suggestions"],
        "ats_score": analysis["ats_score"],
        "job_vs_resume_analysis": analysis["job_vs_resume_analysis"],
        "analysis_match_score": analysis["analysis_match_score"],
    }


def save_analysis_result(
    *,
    user_id: int,
    file_name: str,
    raw_text: str,
    model_id: int,
    analysis: dict,
) -> tuple[int, int]:
    """Persist one analysis and return its resume id and analysis id."""
    with engine.begin() as conn:
        resume_id = insert_resume(
            conn,
            user_id=user_id,
            raw_text=raw_text,
            file_name=file_name,
        )
        analysis_id = insert_analysis(
            conn,
            resume_id=resume_id,
            model_id=model_id,
            **_analysis_kwargs(analysis),
        )
        return resume_id, analysis_id


def save_rewrite_result(
    *,
    user_id: int,
    file_name: str,
    raw_text: str,
    analyzer_model_id: int,
    rewrite_model_id: int,
    template_id: int,
    analysis: dict,
    latex_code: str,
    preview_img_url: str,
    pdf_data: bytes,
    source_resume_id: int | None = None,
    analysis_id: int | None = None,
) -> tuple[int, int, int]:
    """Persist a rewrite and return source id, analysis id, and generated id.

    When a validated analysis is reused, no duplicate resume or analysis row is
    created: the generated PDF is linked to the original source record.
    """
    with engine.begin() as conn:
        if source_resume_id is not None and analysis_id is not None:
            resume_id = int(source_resume_id)
            used_analysis_id = int(analysis_id)
        else:
            resume_id = insert_resume(
                conn,
                user_id=user_id,
                raw_text=raw_text,
                file_name=file_name,
            )
            used_analysis_id = insert_analysis(
                conn,
                resume_id=resume_id,
                model_id=analyzer_model_id,
                **_analysis_kwargs(analysis),
            )

        new_resume_id = insert_generated_resume(
            conn,
            resume_id=resume_id,
            template_id=template_id,
            model_id=rewrite_model_id,
            latex_code=latex_code,
            preview_img_url=preview_img_url,
            pdf_data=pdf_data,
        )
        return resume_id, used_analysis_id, new_resume_id
