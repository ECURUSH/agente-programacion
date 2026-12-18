"""Conversaciones por usuario. El id de la conversación es el thread_id del checkpointer.

Toda consulta filtra por user_id: un usuario nunca puede listar ni abrir conversaciones ajenas.
"""
import uuid

from core.db import get_pool


def create_conversation(user_id: str, title: str) -> str:
    conv_id = str(uuid.uuid4())
    with get_pool().connection() as conn:
        conn.execute(
            "insert into conversations (id, user_id, title) values (%s::uuid, %s::uuid, %s)",
            (conv_id, user_id, title[:80] or "Nueva conversación"),
        )
    return conv_id


def list_conversations(user_id: str, limit: int = 50) -> list[dict]:
    with get_pool().connection() as conn:
        return conn.execute(
            "select id::text as id, title, updated_at from conversations "
            "where user_id = %s::uuid order by updated_at desc limit %s",
            (user_id, limit),
        ).fetchall()


def get_conversation(user_id: str, conv_id: str) -> dict | None:
    """Devuelve la conversación solo si pertenece al usuario."""
    try:
        uuid.UUID(conv_id)
    except ValueError:
        return None
    with get_pool().connection() as conn:
        return conn.execute(
            "select id::text as id, title from conversations where id = %s::uuid and user_id = %s::uuid",
            (conv_id, user_id),
        ).fetchone()


def touch_conversation(user_id: str, conv_id: str) -> None:
    with get_pool().connection() as conn:
        conn.execute(
            "update conversations set updated_at = now() where id = %s::uuid and user_id = %s::uuid",
            (conv_id, user_id),
        )

def delete_conversation(user_id: str, conversation_id: str) -> None:
    """Elimina una conversación perteneciente al usuario."""
    from core.db import get_pool

    with get_pool().connection() as conn:
        conn.execute(
            "delete from conversations where id = %s and user_id = %s",
            (conversation_id, user_id),
        )