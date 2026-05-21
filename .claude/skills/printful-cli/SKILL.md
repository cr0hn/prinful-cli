# Printful + WooCommerce — Integración y automatización de productos

Conocimiento técnico completo y verificado sobre cómo crear y gestionar productos en Printful para
una tienda WooCommerce, incluyendo la API pública, los endpoints internos del dashboard,
los errores frecuentes y cómo automatizarlo todo desde el CLI.

---

## La trampa más importante: dos sistemas completamente distintos

### API pública de Printful (`api.printful.com`)

Autenticación: `Authorization: Bearer TOKEN`  
Token: se genera en https://developers.printful.com/tokens

**Lo que sí funciona para tiendas WooCommerce:**
- `POST /files` — subir archivos al file library (NOTA: `GET /files` fue eliminado, HTTP 410)
- `GET /files/{id}` — info de un archivo específico (incluyendo thumbnail_url)
- `GET /products/{id}` — info de blueprints del catálogo
- `GET /store` — info de la tienda

**Lo que NO funciona para tiendas WooCommerce:**
```
POST /store/products → HTTP 400
"This API endpoint applies only to Printful stores based on the Manual Order / API platform."
```

Esto es permanente y por diseño. Usar siempre el dashboard interno para crear productos en WooCommerce.

### Dashboard interno de Printful (`www.printful.com`)

Autenticación: **cookie de sesión web** (HttpOnly) + **CSRF token del meta tag HTML**

**CRÍTICO**: El CSRF token correcto viene de `<meta name="csrf-token">` en el HTML del dashboard, NO del valor de la cookie `_csrf`. Son tokens distintos.

```python
import re, httpx
resp = httpx.get("https://www.printful.com/es/dashboard/product-templates",
                 headers={"Cookie": cookie_str, "User-Agent": "Mozilla/5.0 ..."})
m = re.search(r'<meta name="csrf-token" content="([^"]+)"', resp.text)
csrf_token = m.group(1)  # Este es el token correcto para X-CSRF-Token
```

---

## Flujo real para crear productos en WooCommerce via Printful

```
1. Subir diseño    → api.printful.com/files            (Bearer token)
2. Guardar template → www.printful.com/rpc/...save     (session cookie + CSRF)
3. Publicar a WC   → www.printful.com/graphql          (session cookie + CSRF)
4. WooCommerce     → recibe el producto vía Printful plugin (~1-2 min async)
```

### Paso 1: Subir archivo a file library

```bash
# Via URL pública (RECOMENDADO — base64 da status "failed")
curl -X POST https://api.printful.com/files \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://mi-servidor.com/diseño.png"}'
# Response: {"result": {"id": FILE_ID, "status": "waiting"}}
```

**Atención:** `status: "waiting"` es normal. El archivo se procesa de forma asíncrona.
`status: "failed"` significa que la subida base64 no funcionó — usar siempre URL pública.

Para obtener la thumbnail_url de un archivo: `GET /files/{FILE_ID}` (incluye thumbnail_url en la respuesta).

### Paso 2: Guardar template (RPC, session cookie)

```http
POST https://www.printful.com/rpc/product-templates-rpc/save
Cookie: {session_cookies_filtradas_a_printful.com}
X-CSRF-Token: {token_del_meta_tag_html}
X-Requested-With: XMLHttpRequest
Content-Type: application/json
```

**Payload (formato verificado 2026-05-21):**

