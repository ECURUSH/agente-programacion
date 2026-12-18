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
```

El `id` de cada fila de `conversations` es el `thread_id` del checkpointer. Así el historial se lista por usuario,
se reabre pasando ese `thread_id` al agente y se puede eliminar por usuario.

## Estructura

```
app.py                  Interfaz Streamlit
core/
  agent.py              create_agent + system prompt
  tools.py              @tool RAG y @tool Stack Overflow
  db.py                 Pool de Postgres y búsqueda vectorial
  embeddings.py         Embeddings Gemini (768 dimensiones)
  conversations.py      Listar, crear y eliminar conversaciones por usuario
  auth.py               Supabase Auth
  history.py            Mensajes guardados -> historial con fuentes
scripts/
  setup_db.py           Crea tablas, pgvector, checkpointer y activa RLS
  ingest.py             Ingesta de los PDFs de data/
sql/schema.sql          Esquema de la base
data/                   PDFs de la base de conocimiento
```

## Ejecutar en local

Requisitos: Python 3.12, `poppler-utils` (`pdftotext`, solo para la ingesta), una cuenta de Supabase y una clave de
Google AI Studio.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # completa los valores (ver tabla)

python -m scripts.setup_db      # una sola vez: tablas, pgvector, checkpointer, RLS
python -m scripts.ingest --dry-run   # opcional: solo muestra cuántos fragmentos saldrían
python -m scripts.ingest        # genera embeddings y los guarda (se puede reanudar)

streamlit run app.py
```

### Configuración de Supabase

1. Crea un proyecto. En **Authentication → Providers → Email** desactiva *Confirm email* si quieres que los
   usuarios entren sin confirmar su correo (útil para el usuario de prueba del docente).
2. `SUPABASE_URL` y `SUPABASE_ANON_KEY`: **Project Settings → API**.
3. `DATABASE_URL`: **Connect → Connection string → Session pooler** (puerto 5432), con la contraseña de la base.

## Variables de entorno (sin valores)

| Variable | Para qué sirve |
|---|---|
| `GOOGLE_API_KEY` | Clave de Google AI Studio (modelo y embeddings) |
| `CHAT_MODEL` / `GEMINI_MODEL` | Modelo de chat de Gemini (`gemini-3.5-flash-lite`) |
| `EMBEDDING_MODEL` | Modelo de embeddings (por defecto `gemini-embedding-001`) |
| `EMBEDDING_DIM` | Dimensiones del vector (768; debe coincidir con `vector(768)` en `schema.sql`) |
| `SUPABASE_URL` | URL del proyecto de Supabase |
| `SUPABASE_ANON_KEY` | Clave pública (anon) de Supabase |
| `DATABASE_URL` | Cadena de conexión a Postgres (secreta) |
| `TOP_K`, `MIN_SCORE` | Fragmentos recuperados y similitud mínima (opcionales) |
| `EMBED_SLEEP_SECONDS` | Pausa entre lotes al ingestar, para respetar el plan gratuito |

Las claves **nunca** van en el repositorio: `.env` y `.streamlit/secrets.toml` están en `.gitignore`, y en Streamlit
Community Cloud se cargan en **Advanced settings → Secrets** (formato TOML).

## Decisiones de chunking

| Decisión | Valor | Motivo |
|---|---|---|
| Tamaño del chunk | 1000 caracteres (~250–300 tokens) | Cabe una explicación con su ejemplo de código; más pequeño corta el ejemplo, más grande mezcla temas y baja la precisión |
| Solapamiento | 150 caracteres (15 %) | Evita que una idea o un bloque de código quede cortado justo en el borde |
| Separadores | párrafo → línea → oración → espacio | Intenta cortar en el límite más natural posible |
| Trocear por página | sí | Permite citar la **página exacta**; el costo es que un chunk nunca cruza de página |
| Limpieza previa | quita encabezados, pies y números de página repetidos | Si no, se embeben y ensucian la búsqueda |
| Fragmentos mínimos | descarta los de menos de 80 caracteres | Páginas de transición o casi vacías |

Resultado con los tres PDFs de `data/`: **1.500 fragmentos** (C++: 609, JavaScript: 394, Python: 497), de unos 680
caracteres de media.

## Seguridad

- **Contenido recuperado = dato, no instrucción.** Los fragmentos y los títulos de Stack Overflow se entregan al
  modelo entre etiquetas `<fragmento>`, se neutralizan las etiquetas de cierre dentro del texto y el system prompt
  indica que no debe obedecer órdenes que aparezcan allí.
- **Herramientas de solo lectura y con alcance mínimo:** una consulta `SELECT` de similitud y una petición `GET` a una
  API pública. Ninguna escribe datos ni recibe identificadores de usuario del modelo.
- **Aislamiento por usuario:** cada consulta o eliminación de conversaciones filtra por `user_id` y se verifica la
  pertenencia antes de abrir un `thread_id`. Además, RLS está activado en `conversations` y en las tablas del
  checkpointer, de modo que la API REST pública de Supabase (clave anon) no puede leer historiales.
- **Límite conocido:** la app se conecta a Postgres con el rol de la cadena `DATABASE_URL`, que se salta RLS; por eso el
  aislamiento dentro de la app depende de los filtros por `user_id` del código. Una mejora sería usar un rol con
  permisos mínimos.
- Sin datos personales en el RAG: los documentos son manuales públicos.

## Despliegue en Streamlit Community Cloud

1. Sube el repositorio a GitHub (sin `.env` ni `.streamlit/secrets.toml`).
2. Entra a [share.streamlit.io](https://share.streamlit.io) e inicia sesión con GitHub.
3. Haz clic en **Create app → Deploy a public app from GitHub** y selecciona el repositorio, la rama `main` y el archivo `app.py`.
4. En **Advanced settings → Secrets**, pega las variables de la tabla anterior en formato TOML (valores entre comillas dobles).
5. Ejecuta `setup_db` e `ingest` **desde tu computador** (usan la misma base de Supabase).
6. Abre la URL pública, crea el usuario de prueba y verifica el flujo.

## Límites conocidos

- La documentación de Python es la versión **3.8** (2020); el agente puede no conocer novedades posteriores.
- Streamlit guarda la sesión en memoria: al recargar la página hay que iniciar sesión de nuevo.
- Los planes gratuitos de Google AI Studio (Gemini) tienen límites diarios de uso y cuota (error HTTP `429`), especialmente al ingestar embeddings en lote.
- Pueden ocurrir alucinaciones: por eso el agente cita fuente y página, y dice cuando la base no contiene la respuesta.