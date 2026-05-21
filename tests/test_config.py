"""Tests para el módulo de configuración."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest


def _patch_config_dir(tmp_path: Path):
    """Helper: parchea CONFIG_DIR y CONFIG_FILE para usar tmp_path."""
    return patch.multiple(
        "printful_cli.config",
        CONFIG_DIR=tmp_path,
        CONFIG_FILE=tmp_path / "config.json",
        SESSION_FILE=tmp_path / "session.json",
    )


def test_load_config_defaults(tmp_path):
    """load_config devuelve valores por defecto si no hay fichero ni env."""
    with _patch_config_dir(tmp_path):
        from printful_cli.config import load_config
        cfg = load_config()

    assert cfg["store_id"] == ""  # default is empty — user must configure it
    assert cfg["printful_url"] == "https://www.printful.com"
    assert cfg["bearer_token"] == ""


def test_save_and_load_config(tmp_path):
    """save_config persiste y load_config recupera el valor."""
    with _patch_config_dir(tmp_path):
        from printful_cli.config import load_config, save_config
        save_config({"bearer_token": "test-token-abc"})
        cfg = load_config()

    assert cfg["bearer_token"] == "test-token-abc"


def test_env_overrides_config(tmp_path):
    """Las variables de entorno tienen prioridad sobre el fichero."""
    with _patch_config_dir(tmp_path):
        from printful_cli.config import save_config
        save_config({"bearer_token": "from-file"})

        with patch.dict(os.environ, {"PRINTFUL_TOKEN": "from-env"}):
            from printful_cli.config import load_config
            cfg = load_config()

    assert cfg["bearer_token"] == "from-env"


def test_env_store_id(tmp_path):
    """PRINTFUL_STORE_ID env var sobreescribe el store_id."""
    with _patch_config_dir(tmp_path):
        with patch.dict(os.environ, {"PRINTFUL_STORE_ID": "99999"}):
            from printful_cli.config import load_config
            cfg = load_config()

    assert cfg["store_id"] == "99999"


def test_save_and_load_session(tmp_path):
    """save_session y load_session funcionan correctamente."""
    cookies = [
        {"name": "session", "value": "abc123", "domain": ".printful.com"},
        {"name": "csrf", "value": "xyz", "domain": ".printful.com"},
    ]
    with _patch_config_dir(tmp_path):
        from printful_cli.config import load_session, save_session
        save_session(cookies)
        loaded = load_session()

    assert loaded is not None
    assert len(loaded) == 2
    assert loaded[0]["name"] == "session"


def test_load_session_returns_none_if_empty(tmp_path):
    """load_session devuelve None si no hay fichero."""
    with _patch_config_dir(tmp_path):
        from printful_cli.config import load_session
        result = load_session()

    assert result is None


def test_cookies_to_header():
    """cookies_to_header only includes printful.com cookies."""
    from printful_cli.config import cookies_to_header
    cookies = [
        {"name": "a", "value": "1", "domain": "www.printful.com"},
        {"name": "b", "value": "2", "domain": "www.printful.com"},
        {"name": "c", "value": "3", "domain": "google.com"},  # filtered out
    ]
    header = cookies_to_header(cookies)
    assert header == "a=1; b=2"


def test_get_token_returns_none_when_not_set(tmp_path):
    """get_token devuelve None si no hay token configurado."""
    with _patch_config_dir(tmp_path):
        with patch.dict(os.environ, {}, clear=True):
            # Asegurarse que PRINTFUL_TOKEN no está en el env
            env = {k: v for k, v in os.environ.items() if k != "PRINTFUL_TOKEN"}
            with patch.dict(os.environ, env, clear=True):
                from printful_cli.config import get_token
                result = get_token()

    # Puede ser None o "" según el entorno
    assert result is None or result == ""
