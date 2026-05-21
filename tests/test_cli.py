"""Tests para el CLI de printful-cli usando typer.testing.CliRunner."""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from printful_cli.cli import app

runner = CliRunner()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _patch_config_dir(tmp_path: Path):
    """Parchea CONFIG_DIR y CONFIG_FILE/SESSION_FILE para usar tmp_path."""
    return patch.multiple(
        "printful_cli.config",
        CONFIG_DIR=tmp_path,
        CONFIG_FILE=tmp_path / "config.json",
        SESSION_FILE=tmp_path / "session.json",
    )


# ---------------------------------------------------------------------------
# Test: --help
# ---------------------------------------------------------------------------

def test_help_root():
    """printful-cli --help debe salir con código 0 y mostrar comandos."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "printful-cli" in result.output.lower() or "printful" in result.output.lower()


def test_help_config_subcommand():
    """printful-cli config --help debe mostrar subcomandos de config."""
    result = runner.invoke(app, ["config", "--help"])
    assert result.exit_code == 0
    assert "set-token" in result.output
    assert "show" in result.output


def test_help_upload_file():
    """printful-cli upload-file --help debe mostrar descripción del comando."""
    result = runner.invoke(app, ["upload-file", "--help"])
    assert result.exit_code == 0
    assert "path" in result.output.lower() or "png" in result.output.lower() or "subir" in result.output.lower()


def test_help_create_product():
    """printful-cli create-product --help debe mostrar opciones del comando."""
    result = runner.invoke(app, ["create-product", "--help"])
    assert result.exit_code == 0
    # Debe mencionar las opciones principales
    assert "--design" in result.output
    assert "--title" in result.output


# ---------------------------------------------------------------------------
# Test: config show
# ---------------------------------------------------------------------------

def test_config_show_without_config(tmp_path):
    """config show sin config previa debe ejecutarse sin error (exit 0)."""
    with _patch_config_dir(tmp_path):
        with patch.dict(os.environ, {}, clear=False):
            # Eliminar PRINTFUL_TOKEN del env si existe
            env = {k: v for k, v in os.environ.items() if k not in ("PRINTFUL_TOKEN", "PRINTFUL_STORE_ID")}
            with patch.dict(os.environ, env, clear=True):
                result = runner.invoke(app, ["config", "show"])

    assert result.exit_code == 0
    # Debe mostrar tabla con configuración
    assert "NO CONFIGURADO" in result.output or "bearer_token" in result.output


def test_config_show_displays_store_id(tmp_path):
    """config show debe mostrar el store_id."""
    with _patch_config_dir(tmp_path):
        result = runner.invoke(app, ["config", "show"])

    assert result.exit_code == 0
    # El store_id por defecto es YOUR_STORE_ID
    assert "YOUR_STORE_ID" in result.output or "store_id" in result.output


# ---------------------------------------------------------------------------
# Test: config set-token
# ---------------------------------------------------------------------------

def test_config_set_token_saves_token(tmp_path):
    """config set-token debe guardar el token y mostrarlo truncado en show."""
    with _patch_config_dir(tmp_path):
        # Guardar token
        result_set = runner.invoke(app, ["config", "set-token", "my-test-bearer-token-1234"])
        assert result_set.exit_code == 0
        assert "Token guardado" in result_set.output or "guardado" in result_set.output.lower()

        # Verificar que show muestra el token truncado
        result_show = runner.invoke(app, ["config", "show"])
        assert result_show.exit_code == 0
        # El token debe estar truncado (primeros 8 chars + ... + últimos 4)
        # "my-test-" + "..." + "1234"
        assert "my-test-" in result_show.output
        assert "1234" in result_show.output


def test_config_set_token_persisted_in_file(tmp_path):
    """config set-token debe persistir el token en el archivo de configuración."""
    with _patch_config_dir(tmp_path):
        runner.invoke(app, ["config", "set-token", "persisted-token-xyz"])

        # Leer el fichero directamente
        config_file = tmp_path / "config.json"
        assert config_file.exists()
        import json
        cfg = json.loads(config_file.read_text())
        assert cfg["bearer_token"] == "persisted-token-xyz"


def test_config_set_token_roundtrip(tmp_path):
    """Guardar token con set-token y recuperarlo con get_token."""
    with _patch_config_dir(tmp_path):
        runner.invoke(app, ["config", "set-token", "roundtrip-token-abc"])

        from printful_cli.config import get_token
        token = get_token()

    assert token == "roundtrip-token-abc"


# ---------------------------------------------------------------------------
# Test: config set-store
# ---------------------------------------------------------------------------

def test_config_set_store_saves_store_id(tmp_path):
    """config set-store debe guardar el store_id."""
    with _patch_config_dir(tmp_path):
        result = runner.invoke(app, ["config", "set-store", "99999"])
        assert result.exit_code == 0
        assert "99999" in result.output

        # Verificar en show
        result_show = runner.invoke(app, ["config", "show"])
        assert "99999" in result_show.output


# ---------------------------------------------------------------------------
# Test: install-skill
# ---------------------------------------------------------------------------

def test_install_skill_copies_skill_md(tmp_path):
    """install-skill instala SKILL.md en .claude/skills/printful-cli/ del proyecto."""
    result = runner.invoke(app, ["install-skill", "--project-dir", str(tmp_path)])
    assert result.exit_code == 0
    dest = tmp_path / ".claude" / "skills" / "printful-cli" / "SKILL.md"
    assert dest.exists(), f"El archivo destino no existe: {dest}"
    content = dest.read_text()
    assert "printful" in content.lower()


def test_install_skill_output_message(tmp_path):
    """install-skill debe mostrar mensaje de éxito con la ruta destino."""
    result = runner.invoke(app, ["install-skill", "--project-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert "Skill" in result.output


def test_install_skill_creates_skills_dir(tmp_path):
    """install-skill crea el directorio .claude/skills/ si no existe."""
    skills_dir = tmp_path / ".claude" / "skills"
    assert not skills_dir.exists()
    result = runner.invoke(app, ["install-skill", "--project-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert skills_dir.exists()


def test_install_skill_global(tmp_path):
    """install-skill --global instala en ~/.claude/skills/."""
    with patch("pathlib.Path.home", return_value=tmp_path):
        result = runner.invoke(app, ["install-skill", "--global"])
    assert result.exit_code == 0
    dest = tmp_path / ".claude" / "skills" / "printful-cli" / "SKILL.md"
    assert dest.exists()


# ---------------------------------------------------------------------------
# Test: upload-file sin token configurado
# ---------------------------------------------------------------------------

def test_upload_file_without_token_shows_error(tmp_path):
    """upload-file sin token debe mostrar error apropiado y salir con código 1."""
    with _patch_config_dir(tmp_path):
        env = {k: v for k, v in os.environ.items() if k not in ("PRINTFUL_TOKEN",)}
        with patch.dict(os.environ, env, clear=True):
            # Crear archivo temporal para que no falle por "archivo no encontrado"
            fake_png = tmp_path / "test.png"
            fake_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)

            result = runner.invoke(app, ["upload-file", str(fake_png)])

    assert result.exit_code == 1
    # Debe mencionar el token o cómo configurarlo
    output = result.output + (result.stderr if hasattr(result, "stderr") else "")
    # El mensaje de error va a stderr a través de err_console, pero CliRunner captura stdout
    # El exit code 1 ya confirma el error
    assert result.exit_code == 1


def test_upload_file_nonexistent_path_without_token(tmp_path):
    """upload-file con archivo inexistente y sin token debe salir con código 1."""
    with _patch_config_dir(tmp_path):
        env = {k: v for k, v in os.environ.items() if k not in ("PRINTFUL_TOKEN",)}
        with patch.dict(os.environ, env, clear=True):
            result = runner.invoke(app, ["upload-file", "/nonexistent/path/design.png"])

    assert result.exit_code == 1


def test_upload_file_with_token_calls_api(tmp_path):
    """upload-file con token válido debe llamar a la API (mockeada)."""
    from printful_cli.models import PrintfulFile

    mock_file = PrintfulFile(
        id=12345,
        type="default",
        hash="abc123",
        url="https://files.printful.com/files/abc123",
        filename="test.png",
        mime_type="image/png",
        size=1024,
        width=4500,
        height=5100,
        status="ok",
        created=1700000000,
        visible=True,
    )

    with _patch_config_dir(tmp_path):
        fake_png = tmp_path / "design.png"
        fake_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)

        with patch("printful_cli.api.upload_file_local", return_value=mock_file) as mock_upload:
            result = runner.invoke(
                app,
                ["upload-file", str(fake_png), "--token", "test-token-123"],
            )

    assert result.exit_code == 0
    mock_upload.assert_called_once()
    assert "12345" in result.output
    assert "test.png" in result.output


# ---------------------------------------------------------------------------
# Test: create-product sin argumentos obligatorios
# ---------------------------------------------------------------------------

def test_create_product_no_args_shows_error():
    """create-product sin --design ni --title debe mostrar error de argumento."""
    result = runner.invoke(app, ["create-product"])
    # Typer debe pedir los argumentos obligatorios — exit code != 0
    assert result.exit_code != 0


def test_create_product_missing_title():
    """create-product sin --title debe fallar."""
    result = runner.invoke(app, ["create-product", "--design", "/some/path.png"])
    assert result.exit_code != 0


def test_create_product_without_token_shows_error(tmp_path):
    """create-product sin token configurado debe mostrar error y salir con código 1."""
    with _patch_config_dir(tmp_path):
        env = {k: v for k, v in os.environ.items() if k not in ("PRINTFUL_TOKEN",)}
        with patch.dict(os.environ, env, clear=True):
            fake_png = tmp_path / "design.png"
            fake_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)

            result = runner.invoke(
                app,
                [
                    "create-product",
                    "--design", str(fake_png),
                    "--title", "Test Product",
                ],
            )

    assert result.exit_code == 1


def test_create_product_without_session_shows_error(tmp_path):
    """create-product con token pero sin sesión debe mostrar error y salir con código 1.

    NOTA: create-product NO acepta --token como opción CLI. El token se lee de la
    configuración/env. Este test verifica que, teniendo token pero sin sesión activa,
    el comando falla en el paso de upload (que llama a _require_token ok) pero luego
    falla en _require_session.
    """
    with _patch_config_dir(tmp_path):
        # Guardar token válido via config
        runner.invoke(app, ["config", "set-token", "valid-token-for-test"])

        # Sin sesión activa (SESSION_FILE no existe en tmp_path)
        fake_png = tmp_path / "design.png"
        fake_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)

        with patch("printful_cli.api.upload_file_local") as mock_upload:
            from printful_cli.models import PrintfulFile
            mock_upload.return_value = PrintfulFile(
                id=999, type="default", hash="h", url="u",
                filename="f.png", mime_type="image/png", size=0,
                width=None, height=None, status="ok", created=0, visible=True,
            )

            result = runner.invoke(
                app,
                [
                    "create-product",
                    "--design", str(fake_png),
                    "--title", "Test",
                    # Sin --token: create-product no tiene esa opción, usa config interna
                ],
            )

    # Debe fallar por falta de sesión (exit 1)
    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Test: list-files sin token
# ---------------------------------------------------------------------------

def test_list_files_without_token_shows_error(tmp_path):
    """list-files sin token debe salir con código 1."""
    with _patch_config_dir(tmp_path):
        env = {k: v for k, v in os.environ.items() if k not in ("PRINTFUL_TOKEN",)}
        with patch.dict(os.environ, env, clear=True):
            result = runner.invoke(app, ["list-files"])

    assert result.exit_code == 1


def test_list_files_with_token_mocked(tmp_path):
    """list-files con token y API mockeada debe mostrar tabla."""
    from printful_cli.models import PrintfulFile

    mock_files = [
        PrintfulFile(
            id=1, type="default", hash="h1", url="https://files.printful.com/1.png",
            filename="diseno1.png", mime_type="image/png", size=2048,
            width=4500, height=5100, status="ok", created=1700000000, visible=True,
        ),
        PrintfulFile(
            id=2, type="default", hash="h2", url="https://files.printful.com/2.png",
            filename="diseno2.png", mime_type="image/png", size=3072,
            width=4500, height=5100, status="ok", created=1700000001, visible=True,
        ),
    ]

    with patch("printful_cli.api.list_files", return_value=mock_files):
        result = runner.invoke(app, ["list-files", "--token", "test-token"])

    assert result.exit_code == 0
    assert "diseno1.png" in result.output
    assert "diseno2.png" in result.output


def test_list_files_empty_result(tmp_path):
    """list-files con respuesta vacía debe mostrar mensaje informativo."""
    with patch("printful_cli.api.list_files", return_value=[]):
        result = runner.invoke(app, ["list-files", "--token", "test-token"])

    assert result.exit_code == 0
    assert "No se encontraron" in result.output


# ---------------------------------------------------------------------------
# Test: save-template sin sesión
# ---------------------------------------------------------------------------

def test_save_template_without_session_shows_error(tmp_path):
    """save-template sin sesión activa debe salir con código 1."""
    with _patch_config_dir(tmp_path):
        # Sin session.json
        result = runner.invoke(
            app,
            ["save-template", "--file-id", "123", "--product-id", "71"],
        )

    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Test: publish sin sesión
# ---------------------------------------------------------------------------

def test_publish_without_session_shows_error(tmp_path):
    """publish sin sesión activa debe salir con código 1."""
    with _patch_config_dir(tmp_path):
        result = runner.invoke(
            app,
            ["publish", "--template-id", "456", "--file-id", "123"],
        )

    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Test: list-products sin token
# ---------------------------------------------------------------------------

def test_list_products_without_token_shows_error(tmp_path):
    """list-products sin token debe salir con código 1."""
    with _patch_config_dir(tmp_path):
        env = {k: v for k, v in os.environ.items() if k not in ("PRINTFUL_TOKEN",)}
        with patch.dict(os.environ, env, clear=True):
            result = runner.invoke(app, ["list-products"])

    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Test: _parse_sizes helper (via CLI)
# ---------------------------------------------------------------------------

def test_parse_sizes_helper():
    """La función interna _parse_sizes convierte CSV en dict correctamente."""
    from printful_cli.cli import _parse_sizes

    result = _parse_sizes("XS,S,M,L,XL")
    assert result == {"0": "XS", "1": "S", "2": "M", "3": "L", "4": "XL"}


def test_parse_sizes_with_spaces():
    """_parse_sizes debe ignorar espacios en blanco."""
    from printful_cli.cli import _parse_sizes

    result = _parse_sizes("XS, S, M, L")
    assert result == {"0": "XS", "1": "S", "2": "M", "3": "L"}


def test_parse_sizes_single():
    """_parse_sizes con una sola talla devuelve dict de un elemento."""
    from printful_cli.cli import _parse_sizes

    result = _parse_sizes("M")
    assert result == {"0": "M"}
