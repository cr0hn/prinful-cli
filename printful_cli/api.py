"""Todas las llamadas a la API de Printful (REST, RPC y GraphQL)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx

from .config import cookies_to_header, get_store_id, get_token, load_session
from .models import (
    PRODUCT_DEFAULTS,
    PrintfulFile,
    ProductTemplate,
    PublishResult,
    SyncProduct,
)

PRINTFUL_API = "https://api.printful.com"
PRINTFUL_WEB = "https://www.printful.com"

TIMEOUT = httpx.Timeout(60.0)


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _bearer_headers(token: str | None = None) -> dict[str, str]:
    t = token or get_token()
    if not t:
        raise ValueError(
            "No se encontró el Bearer token. "
            "Ejecuta: printful-cli config set-token TOKEN\n"
            "O define la variable de entorno PRINTFUL_TOKEN."
        )
    return {
        "Authorization": f"Bearer {t}",
        "Content-Type": "application/json",
    }


def _fetch_csrf_token(cookies: list[dict]) -> str | None:
    """Obtiene el CSRF token real desde el meta tag del HTML del dashboard."""
    cookie_str = cookies_to_header(cookies)
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0)) as client:
            resp = client.get(
                f"{PRINTFUL_WEB}/es/dashboard/product-templates",
                headers={
                    "Cookie": cookie_str,
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/124.0.0.0 Safari/537.36"
                    ),
                    "Accept": "text/html",
                },
                follow_redirects=True,
            )
        m = re.search(r'<meta name="csrf-token" content="([^"]+)"', resp.text)
        return m.group(1) if m else None
    except Exception:
        return None


def _session_headers(cookies: list[dict] | None = None, csrf_token: str | None = None) -> dict[str, str]:
    c = cookies or load_session()
    if not c:
        raise ValueError(
            "No se encontró sesión activa. "
            "Ejecuta: printful-cli auth"
        )
    # El CSRF token real viene del meta tag del HTML, no de la cookie _csrf
    token = csrf_token or _fetch_csrf_token(c)
    headers = {
        "Cookie": cookies_to_header(c),
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "X-Requested-With": "XMLHttpRequest",
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.printful.com/es/dashboard/product-templates",
        "Origin": "https://www.printful.com",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }
    if token:
        headers["X-CSRF-Token"] = token
    return headers


def _raise_for_status(resp: httpx.Response, context: str = "") -> None:
    if resp.status_code >= 400:
        try:
            body = resp.json()
        except Exception:
            body = resp.text[:500]
        msg = f"Error HTTP {resp.status_code}"
        if context:
            msg = f"{context}: {msg}"
        raise httpx.HTTPStatusError(
            f"{msg}\nRespuesta: {body}",
            request=resp.request,
            response=resp,
        )


# ---------------------------------------------------------------------------
# 1. Upload de archivos (Bearer token)
# ---------------------------------------------------------------------------

def upload_file_by_url(public_url: str, token: str | None = None) -> PrintfulFile:
    """
    Sube un archivo a la Printful file library usando una URL pública.
    Printful descarga la imagen desde la URL proporcionada.
    """
    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.post(
            f"{PRINTFUL_API}/files",
            headers=_bearer_headers(token),
            json={"url": public_url},
        )
    _raise_for_status(resp, "upload_file_by_url")
    data = resp.json()
    return PrintfulFile.from_dict(data.get("result", data))


def upload_file_local(file_path: Path | str, token: str | None = None) -> PrintfulFile:
    """
    Sube un archivo local a Printful.
    Nota: la API de Printful acepta URLs públicas. Para archivos locales
    necesitamos un servidor temporal o usar base64 (prone a errores de procesado).
    Esta función intenta base64 como fallback.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {path}")

    import base64
    content = base64.b64encode(path.read_bytes()).decode()
    mime_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"

    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.post(
            f"{PRINTFUL_API}/files",
            headers=_bearer_headers(token),
            json={
                "contents": content,
                "type": "default",
                "filename": path.name,
                "mime_type": mime_type,
            },
        )
    _raise_for_status(resp, "upload_file_local")
    data = resp.json()
    return PrintfulFile.from_dict(data.get("result", data))


# ---------------------------------------------------------------------------
# 2. Listar archivos (Bearer token)
# ---------------------------------------------------------------------------

