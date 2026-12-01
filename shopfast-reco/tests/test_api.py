"""Pruebas de contrato de la API REST (requiere fastapi + httpx: pip install -r api/requirements.txt)."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

c = TestClient(app)
H = {"x-api-key": "dev-key-shopfast"}


def test_health():
    assert c.get("/health").json()["status"] == "ok"


def test_sin_api_key_401():
    assert c.get("/v1/recommendations/1").status_code == 401


def test_recomendaciones_200():
    r = c.get("/v1/recommendations/1?n=10&explain=true&history=3,4", headers=H)
    assert r.status_code == 200 and len(r.json()["items"]) == 10


def test_n_invalido_422():
    assert c.get("/v1/recommendations/1?n=500", headers=H).status_code == 422


def test_interaccion_202():
    r = c.post("/v1/interactions", headers=H, json={"user_hash": "ab12cd34ef56", "product_id": 5, "type": "click"})
    assert r.status_code == 202 and r.json()["accepted"]


def test_openapi_publicado():
    assert "/v1/recommendations/{user_id}" in c.get("/openapi.json").json()["paths"]


def test_dashboard_web_y_datos():
    assert "ShopFast" in c.get("/").text
    for ruta in ["overview", "users", "model", "performance", "architecture", "events", "tests"]:
        assert c.get(f"/v1/dashboard/{ruta}", headers=H).status_code == 200


def test_stats_en_vivo():
    c.get("/v1/recommendations/1", headers=H)
    d = c.get("/v1/stats", headers=H).json()
    assert d["total_requests"] >= 1 and "series" in d