```json
{
  "designData": {
    "storeId": 0,
    "productId": 71,
    "productTemplateId": null,
    "productOptions": {
      "embroidery_type": null,
      "thread_colors": null,
      "text_thread_colors_front_large": []
    },
    "filesIdsByPlacement": {"front_large": [FILE_ID]},
    "colors": {"0": "Black Heather"},
    "sizes": {"0":"XS","1":"S","2":"M","3":"L","4":"XL","5":"2XL","6":"3XL"},
    "templateSelectedSizes": {"0":"XS","1":"S","2":"M","3":"L","4":"XL","5":"2XL","6":"3XL"},
    "defaultGeneratorVariantId": 150920,
    "templates": {
      "front_large_333": {
        "templateId": 333,
        "placementId": "front_large",
        "layers": {
          "0": {
            "type": "file",
            "fileId": FILE_ID,
            "url": "https://files.cdn.printful.com/files/XXX/XXX_thumb.png",
            "position": {"areaWidth":15,"areaHeight":18,"left":2.1667,"top":3.6667,"width":10.6667,"height":10.6667,"rotation":0},
            "cropPosition": null, "overrideColors": null,
            "isCustomizable": 0, "customizeKey": null,
            "uniqueId": 1, "parentLayerUniqueId": null,
            "hasMirrorLayer": false, "isMirroredLayer": false,
            "animation": "", "overrideImage": null, "overrideImagePulse": null,
            "embroideryType": "", "isEmbroideryAfterMigration": null,
            "migratedToNewPicker": null, "patternType": null, "patternSpacing": null,
            "flipX": null, "flipY": null, "isUpscaled": false, "isRemovedBg": null,
            "isCropState": false, "removeBgPreview": null, "shouldUseTempFile": false,
            "isExisting": null, "quickDesignId": null,
            "groupType": null, "groupId": null, "uniqueGroupLayerId": null,
            "disableCentering": false, "isLocked": false, "insideLabelTemplateId": null
          }
        },
        "technique": "T-SHIRT",
        "placementName": "Impresión frontal de gran tamaño"
      }
    },
    "title": "Nombre del producto",
    "technique": "T-SHIRT",
    "useSizeConversion": 1,
    "rawPlacementOptions": {
      "0":{"placement":"front_large","options":{}},
      "1":{"placement":"back","options":{}},
      "2":{"placement":"sleeve_left","options":{}},
      "3":{"placement":"sleeve_right","options":{}},
      "4":{"placement":"label_inside","options":{}},
      "5":{"placement":"label_outside","options":{}}
    }
  },
  "existingTemplateId": null,
  "isDraftSave": false,
  "isFinalSubmit": true,
  "saveFlowType": "DEFAULT",
  "isUsingEmbroideryPredictions": false,
  "embroideryTaskId": null,
  "sourceOfCreation": null,
  "collectionId": null,
  "multipleProductsSessionId": null,
  "techniqueRecommendation": null
}
```

**Notas clave:**
- `storeId: 0` en save (no el real)
- Template key es `"front_large_333"` (formato `{placementId}_{templateId}`), NO `"0"`
- `technique: "T-SHIRT"` (no `"dtg"`)
- `saveFlowType: "DEFAULT"` (no `"PRODUCT_PUSH"`)
- `url` del layer: usar thumbnail_url del archivo (obtenida via `GET /files/{id}`)
- `title` va dentro de `designData`
- Los campos extra del layer son necesarios (aunque sean null/false)

Response exitosa: `{"result": {"success": 1, "item": {"id": TEMPLATE_ID, ...}}}`

### Paso 3: Publicar a WooCommerce (GraphQL, session cookie)

```http
POST https://www.printful.com/graphql
Cookie: {session_cookies}
X-CSRF-Token: {csrf_from_meta_tag}
X-Requested-With: XMLHttpRequest
Content-Type: application/json
```

**GraphQL mutation (verificada 2026-05-21):**
```graphql
mutation publishProduct($designData: JSONObject!, $customMockupData: JSONObject) {
  myProducts {
    publishProduct(designData: $designData, customMockupData: $customMockupData) {
      taskPusherKey
      taskId
      designId
      __typename
    }
    __typename
  }
}
```

**Variables:**
```json
{
  "designData": "JSON_STRING_del_design_data",
  "customMockupData": null
}
```

**CRÍTICO**: `designData` se envía como **JSON string** (no objeto JSON), aunque el tipo GraphQL sea `JSONObject!`. El scalar custom del servidor acepta tanto strings como objetos.

**`designData` para publish (formato diferente al de save):**
```json
{
  "storeId": YOUR_STORE_ID,
  "productId": 71,
  "productTemplateId": TEMPLATE_ID,
  "filesIdsByPlacement": {"front_large": [FILE_ID]},
  "colors": {"0": "Black Heather"},
  "sizes": {"0":"XS",...},
  "templates": {
    "0": {
      "templateId": 333,
      "placementId": "front_large",
      "layers": {"0": {... layer con isExisting: true ...}},
      "technique": "T-SHIRT"
    }
  },
  "title": "Nombre del producto",
  "description": "Descripción del producto",
  "prices": {"0":{"priceKey":"XS","retailPrice":14},...},
  "categoryIds": {"0": "WC_CATEGORY_ID"},
  "isVisible": 1,
  "productType": "T-SHIRT",
  "translationLanguage": "en_US",
  "technique": "T-SHIRT",
  ... otros campos del wizard (ver código del CLI) ...
}
```

**Diferencias save vs publish:**
- `storeId`: `0` en save, ID real en publish
- Template key: `"front_large_333"` en save, `"0"` en publish
- `isExisting` del layer: `null` en save, `true` en publish
- Publish incluye campos del wizard: `description`, `prices`, `categoryIds`, `isVisible`, etc.

