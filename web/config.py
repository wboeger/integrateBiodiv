"""Configuração do portal via variáveis de ambiente."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
REPO_DIR = BASE_DIR.parent


def get_data_dir() -> Path:
    raw = os.environ.get("PORTAL_DATA_DIR")
    if raw:
        return Path(raw)
    return REPO_DIR / ".portal_data"


def get_db_path() -> Path:
    return get_data_dir() / "portal.sqlite3"


def get_rounds_dir() -> Path:
    return get_data_dir() / "rodadas"


def get_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    key_file = get_data_dir() / ".secret_key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    generated = secrets.token_urlsafe(32)
    key_file.write_text(generated, encoding="utf-8")
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return generated


def get_admin_password() -> str:
    return os.environ.get("ADMIN_PASSWORD", "admin-local")


def get_admin_api_token() -> str:
    return os.environ.get("ADMIN_API_TOKEN") or get_admin_password()


def get_base_url() -> str:
    env_url = os.environ.get("BASE_URL", "").strip()
    railway_domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
    is_railway = bool(os.environ.get("RAILWAY_ENVIRONMENT") or railway_domain)

    # Em produção no Railway, ignora eventual BASE_URL=http://localhost:... herdado de .env local
    if is_railway and env_url and ("localhost" in env_url or "127.0.0.1" in env_url):
        env_url = ""

    url = env_url or railway_domain
    if url and not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url.rstrip("/")


def is_secure_cookie() -> bool:
    if os.environ.get("COOKIE_SECURE", "").lower() in ("1", "true", "yes"):
        return True
    return bool(os.environ.get("RAILWAY_ENVIRONMENT"))


def get_resend_api_key() -> str:
    return os.environ.get("RESEND_API_KEY", "").strip()


def get_mail_from() -> str:
    return os.environ.get("MAIL_FROM", "Recomendações CTFB <no-reply@example.org>").strip()
