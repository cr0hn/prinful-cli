# Skill: printful-cli

CLI en Python para gestionar productos de Printful para la tienda **Fucking Navidad**.
Automatiza el flujo completo: subir diseños → crear templates → publicar en WooCommerce.

## Instalación

```bash
cd /Users/cr0hn/Dropbox/Projects/fuckingnavidad/scripts/printful-cli
pip install -e .
playwright install chromium
```

## Variables de entorno soportadas

| Variable | Descripción |
|---|---|
| `PRINTFUL_TOKEN` | Bearer token de la API de Printful |
| `PRINTFUL_STORE_ID` | Store ID de WooCommerce (default: `YOUR_STORE_ID`) |

Se leen automáticamente del `.env` del directorio actual si existe.

## Ficheros de configuración

- `~/.config/printful-cli/config.json` — token, store_id, url base
- `~/.config/printful-cli/session.json` — cookies de sesión Playwright

## Flujo de trabajo estándar

### 1. Primera vez: configurar credenciales

```bash
# Configurar el Bearer token de Printful
printful-cli config set-token TU_TOKEN_AQUI

# Verificar configuración
printful-cli config show

# Hacer login en Printful con browser (para operaciones RPC/GraphQL)
printful-cli auth
```

### 2. Subir un diseño

```bash
# Subir archivo local
printful-cli upload-file /ruta/al/diseño.png

# Subir por URL pública (PATH es opcional cuando se usa --url)
printful-cli upload-file --url https://mi-servidor.com/diseno.png
```

### 3. Flujo completo (recomendado)

```bash
printful-cli create-product \
  --design ./designs/terminados/mi-diseno.png \
  --title "Camiseta Navidad Macarrona" \
  --color "Black Heather" \
  --sizes "XS,S,M,L,XL,2XL,3XL" \
  --product-id 71
```

### 4. Flujo manual paso a paso

```bash
# Paso 1: Subir diseño
printful-cli upload-file ./mi-diseno.png
# → anota el FILE_ID devuelto

# Paso 2: Crear template
printful-cli save-template \
  --file-id FILE_ID \
  --product-id 71 \
  --color "Black Heather" \
  --sizes "XS,S,M,L,XL,2XL,3XL"
# → anota el TEMPLATE_ID

# Paso 3: Publicar en WooCommerce
printful-cli publish \
  --template-id TEMPLATE_ID \
  --file-id FILE_ID \
  --color "Black Heather"
```

## Referencia de comandos

### `printful-cli auth`
Abre Chromium, espera que el usuario haga login en Printful y guarda las cookies.
Necesario para `save-template` y `publish`.

### `printful-cli upload-file [PATH] [--url URL] [--token TOKEN]`
Sube un archivo a la Printful file library. PATH o --url son obligatorios (se puede usar cualquiera de los dos).
Devuelve el FILE_ID necesario para los siguientes pasos.

### `printful-cli list-files [--token TOKEN] [--limit N]`
Lista los archivos en la file library de Printful.

### `printful-cli save-template --file-id ID --product-id ID --color COLOR [--sizes CSV] [--name NAME] [--store-id ID]`
Crea un template en Printful via RPC.
Requiere sesión activa (ejecutar `printful-cli auth` primero).

### `printful-cli publish --template-id ID --file-id ID [--product-id ID] [--color COLOR] [--sizes CSV] [--title TITLE] [--store-id ID]`
Publica un template en WooCommerce via GraphQL de Printful.
Requiere sesión activa.

### `printful-cli create-product --design PATH --title TITLE [--color COLOR] [--sizes CSV] [--product-id ID] [--price N] [--store-id ID]`
Flujo completo: upload + template + publish en un solo comando.
Requiere token Y sesión activa.

### `printful-cli list-products [--token TOKEN] [--store-id ID]`
Lista productos sincronizados con WooCommerce.
Nota: la API REST de Printful puede devolver 400 para stores WooCommerce.

### `printful-cli config set-token TOKEN`
Guarda el Bearer token en `~/.config/printful-cli/config.json`.

### `printful-cli config set-store STORE_ID`
Guarda el Store ID en la configuración.

### `printful-cli config show`
Muestra la configuración actual (token truncado por seguridad).

### `printful-cli install-skill`
Copia este skill.md a `~/.claude/skills/printful-cli.md`.

## Blueprints disponibles (Fucking Navidad)

| Nombre | product-id | Color | Descripción |
|---|---|---|---|
| BC3001 adulto negro | `71` | `Black Heather` | Bella+Canvas 3001 adulto |
| BC3001 adulto blanco | `71` | `White` | Bella+Canvas 3001 adulto |
| BC3001Y niño blanco | `307` | `White` | Bella+Canvas 3001Y niño |

Placement template ID fijo: `333` (front_large DTG).

## Los 12 diseños de Fucking Navidad

Los diseños están en `/Users/cr0hn/Dropbox/Projects/fuckingnavidad/designs/terminados/`.

Archivos disponibles:
- `camiseta-1.png` … `camiseta-12.png`

> **Nota:** Los File IDs de Printful se obtienen tras ejecutar `upload-file` y se muestran
> en la salida del comando. Guárdalos para poder referenciarlos sin re-subir el archivo.

Para crear todos los productos de una vez:

```bash
# Crear los 12 productos adulto negro (Bella+Canvas 3001)
for f in /Users/cr0hn/Dropbox/Projects/fuckingnavidad/designs/terminados/*.png; do
  nombre=$(basename "$f" .png)
  printful-cli create-product \
    --design "$f" \
    --title "Camiseta $nombre" \
    --color "Black Heather" \
    --sizes "XS,S,M,L,XL,2XL,3XL" \
    --product-id 71
done

# Para versión blanca (mismo blueprint, color diferente)
for f in /Users/cr0hn/Dropbox/Projects/fuckingnavidad/designs/terminados/*.png; do
  nombre=$(basename "$f" .png)
  printful-cli create-product \
    --design "$f" \
    --title "Camiseta $nombre Blanca" \
    --color "White" \
    --sizes "XS,S,M,L,XL,2XL,3XL" \
    --product-id 71
done
```

## Notas importantes sobre la API de Printful

1. **Bearer token** — Solo para `upload-file` y `list-files` (API pública `api.printful.com`).
2. **Session cookies** — Para `save-template` (RPC) y `publish` (GraphQL) se necesita la sesión del browser.
3. **list-products** — La API REST puede devolver 400 para stores WooCommerce. En ese caso gestiona los productos desde el panel de WooCommerce o la API de WooCommerce directamente.
4. **designData en GraphQL** — El campo `designData` se envía como **JSON string** (serializado), no como objeto.
5. **Store ID** — Para `save-template` se usa `storeId: 0`; para `publish` se usa el store ID real (`YOUR_STORE_ID`).
