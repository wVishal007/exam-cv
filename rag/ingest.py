"""Index knowledge_base/*.md into Postgres. Run: python -m rag.ingest

CLI only on purpose: no upload endpoint means users cannot poison the index.
"""

import hashlib
from pathlib import Path

from database.db import engine, text
from llms.embeddings import embed_documents, to_pgvector
from rag.chunking import chunk_markdown

KB_DIR = Path(__file__).resolve().parents[1] / "knowledge_base"


def ingest(kb_dir: Path = KB_DIR) -> None:
    files = sorted(kb_dir.glob("*.md"))
    if not files:
        raise SystemExit(f"No .md files in {kb_dir}; index left unchanged.")

    for path in files:
        content = path.read_text(encoding="utf-8-sig")
        if not content.strip():
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM kb_documents WHERE source = :s"), {"s": path.name}
                )
            print(f"removed   {path.name} (empty)")
            continue
        digest = hashlib.sha256(content.encode()).hexdigest()
        with engine.begin() as conn:
            old = conn.execute(
                text("SELECT content_hash FROM kb_documents WHERE source = :s"),
                {"s": path.name},
            ).scalar_one_or_none()
        if old == digest:
            print(f"unchanged  {path.name}")
            continue

        chunks = chunk_markdown(content)
        vectors = embed_documents(chunks)
        title = content.lstrip().splitlines()[0].lstrip("# ").strip()

        with engine.begin() as conn:
            document_id = conn.execute(
                text("""
                    INSERT INTO kb_documents (source, title, content_hash)
                    VALUES (:s, :t, :h)
                    ON CONFLICT (source) DO UPDATE
                    SET title = EXCLUDED.title, content_hash = EXCLUDED.content_hash,
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING document_id
                """),
                {"s": path.name, "t": title, "h": digest},
            ).scalar_one()
            conn.execute(
                text("DELETE FROM kb_chunks WHERE document_id = :d"), {"d": document_id}
            )
            for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
                conn.execute(
                    text("""
                        INSERT INTO kb_chunks (document_id, chunk_index, content, embedding)
                        VALUES (:d, :i, :c, CAST(:e AS vector))
                    """),
                    {"d": document_id, "i": index, "c": chunk, "e": to_pgvector(vector)},
                )
        print(f"indexed    {path.name} ({len(chunks)} chunks)")

    with engine.begin() as conn:  # drop documents whose file was removed
        conn.execute(
            text("DELETE FROM kb_documents WHERE NOT (source = ANY(:names))"),
            {"names": [p.name for p in files]},
        )


if __name__ == "__main__":
    ingest()
