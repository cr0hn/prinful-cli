"""Dataclasses para respuestas de la API de Printful."""
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PrintfulFile:
    id: int
    type: str
    hash: str
    url: str
    filename: str
    mime_type: str
    size: int
    width: int | None
    height: int | None
    status: str
    created: int
    visible: bool
    thumbnail_url: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "PrintfulFile":
        return cls(
            id=d.get("id", 0),
            type=d.get("type", ""),
            hash=d.get("hash", ""),
            url=d.get("url", ""),
            filename=d.get("filename", ""),
            mime_type=d.get("mime_type", ""),
            size=d.get("size", 0),
            width=d.get("width"),
            height=d.get("height"),
            status=d.get("status", ""),
            created=d.get("created", 0),
            visible=d.get("visible", True),
            thumbnail_url=d.get("thumbnail_url"),
        )


@dataclass
class ProductTemplate:
    product_template_id: int
    title: str | None
    product_id: int
    colors: dict[str, str]
    sizes: dict[str, str]
    file_id: int | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "ProductTemplate":
        # La respuesta del dashboard usa "id" en lugar de "productTemplateId"
        template_id = d.get("id") or d.get("productTemplateId", 0)
        return cls(
            product_template_id=int(template_id) if template_id else 0,
            title=d.get("title"),
            product_id=d.get("productId") or d.get("product_id", 71),
            colors=d.get("colors", {}),
            sizes=d.get("sizes", {}),
            file_id=None,
        )


@dataclass
class SyncProduct:
    id: int
    external_id: str
    name: str
    variants: int
    synced: int
    thumbnail_url: str | None = None
    is_ignored: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> "SyncProduct":
        return cls(
            id=d.get("id", 0),
            external_id=d.get("external_id", ""),
            name=d.get("name", ""),
            variants=d.get("variants", 0),
            synced=d.get("synced", 0),
            thumbnail_url=d.get("thumbnail_url"),
            is_ignored=d.get("is_ignored", False),
        )


@dataclass
class PublishResult:
    sync_product_id: int | None
    task_id: int | None = None
    task_pusher_key: str | None = None
    design_id: int | None = None
    errors: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "PublishResult":
        # Nuevo formato: {"publishProduct": {"taskId": ..., "taskPusherKey": ..., "designId": ...}}
        data = d.get("publishProduct", d)
        return cls(
            sync_product_id=data.get("syncProductId"),
            task_id=data.get("taskId"),
            task_pusher_key=data.get("taskPusherKey"),
            design_id=data.get("designId"),
            errors=data.get("errors") or [],
        )


# Blueprints confirmados de Printful
BLUEPRINTS = {
    "BC3001_ADULTO_NEGRO": {
        "product_id": 71,
        "color": "Black Heather",
        "template_id": 333,
        "placement_id": "front_large",
        "description": "Bella+Canvas 3001 adulto negro",
    },
    "BC3001_ADULTO_BLANCO": {
        "product_id": 71,
        "color": "White",
        "template_id": 333,
        "placement_id": "front_large",
        "description": "Bella+Canvas 3001 adulto blanco",
    },
    "BC3001Y_NINO": {
        "product_id": 307,
        "template_id": 9,
        "placement_id": "front",
        "description": "Bella+Canvas 3001Y niño/a",
    },
    "BC3001B_BEBE": {
        "product_id": 305,
        "template_id": 55,
        "placement_id": "front",
        "description": "Bella+Canvas 3001B bebé",
    },
}

DEFAULT_SIZES_ADULTO = {
    "0": "XS", "1": "S", "2": "M", "3": "L",
    "4": "XL", "5": "2XL", "6": "3XL", "7": "4XL", "8": "5XL",
}

DEFAULT_SIZES_NINO = {
    "0": "S", "1": "M", "2": "L", "3": "XL",
}

DEFAULT_SIZES_BEBE = {
    "0": "6-12m", "1": "12-18m", "2": "18-24m",
}

# Posiciones por blueprint (centradas, proporcionadas al área de impresión)
DEFAULT_POSITION = {  # BC3001 adulto — front_large (15x18 inches)
    "areaWidth": 15, "areaHeight": 18,
    "left": 2.1667, "top": 3.6667, "width": 10.6667, "height": 10.6667, "rotation": 0,
}

DEFAULT_POSITION_NINO = {  # BC3001Y niño — front (10x12 inches)
    "areaWidth": 10, "areaHeight": 12,
    "left": 1.5, "top": 2.5, "width": 7.0, "height": 7.0, "rotation": 0,
}

DEFAULT_POSITION_BEBE = {  # BC3001B bebé — front (7x8 inches)
    "areaWidth": 7, "areaHeight": 8,
    "left": 1.0, "top": 1.6, "width": 5.0, "height": 5.0, "rotation": 0,
}

PRODUCT_DEFAULTS = {
    # BC3001 adulto: front_large, tallas XS-5XL, default variant Black Heather M
    71:  {"placement_id": "front_large", "template_id": 333, "position": DEFAULT_POSITION,       "sizes": DEFAULT_SIZES_ADULTO, "variant_id": 150920,  "default_color": "Black Heather"},
    # BC3001Y niño/a: front, tallas S-XL (NO XS, 2XL), default variant Black M — "Black Heather" NO existe
    307: {"placement_id": "front",       "template_id": 9,   "position": DEFAULT_POSITION_NINO,  "sizes": DEFAULT_SIZES_NINO,   "variant_id": 9427,    "default_color": "Black"},
    # BC3001B bebé: front, tallas 6-12m/12-18m/18-24m (NO 6m/24m por separado), "Black Heather" NO existe
    305: {"placement_id": "front",       "template_id": 55,  "position": DEFAULT_POSITION_BEBE,  "sizes": DEFAULT_SIZES_BEBE,   "variant_id": None,    "default_color": "Black"},
}
