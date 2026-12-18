import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PDFLATEX_TIMEOUT_SECONDS = 120


def generate_pdf_from_latex(
    latex_code: str,
    source_file_name: str,
    artifact_id: str,
) -> Path:
    """Compile LaTeX into a uniquely named PDF and return its path."""
    temp_dir = Path(tempfile.mkdtemp(prefix="resume-tex-"))
    output_dir = Path(tempfile.gettempdir()) / "output" / "resumes"
    output_dir.mkdir(parents=True, exist_ok=True)

    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(source_file_name).stem).strip("._")
    file_name = stem or "resume"
    tex_file = temp_dir / f"{file_name}.tex"
    pdf_file = temp_dir / f"{file_name}.pdf"

    try:
        tex_file.write_text(latex_code, encoding="utf-8")

        try:
            result = subprocess.run(
                [
                    "pdflatex",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    tex_file.name,
                ],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                timeout=PDFLATEX_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"LaTeX compilation timed out after {PDFLATEX_TIMEOUT_SECONDS}s."
            ) from exc

        if result.returncode != 0 or not pdf_file.exists():
            raise RuntimeError(
                f"LaTeX compilation failed:\n{result.stdout}\n{result.stderr}"
            )

        destination_pdf = output_dir / f"resume_{artifact_id}.pdf"
        destination_tex = output_dir / f"resume_{artifact_id}.tex"
        shutil.copy2(pdf_file, destination_pdf)
        shutil.copy2(tex_file, destination_tex)
        return destination_pdf
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
