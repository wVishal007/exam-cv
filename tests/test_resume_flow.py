import asyncio
import subprocess
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile

from api.routes import resume as routes
from database.operations.credits import CreditReservation
import utils.cloudinary_upload as cloudinary_upload
import utils.latex_compiler as latex_compiler

ANALYSIS = {
    "ats_score": 78,
    "feedback": "Clear impact.",
    "suggestions": "Add role terms.",
    "job_vs_resume_analysis": "Two terms missing.",
    "analysis_match_score": 64,
    "latex_code": "\\documentclass{article}\\begin{document}Resume\\end{document}",
    "has_job_description": False,
    "analysis_reused": False,
}


def make_upload() -> UploadFile:
    return UploadFile(filename="resume.pdf", file=BytesIO(b"%PDF-1.4 fake"))


def happy_artifacts(monkeypatch, tmp_path: Path, calls: dict) -> None:
    pdf_path = tmp_path / "generated.pdf"
    preview_path = tmp_path / "generated.png"

    monkeypatch.setattr(routes, "get_analyzer_model_id", lambda: 1)
    monkeypatch.setattr(routes, "get_rewrite_model_id", lambda: 2)
    monkeypatch.setattr(
        routes,
        "_extract_resume_text",
        lambda **_: ("extracted resume text", "resume.pdf"),
    )
    monkeypatch.setattr(routes, "rewrite_resume", lambda **_: dict(ANALYSIS))

    def fake_compile(**kwargs):
        calls["artifact_id"] = kwargs["artifact_id"]
        pdf_path.write_bytes(b"%PDF-1.4 generated")
        return pdf_path

    def fake_preview(**kwargs):
        preview_path.write_bytes(b"png")
        return preview_path

    def fake_upload(*, image_path, public_id):
        calls["public_id"] = public_id
        calls["image_path"] = image_path
        return "https://example.test/preview.png"

    def fake_save(**kwargs):
        calls["save"] = kwargs
        return 12, 34, 56

    monkeypatch.setattr(routes, "generate_pdf_from_latex", fake_compile)
    monkeypatch.setattr(routes, "generate_pdf_preview", fake_preview)
    monkeypatch.setattr(routes, "upload_resume_preview", fake_upload)
    monkeypatch.setattr(routes, "save_rewrite_result", fake_save)

    # Mock credit operations
    mock_reservation = CreditReservation(
        user_id=7,
        operation="rewrite",
        transaction_id=999,
        entitlement="unlimited",
        amount=0,
        balance_after=0,
    )
    monkeypatch.setattr(routes, "reserve_credit", lambda u, op: mock_reservation)
    monkeypatch.setattr(routes, "_commit_usage", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_release_failed", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "get_user_analysis", lambda *a, **kw: None)


def test_rewrite_uses_generated_id_and_unique_preview(monkeypatch, tmp_path):
    calls: dict = {}
    happy_artifacts(monkeypatch, tmp_path, calls)

    result = asyncio.run(
        routes.rewrite_resume_route(
            file=make_upload(),
            job_description="",
            template_id=3,
            analysis_id=0,
            source_resume_id=0,
            user_id=7,
        )
    )

    assert result["new_resume_id"] == 56
    assert result["resume_id"] == 12
    assert result["pdf_url"] == "/generated-rewrites/56/pdf"
    assert calls["public_id"] == f"resume_{calls['artifact_id']}"
    assert calls["public_id"] != "resume_12"
    assert calls["save"]["user_id"] == 7
    assert calls["save"]["analyzer_model_id"] == 1
    assert calls["save"]["rewrite_model_id"] == 2
    assert not Path(calls["image_path"]).exists()


def test_failed_compile_persists_nothing(monkeypatch, tmp_path):
    calls: dict = {}
    happy_artifacts(monkeypatch, tmp_path, calls)

    def fail_compile(**_):
        raise RuntimeError("LaTeX compilation failed")

    monkeypatch.setattr(routes, "generate_pdf_from_latex", fail_compile)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            routes.rewrite_resume_route(
                file=make_upload(),
                job_description="",
                template_id=3,
                analysis_id=0,
                source_resume_id=0,
                user_id=7,
            )
        )

    assert exc.value.status_code == 500
    assert "save" not in calls
    assert "public_id" not in calls


def test_generated_pdf_route_uses_generated_id(monkeypatch):
    monkeypatch.setattr(
        routes,
        "get_generated_resume_pdf_by_id",
        lambda *, new_resume_id, user_id: b"%PDF-exact" if new_resume_id == 77 else None,
    )

    response = asyncio.run(routes.get_generated_rewrite_pdf_route(new_resume_id=77, user_id=1))
    assert response.body == b"%PDF-exact"
    assert 'filename="resume_77.pdf"' in response.headers["content-disposition"]

    with pytest.raises(HTTPException) as exc:
        asyncio.run(routes.get_generated_rewrite_pdf_route(new_resume_id=78, user_id=1))
    assert exc.value.status_code == 404


def test_preview_upload_does_not_overwrite(monkeypatch):
    called: dict = {}

    def fake_upload(path, **kwargs):
        called.update(kwargs)
        return {"secure_url": "https://example.test/preview.png"}

    monkeypatch.setattr(cloudinary_upload.cloudinary.uploader, "upload", fake_upload)

    url = cloudinary_upload.upload_resume_preview(
        image_path="preview.png",
        public_id="resume_unique_artifact",
    )

    assert url == "https://example.test/preview.png"
    assert called["public_id"] == "resume_unique_artifact"
    assert called["overwrite"] is False


def test_pdflatex_has_a_timeout(monkeypatch):
    seen: dict = {}

    def fake_run(*args, **kwargs):
        seen.update(kwargs)
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(latex_compiler.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="timed out"):
        latex_compiler.generate_pdf_from_latex(
            latex_code="\\documentclass{article}",
            source_file_name="my resume.pdf",
            artifact_id="artifact",
        )

    assert seen["timeout"] == latex_compiler.PDFLATEX_TIMEOUT_SECONDS
