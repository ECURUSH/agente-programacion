"""Interfaz web (Streamlit): login, lista de conversaciones, chat con citas."""
import streamlit as st

from core import auth
from core.agent import build_agent
from core.conversations import (
    create_conversation,
    delete_conversation,
    get_conversation,
    list_conversations,
    touch_conversation,
)
from core.history import history_from_messages

st.set_page_config(page_title="DevTutor", page_icon="💻", layout="wide")


@st.cache_resource(show_spinner="Iniciando el agente…")
def get_agent():
    return build_agent()


def load_history(thread_id: str) -> list[dict]:
    state = get_agent().get_state({"configurable": {"thread_id": thread_id}})
    return history_from_messages(state.values.get("messages", []))


def render_message(item: dict) -> None:
    with st.chat_message(item["role"]):
        st.markdown(item["text"])
        if item["sources"]:
            with st.expander("📚 Fuentes consultadas"):
                for src, page in item["sources"]:
                    st.markdown(f"- **{src}**, pág. {page}")


# ---------------------------------------------------------------- autenticación
if "user" not in st.session_state:
    st.title("💻 DevTutor")
    st.caption("Tutor de programación con RAG sobre apuntes de C++, manual de JavaScript y documentación de Python.")
    tab_login, tab_signup = st.tabs(["Iniciar sesión", "Registrarse"])
    with tab_login:
        with st.form("login"):
            email = st.text_input("Correo")
            password = st.text_input("Contraseña", type="password")
            if st.form_submit_button("Entrar"):
                try:
                    st.session_state.user = auth.sign_in(email.strip(), password)
                    st.rerun()
                except Exception:  # noqa: BLE001
                    st.error("Correo o contraseña incorrectos.")
    with tab_signup:
        with st.form("signup"):
            email = st.text_input("Correo", key="su_email")
            password = st.text_input("Contraseña (mínimo 6 caracteres)", type="password", key="su_pass")
            if st.form_submit_button("Crear cuenta"):
                try:
                    res = auth.sign_up(email.strip(), password)
                    if res["needs_confirmation"]:
                        st.success("Cuenta creada. Revisa tu correo para confirmarla y luego inicia sesión.")
                    else:
                        st.session_state.user = {"id": res["id"], "email": res["email"]}
                        st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"No se pudo crear la cuenta: {exc}")
    st.stop()

user = st.session_state.user

# ---------------------------------------------------------------- barra lateral
# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    st.markdown(f"👤 **{user['email']}**")
    if st.button("Cerrar sesión"):
        st.session_state.clear()
        st.rerun()
    st.divider()
    if st.button("➕ Nueva conversación", use_container_width=True):
        st.session_state.thread_id = None
        st.rerun()
    st.subheader("Mis conversaciones")
    for conv in list_conversations(user["id"]):
        active = conv["id"] == st.session_state.get("thread_id")
        label = ("▶ " if active else "") + conv["title"]
        col1, col2 = st.columns([0.82, 0.18])
        with col1:
            if st.button(
                label,
                key=f"conv_{conv['id']}",
                use_container_width=True,
                type="primary" if active else "secondary",
            ):
                st.session_state.thread_id = conv["id"]
                st.rerun()
        with col2:
            if st.button("🗑️", key=f"del_{conv['id']}", use_container_width=True, help="Eliminar conversación"):
                delete_conversation(user["id"], conv["id"])
                if active:
                    st.session_state.thread_id = None
                st.rerun()

# ---------------------------------------------------------------- chat
st.title("💻 DevTutor")
thread_id = st.session_state.get("thread_id")


if thread_id and not get_conversation(user["id"], thread_id):
    st.session_state.thread_id = thread_id = None

if thread_id:
    for item in load_history(thread_id):
        render_message(item)
else:
    st.info("Escribe tu primera pregunta para empezar una conversación nueva. "
            "Ejemplos: «¿Qué es un puntero en C++?», «Explica los closures en JavaScript», "
            "«¿Cómo funcionan los generadores en Python?».")

prompt = st.chat_input("Pregunta sobre C++, JavaScript o Python…")
if prompt:
    prompt = prompt[:4000]
    if not thread_id:
        thread_id = create_conversation(user["id"], prompt)
        st.session_state.thread_id = thread_id
    with st.chat_message("user"):
        st.markdown(prompt)
    try:
        with st.spinner("Pensando…"):
            get_agent().invoke(
                {"messages": [{"role": "user", "content": prompt}]},
                {"configurable": {"thread_id": thread_id}},
            )
        touch_conversation(user["id"], thread_id)
        st.rerun()
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            st.error("Se alcanzó el límite de uso de la API de Gemini. Espera un minuto e inténtalo de nuevo.")
        else:
            st.error(f"Ocurrió un error al consultar el agente: {type(exc).__name__}: {msg}")