**Respuesta del publish (asíncrona):**
```json
{
  "data": {
    "myProducts": {
      "publishProduct": {
        "taskPusherKey": "generator-task-XXX",
        "taskId": 923076526,
        "designId": 389168298
      }
    }
  }
}
```

El `taskId` es para polling del status. El producto aparece en WooCommerce en ~1-2 minutos.

---

## Autenticación: obtener la session cookie

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("https://www.printful.com/login")
    page.wait_for_url("**/dashboard**", timeout=120000)
    cookies = [dict(c) for c in context.cookies()]
    # Guardar cookies (solo las de printful.com)
    printful_cookies = [c for c in cookies if "printful.com" in c.get("domain", "")]
```

```bash
# Via CLI:
printful-cli auth  # Abre browser automáticamente
```

---

## Errores frecuentes y soluciones

### `save-template: success: 0` (HTTP 200 pero falla)
**Causa:** CSRF token incorrecto (usando valor de cookie `_csrf` en lugar del meta tag).  
**Solución:** Obtener CSRF de `<meta name="csrf-token" content="...">` en el HTML del dashboard.

### `publish: Cannot query field "publishProduct" on type "Mutation"`
**Causa:** La mutation antigua usaba `publishProduct` directamente en la raíz del schema.  
**Solución:** La mutation correcta está dentro de `myProducts { publishProduct(...) { ... } }`.

### `publish: Variable "$designData" of type "String!" used in position expecting type "JSONObject!"`
**Causa:** Se declaró `$designData: String!` pero el schema espera `JSONObject!`.  
**Solución:** Cambiar el tipo de la variable en la mutation a `JSONObject!`.

### `publish: Internal server error` (aunque el tipo sea correcto)
**Causa:** `designData` se envía como objeto Python, pero el servidor espera un JSON string.  
**Solución:** Hacer `json.dumps(design_data)` antes de ponerlo en las variables.

### `HTTP 400: Incapaz de verificar los datos enviados`
**Causa:** CSRF token incorrecto o cookies expiradas.  
**Solución:** Renovar sesión con `printful-cli auth` y usar el CSRF del meta tag.

### `GET /files → HTTP 410`
**Causa:** El endpoint de listado de archivos fue eliminado permanentemente.  
**Solución:** Usar `GET /files/{id}` para un archivo específico.

### `file upload: status "failed"`
**Causa:** Subida con base64 — Printful la acepta pero no la procesa.  
**Solución:** Usar siempre `{"url": "https://..."}` apuntando a una URL pública HTTPS.

### `HTTP 403` en endpoints RPC o GraphQL
**Causa:** Session cookies expiradas.  
**Solución:** Re-ejecutar el login con `printful-cli auth`.

---

## Blueprints verificados — Restricciones críticas por producto

### BC3001 — Adulto Unisex (product-id=71)
| Campo | Valor |
|---|---|
| Placement | `front_large` |
| Template ID | `333` |
| Template key (save) | `front_large_333` |
| Tallas válidas | XS, S, M, L, XL, 2XL, 3XL, 4XL, 5XL |
| Colores disponibles | `"Black Heather"`, `"White"`, `"Black"`, y muchos más |
| Default variant ID | `150920` (Black Heather M) |
| WC Category | `camisetas-chico` (16) y/o `camisetas-chica` (17) |

### BC3001Y — Niño/a (product-id=307) ⚠️ RESTRICCIONES
| Campo | Valor |
|---|---|
| Placement | `front` (NO `front_large`) |
| Template ID | `9` |
| Template key (save) | `front_9` |
| Tallas válidas | **S, M, L, XL** — NO tiene XS ni 2XL ni superiores |
| Colores | `"Black"`, `"White"` — **NO existe `"Black Heather"`** |
| Default variant ID | `9427` (White M) |
| WC Category | **SOLO** `camisetas-nino` (19) — nunca añadir chico/chica/bebe |
| Auto-sync | El plugin WC puede auto-sincronizar variantes BC3001Y con títulos "X — Niño/a" |

### BC3001B — Bebé (product-id=305) ⚠️ RESTRICCIONES
| Campo | Valor |
|---|---|
| Placement | `front` (NO `front_large`) |
| Template ID | `55` |
| Template key (save) | `front_55` |
| Tallas válidas | **"6-12m", "12-18m", "18-24m"** — formato con guión, solo 3 tallas |
| Colores | `"Black"`, `"White"` — **NO existe `"Black Heather"`** |
| WC Category | **SOLO** `camisetas-bebe` (18) |

---

## Requisitos de producto en WooCommerce

### Imágenes
- **Máximo 6-7 imágenes** por producto
- La imagen principal (portada) NO debe ser la "ghost" (camiseta sola sobre fondo blanco sin diseño)
- Filtrar imágenes con `ghost`, `whitebg`, `base_whitebg` en la URL
- Usar variedad: diferentes ángulos, vistas y modelos si los hay

### Descripciones
- **Mínimo 100 caracteres**, idealmente 200-350
- Deben ser **originales por producto** — nunca la misma para todos
- Estilo macarra/canalla con storytelling relacionado con el diseño
- Siempre con tema navideño y relacionadas con la imagen de la camiseta
- **NO** usar texto genérico de Printful como descripción del producto

### Categorías (reglas estrictas)
```
Adulto (chico/chica) → camisetas-chico (16) y/o camisetas-chica (17)
Niño/a              → SOLO camisetas-nino (19), nunca mezclar con chico/chica/bebe
Bebé                → SOLO camisetas-bebe (18), nunca mezclar con otros
```
Si un producto niño aparece en chico/chica: usar `--fix` en `review-products` o actualizar vía WC API.

### Colores por tipo de diseño
- Diseños con fondo blanco/claro/transparente → `"White"` (para adulto) o `"White"` (para niño/bebé)
- Diseños con fondo oscuro → `"Black Heather"` (adulto) o `"Black"` (niño/bebé)

---

## Instalación del CLI

```bash
# Instalar globalmente con uv (desde el directorio del proyecto)
cd scripts/printful-cli && uv tool install --editable .

