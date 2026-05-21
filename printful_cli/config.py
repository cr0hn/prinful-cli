"""Gestión de configuración persistente para printful-cli."""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

# Cargar .env del directorio actual si existe
load_dotenv(dotenv_path=Path.cwd() / ".env", override=False)

CONFIG_DIR = Path.home() / ".config" / "printful-cli"
CONFIG_FILE = CONFIG_DIR / "config.json"
SESSION_FILE = CONFIG_DIR / "session.json"

_DEFAULTS = {
    "bearer_token": "",
    "store_id": "",
    "printful_url": "https://www.printful.com",
}


def _ensure_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    """Carga la configuración desde disco, env vars y valores por defecto."""
    _ensure_dir()
    data = dict(_DEFAULTS)

    if CONFIG_FILE.exists():
        try:
            data.update(json.loads(CONFIG_FILE.read_text()))
        except (json.JSONDecodeError, OSError):
            pass

    # Env vars tienen prioridad sobre el fichero
    if token := os.getenv("PRINTFUL_TOKEN"):
        data["bearer_token"] = token
    if store := os.getenv("PRINTFUL_STORE_ID"):
        data["store_id"] = store

    return data


def save_config(cfg: dict) -> None:
    """Persiste la configuración en disco."""
    _ensure_dir()
    current = load_config_raw()
    current.update(cfg)
    CONFIG_FILE.write_text(json.dumps(current, indent=2))


def load_config_raw() -> dict:
    """Carga solo desde disco sin aplicar env vars."""
    _ensure_dir()
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return dict(_DEFAULTS)


def get_token() -> str | None:
    """Devuelve el Bearer token o None si no está configurado."""
    cfg = load_config()
    return cfg.get("bearer_token") or None


def get_store_id() -> str:
    """Devuelve el store ID."""
    cfg = load_config()
    return cfg.get("store_id", _DEFAULTS["store_id"])


# --- Session / Cookies ---

def load_session() -> list[dict] | None:
    """Carga las cookies de sesión de Playwright."""
    if SESSION_FILE.exists():
        try:
            cookies = json.loads(SESSION_FILE.read_text())
            if isinstance(cookies, list) and len(cookies) > 0:
                return cookies
        except (json.JSONDecodeError, OSError):
            pass
    return None


def save_session(cookies: list[dict]) -> None:
    """Guarda las cookies de sesión de Playwright."""
    _ensure_dir()
    SESSION_FILE.write_text(json.dumps(cookies, indent=2))


def cookies_to_header(cookies: list[dict]) -> str:
    """Convierte lista de cookies a string para la cabecera Cookie.
    Solo incluye cookies del dominio printful.com para evitar headers excesivamente largos.
    """
    printful = [c for c in cookies if "printful.com" in c.get("domain", "")]
    return "; ".join(f"{c['name']}={c['value']}" for c in printful)


def session_file_path() -> Path:
    return SESSION_FILE


def config_file_path() -> Path:
    return CONFIG_FILE
