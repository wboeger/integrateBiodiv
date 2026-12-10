"""Autenticação por link mágico (destinatários) e sessão assinada (admin)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from web.config import (
    get_admin_api_token,
    get_admin_password,
    get_secret_key,
)
from web.db import now_iso

PORTAL_COOKIE = "ctfb_portal_sess"
ADMIN_COOKIE = "ctfb_admin_sess"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 dias
ADMIN_MAX_AGE = 60 * 60 * 12  # 12 horas


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_secret_key(), salt="integrateBiodiv-portal-v1")


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_magic_token(
    conn: sqlite3.Connection,
    destinatario_id: str,
    valid_days: int = 90,
    rotulo: str = "rodada",
) -> str:
    raw = secrets.token_urlsafe(32)
    exp = (datetime.now(timezone.utc) + timedelta(days=valid_days)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    conn.execute(
        """
        INSERT INTO tokens_acesso (destinatario_id, token_hash, criado_em, expira_em, revogado, rotulo)
        VALUES (?, ?, ?, ?, 0, ?)
        """,
        (destinatario_id, hash_token(raw), now_iso(), exp, rotulo),
    )
    return raw


def verify_magic_token(conn: sqlite3.Connection, raw_token: str) -> str | None:
    if not raw_token or len(raw_token) < 16:
        return None
    row = conn.execute(
        """
        SELECT id, destinatario_id, expira_em, revogado
        FROM tokens_acesso
        WHERE token_hash = ?
        """,
        (hash_token(raw_token),),
    ).fetchone()
    if not row or row["revogado"]:
        return None
    if row["expira_em"] < now_iso():
        return None
    conn.execute(
        "UPDATE tokens_acesso SET ultimo_uso_em = ? WHERE id = ?",
        (now_iso(), row["id"]),
    )
    return str(row["destinatario_id"])


def revoke_tokens_for_dest(conn: sqlite3.Connection, destinatario_id: str) -> int:
    cur = conn.execute(
        "UPDATE tokens_acesso SET revogado = 1 WHERE destinatario_id = ? AND revogado = 0",
        (destinatario_id,),
    )
    return cur.rowcount


def list_active_token_counts(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT destinatario_id,
               COUNT(*) AS ativos,
               MAX(ultimo_uso_em) AS ultimo_uso
        FROM tokens_acesso
        WHERE revogado = 0 AND expira_em >= ?
        GROUP BY destinatario_id
        """,
        (now_iso(),),
    ).fetchall()
    return {
        r["destinatario_id"]: {"ativos": r["ativos"], "ultimo_uso": r["ultimo_uso"]}
        for r in rows
    }


def sign_portal_session(destinatario_id: str) -> str:
    return _serializer().dumps({"role": "portal", "dest_id": destinatario_id})


def verify_portal_session(cookie_value: str | None) -> str | None:
    if not cookie_value:
        return None
    try:
        data = _serializer().loads(cookie_value, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    if isinstance(data, dict) and data.get("role") == "portal" and data.get("dest_id"):
        return str(data["dest_id"])
    return None


def sign_admin_session() -> str:
    return _serializer().dumps({"role": "admin"})


def verify_admin_session(cookie_value: str | None) -> bool:
    if not cookie_value:
        return False
    try:
        data = _serializer().loads(cookie_value, max_age=ADMIN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return False
    return isinstance(data, dict) and data.get("role") == "admin"


def verify_admin_password(password: str) -> bool:
    expected = get_admin_password()
    if not expected:
        return False
    return hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8"))


def verify_api_bearer(auth_header: str | None) -> bool:
    if not auth_header or not auth_header.startswith("Bearer "):
        return False
    token = auth_header[7:].strip()
    expected = get_admin_api_token()
    if not expected:
        return False
    return hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8"))
