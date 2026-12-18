from sqlalchemy.engine import Connection

from database.db import engine, text


def insert_analysis(
    conn: Connection,
    *,
    resume_id: int,
    model_id: int,
    feedback: str,
    suggestions: str,
    ats_score: int,
    job_vs_resume_analysis: str,
    analysis_match_score: int,
) -> int:
    """Insert one analysis row on an existing connection and return its id."""
    query = text("""
        INSERT INTO resume_analysis (
            resume_id,
            model_id,
            ats_score,
            feedback,
            suggestions,
            analysis_match_score,
            job_vs_resume_analysis
        )
        VALUES (
            :resume_id,
            :model_id,
            :ats_score,
            :feedback,
            :suggestions,
            :analysis_match_score,
            :job_vs_resume_analysis
        )
        RETURNING analysis_id
    """)
    result = conn.execute(
        query,
        {
            "resume_id": resume_id,
            "model_id": model_id,
            "ats_score": ats_score,
            "feedback": feedback,
            "suggestions": suggestions,
            "analysis_match_score": analysis_match_score,
            "job_vs_resume_analysis": job_vs_resume_analysis,
        },
    )
    return int(result.scalar_one())


def get_user_analysis(
    *,
    analysis_id: int,
    user_id: int,
    source_resume_id: int | None = None,
):
    """Return a user's analysis plus its source resume text for validated reuse."""
    conditions = ["a.analysis_id = :analysis_id", "r.user_id = :user_id"]
    params: dict[str, object] = {
        "analysis_id": analysis_id,
        "user_id": user_id,
    }
    if source_resume_id is not None:
        conditions.append("r.resume_id = :source_resume_id")
        params["source_resume_id"] = source_resume_id

    query = text(f"""
        SELECT
            a.analysis_id,
            r.resume_id,
            r.raw_text,
            r.file_name,
            a.ats_score,
            a.feedback,
            a.suggestions,
            a.analysis_match_score,
            a.job_vs_resume_analysis
        FROM resume_analysis a
        INNER JOIN resumes r ON a.resume_id = r.resume_id
        WHERE {' AND '.join(conditions)}
    """)
    with engine.begin() as conn:
        result = conn.execute(query, params).mappings().first()
        return dict(result) if result else None


def create_analysis(
    resume_id: int,
    model_id: int,
    feedback: str,
    suggestions: str,
    ats_score: int,
    job_vs_resume_analysis: str,
    analysis_match_score: int,
) -> int:
    """Insert a standalone analysis row (kept for external callers)."""
    with engine.begin() as conn:
        return insert_analysis(
            conn,
            resume_id=resume_id,
            model_id=model_id,
            feedback=feedback,
            suggestions=suggestions,
            ats_score=ats_score,
            job_vs_resume_analysis=job_vs_resume_analysis,
            analysis_match_score=analysis_match_score,
        )


def get_analysis_history(user_id: int):
    query = text("""
        SELECT
            r.resume_id,
            r.file_name,
            r.created_at AS resume_created_at,

            a.ats_score,
            a.created_at AS analysis_created_at,
            a.feedback,
            a.suggestions,
            a.analysis_match_score,
            a.job_vs_resume_analysis

        FROM resume_analysis a

        INNER JOIN resumes r
            ON a.resume_id = r.resume_id

        WHERE r.user_id = :user_id

        ORDER BY a.created_at DESC
    """)

    with engine.begin() as conn:
        result = conn.execute(query, {"user_id": user_id})
        return result.mappings().all()
