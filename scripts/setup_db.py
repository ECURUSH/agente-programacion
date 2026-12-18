"""Crea tablas, extensión pgvector, tablas del checkpointer y activa RLS en ellas.

Uso:  python -m scripts.setup_db
"""
from pathlib import Path

from langgraph.checkpoint.postgres import PostgresSaver

from core.db import get_pool

CHECKPOINT_TABLES = ["checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"]


def main() -> None:
    pool = get_pool()
    schema = (Path(__file__).resolve().parent.parent / "sql" / "schema.sql").read_text(encoding="utf-8")
    with pool.connection() as conn:
        for stmt in schema.split(";"):
            if stmt.strip():
                conn.execute(stmt)
    print("✔ Esquema de documentos y conversaciones creado")

    PostgresSaver(pool).setup()
    print("✔ Tablas del checkpointer creadas")

    
    with pool.connection() as conn:
        for table in CHECKPOINT_TABLES:
            conn.execute(f"alter table public.{table} enable row level security")
    print("✔ RLS activado en las tablas del checkpointer")


if __name__ == "__main__":
    main()
