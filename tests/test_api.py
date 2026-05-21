"""Tests para el módulo de API de Printful."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from printful_cli.models import (
    DEFAULT_SIZES_ADULTO,
    PrintfulFile,
    ProductTemplate,
    PublishResult,
    SyncProduct,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_file_response():
    return {
        "result": {
            "id": 999,
            "type": "default",
            "hash": "abc123",
            "url": "https://files.printful.com/files/999/test.png",
            "filename": "test.png",
            "mime_type": "image/png",
            "size": 102400,
            "width": 4500,
            "height": 5400,
            "status": "ok",
            "created": 1700000000,
            "visible": True,
        }
    }


@pytest.fixture
def mock_template_response():
    return {
        "code": 200,
        "result": {
            "productTemplateId": 12345,
            "productId": 71,
            "colors": {"0": "Black Heather"},
            "sizes": DEFAULT_SIZES_ADULTO,
        },
    }


@pytest.fixture
def mock_publish_response():
    # Current format: publishProduct is nested inside myProducts
    return {
        "data": {
            "myProducts": {
                "publishProduct": {
                    "taskPusherKey": "generator-task-abc",
                    "taskId": 923079350,
                    "designId": 389168298,
                    "__typename": "PublishProductResponse",
                },
                "__typename": "MyProductsMutation",
            }
        }
    }


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def test_printful_file_from_dict(mock_file_response):
    f = PrintfulFile.from_dict(mock_file_response["result"])
    assert f.id == 999
    assert f.filename == "test.png"
    assert f.status == "ok"
    assert f.width == 4500


def test_product_template_from_dict(mock_template_response):
    t = ProductTemplate.from_dict(mock_template_response["result"])
    assert t.product_template_id == 12345
    assert t.product_id == 71


def test_publish_result_from_dict(mock_publish_response):
    r = PublishResult.from_dict(mock_publish_response["data"]["myProducts"])
    assert r.task_id == 923079350
    assert r.design_id == 389168298
    assert r.errors == []


def test_sync_product_from_dict():
    d = {"id": 1, "external_id": "ext-1", "name": "Camiseta", "variants": 9, "synced": 9}
    p = SyncProduct.from_dict(d)
    assert p.id == 1
    assert p.name == "Camiseta"
    assert p.variants == 9


# ---------------------------------------------------------------------------
# API: upload_file_by_url
# ---------------------------------------------------------------------------

def test_upload_file_by_url_success(mock_file_response):
    """upload_file_by_url llama correctamente a la API y devuelve PrintfulFile."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_file_response

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        from printful_cli.api import upload_file_by_url
        result = upload_file_by_url("https://example.com/test.png", token="test-token")

    assert result.id == 999
    assert result.filename == "test.png"
    # Verificar que se llamó con los parámetros correctos
    call_kwargs = mock_client.post.call_args
    assert "api.printful.com/files" in call_kwargs[0][0]


def test_upload_file_by_url_http_error():
    """upload_file_by_url lanza error en respuesta 4xx."""
    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.status_code = 401
    mock_resp.json.return_value = {"code": 401, "error": {"message": "Unauthorized"}}
    mock_resp.headers = {"content-type": "application/json"}
    mock_resp.request = MagicMock()

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        from printful_cli.api import upload_file_by_url
        with pytest.raises(httpx.HTTPStatusError):
            upload_file_by_url("https://example.com/test.png", token="bad-token")


# ---------------------------------------------------------------------------
# API: list_files
# ---------------------------------------------------------------------------

def test_list_files_success():
    """list_files devuelve lista de PrintfulFile."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "result": [
            {
                "id": 1,
                "type": "default",
                "hash": "h1",
                "url": "https://f.com/1.png",
                "filename": "a.png",
                "mime_type": "image/png",
                "size": 1024,
                "width": 100,
                "height": 100,
                "status": "ok",
                "created": 1700000000,
                "visible": True,
            }
        ]
    }

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        from printful_cli.api import list_files
        files = list_files(token="test-token")

    assert len(files) == 1
    assert files[0].filename == "a.png"


# ---------------------------------------------------------------------------
# API: _build_design_data
# ---------------------------------------------------------------------------

def test_build_design_data_structure():
    """_build_design_data produce la estructura correcta para la API."""
    from printful_cli.api import _build_design_data

    data = _build_design_data(
        file_id=123,
        product_id=71,
        color="Black Heather",
        sizes={"0": "S", "1": "M"},
        store_id=0,
        template_placement_id=333,
    )

    assert data["productId"] == 71
    assert data["colors"] == {"0": "Black Heather"}
    assert data["filesIdsByPlacement"]["front_large"] == [123]
    assert data["technique"] == "T-SHIRT"
    assert data["templates"]["front_large_333"]["templateId"] == 333
    assert data["templates"]["front_large_333"]["layers"]["0"]["fileId"] == 123
    assert data["storeId"] == 0


def test_build_design_data_with_store():
    """_build_design_data usa el store_id proporcionado."""
    from printful_cli.api import _build_design_data

    data = _build_design_data(
        file_id=999,
        product_id=71,
        color="White",
        sizes=DEFAULT_SIZES_ADULTO,
        store_id=12345678,
    )

    assert data["storeId"] == 12345678


# ---------------------------------------------------------------------------
# API: save_template
# ---------------------------------------------------------------------------

def test_save_template_success(mock_template_response):
    """save_template llama al RPC y devuelve ProductTemplate."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_template_response

    mock_cookies = [{"name": "session", "value": "abc", "domain": ".printful.com"}]

    with patch("httpx.Client") as mock_client_cls, \
         patch("printful_cli.api.load_session", return_value=mock_cookies):
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        from printful_cli.api import save_template
        result = save_template(file_id=123, product_id=71, color="Black Heather")

    assert result.product_template_id == 12345
    assert result.file_id == 123


# ---------------------------------------------------------------------------
# API: publish_template
# ---------------------------------------------------------------------------

def test_publish_template_success(mock_publish_response):
    """publish_template llama al GraphQL y devuelve PublishResult."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_publish_response

    mock_cookies = [{"name": "session", "value": "abc", "domain": ".printful.com"}]

    with patch("httpx.Client") as mock_client_cls, \
         patch("printful_cli.api.load_session", return_value=mock_cookies), \
         patch("printful_cli.api.get_store_id", return_value="12345678"):
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        from printful_cli.api import publish_template
        result = publish_template(
            template_id=12345,
            file_id=123,
            product_id=71,
            color="Black Heather",
        )

    assert result.task_id == 923079350
    assert result.design_id == 389168298
    assert result.errors == []


def test_publish_template_graphql_serializes_design_data(mock_publish_response):
    """El campo designData en GraphQL debe ser un JSON string."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_publish_response

    mock_cookies = [{"name": "s", "value": "x", "domain": ".printful.com"}]
    captured_payload = {}

    def capture_post(url, headers, json):
        captured_payload.update(json)
        return mock_resp

    with patch("httpx.Client") as mock_client_cls, \
         patch("printful_cli.api.load_session", return_value=mock_cookies), \
         patch("printful_cli.api.get_store_id", return_value="12345678"):
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.side_effect = capture_post
        mock_client_cls.return_value = mock_client

        from printful_cli.api import publish_template
        publish_template(template_id=1, file_id=1, product_id=71)

    # designData debe ser string JSON, no dict
    design_data_var = captured_payload.get("variables", {}).get("designData", "")
    assert isinstance(design_data_var, str)
    parsed = json.loads(design_data_var)
    assert isinstance(parsed, dict)
    assert "productId" in parsed