# Configurar Bearer token
printful-cli config set-token TOKEN

# Autenticación (abre browser)
printful-cli auth

# Instalar skill en Claude Code
printful-cli install-skill
```

## Comandos principales

```bash
# Flujo completo adulto (negro, por defecto)
printful-cli create-product \
  --design ./diseño.png \
  --title "Nombre del producto" \
  --design-url "https://servidor.com/diseño.png"

# Adulto blanco (diseños con fondo claro)
printful-cli create-product --color "White" --design ./diseño.png --title "..." --design-url "..."

# Niño (BC3001Y) — usar "Black" o "White", nunca "Black Heather"
printful-cli create-product --product-id 307 --color "Black" --design ./diseño.png --title "... — Niño/a" --design-url "..."

# Bebé (BC3001B) — usar "Black" o "White", nunca "Black Heather"
printful-cli create-product --product-id 305 --color "Black" --design ./diseño.png --title "... — Bebé" --design-url "..."

# Pasos individuales
printful-cli upload-file --url "https://servidor.com/diseño.png"
printful-cli save-template --file-id FILE_ID --name "nombre"
printful-cli publish --template-id TEMPLATE_ID --file-id FILE_ID --title "nombre"

# Auditoría de productos WooCommerce
printful-cli review-products \
  --wc-url "https://tienda.com/wp-json/wc/v3" \
  --wc-key "ck_..." \
  --wc-secret "cs_..."

# Auditoría + fixes automáticos
printful-cli review-products --wc-url "..." --wc-key "..." --wc-secret "..." --fix

# Utilidades
printful-cli auth              # Renovar sesión
printful-cli config show       # Ver configuración
printful-cli config set-token TOKEN
```

---

## Endpoints internos del dashboard (capturados por reverse engineering)

```
Catálogo de productos:
  POST /graphql?getCatalogData
  GET  /rpc/search-rpc/products/?q=QUERY&flowType=productsTemplates

Al cargar el editor:
  POST /rpc/product-generator-rpc/get-generator-product-data
  POST /rpc/product-generator-rpc/get-generator-design-data
  POST /rpc/product-generator-rpc/get-generator-variant-data

File library:
  POST /rpc/library-rpc/get-directory
  POST /rpc/library-rpc/get-directory-configs
  POST /rpc/library-rpc/get-recently-used-files
  POST /rpc/library-rpc/get-directory-files

Verificación antes de guardar:
  POST /rpc/designer-rpc/get-technique-recommendations

Al guardar el template:
  POST /rpc/product-templates-rpc/save   ← PASO 2

Wizard de publicación:
  POST /graphql?getStores
  POST /graphql?getMockupsStepData
  POST /graphql?getPricingStepData
  POST /graphql?getDetailsStepData
  POST /graphql?publishProduct            ← PASO 3 (dentro de myProducts mutation)

Polling del estado de publicación:
  POST /rpc/sync-rpc/get-sync-products-list-data
```
