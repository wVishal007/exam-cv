from dataclasses import dataclass

from config.settings import settings
from database.db import engine, text
from llms.embeddings import embed_query, to_pgvector


@dataclass(frozen=True)
class Chunk:
    chunk_id: int
    source: str
    title: str
    content: str
    similarity: float


def retrieve(query: str, top_k: int | None = None) -> list[Chunk]:
    """Nearest chunks by cosine similarity, dropping weak matches."""
    k = settings.RAG_TOP_K if top_k is None else top_k
    with_vector = {"q": to_pgvector(embed_query(query)), "k": k}
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT c.chunk_id, d.source, d.title, c.content,
                       1 - (c.embedding <=> CAST(:q AS vector)) AS similarity
                FROM kb_chunks c
                JOIN kb_documents d ON d.document_id = c.document_id
                ORDER BY c.embedding <=> CAST(:q AS vector)
                LIMIT :k
            """),
            with_vector,
        ).mappings().all()
    return [Chunk(**row) for row in rows if row["similarity"] >= settings.RAG_MIN_SIMILARITY]
