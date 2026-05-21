"""Autenticación via Playwright — login en Printful y extracción de cookies."""
from __future__ import annotations

from rich.console import Console
from rich.panel import Panel

from .config import save_session, session_file_path

console = Console()


def browser_login() -> list[dict]:
    """
    Abre un browser Chromium, espera a que el usuario se loguee en Printful
    y guarda las cookies de sesión en disco.

    Returns:
        Lista de cookies (dicts).
    Raises:
        RuntimeError: si Playwright no está instalado o el login falla.
    """
    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-untyped]
    except ImportError:
        raise RuntimeError(
            "Playwright no está instalado. Ejecuta: pip install playwright && playwright install chromium"
        )

    console.print(Panel(
        "[bold yellow]Se abrirá un browser Chromium.[/]\n\n"
        "1. Haz login en Printful con tu cuenta\n"
        "2. Cuando llegues al [bold green]dashboard[/] el CLI guardará las cookies automáticamente\n"
        "3. NO cierres el browser manualmente — se cerrará solo",
        title="[bold cyan]Printful Auth[/]",
        border_style="cyan",
    ))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        page.goto("https://www.printful.com/login")

        console.print("[dim]Esperando que el usuario complete el login...[/dim]")

        try:
            # Esperar a que llegue a alguna URL de dashboard
            page.wait_for_url(
                lambda url: "dashboard" in url or "/my-stores" in url,
                timeout=180_000,  # 3 minutos
            )
        except Exception:
            browser.close()
            raise RuntimeError(
                "Timeout esperando el login. Vuelve a ejecutar `printful-cli auth` e intenta de nuevo."
            )

        raw_cookies: list[dict] = [dict(c) for c in context.cookies()]
        browser.close()

    save_session(raw_cookies)
    console.print(f"[bold green]Cookies guardadas en {session_file_path()}[/bold green]")
    console.print(f"[dim]Total cookies: {len(raw_cookies)}[/dim]")
    return raw_cookies


def verify_session(cookies: list[dict]) -> bool:
    """
    Verifica que la sesión es válida haciendo una petición ligera al dashboard.
    Devuelve True si el servidor responde 200.
    """
    import httpx

    from .config import cookies_to_header

    try:
        resp = httpx.get(
            "https://www.printful.com/api/oauth/current-user",
            headers={
                "Cookie": cookies_to_header(cookies),
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=10,
            follow_redirects=True,
        )
        return resp.status_code == 200
    except Exception:
        return False