def list_files(token: str | None = None, limit: int = 50) -> list[PrintfulFile]:
    """Lista los archivos en la Printful file library."""
    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.get(
            f"{PRINTFUL_API}/files",
            headers=_bearer_headers(token),
            params={"limit": limit},
        )
    _raise_for_status(resp, "list_files")
    data = resp.json()
    items = data.get("result", [])
    return [PrintfulFile.from_dict(f) for f in items]


# ---------------------------------------------------------------------------
# 3. Guardar template (RPC — session cookie)
# ---------------------------------------------------------------------------

def _build_design_data(
    file_id: int,
    product_id: int,
    color: str,
    sizes: dict[str, str],
    store_id: int = 0,
    template_placement_id: int | None = None,
    file_thumbnail_url: str | None = None,
    title: str | None = None,
    default_variant_id: int | None = None,
) -> dict:
    """Construye el objeto designData para RPC y GraphQL usando el formato exacto del dashboard."""
    # Obtener configuración específica del producto
    prod_cfg = PRODUCT_DEFAULTS.get(product_id, PRODUCT_DEFAULTS[71])
    placement_id = prod_cfg["placement_id"]
    tmpl_id = template_placement_id if template_placement_id is not None else prod_cfg["template_id"]
    position = prod_cfg["position"]
    variant_id = default_variant_id if default_variant_id is not None else prod_cfg.get("variant_id") or 150920

    template_key = f"{placement_id}_{tmpl_id}"
    color_hex = "#0b0b0b"  # Black Heather (approx)

    layer = {
        "type": "file",
        "fileId": file_id,
        "url": file_thumbnail_url,
        "position": position,
        "cropPosition": None,
        "overrideColors": None,
        "isCustomizable": 0,
        "customizeKey": None,
        "uniqueId": 1,
        "parentLayerUniqueId": None,
        "hasMirrorLayer": False,
        "isMirroredLayer": False,
        "animation": "",
        "overrideImage": None,
        "overrideImagePulse": None,
        "embroideryType": "",
        "isEmbroideryAfterMigration": None,
        "migratedToNewPicker": None,
        "patternType": None,
        "patternSpacing": None,
        "flipX": None,
        "flipY": None,
        "isUpscaled": False,
        "isRemovedBg": None,
        "isCropState": False,
        "removeBgPreview": None,
        "shouldUseTempFile": False,
        "isExisting": None,
        "quickDesignId": None,
        "groupType": None,
        "groupId": None,
        "uniqueGroupLayerId": None,
        "disableCentering": False,
        "isLocked": False,
        "insideLabelTemplateId": None,
    }

    return {
        "storeId": store_id,
        "productId": product_id,
        "productTemplateId": None,
        "customProductId": None,
        # productOptions varía según el placement
        "productOptions": (
            {
                "embroidery_type": None, "thread_colors": None, "thread_colors_3d": None,
                "thread_colors_chest_left": None, "thread_colors_chest_center": None,
                "thread_colors_large_center": None, "thread_colors_sleeve_left_top": None,
                "thread_colors_sleeve_right_top": None, "text_thread_colors_front_large": [],
            } if placement_id == "front_large" else {
                "embroidery_type": None, "thread_colors": None, "thread_colors_3d": None,
                f"text_thread_colors_{placement_id}": [],
            }
        ),
        "filesIdsByPlacement": {placement_id: [file_id]},
        "colors": {"0": color},
        "sizes": sizes,
        "templateSelectedSizes": sizes,
        "defaultGeneratorVariantId": variant_id,
        "templates": {
            template_key: {
                "templateId": tmpl_id,
                "placementId": placement_id,
                "layers": {"0": layer},
                "technique": "T-SHIRT",
                "placementName": "Impresión frontal de gran tamaño" if placement_id == "front_large" else "Impresión frontal",
            }
        },
        "title": title or "Unisex t-shirt",
        "quantities": None,
        "useSizeConversion": 1,
        "genderCategory": None,
        "generatorVariantsIdsToSave": {"0": variant_id},
        "productMockupIdsToGenerate": {},
        "mainProductMockupVariantId": None,
        "productMockupPlacementIdsToSave": None,
        "productMockupVariantIdsToGenerate": {},
        "multipleMockups": 0,
        "forceOrientation": "",
        "forceTemplateType": "simple",
        "generatorDesignId": None,
        "arePrintfilesHidden": 0,
        "templateKeysToSave": None,
        "orderId": None,
        "itemUniqueId": None,
        "labelTemplateType": None,
        # rawPlacementOptions varía según el producto
        "rawPlacementOptions": (
            {
                "0": {"placement": "front_large", "options": {}},
                "1": {"placement": "back", "options": {}},
                "2": {"placement": "sleeve_left", "options": {}},
                "3": {"placement": "sleeve_right", "options": {}},
                "4": {"placement": "label_inside", "options": {}},
                "5": {"placement": "label_outside", "options": {}},
            } if placement_id == "front_large" else {
                "0": {"placement": "front", "options": {}},
                "1": {"placement": "back", "options": {}},
            }
        ),
        "lifelikeVariants": {placement_id: [f"{color_hex}__{color}"]},
        "additionalGeneratorVariantIds": None,
        "designMeta": {},
        "marketplaceIdentities": None,
        "isTransparent": 0,
        "selectedVariantIds": None,
        "largeEmbroideryData": None,
        "technique": "T-SHIRT",
        "blankGeneratorVariantIds": {},
        "dataLayerData": None,
        "forceV3Mockups": 0,
    }


