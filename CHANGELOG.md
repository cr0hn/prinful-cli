# CHANGELOG — printful-cli

## 2026-05-21 — Publicación masiva de productos (adulto blanco + niño + bebé)

### Productos publicados
- **Tarea 1**: 6 camisetas adulto con fondo blanco corregidas (color White en lugar de Black Heather)
  - Diseños 2,3,6,7,8,9 ahora en camiseta blanca BC3001
  - WC IDs: 1912, 2156, 2408, 2562, 2688, 2814 (White versions)
- **Tarea 2**: 12 camisetas Niño (BC3001Y, product-id=307) publicadas
  - WC IDs: 3115, 3142, 3169, 3196, 3223, 3358, 3385, 3412, 3439, 3466, 3493, 3520
  - Categorías: Camisetas Niño(19) + Chico(16)/Chica(17) según diseño
- **Tarea 3**: 12 camisetas Bebé (BC3001B, product-id=305) publicadas
  - WC IDs: 3250-3349 (12 productos)
  - Categoría: Camisetas Bebé(18)

### Fixes descubiertos durante la publicación
- **BC3001Y y BC3001B**: El color correcto es `"Black"` (NO `"Black Heather"`). BC3001Y solo tiene: Black, White, Athletic Heather, Berry, Navy, etc.
- **BC3001B tallas**: Las tallas correctas son `"6-12m,12-18m,18-24m"` (con guión), NO `"6m,12m,18m,24m"`. Solo 3 tallas disponibles (no 24m).
- **BC3001Y tallas**: Solo S,M,L,XL. No tiene XS, 2XL ni 3XL.
- **Printful async**: Los productos tardan 1-5 min en aparecer en WooCommerce tras el publish. Algunos primeros intentos tardaron más de 2 horas (se re-crearon con éxito).

### Scripts auxiliares creados
- `run_all_tasks.py` — Script principal (con bugs de color/sizes ya documentados)
- `fix_nino_bebe.py` — Fix con colores y tallas correctas para niño/bebé
- `fix_categories_final.py` — Fix de categorías por detección de tallas
- `assign_categories_monitor.py` — Monitor continuo de categorías por título
- `recreate_missing_nino.py` — Re-crear niños blancos que no aparecieron en WC

## 2026-05-21 (antes)

### Fixes críticos — CLI completamente funcional

#### `save-template` — HTTP 400 resuelto
- **CSRF token**: El token correcto viene de `<meta name="csrf-token">` en el HTML del dashboard, NO del valor de la cookie `_csrf`. La función `_fetch_csrf_token()` hace un GET al dashboard y extrae el meta tag.
- **Template key format**: El objeto `templates` usa la clave `"front_large_333"` (formato `{placementId}_{templateId}`), no `"0"` como antes.
- **Técnica**: `"T-SHIRT"` (no `"dtg"`).
- **`saveFlowType`**: `"DEFAULT"` (no `"PRODUCT_PUSH"`).
- **`title`**: Va dentro de `designData`, no en el payload de nivel superior.
- **`url` del layer**: Necesita la thumbnail URL del archivo (obtenida via `GET /files/{id}`).
- **Campos extra del layer**: ~25 campos adicionales (todos null/false) son necesarios para que el servidor acepte el payload.
- **`productOptions`**: Debe ser un objeto con claves de embroidery (todas null), no `null`.
- **`templateSelectedSizes`**: Igual que `sizes`.

#### `publish` — GraphQL mutation corregida
- **Mutation correcta**: `myProducts { publishProduct(...) { taskId taskPusherKey designId } }` (la anterior intentaba `publishProduct` directamente en raíz).
- **Tipo de `designData`**: El scalar `JSONObject!` del servidor acepta un **JSON string** (no un objeto Python). Hay que hacer `json.dumps(design_data)` antes de enviarlo.
- **Respuesta asíncrona**: Ahora devuelve `taskId` en lugar de `syncProductId`. Printful genera mockups en background (~1-2 min).
- **Campos del wizard**: El publish requiere campos del wizard de publicación: `description`, `prices`, `categoryIds`, `isVisible`, `productType`, `translationLanguage`, etc.
- **`customMockupData`**: Parámetro requerido en la mutation, pasa `null`.

#### Descubrimientos sobre la arquitectura
- La API pública (`api.printful.com`) usa Bearer token — solo válida para file library.
- El dashboard interno (`www.printful.com`) usa cookies de sesión de Playwright.
- Los IDs de archivo son los mismos entre la API pública y la library del dashboard.
- El endpoint `GET /files` (listing) fue eliminado (HTTP 410). Usar `GET /files/{id}` para obtener info de un archivo específico.

## 2026-05-20

### Creación inicial del CLI
- Proyecto Python + Typer + httpx + Playwright
- Comandos: `upload-file`, `save-template`, `publish`, `create-product`, `list-files`, `auth`, `config`
- Skill instalable via `printful-cli install-skill`
- Instalación: `uv tool install --editable .`
