"""Conexión a Postgres (Supabase) y búsqueda vectorial con pgvector."""
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from core.config import require

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    """Pool único por proceso. Los kwargs son los que exige PostgresSaver."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            conninfo=require("DATABASE_URL"),
            min_size=1,
            max_size=5,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            open=True,
        )
    return _pool


def to_vector_literal(embedding: list[float]) -> str:
    return "[" + ",".join(f"{x:.7f}" for x in embedding) + "]"


def search_chunks(query_embedding: list[float], k: int) -> list[dict]:
    """Devuelve los k fragmentos más cercanos (distancia coseno). Consulta de solo lectura."""
    vec = to_vector_literal(query_embedding)
    sql = """
        select source, page, content, 1 - (embedding <=> %s::vector) as score
        from documents
        order by embedding <=> %s::vector
        limit %s
    """
    with get_pool().connection() as conn:
        return conn.execute(sql, (vec, vec, k)).fetchall()
