"""Embeddings con Gemini. Se usan 768 dimensiones para poder indexar con HNSW en pgvector."""
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from core.config import EMBEDDING_DIM, EMBEDDING_MODEL, require

_client: GoogleGenerativeAIEmbeddings | None = None


def _get() -> GoogleGenerativeAIEmbeddings:
    global _client
    if _client is None:
        model = EMBEDDING_MODEL if EMBEDDING_MODEL.startswith("models/") else f"models/{EMBEDDING_MODEL}"
        _client = GoogleGenerativeAIEmbeddings(model=model, google_api_key=require("GOOGLE_API_KEY"))
    return _client


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _get().embed_documents(
        texts, task_type="RETRIEVAL_DOCUMENT", output_dimensionality=EMBEDDING_DIM
    )


def embed_query(text: str) -> list[float]:
    return _get().embed_query(
        text, task_type="RETRIEVAL_QUERY", output_dimensionality=EMBEDDING_DIM
    )
