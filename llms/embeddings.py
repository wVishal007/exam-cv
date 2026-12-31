from functools import lru_cache

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from config.settings import settings

EMBEDDING_DIMENSIONS = 768  # must match vector(768) in chat_rag.sql


@lru_cache(maxsize=1)
def _client() -> GoogleGenerativeAIEmbeddings:
    if not settings.GOOGLE_API_KEY:
        raise RuntimeError("GOOGLE_API_KEY is required for embeddings.")
    return GoogleGenerativeAIEmbeddings(
        model=settings.EMBEDDING_MODEL, api_key=settings.GOOGLE_API_KEY
    )


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _client().embed_documents(
        texts,
        task_type="RETRIEVAL_DOCUMENT",
        output_dimensionality=EMBEDDING_DIMENSIONS,
    )


def embed_query(text: str) -> list[float]:
    return _client().embed_query(
        text,
        task_type="RETRIEVAL_QUERY",
        output_dimensionality=EMBEDDING_DIMENSIONS,
    )


def to_pgvector(values: list[float]) -> str:
    if len(values) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Expected {EMBEDDING_DIMENSIONS}-dimensional embeddings, got {len(values)}. "
            "Check EMBEDDING_MODEL against vector(768) in the schema."
        )
    return "[" + ",".join(f"{v:.8f}" for v in values) + "]"
