"""Convierte los mensajes guardados por el checkpointer en elementos listos para mostrar."""
import re

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.tools import RAG_TOOL_NAME

SOURCE_RE = re.compile(r"Fuente: (.+?), pág\. (\d+)")


def msg_text(content) -> str:
    """Gemini puede devolver el contenido como texto o como lista de bloques."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts)


def history_from_messages(messages) -> list[dict]:
    """[{role, text, sources}]: las fuentes de la herramienta RAG se asocian a la respuesta final."""
    items, pending = [], []
    for m in messages:
        if isinstance(m, HumanMessage):
            items.append({"role": "user", "text": msg_text(m.content), "sources": []})
            pending = []
        elif isinstance(m, ToolMessage) and m.name == RAG_TOOL_NAME:
            for src, page in SOURCE_RE.findall(msg_text(m.content)):
                if (src, page) not in pending:
                    pending.append((src, page))
        elif isinstance(m, AIMessage) and not m.tool_calls and msg_text(m.content).strip():
            items.append({"role": "assistant", "text": msg_text(m.content), "sources": pending})
            pending = []
    return items
