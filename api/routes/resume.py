import logging
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from cloudinary.exceptions import Error as CloudinaryError
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.exc import SQLAlchemyError

from agents.analyzer_agent import get_analyzer_model_id
from agents.resume_rewrite_agent import get_rewrite_model_id
from api.controllers.resume import analyze_resume, deep_match_resume, rewrite_resume
from api.routes.auth import get_current_user
from config.settings import settings
from database.operations.generate_resume import (
    get_generated_resume_pdf,
    get_generated_resume_pdf_by_id,
    get_rewrite_history,
)
from database.operations.resume_analysis import get_analysis_history, get_user_analysis
from database.operations.resume_flow import save_analysis_result, save_rewrite_result
from database.operations.resume_templates import get_templates
from services.credits import commit_operation, fail_operation, reserve_credit
from utils.cloudinary_upload import delete_resume_preview, upload_resume_preview
from utils.latex_compiler import generate_pdf_from_latex
from utils.pdf_preview import generate_pdf_preview
from utils.pdf_read import extract_resume_text

logger = logging.getLogger(__name__)
router = APIRouter()


def _validate_pdf_upload(file: UploadFile) -> None:
    filename = (file.filename or "").lower()
    if not filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF resumes are supported.")


async def _save_upload_to_temp_pdf(file: UploadFile) -> str:
    _validate_pdf_upload(file)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        temp.write(content)
        return temp.name


