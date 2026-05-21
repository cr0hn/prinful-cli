# printful-cli

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![uv](https://img.shields.io/badge/managed%20with-uv-5C4EE5.svg)](https://docs.astral.sh/uv/)

**CLI for managing Printful products connected to a WooCommerce store.** Automates the full product creation flow: upload designs, save templates, and publish — working around Printful's API limitations for WooCommerce stores.

> **Also available as an MCP server**: [mcp-printful](https://github.com/cr0hn/mcp-printful) — lets Claude manage your Printful products directly in conversation.

---

## Why this CLI exists

Printful's public REST API (`api.printful.com`) **does not support creating products for WooCommerce stores**. Any `POST /store/products` call returns HTTP 400 by design — Printful's own documentation confirms this is permanent.

The only way to create products for WooCommerce is through Printful's internal dashboard endpoints, which require browser session cookies. This CLI automates that flow using Playwright for authentication.

---

## Installation

```bash
# Install globally with uv
uv tool install git+https://github.com/cr0hn/prinful-cli

# Or clone and install locally
git clone https://github.com/cr0hn/prinful-cli
cd prinful-cli
uv tool install --editable .
```

---

## Quick start

```bash
# 1. Configure your Bearer token (for file uploads)
printful-cli config set-token YOUR_TOKEN

# 2. Configure your WooCommerce store ID
printful-cli config set-store YOUR_STORE_ID

# 3. Log in via browser (for template save + publish)
printful-cli auth

# 4. Create a product (full flow)
printful-cli create-product \
  --design-url "https://yourserver.com/design.png" \
  --title "My Product" \
  --color "Black Heather"
```

---

## Configuration

| Variable | Description | How to set |
|---|---|---|
| `PRINTFUL_TOKEN` | Bearer token for file uploads | `printful-cli config set-token TOKEN` or env var |
| `PRINTFUL_STORE_ID` | Your WooCommerce store ID | `printful-cli config set-store STORE_ID` or env var |

**Getting the Bearer token**: Generate it at [developers.printful.com/tokens](https://developers.printful.com/tokens). Requires `file_library` scope at minimum.

**Getting the store ID**: Find it at `https://api.printful.com/stores` (authenticated) or in your Printful dashboard URL.

**Session cookies** (for save/publish): Obtained automatically via `printful-cli auth`.

---

## Commands

### `create-product` — Full flow (recommended)

```bash
printful-cli create-product \
  --design ./design.png \
  --title "Product Title" \
  --design-url "https://yourserver.com/design.png" \
  --color "Black Heather" \
  --product-id 71
```

Upload → save template → publish to WooCommerce. Returns a `task_id` — the product appears in WooCommerce in 1–2 minutes.

### `upload-file` — Upload design to Printful library

```bash
# From URL (recommended — base64 upload is unreliable)
printful-cli upload-file --url "https://yourserver.com/design.png"

# From local file
printful-cli upload-file ./design.png
```

### `save-template` — Save design as Printful template

```bash
printful-cli save-template \
  --file-id FILE_ID \
  --name "Template name" \
  --color "Black Heather" \
  --product-id 71
```

### `publish` — Publish template to WooCommerce

```bash
printful-cli publish \
  --template-id TEMPLATE_ID \
  --file-id FILE_ID \
  --title "Product Title"
```

### `auth` — Browser login

```bash
printful-cli auth
```

Opens a browser window for Printful login. Saves session cookies to `~/.config/printful-cli/session.json`.

### `review-products` — Audit WooCommerce products

```bash
printful-cli review-products \
  --wc-url "https://yourstore.com/wp-json/wc/v3" \
  --wc-key "ck_..." \
  --wc-secret "cs_..."

# Auto-fix detected issues
printful-cli review-products ... --fix
```

Detects: wrong categories (e.g. youth product tagged as adult), too many images, short descriptions, price 0, ghost images as main photo.

### `install-skill` — Install Claude Code skill

```bash
# Install in current project's .claude/skills/
printful-cli install-skill

# Install in specific project directory
printful-cli install-skill --project-dir /path/to/project

# Install globally in ~/.claude/skills/
printful-cli install-skill --global
```

### `config` — Manage configuration

```bash
printful-cli config show
printful-cli config set-token TOKEN
printful-cli config set-store STORE_ID
```

---

## Supported blueprints

| Product | `--product-id` | Sizes | Colors | Notes |
|---|---|---|---|---|
| Bella+Canvas 3001 (Adult Unisex) | `71` | XS–5XL | `"Black Heather"`, `"White"`, and many more | Default |
| Bella+Canvas 3001Y (Youth) | `307` | S, M, L, XL | `"Black"`, `"White"` | ⚠️ No XS/2XL. No "Black Heather" |
| Bella+Canvas 3001B (Infant) | `305` | 6-12m, 12-18m, 18-24m | `"Black"`, `"White"` | ⚠️ No "Black Heather". Dash format sizes |

> ⚠️ `"Black Heather"` only exists for BC3001 adult (product_id=71). For youth and infant, use `"Black"`.

---

## How it works

Printful's WooCommerce integration requires two different authentication systems:

```
File upload   →  api.printful.com   →  Bearer token
Save template →  www.printful.com   →  Browser session cookie + CSRF token (from HTML meta tag)
Publish       →  www.printful.com   →  Browser session cookie + CSRF token
```

The CSRF token must come from `<meta name="csrf-token">` in the dashboard HTML — the `_csrf` cookie value is different and won't work.

Full product creation flow:
```
1. upload-file    →  file_id
2. save-template  →  template_id
3. publish        →  task_id  (async — product appears in WC in ~1-2 min)
```

---

## Claude Code integration

Install the bundled skill so Claude understands the Printful API, blueprints and restrictions:

```bash
printful-cli install-skill --project-dir /path/to/your/project
```

Or use the [mcp-printful](https://github.com/cr0hn/mcp-printful) MCP server to let Claude call the API directly in conversation, without writing scripts.

---

## Development

```bash
git clone https://github.com/cr0hn/prinful-cli
cd prinful-cli
uv sync --all-groups
uv run pytest
```

---

## License

MIT
