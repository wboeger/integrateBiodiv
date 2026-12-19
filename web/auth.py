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
    *,
    escopo_taxon: str | None = None,
    delegado_por_id: str | None = None,
    delegado_nome: str | None = None,
    delegado_email: str | None = None,
    delegado_nota: str | None = None,
) -> str:
    raw = secrets.token_urlsafe(32)
    exp = (datetime.now(timezone.utc) + timedelta(days=valid_days)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    conn.execute(
        """
        INSERT INTO tokens_acesso (
            destinatario_id, token_hash, criado_em, expira_em, revogado, rotulo,
            escopo_taxon, delegado_por_id, delegado_nome, delegado_email, delegado_nota
        )
        VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)
        """,
        (
            destinatario_id,
            hash_token(raw),
            now_iso(),
            exp,
            rotulo,
            (escopo_taxon or "").strip() or None,
            (delegado_por_id or "").strip() or None,
            (delegado_nome or "").strip() or None,
            (delegado_email or "").strip() or None,
            (delegado_nota or "").strip() or None,
        ),
    )
    return raw


def verify_magic_token_info(conn: sqlite3.Connection, raw_token: str) -> dict[str, Any] | None:
    if not raw_token or len(raw_token) < 16:
        return None
    row = conn.execute(
        """
        SELECT id, destinatario_id, expira_em, revogado,
               escopo_taxon, delegado_por_id, delegado_nome, delegado_email, delegado_nota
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
    return {
        "token_id": int(row["id"]),
        "dest_id": str(row["destinatario_id"]),
        "escopo_taxon": row["escopo_taxon"] or "",
        "delegado_por_id": row["delegado_por_id"] or "",
        "delegado_nome": row["delegado_nome"] or "",
        "delegado_email": row["delegado_email"] or "",
        "delegado_nota": row["delegado_nota"] or "",
    }


def verify_magic_token(conn: sqlite3.Connection, raw_token: str) -> str | None:
    info = verify_magic_token_info(conn, raw_token)
    return info["dest_id"] if info else None


def list_delegated_tokens(
    conn: sqlite3.Connection,
    delegado_por_id: str,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, escopo_taxon, delegado_nome, delegado_email, delegado_nota,
               criado_em, expira_em, ultimo_uso_em, revogado
        FROM tokens_acesso
        WHERE delegado_por_id = ?
        ORDER BY criado_em DESC
        LIMIT 50
        """,
        (delegado_por_id,),
    ).fetchall()
    now = now_iso()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        d["ativo"] = (not d["revogado"]) and (d["expira_em"] >= now)
        out.append(d)
    return out


def revoke_delegated_token(
    conn: sqlite3.Connection,
    token_id: int,
    delegado_por_id: str,
) -> bool:
    cur = conn.execute(
        "UPDATE tokens_acesso SET revogado = 1 WHERE id = ? AND delegado_por_id = ? AND revogado = 0",
        (token_id, delegado_por_id),
    )
    return cur.rowcount > 0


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


def sign_portal_session(
    destinatario_id: str,
    delegation: dict[str, Any] | None = None,
) -> str:
    payload: dict[str, Any] = {"role": "portal", "dest_id": destinatario_id}
    if delegation and delegation.get("escopo_taxon"):
        payload["escopo_taxon"] = str(delegation["escopo_taxon"])
        payload["delegado_por_id"] = str(delegation.get("delegado_por_id") or "")
        payload["delegado_nome"] = str(delegation.get("delegado_nome") or "")
        payload["delegado_email"] = str(delegation.get("delegado_email") or "")
        payload["delegado_nota"] = str(delegation.get("delegado_nota") or "")
    return _serializer().dumps(payload)


def verify_portal_session_info(cookie_value: str | None) -> dict[str, Any] | None:
    if not cookie_value:
        return None
    try:
        data = _serializer().loads(cookie_value, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    if isinstance(data, dict) and data.get("role") == "portal" and data.get("dest_id"):
        return {
            "dest_id": str(data["dest_id"]),
            "escopo_taxon": str(data.get("escopo_taxon") or ""),
            "delegado_por_id": str(data.get("delegado_por_id") or ""),
            "delegado_nome": str(data.get("delegado_nome") or ""),
            "delegado_email": str(data.get("delegado_email") or ""),
            "delegado_nota": str(data.get("delegado_nota") or ""),
        }
    return None


def verify_portal_session(cookie_value: str | None) -> str | None:
    info = verify_portal_session_info(cookie_value)
    return info["dest_id"] if info else None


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