def get_file_info(file_id: int, token: str | None = None) -> PrintfulFile:
    """Obtiene la información de un archivo de Printful (incluyendo thumbnail_url)."""
    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.get(
            f"{PRINTFUL_API}/files/{file_id}",
            headers=_bearer_headers(token),
        )
    _raise_for_status(resp, "get_file_info")
    data = resp.json()
    return PrintfulFile.from_dict(data.get("result", data))


def save_template(
    file_id: int,
    product_id: int = 71,
    color: str = "Black Heather",
    sizes: dict[str, str] | None = None,
    name: str | None = None,
    store_id: int | None = None,
    cookies: list[dict] | None = None,
    template_placement_id: int | None = None,
    file_thumbnail_url: str | None = None,
    token: str | None = None,
) -> ProductTemplate:
    """
    Crea/guarda un template en Printful via RPC interno del dashboard.
    Requiere sesión activa (cookies de Playwright).
    """
    # Usar tallas por defecto según el producto si no se especifican
    if sizes is not None:
        effective_sizes = sizes
    else:
        effective_sizes = PRODUCT_DEFAULTS.get(product_id, PRODUCT_DEFAULTS[71])["sizes"]

    # Obtener thumbnail_url si no se proporcionó
    thumb_url = file_thumbnail_url
    if not thumb_url:
        try:
            file_info = get_file_info(file_id, token)
            thumb_url = file_info.thumbnail_url
        except Exception:
            thumb_url = None

    # Obtener CSRF token del HTML del dashboard (una sola vez)
    c = cookies or load_session()
    csrf_token = _fetch_csrf_token(c) if c else None

    design_data = _build_design_data(
        file_id=file_id,
        product_id=product_id,
        color=color,
        sizes=effective_sizes,
        store_id=0,
        template_placement_id=template_placement_id,
        file_thumbnail_url=thumb_url,
        title=name,
    )

    payload = {
        "designData": design_data,
        "existingTemplateId": None,
        "isDraftSave": False,
        "isFinalSubmit": True,
        "saveFlowType": "DEFAULT",
        "isUsingEmbroideryPredictions": False,
        "embroideryTaskId": None,
        "sourceOfCreation": None,
        "collectionId": None,
        "multipleProductsSessionId": None,
        "techniqueRecommendation": None,
    }

    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.post(
            f"{PRINTFUL_WEB}/rpc/product-templates-rpc/save",
            headers=_session_headers(c, csrf_token),
            json=payload,
        )
    _raise_for_status(resp, "save_template")
    data = resp.json()

    result = data.get("result", {})
    if isinstance(result, dict) and result.get("success") == 0:
        raise RuntimeError(f"Error RPC save_template: {data}")

    # La respuesta exitosa tiene: {"result": {"success": 1, "item": {...}}}
    item = result.get("item", result) if isinstance(result, dict) else result
    tmpl = ProductTemplate.from_dict(item)
    tmpl.file_id = file_id
    return tmpl


# ---------------------------------------------------------------------------
# 4. Publicar a WooCommerce (GraphQL — session cookie)
# El mutation correcto está dentro de myProducts y devuelve taskId (asíncrono)
# ---------------------------------------------------------------------------

