"""Registro e inicio de sesión con Supabase Auth.

Se crea un cliente nuevo por operación para no compartir sesiones entre usuarios del mismo proceso.
"""
from supabase import create_client

from core.config import require


def _client():
    return create_client(require("SUPABASE_URL"), require("SUPABASE_ANON_KEY"))


def sign_up(email: str, password: str) -> dict:
    res = _client().auth.sign_up({"email": email, "password": password})
    if res.user is None:
        raise ValueError("No se pudo crear la cuenta.")
    needs_confirmation = res.session is None
    return {"id": res.user.id, "email": res.user.email, "needs_confirmation": needs_confirmation}


def sign_in(email: str, password: str) -> dict:
    res = _client().auth.sign_in_with_password({"email": email, "password": password})
    return {"id": res.user.id, "email": res.user.email}
