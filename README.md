# DevTutor — agente LangChain con RAG sobre programación

Agente de IA que responde dudas de **C++, JavaScript y Python** usando una base de conocimiento propia (RAG),
consulta **Stack Overflow** cuando la pregunta sale de esa base, **guarda y permite eliminar cada conversación** y separa a los usuarios.

- Agente: LangChain `create_agent` + Gemini (Google AI Studio)
- RAG: PDFs → chunks → embeddings Gemini → **Supabase (Postgres + pgvector)**
- Herramienta externa: API pública de Stack Exchange (Stack Overflow)
- Memoria: `PostgresSaver` (LangGraph) con un `thread_id` por conversación
- Usuarios: Supabase Auth
- Interfaz: Streamlit · Despliegue: Streamlit Community Cloud

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> UI[Streamlit<br/>chat + lista de conversaciones]
    UI -->|login / registro| AUTH[Supabase Auth]
    UI --> AG[Agente LangChain<br/>create_agent + system prompt]
    AG -->|thread_id| CP[(PostgresSaver<br/>historial)]
    AG -->|@tool RAG| VS[(pgvector<br/>documents)]
    AG -->|@tool| SO[API Stack Overflow]
    AG --> LLM[Gemini 3.5-flash-lite]
    VS -.embeddings.-> EMB[Gemini Embedding]
    ING[scripts/ingest.py<br/>PDF → chunks → embeddings] --> VS
    UI --> CONV[(conversations<br/>id, user_id, título)]
