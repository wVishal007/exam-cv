import tempfile
from pathlib import Path

import fitz


def generate_pdf_preview(*, pdf_path: str | Path, artifact_id: str) -> Path:
    """Render page one of a PDF to a uniquely named PNG and return its path."""
    preview_dir = Path(tempfile.gettempdir()) / "output" / "resume-previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    preview_path = preview_dir / f"resume_{artifact_id}.png"

    document = fitz.open(str(pdf_path))
    try:
        if document.page_count == 0:
            raise ValueError("Generated PDF contains no pages.")

        page = document[0]
        pixmap = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
        pixmap.save(str(preview_path))
    finally:
        document.close()

    return preview_path