def _extract_resume_text(*, temp_path: str, filename: str | None) -> tuple[str, str]:
    try:
        data = extract_resume_text(temp_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    resume_text = data["resume_data"]
    resume_name = filename or data.get("file_name") or "resume.pdf"
    return resume_text, resume_name


def _remove_if_exists(path: Path | str | None) -> None:
    if path is None:
        return
    candidate = Path(path)
    try:
        candidate.unlink()
    except FileNotFoundError:
        pass


def _pop_usage(response: dict) -> list[dict[str, Any]]:
    usage = response.pop("ai_usage", [])
    return list(usage or [])


def _commit_usage(reservation, usage: list[dict[str, Any]], fallback_model_name: str) -> None:
    try:
        commit_operation(reservation, usage=usage, fallback_model_name=fallback_model_name)
    except Exception:
        # The user's operation already succeeded; accounting must not turn a
        # successful response into a failure. The gap is visible in logs.
        logger.exception("Could not record AI usage for %s", reservation.operation)


def _release_failed(reservation, reason: str) -> None:
    try:
        fail_operation(reservation, reason=reason)
    except Exception:
        logger.exception("Could not release credit reservation for %s", reservation.operation)


def _normalized_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip().casefold()


def _reusable_analysis(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "ats_score": int(row["ats_score"]),
        "feedback": row["feedback"],
        "suggestions": row["suggestions"],
        "job_vs_resume_analysis": row["job_vs_resume_analysis"],
        "analysis_match_score": int(row["analysis_match_score"]),
    }


@router.post("/analyze_resume")
async def analyze_resume_route(
    file: UploadFile = File(...),
    job_description: str = Form(""),
    user_id: int = Depends(get_current_user),
):
    reservation = reserve_credit(user_id, "analyze")
    temp_path = await _save_upload_to_temp_pdf(file)
    try:
        resume_text, resume_name = _extract_resume_text(
            temp_path=temp_path,
            filename=file.filename,
        )
        response = analyze_resume(data=resume_text, job_description=job_description)
        usage = _pop_usage(response)
        resume_id, analysis_id = save_analysis_result(
            user_id=user_id,
            file_name=resume_name,
            raw_text=resume_text,
            model_id=get_analyzer_model_id(),
            analysis=response,
        )
        _commit_usage(reservation, usage, settings.ANALYZER_MODEL)
        return {
            "resume_id": resume_id,
            "analysis_id": analysis_id,
            "has_job_description": response["has_job_description"],
            "ats_score": response["ats_score"],
            "feedback": response["feedback"],
            "suggestions": response["suggestions"],
            "job_vs_resume_analysis": response["job_vs_resume_analysis"],
            "analysis_match_score": response["analysis_match_score"],
        }
    except Exception:
        _release_failed(reservation, "analysis failed")
        raise
    finally:
        _remove_if_exists(temp_path)


@router.post("/deep_match")
async def deep_match_route(
    file: UploadFile | None = File(None),
    analysis_id: int = Form(0),
    job_description: str = Form(""),
    user_id: int = Depends(get_current_user),
):
    """Opt-in detailed JD analysis. Reuses the stored resume when possible."""
    reservation = reserve_credit(user_id, "deep_match")
    temp_path: str | None = None
    try:
        source_resume_id: int | None = None
        if analysis_id:
            row = get_user_analysis(analysis_id=analysis_id, user_id=user_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Analysis not found.")
            resume_text = row["raw_text"]
            source_resume_id = int(row["resume_id"])
        elif file is not None:
            temp_path = await _save_upload_to_temp_pdf(file)
            resume_text, _ = _extract_resume_text(
                temp_path=temp_path,
                filename=file.filename,
            )
        else:
            raise HTTPException(
                status_code=400,
                detail="Upload a resume or provide an analysis_id for Deep Match.",
            )

        response = deep_match_resume(data=resume_text, job_description=job_description)
        usage = _pop_usage(response)
        _commit_usage(reservation, usage, settings.DEEP_MATCH_MODEL)
        return {
            "analysis_id": analysis_id or None,
            "resume_id": source_resume_id,
            **response,
        }
    except Exception:
        _release_failed(reservation, "Deep Match failed")
        raise
    finally:
        _remove_if_exists(temp_path)


@router.post("/rewrite_resume")
async def rewrite_resume_route(
    file: UploadFile = File(...),
    job_description: str = Form(""),
    template_id: int = Form(...),
    analysis_id: int = Form(0),
    source_resume_id: int = Form(0),
    user_id: int = Depends(get_current_user),
):
    reservation = reserve_credit(user_id, "rewrite")
    artifact_id = uuid.uuid4().hex
    public_id = f"resume_{artifact_id}"
    preview_img_url: str | None = None
    pdf_path: Path | None = None
    preview_path: Path | None = None
    temp_path = await _save_upload_to_temp_pdf(file)

    try:
        resume_text, resume_name = _extract_resume_text(
            temp_path=temp_path,
            filename=file.filename,
        )

        reused_analysis = None
        if analysis_id:
            row = get_user_analysis(
                analysis_id=analysis_id,
                user_id=user_id,
                source_resume_id=source_resume_id or None,
            )
            if row is None:
                raise HTTPException(status_code=400, detail="Analysis not found for this account.")
            if _normalized_text(row["raw_text"]) != _normalized_text(resume_text):
                raise HTTPException(
                    status_code=400,
                    detail="The uploaded resume does not match the saved analysis.",
                )
            reused_analysis = _reusable_analysis(row)

        response = rewrite_resume(
            data=resume_text,
            job_description=job_description,
            resume_format=template_id,
            analysis=reused_analysis,
        )
        usage = _pop_usage(response)

        pdf_path = generate_pdf_from_latex(
            latex_code=response["latex_code"],
            source_file_name=resume_name,
            artifact_id=artifact_id,
        )
        preview_path = generate_pdf_preview(
            pdf_path=pdf_path,
            artifact_id=artifact_id,
        )
        preview_img_url = upload_resume_preview(
            image_path=str(preview_path),
            public_id=public_id,
        )
        resume_id, used_analysis_id, new_resume_id = save_rewrite_result(
            user_id=user_id,
            file_name=resume_name,
            raw_text=resume_text,
            analyzer_model_id=get_analyzer_model_id(),
            rewrite_model_id=get_rewrite_model_id(),
            template_id=template_id,
            analysis=response,
            latex_code=response["latex_code"],
            preview_img_url=preview_img_url,
            pdf_data=pdf_path.read_bytes(),
            source_resume_id=int(row["resume_id"]) if reused_analysis else None,
            analysis_id=analysis_id if reused_analysis else None,
        )
        _commit_usage(reservation, usage, settings.REWRITE_MODEL)

        return {
            "new_resume_id": new_resume_id,
            "resume_id": resume_id,
            "analysis_id": used_analysis_id,
            "analysis_reused": response["analysis_reused"],
            "has_job_description": response["has_job_description"],
            "ats_score": response["ats_score"],
            "feedback": response["feedback"],
            "suggestions": response["suggestions"],
            "job_vs_resume_analysis": response["job_vs_resume_analysis"],
            "analysis_match_score": response["analysis_match_score"],
            "pdf_url": f"/generated-rewrites/{new_resume_id}/pdf",
            "preview_img_url": preview_img_url,
        }
    except RuntimeError as exc:
        _release_failed(reservation, "rewrite failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except CloudinaryError as exc:
        _release_failed(reservation, "preview upload failed")
        if preview_img_url is not None:
            try:
                delete_resume_preview(public_id)
            except CloudinaryError:
                logger.warning("Could not delete orphan preview %s", public_id)
        raise HTTPException(
            status_code=502,
            detail="Resume preview upload failed. Check Cloudinary configuration.",
        ) from exc
    except SQLAlchemyError as exc:
        _release_failed(reservation, "persistence failed")
        if preview_img_url is not None:
            try:
                delete_resume_preview(public_id)
            except CloudinaryError:
                logger.warning("Could not delete orphan preview %s", public_id)
        logger.exception("Failed to persist rewritten resume")
        raise HTTPException(status_code=500, detail="Could not save the rewritten resume.") from exc
    except Exception:
        _release_failed(reservation, "rewrite failed")
        raise
    finally:
        for path in (
            temp_path,
            pdf_path,
            pdf_path.with_suffix(".tex") if pdf_path else None,
            preview_path,
        ):
            _remove_if_exists(path)


@router.get("/analysis-history")
async def get_resume_analysis_history(user_id: int = Depends(get_current_user)):
    return get_analysis_history(user_id)


@router.get("/rewrite-history")
async def get_resume_rewrite_history(user_id: int = Depends(get_current_user)):
    return get_rewrite_history(user_id)


@router.get("/generated-rewrites/{new_resume_id}/pdf")
async def get_generated_rewrite_pdf_route(
    new_resume_id: int,
    user_id: int = Depends(get_current_user),
):
    """Download the exact rewrite identified by its generated row id."""
    pdf_bytes = get_generated_resume_pdf_by_id(
        new_resume_id=new_resume_id,
        user_id=user_id,
    )
    if pdf_bytes is None:
        raise HTTPException(status_code=404, detail="Generated resume PDF not found")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="resume_{new_resume_id}.pdf"'},
    )


@router.get("/generated-resumes/{resume_id}/pdf")
async def get_generated_resume_pdf_route(
    resume_id: int,
    user_id: int = Depends(get_current_user),
):
    """Deprecated source-id lookup kept for already-deployed frontend bundles."""
    pdf_bytes = get_generated_resume_pdf(resume_id=resume_id, user_id=user_id)
    if pdf_bytes is None:
        raise HTTPException(status_code=404, detail="Generated resume PDF not found")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="resume_{resume_id}.pdf"'},
    )


@router.get("/templates")
async def send_templates():
    return get_templates()
