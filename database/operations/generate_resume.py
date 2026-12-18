from sqlalchemy.engine import Connection

from database.db import engine, text


def insert_generated_resume(
    conn: Connection,
    *,
    resume_id: int,
    template_id: int,
    model_id: int,
    latex_code: str,
    preview_img_url: str,
    pdf_data: bytes,
) -> int:
    """Insert one generated resume row on an existing connection."""
    query = text("""
        INSERT INTO generated_resumes (
            resume_id,
            template_id,
            model_id,
            latex_code,
            preview_img_url,
            pdf_data
        )
        VALUES (
            :resume_id,
            :template_id,
            :model_id,
            :latex_code,
            :preview_img_url,
            :pdf_data
        )
        RETURNING new_resume_id
    """)

    result = conn.execute(
        query,
        {
            "resume_id": resume_id,
            "template_id": template_id,
            "model_id": model_id,
            "latex_code": latex_code,
            "preview_img_url": preview_img_url,
            "pdf_data": pdf_data,
        },
    )
    return int(result.scalar_one())


def save_generated_resume(
    resume_id: int,
    template_id: int,
    model_id: int,
    latex_code: str,
    preview_img_url: str,
    pdf_data: bytes,
) -> int:
    """Insert a standalone generated resume row (kept for external callers)."""
    with engine.begin() as conn:
        return insert_generated_resume(
            conn,
            resume_id=resume_id,
            template_id=template_id,
            model_id=model_id,
            latex_code=latex_code,
            preview_img_url=preview_img_url,
            pdf_data=pdf_data,
        )


def get_generated_resume_pdf_by_id(new_resume_id: int, user_id: int):
    """Read the exact generated PDF, scoped to its owner."""
    query = text("""
        SELECT g.pdf_data
        FROM generated_resumes g
        INNER JOIN resumes r
            ON g.resume_id = r.resume_id
        WHERE g.new_resume_id = :new_resume_id
          AND r.user_id = :user_id
    """)

    with engine.begin() as conn:
        result = conn.execute(
            query,
            {"new_resume_id": new_resume_id, "user_id": user_id},
        )
        return result.scalar_one_or_none()


def get_generated_resume_pdf(resume_id: int, user_id: int):
    """Legacy lookup by source resume id, returning its newest render."""
    query = text("""
        SELECT g.pdf_data
        FROM generated_resumes g
        INNER JOIN resumes r
            ON g.resume_id = r.resume_id
        WHERE g.resume_id = :resume_id
          AND r.user_id = :user_id
        ORDER BY g.new_resume_id DESC
        LIMIT 1
    """)

    with engine.begin() as conn:
        result = conn.execute(
            query,
            {"resume_id": resume_id, "user_id": user_id},
        )
        return result.scalar_one_or_none()


def get_rewrite_history(user_id: int):
    query = text("""
        SELECT
            g.new_resume_id,
            g.resume_id,
            g.preview_img_url,
            g.created_at AS generated_created_at,

            r.file_name,
            r.created_at AS resume_created_at,

            t.template_id,
            t.name AS template_name,
            t.preview_img,

            a.ats_score,
            a.created_at AS analysis_created_at,
            a.feedback,
            a.suggestions,
            a.analysis_match_score,
            a.job_vs_resume_analysis

        FROM generated_resumes g

        INNER JOIN resumes r
            ON g.resume_id = r.resume_id

        LEFT JOIN resume_templates t
            ON g.template_id = t.template_id

        LEFT JOIN LATERAL (
            SELECT
                ats_score,
                created_at,
                feedback,
                suggestions,
                analysis_match_score,
                job_vs_resume_analysis
            FROM resume_analysis
            WHERE resume_analysis.resume_id = r.resume_id
            ORDER BY created_at DESC
            LIMIT 1
        ) a ON TRUE

        WHERE r.user_id = :user_id

        ORDER BY g.created_at DESC
    """)

    with engine.begin() as conn:
        result = conn.execute(query, {"user_id": user_id})
        return result.mappings().all()
