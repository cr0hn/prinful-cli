"""CLI principal de printful-cli usando Typer."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

app = typer.Typer(
    name="printful-cli",
    help="[bold red]Printful CLI[/] — gestión de productos para [bold]Fucking Navidad[/]",
    rich_markup_mode="rich",
    no_args_is_help=True,
)

config_app = typer.Typer(help="Gestión de configuración", no_args_is_help=True)
app.add_typer(config_app, name="config")

console = Console()
err_console = Console(stderr=True, style="bold red")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_token() -> str:
    from .config import get_token
    token = get_token()
    if not token:
        err_console.print(
            "[bold red]Error:[/] No se encontró el Bearer token.\n"
            "Configúralo con:\n"
            "  [cyan]printful-cli config set-token TOKEN[/]\n"
            "O define la variable de entorno [cyan]PRINTFUL_TOKEN[/]."
        )
        raise typer.Exit(1)
    return token


def _require_session() -> list[dict]:
    from .config import load_session
    session = load_session()
    if not session:
        err_console.print(
            "[bold red]Error:[/] No se encontró sesión activa.\n"
            "Haz login con:\n"
            "  [cyan]printful-cli auth[/]"
        )
        raise typer.Exit(1)
    return session


def _parse_sizes(sizes_str: str) -> dict[str, str]:
    """Convierte 'XS,S,M,L,XL' en {\"0\":\"XS\",\"1\":\"S\",...}"""
    parts = [s.strip() for s in sizes_str.split(",") if s.strip()]
    return {str(i): s for i, s in enumerate(parts)}


# ---------------------------------------------------------------------------
# Comando: auth
# ---------------------------------------------------------------------------

@app.command()
def auth() -> None:
    """Abre browser, el usuario se loguea en Printful y guarda las cookies."""
    from .auth import browser_login
    try:
        cookies = browser_login()
        console.print(
            Panel(
                f"[bold green]Login correcto![/] {len(cookies)} cookies guardadas.",
                title="Auth",
                border_style="green",
            )
        )
    except RuntimeError as exc:
        err_console.print(f"[bold red]Error de autenticación:[/] {exc}")
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Comando: upload-file
# ---------------------------------------------------------------------------

@app.command("upload-file")
def upload_file(
    path: Annotated[Optional[Path], typer.Argument(help="Ruta al archivo PNG/JPG a subir (opcional si se usa --url)")] = None,
    url: Annotated[Optional[str], typer.Option("--url", help="URL pública del archivo (alternativa a path)")] = None,
    token: Annotated[Optional[str], typer.Option("--token", help="Bearer token (sobreescribe config)")] = None,
) -> None:
    """Sube un archivo PNG a la Printful file library."""
    from . import api

    if not path and not url:
        err_console.print("[bold red]Error:[/] Debes proporcionar PATH o --url.")
        raise typer.Exit(1)

    t = token or _require_token()

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        task = progress.add_task("Subiendo archivo a Printful...", total=None)

        try:
            if url:
                result = api.upload_file_by_url(url, token=t)
            else:
                if path and not path.exists():
                    err_console.print(f"[bold red]Error:[/] Archivo no encontrado: {path}")
                    raise typer.Exit(1)
                result = api.upload_file_local(path, token=t)  # type: ignore[arg-type]
            progress.update(task, description="[green]Archivo subido!")
        except Exception as exc:
            err_console.print(f"[bold red]Error subiendo archivo:[/] {exc}")
            raise typer.Exit(1)

    console.print(
        Panel(
            f"[bold green]Archivo subido correctamente[/]\n\n"
            f"ID: [bold cyan]{result.id}[/]\n"
            f"Filename: {result.filename}\n"
            f"URL: {result.url}\n"
            f"Status: {result.status}",
            title="Upload OK",
            border_style="green",
        )
    )


# ---------------------------------------------------------------------------
# Comando: list-files
# ---------------------------------------------------------------------------

@app.command("list-files")
def list_files(
    token: Annotated[Optional[str], typer.Option("--token", help="Bearer token")] = None,
    limit: Annotated[int, typer.Option("--limit", help="Máximo de archivos a listar")] = 50,
) -> None:
    """Lista los archivos en la Printful file library."""
    from . import api

    t = token or _require_token()

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        progress.add_task("Cargando archivos...", total=None)
        try:
            files = api.list_files(token=t, limit=limit)
        except Exception as exc:
            err_console.print(f"[bold red]Error:[/] {exc}")
            raise typer.Exit(1)

    if not files:
        console.print("[yellow]No se encontraron archivos en la file library.[/yellow]")
        return

    table = Table(title=f"Archivos en Printful ({len(files)})", border_style="cyan")
    table.add_column("ID", style="bold cyan", no_wrap=True)
    table.add_column("Filename", style="white")
    table.add_column("Tipo", style="dim")
    table.add_column("Tamaño", style="dim")
    table.add_column("Status", style="green")
    table.add_column("URL", style="dim", max_width=50)

    for f in files:
        size_kb = f"{f.size // 1024} KB" if f.size else "—"
        table.add_row(str(f.id), f.filename, f.type, size_kb, f.status, f.url or "—")

    console.print(table)


# ---------------------------------------------------------------------------
# Comando: save-template
# ---------------------------------------------------------------------------

@app.command("save-template")
def save_template(
    file_id: Annotated[int, typer.Option("--file-id", help="ID del archivo en Printful")],
    product_id: Annotated[int, typer.Option("--product-id", help="ID del blueprint (71=BC3001, 307=BC3001Y)")] = 71,
    color: Annotated[str, typer.Option("--color", help='Color, ej: "Black Heather", "White"')] = "Black Heather",
    sizes: Annotated[str, typer.Option("--sizes", help="Tallas separadas por comas: XS,S,M,L,XL")] = "XS,S,M,L,XL,2XL,3XL",
    name: Annotated[Optional[str], typer.Option("--name", help="Nombre del template")] = None,
    store_id: Annotated[Optional[str], typer.Option("--store-id", help="Store ID")] = None,
) -> None:
    """Crea un template en Printful via RPC (requiere sesión activa)."""
    from . import api

    session = _require_session()
    sizes_dict = _parse_sizes(sizes)

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        progress.add_task("Guardando template en Printful...", total=None)
        try:
            result = api.save_template(
                file_id=file_id,
                product_id=product_id,
                color=color,
                sizes=sizes_dict,
                name=name,
                store_id=int(store_id) if store_id else None,
                cookies=session,
            )
        except Exception as exc:
            err_console.print(f"[bold red]Error guardando template:[/] {exc}")
            raise typer.Exit(1)

    console.print(
        Panel(
            f"[bold green]Template guardado[/]\n\n"
            f"Template ID: [bold cyan]{result.product_template_id}[/]\n"
            f"Product ID: {result.product_id}\n"
            f"Color: {color}\n"
            f"Tallas: {sizes}",
            title="Template OK",
            border_style="green",
        )
    )


# ---------------------------------------------------------------------------
# Comando: publish
# ---------------------------------------------------------------------------

@app.command()
def publish(
    template_id: Annotated[int, typer.Option("--template-id", help="ID del template a publicar")],
    file_id: Annotated[int, typer.Option("--file-id", help="ID del archivo (necesario para designData)")],
    product_id: Annotated[int, typer.Option("--product-id", help="Blueprint product ID")] = 71,
    color: Annotated[str, typer.Option("--color", help="Color del producto")] = "Black Heather",
    sizes: Annotated[str, typer.Option("--sizes", help="Tallas separadas por comas")] = "XS,S,M,L,XL,2XL,3XL",
    title: Annotated[Optional[str], typer.Option("--title", help="Título del producto en WooCommerce")] = None,
    store_id: Annotated[Optional[str], typer.Option("--store-id", help="Store ID")] = None,
) -> None:
    """Publica un template a WooCommerce via GraphQL (requiere sesión activa)."""
    from . import api

    session = _require_session()
    sizes_dict = _parse_sizes(sizes)

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        progress.add_task("Publicando producto a WooCommerce...", total=None)
        try:
            result = api.publish_template(
                template_id=template_id,
                file_id=file_id,
                product_id=product_id,
                color=color,
                sizes=sizes_dict,
                title=title,
                store_id=store_id,
                cookies=session,
            )
        except Exception as exc:
            err_console.print(f"[bold red]Error publicando:[/] {exc}")
            raise typer.Exit(1)

    if result.errors:
        err_console.print(f"[bold yellow]Advertencias:[/] {result.errors}")

    # La respuesta es asíncrona — Printful genera los mockups en background
    task_info = ""
    if result.task_id:
        task_info = f"\nTask ID: [bold cyan]{result.task_id}[/] (procesando en background)"
    elif result.sync_product_id:
        task_info = f"\nSync Product ID: [bold cyan]{result.sync_product_id}[/]"

    console.print(
        Panel(
            f"[bold green]Producto enviado a WooCommerce[/]{task_info}\n\n"
            f"[dim]Printful está generando mockups y sincronizando con WooCommerce.[/]\n"
            f"[dim]El producto aparecerá en WooCommerce en 1-2 minutos.[/]",
            title="Publish OK",
            border_style="green",
        )
    )


# ---------------------------------------------------------------------------
# Comando: create-product (todo en uno)
# ---------------------------------------------------------------------------

@app.command("create-product")
def create_product(
    design: Annotated[Path, typer.Option("--design", help="Ruta al archivo PNG del diseño")],
    title: Annotated[str, typer.Option("--title", help="Título del producto")],
    color: Annotated[str, typer.Option("--color", help='Color: "Black Heather", "White"')] = "Black Heather",
    sizes: Annotated[str, typer.Option("--sizes", help="Tallas separadas por comas")] = "XS,S,M,L,XL,2XL,3XL",
    product_id: Annotated[int, typer.Option("--product-id", help="Blueprint ID (71 adulto, 307 niño)")] = 71,
    price: Annotated[Optional[float], typer.Option("--price", help="Precio (informativo, configúralo en WooCommerce)")] = None,
    store_id: Annotated[Optional[str], typer.Option("--store-id", help="Store ID")] = None,
    design_url: Annotated[Optional[str], typer.Option("--design-url", help="URL pública del diseño (alternativa a --design)")] = None,
) -> None:
    """
    Flujo completo: upload de diseño → guardar template → publicar en WooCommerce.
    Requiere sesión activa ([cyan]printful-cli auth[/]) Y Bearer token ([cyan]printful-cli config set-token[/]).
    """
    from . import api

    token = _require_token()
    session = _require_session()
    sizes_dict = _parse_sizes(sizes)

    console.print(Panel(
        f"[bold]Creando producto:[/] {title}\n"
        f"Color: {color} | Tallas: {sizes} | Blueprint: {product_id}",
        title="[bold cyan]create-product[/]",
        border_style="cyan",
    ))

    file_result = None
    template_result = None
    publish_result = None

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:

        # Paso 1: Upload
        task1 = progress.add_task("[1/3] Subiendo diseño a Printful...", total=None)
        try:
            if design_url:
                file_result = api.upload_file_by_url(design_url, token=token)
            else:
                if not design.exists():
                    err_console.print(f"[bold red]Error:[/] Diseño no encontrado: {design}")
                    raise typer.Exit(1)
                file_result = api.upload_file_local(design, token=token)
            progress.update(task1, description=f"[green][1/3] Diseño subido — File ID: {file_result.id}")
        except Exception as exc:
            err_console.print(f"[bold red]Error subiendo diseño:[/] {exc}")
            raise typer.Exit(1)

        # Paso 2: Guardar template
        task2 = progress.add_task("[2/3] Guardando template...", total=None)
        try:
            template_result = api.save_template(
                file_id=file_result.id,
                product_id=product_id,
                color=color,
                sizes=sizes_dict,
                name=title,
                store_id=int(store_id) if store_id else None,
                cookies=session,
            )
            progress.update(task2, description=f"[green][2/3] Template guardado — Template ID: {template_result.product_template_id}")
        except Exception as exc:
            err_console.print(f"[bold red]Error guardando template:[/] {exc}")
            raise typer.Exit(1)

        # Paso 3: Publicar
        task3 = progress.add_task("[3/3] Publicando en WooCommerce...", total=None)
        try:
            publish_result = api.publish_template(
                template_id=template_result.product_template_id,
                file_id=file_result.id,
                product_id=product_id,
                color=color,
                sizes=sizes_dict,
                title=title,
                store_id=store_id,
                cookies=session,
            )
            ref = publish_result.task_id or publish_result.sync_product_id
            progress.update(task3, description=f"[green][3/3] Publicado — Task ID: {ref}")
        except Exception as exc:
            err_console.print(f"[bold red]Error publicando:[/] {exc}")
            raise typer.Exit(1)

    if publish_result.errors:
        console.print(f"[yellow]Advertencias de publicación:[/] {publish_result.errors}")

    ref = publish_result.task_id or publish_result.sync_product_id
    console.print(
        Panel(
            f"[bold green]Producto creado correctamente[/]\n\n"
            f"Título: {title}\n"
            f"File ID: [cyan]{file_result.id}[/]\n"
            f"Template ID: [cyan]{template_result.product_template_id}[/]\n"
            f"Task ID: [bold cyan]{ref}[/] (sincronizando con WooCommerce...)\n"
            + (f"Precio sugerido: {price}€" if price else ""),
            title="Producto creado",
            border_style="green",
        )
    )


# ---------------------------------------------------------------------------
# Comando: list-products
# ---------------------------------------------------------------------------

@app.command("list-products")
def list_products(
    token: Annotated[Optional[str], typer.Option("--token", help="Bearer token")] = None,
    store_id: Annotated[Optional[str], typer.Option("--store-id", help="Store ID")] = None,
) -> None:
    """Lista los productos publicados en WooCommerce via Printful."""
    from . import api

    t = token or _require_token()

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        progress.add_task("Cargando productos...", total=None)
        try:
            products = api.list_products(token=t, store_id=store_id)
        except RuntimeError as exc:
            console.print(f"[yellow]{exc}[/yellow]")
            raise typer.Exit(0)
        except Exception as exc:
            err_console.print(f"[bold red]Error:[/] {exc}")
            raise typer.Exit(1)

    if not products:
        console.print("[yellow]No se encontraron productos.[/yellow]")
        return

    table = Table(title=f"Productos en WooCommerce ({len(products)})", border_style="cyan")
    table.add_column("ID", style="bold cyan", no_wrap=True)
    table.add_column("Nombre", style="white")
    table.add_column("Variantes", style="dim")
    table.add_column("Sincronizadas", style="green")
    table.add_column("External ID", style="dim")

    for p in products:
        table.add_row(
            str(p.id),
            p.name,
            str(p.variants),
            str(p.synced),
            p.external_id or "—",
        )

    console.print(table)


# ---------------------------------------------------------------------------
# Comando: review-products
# ---------------------------------------------------------------------------

@app.command("review-products")
def review_products(
    wc_url: Annotated[str, typer.Option("--wc-url", envvar="WC_URL", help="URL base WooCommerce REST API")] = "",
    wc_key: Annotated[str, typer.Option("--wc-key", envvar="WC_CONSUMER_KEY", help="Consumer Key")] = "",
    wc_secret: Annotated[str, typer.Option("--wc-secret", envvar="WC_CONSUMER_SECRET", help="Consumer Secret")] = "",
    fix: Annotated[bool, typer.Option("--fix", help="Aplicar fixes automáticos donde sea posible")] = False,
) -> None:
    """
    Audita los productos de WooCommerce y detecta problemas:
    categorías incorrectas, demasiadas imágenes, descripciones vacías, precios 0.
    """
    import httpx
    from rich.text import Text

    if not all([wc_url, wc_key, wc_secret]):
        err_console.print(
            "[bold red]Error:[/] Faltan credenciales WooCommerce.\n"
            "Usa --wc-url, --wc-key, --wc-secret o las variables de entorno:\n"
            "  WC_URL, WC_CONSUMER_KEY, WC_CONSUMER_SECRET"
        )
        raise typer.Exit(1)

    # Reglas de validación por slug de categoría
    CATEGORY_RULES = {
        "camisetas-nino":  {"allowed": {"camisetas-nino"}, "forbidden": {"camisetas-chico", "camisetas-chica", "camisetas-bebe"}},
        "camisetas-bebe":  {"allowed": {"camisetas-bebe"}, "forbidden": {"camisetas-chico", "camisetas-chica", "camisetas-nino"}},
        "camisetas-chico": {"allowed": {"camisetas-chico", "camisetas-chica"}, "forbidden": {"camisetas-nino", "camisetas-bebe"}},
        "camisetas-chica": {"allowed": {"camisetas-chico", "camisetas-chica"}, "forbidden": {"camisetas-nino", "camisetas-bebe"}},
    }
    MAX_IMAGES = 7
    MIN_DESC_LEN = 100

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        task = progress.add_task("Obteniendo productos de WooCommerce...", total=None)
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.get(
                    f"{wc_url.rstrip('/')}/products",
                    auth=(wc_key, wc_secret),
                    params={"per_page": 100, "status": "publish"},
                )
            resp.raise_for_status()
            products = resp.json()
            progress.update(task, description=f"[green]{len(products)} productos cargados")
        except Exception as exc:
            err_console.print(f"[bold red]Error cargando productos:[/] {exc}")
            raise typer.Exit(1)

    if not products:
        console.print("[yellow]No se encontraron productos publicados.[/]")
        return

    issues_by_product: list[tuple] = []  # (id, name, issues, fixes)

    for p in products:
        pid = p["id"]
        name = p["name"]
        cats = {c["slug"] for c in p.get("categories", [])}
        cat_ids = {c["id"] for c in p.get("categories", [])}
        images = p.get("images", [])
        desc = (p.get("description") or "").strip()
        price = float(p.get("price") or 0)

        issues: list[str] = []
        auto_fixes: dict = {}

        # 1. Precio 0
        if price == 0:
            issues.append("[red]⚠ Precio 0[/]")

        # 2. Sin descripción o muy corta
        if len(desc) < MIN_DESC_LEN:
            issues.append(f"[yellow]⚠ Descripción corta ({len(desc)}ch)[/]")

        # 3. Demasiadas imágenes
        if len(images) > MAX_IMAGES:
            issues.append(f"[yellow]⚠ {len(images)} imágenes (máx {MAX_IMAGES})[/]")
            if fix:
                good = [img for img in images if not any(x in img.get("src","") for x in ["ghost","whitebg","base_whitebg"])]
                selected = (good if good else images)[:MAX_IMAGES]
                auto_fixes["images"] = [{"id": img["id"]} for img in selected]

        # 4. Categorías incorrectas (niño con chico/chica, bebé con chico, etc.)
        for cat_slug in cats:
            rule = CATEGORY_RULES.get(cat_slug)
            if rule:
                wrong = cats & rule["forbidden"]
                if wrong:
                    issues.append(f"[red]⚠ Cat incorrecta: tiene {wrong} + {cat_slug}[/]")
                    if fix and cat_slug == "camisetas-nino":
                        auto_fixes["categories"] = [{"id": 19}]
                    elif fix and cat_slug == "camisetas-bebe":
                        auto_fixes["categories"] = [{"id": 18}]
                break

        # 5. Sin categoría
        if not cats:
            issues.append("[red]⚠ Sin categoría[/]")

        # 6. Imagen fantasma como portada
        if images and any(x in images[0].get("src","") for x in ["ghost","whitebg","base_whitebg"]):
            issues.append("[dim]ℹ Portada es imagen fantasma[/]")

        if issues or auto_fixes:
            issues_by_product.append((pid, name, issues, auto_fixes))

    # Aplicar fixes si se pidió
    fixes_applied = 0
    if fix:
        with httpx.Client(timeout=30.0) as client:
            for pid, name, issues, auto_fixes in issues_by_product:
                if auto_fixes:
                    r = client.put(
                        f"{wc_url.rstrip('/')}/products/{pid}",
                        auth=(wc_key, wc_secret),
                        json=auto_fixes,
                    )
                    if r.status_code in (200, 201):
                        fixes_applied += 1

    # Mostrar resultados
    ok_count = len(products) - len(issues_by_product)

    table = Table(
        title=f"Auditoría de productos WooCommerce — {len(products)} total",
        border_style="cyan",
        show_lines=True,
    )
    table.add_column("ID", style="bold cyan", width=6, no_wrap=True)
    table.add_column("Nombre", style="white", max_width=42)
    table.add_column("Categorías", style="dim", max_width=28)
    table.add_column("Imgs", justify="center", width=5)
    table.add_column("Desc", justify="center", width=5)
    table.add_column("Precio", justify="right", width=7)
    table.add_column("Issues", style="yellow", max_width=40)

    for pid, name, issues, _ in issues_by_product:
        p = next((x for x in products if x["id"] == pid), {})
        cats_str = ", ".join(c["slug"].replace("camisetas-","") for c in p.get("categories",[]))
        imgs = len(p.get("images", []))
        desc_len = len((p.get("description") or "").strip())
        price = p.get("price", "?")
        table.add_row(
            str(pid),
            name,
            cats_str,
            str(imgs),
            str(desc_len),
            f"{price}€",
            " | ".join(issues),
        )

    if issues_by_product:
        console.print(table)

    status_color = "green" if not issues_by_product else "yellow"
    summary = (
        f"[bold green]✓ {ok_count} productos OK[/]  "
        f"[bold yellow]⚠ {len(issues_by_product)} con issues[/]"
    )
    if fix and fixes_applied:
        summary += f"  [bold cyan]→ {fixes_applied} fixes aplicados[/]"

    console.print(Panel(summary, title="Resultado", border_style=status_color))


# ---------------------------------------------------------------------------
# Subcomandos: config
# ---------------------------------------------------------------------------

@config_app.command("set-token")
def config_set_token(
    token: Annotated[str, typer.Argument(help="Bearer token de Printful")],
) -> None:
    """Guarda el Bearer token en la configuración."""
    from .config import config_file_path, save_config

    save_config({"bearer_token": token})
    console.print(f"[green]Token guardado en {config_file_path()}[/green]")


@config_app.command("set-store")
def config_set_store(
    store_id: Annotated[str, typer.Argument(help="Store ID de Printful/WooCommerce")],
) -> None:
    """Guarda el Store ID en la configuración."""
    from .config import config_file_path, save_config

    save_config({"store_id": store_id})
    console.print(f"[green]Store ID [{store_id}] guardado en {config_file_path()}[/green]")


@config_app.command("show")
def config_show() -> None:
    """Muestra la configuración actual."""
    from .config import config_file_path, load_config, load_session, session_file_path

    cfg = load_config()
    session = load_session()

    table = Table(title="Configuración actual", border_style="cyan")
    table.add_column("Clave", style="bold cyan")
    table.add_column("Valor", style="white")
    table.add_column("Fuente", style="dim")

    import os
    token_src = "env" if os.getenv("PRINTFUL_TOKEN") else "config"
    store_src = "env" if os.getenv("PRINTFUL_STORE_ID") else "config"

    token_display = (cfg.get("bearer_token") or "")
    if token_display:
        token_display = token_display[:8] + "..." + token_display[-4:]
    else:
        token_display = "[red]NO CONFIGURADO[/red]"

    table.add_row("bearer_token", token_display, token_src)
    table.add_row("store_id", cfg.get("store_id", "—"), store_src)
    table.add_row("printful_url", cfg.get("printful_url", "—"), "config")
    table.add_row(
        "sesión activa",
        f"[green]Sí ({len(session)} cookies)[/green]" if session else "[red]No[/red]",
        str(session_file_path()),
    )
    table.add_row("config file", str(config_file_path()), "—")

    console.print(table)


# ---------------------------------------------------------------------------
# Comando: install-skill
# ---------------------------------------------------------------------------

@app.command("install-skill")
def install_skill(
    project_dir: Annotated[Optional[Path], typer.Option(
        "--project-dir", "-p",
        help="Raíz del proyecto donde instalar (.claude/skills/). Por defecto: directorio actual.",
    )] = None,
    global_install: Annotated[bool, typer.Option(
        "--global", "-g",
        help="Instalar en ~/.claude/skills/ (global) en lugar del proyecto.",
    )] = False,
) -> None:
    """
    Instala el skill de printful-cli en el proyecto actual (.claude/skills/printful-cli/SKILL.md).
    Usa --global para instalación global en ~/.claude/skills/.
    """
    from importlib.resources import files

    try:
        skill_content = files("printful_cli").joinpath("skill.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        err_console.print("[bold red]Error:[/] No se encontró skill.md en el paquete.")
        raise typer.Exit(1)

    if global_install:
        base = Path.home() / ".claude"
    else:
        base = (project_dir or Path.cwd()) / ".claude"

    skill_dir = base / "skills" / "printful-cli"
    skill_dir.mkdir(parents=True, exist_ok=True)
    dest = skill_dir / "SKILL.md"
    dest.write_text(skill_content, encoding="utf-8")

    scope = "global (~/.claude)" if global_install else f"proyecto ({base.parent})"
    console.print(f"[bold green]Skill instalada en {dest}[/bold green]")
    console.print(f"[dim]Ámbito: {scope}[/dim]")
    console.print("[dim]Usa '/printful-cli' en Claude Code para activar el skill[/dim]")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    app()


if __name__ == "__main__":
    main()