_PUBLISH_MUTATION = (
    "mutation publishProduct($designData: JSONObject!, $customMockupData: JSONObject) {\n"
    "  myProducts {\n"
    "    publishProduct(designData: $designData, customMockupData: $customMockupData) {\n"
    "      taskPusherKey\n"
    "      taskId\n"
    "      designId\n"
    "      __typename\n"
    "    }\n"
    "    __typename\n"
    "  }\n"
    "}\n"
)


def publish_template(
    template_id: int,
    file_id: int,
    product_id: int = 71,
    color: str = "Black Heather",
    sizes: dict[str, str] | None = None,
    title: str | None = None,
    store_id: str | None = None,
    cookies: list[dict] | None = None,
    template_placement_id: int | None = None,
    file_thumbnail_url: str | None = None,
    token: str | None = None,
    retail_price: float = 14.0,
    description: str | None = None,
    category_ids: dict[str, str] | None = None,
) -> PublishResult:
    """
    Publica un template a WooCommerce via GraphQL de Printful.
    Requiere sesión activa (cookies de Playwright).
    La respuesta es asíncrona: devuelve taskId en lugar de syncProductId.
    """
    # Usar tallas por defecto según el producto si no se especifican
    if sizes is not None:
        effective_sizes = sizes
    else:
        effective_sizes = PRODUCT_DEFAULTS.get(product_id, PRODUCT_DEFAULTS[71])["sizes"]
    sid = int(store_id or get_store_id())

    # Obtener thumbnail_url si no se proporcionó
    thumb_url = file_thumbnail_url
    if not thumb_url:
        try:
            file_info = get_file_info(file_id, token)
            thumb_url = file_info.thumbnail_url
        except Exception:
            thumb_url = None

    # El designData para publish usa formato de template key "0" (no "front_large_333")
    # y tiene el storeId real + productTemplateId
    prod_cfg = PRODUCT_DEFAULTS.get(product_id, PRODUCT_DEFAULTS[71])
    placement_id = prod_cfg["placement_id"]
    tmpl_id_pub = template_placement_id if template_placement_id is not None else prod_cfg["template_id"]
    position_pub = prod_cfg["position"]
    layer = {
        "type": "file",
        "fileId": file_id,
        "url": thumb_url,
        "position": position_pub,
        "cropPosition": None,
        "overrideColors": None,
        "isCustomizable": 0,
        "customizeKey": None,
        "uniqueId": 1,
        "parentLayerUniqueId": None,
        "animation": None,
        "overrideImage": None,
        "overrideImagePulse": None,
        "embroideryType": None,
        "isEmbroideryAfterMigration": None,
        "migratedToNewPicker": None,
        "patternType": None,
        "patternSpacing": None,
        "flipX": False,
        "flipY": False,
        "isUpscaled": False,
        "isRemovedBg": False,
        "isCropState": False,
        "removeBgPreview": None,
        "shouldUseTempFile": False,
        "isExisting": True,
        "quickDesignId": None,
        "groupType": None,
        "groupId": None,
        "uniqueGroupLayerId": None,
        "disableCentering": False,
        "isLocked": False,
        "insideLabelTemplateId": None,
        "designColors": None,
    }

    design_data = {
        "storeId": sid,
        "productId": product_id,
        "productTemplateId": template_id,
        "customProductId": None,
        "productOptions": None,
        "filesIdsByPlacement": {placement_id: [file_id]},
        "colors": {"0": color},
        "sizes": effective_sizes,
        "templateSelectedSizes": {},
        "defaultGeneratorVariantId": None,
        "templates": {
            "0": {
                "templateId": tmpl_id_pub,
                "placementId": placement_id,
                "layers": {"0": layer},
                "technique": "T-SHIRT",
                "placementName": "Impresión frontal de gran tamaño" if placement_id == "front_large" else "Impresión frontal",
            }
        },
        "title": title or "Unisex t-shirt",
        "quantities": None,
        "useSizeConversion": 1,
        "genderCategory": None,
        "generatorVariantsIdsToSave": None,
        "productMockupIdsToGenerate": None,
        "mainProductMockupVariantId": None,
        "productMockupPlacementIdsToSave": None,
        "productMockupVariantIdsToGenerate": {},
        "multipleMockups": 0,
        "forceOrientation": "",
        "forceTemplateType": None,
        "generatorDesignId": None,
        "arePrintfilesHidden": 0,
        "templateKeysToSave": None,
        "orderId": None,
        "itemUniqueId": None,
        "labelTemplateType": None,
        "rawPlacementOptions": {
            "0": {"placement": "front_large", "options": {}},
            "1": {"placement": "back", "options": {}},
            "2": {"placement": "sleeve_left", "options": {}},
            "3": {"placement": "sleeve_right", "options": {}},
            "4": {"placement": "label_inside", "options": {}},
            "5": {"placement": "label_outside", "options": {}},
        },
        "lifelikeVariants": None,
        "additionalGeneratorVariantIds": None,
        "designMeta": {},
        "marketplaceIdentities": None,
        "isTransparent": 0,
        "selectedVariantIds": None,
        "largeEmbroideryData": None,
        "technique": "T-SHIRT",
        "blankGeneratorVariantIds": {},
        "dataLayerData": None,
        "forceV3Mockups": 0,
        # --- Campos del wizard de publicación ---
        "isVisible": 1,
        "productType": "T-SHIRT",
        "translationLanguage": "en_US",
        "tags": "",
        "productVendor": "",
        "skuPrefix": None,
        "isFreeShippingEnabled": 0,
        "withSizeGuide": 0,
        "selectedBrandingProfile": -1,
        "selectedShippingCost": None,
        "shippingProfileId": None,
        "is3dModelGenerationRequired": 0,
        "suggestedMarkup": None,
        "taxCode": None,
        "taxRuleId": None,
        "hasPodDescription": None,
        "podDescriptionText": None,
        "pushableVideoIds": None,
        "productTemplateIdToBindTo": None,
        "integrationMarketplaceCategoryIds": None,
        "sizeGuideUnits": {},
        "ebayGpsrInputInformation": {},
        "gpsrInputText": {},
        "gpsrText": None,
        "gpsrTextType": "",
        "gpsrInputTextPlaceholder": None,
        "chemicalWarningText": None,
        "environmentalText": None,
        "multiLanguageDetails": {
            "0": {"type": "title", "language": "en_US", "value": title or "Unisex t-shirt"},
            "1": {"type": "description", "language": "en_US", "value": description or ""},
        },
        "description": description or "",
        "categoryIds": category_ids or {},
        "prices": {
            str(i): {"priceKey": size, "retailPrice": retail_price}
            for i, size in enumerate(effective_sizes.values())
        },
    }

    c = cookies or load_session()
    csrf_token = _fetch_csrf_token(c) if c else None
    headers = _session_headers(c, csrf_token)

    # El servidor Printful espera designData como JSON string (custom scalar JSONObject)
    payload = {
        "operationName": "publishProduct",
        "variables": {
            "designData": json.dumps(design_data),
            "customMockupData": None,
        },
        "query": _PUBLISH_MUTATION,
    }

    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.post(
            f"{PRINTFUL_WEB}/graphql",
            headers=headers,
            json=payload,
        )

    _raise_for_status(resp, "publish_template")
    data = resp.json()

    errors = data.get("errors")
    if errors:
        raise RuntimeError(f"GraphQL errors: {errors}")

    result_data = data.get("data", {}).get("myProducts", {})
    return PublishResult.from_dict(result_data)


# ---------------------------------------------------------------------------
# 5. Listar productos de WooCommerce (Bearer token)
# ---------------------------------------------------------------------------

def list_products(token: str | None = None, store_id: str | None = None) -> list[SyncProduct]:
    """
    Lista los productos sincronizados con WooCommerce.
    Nota: la API REST de Printful puede devolver 400 para stores WooCommerce;
    en ese caso se lanza un error descriptivo.
    """
    sid = store_id or get_store_id()
    params: dict[str, Any] = {"limit": 100}
    if sid:
        params["store_id"] = sid

    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.get(
            f"{PRINTFUL_API}/store/products",
            headers=_bearer_headers(token),
            params=params,
        )

    if resp.status_code == 400:
        body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        raise RuntimeError(
            f"La API REST de Printful devuelve 400 para stores WooCommerce.\n"
            f"Respuesta: {body}\n"
            "Para listar productos usa el panel de WooCommerce o la API de WooCommerce directamente."
        )

    _raise_for_status(resp, "list_products")
    data = resp.json()
    items = data.get("result", [])
    return [SyncProduct.from_dict(p) for p in items]
