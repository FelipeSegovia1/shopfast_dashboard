"""Pruebas unitarias e integración (no requieren AWS). Ejecutar: pytest -v"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "sagemaker"), str(ROOT / "api")]

from app.core import EventPublisher, ModelClient, RateLimiter, valid_api_key  # noqa: E402
from reco_core.metrics import classification_metrics, regression_metrics  # noqa: E402
from reco_core.model import SVDModel  # noqa: E402
import inference  # noqa: E402

MODEL_DIR = ROOT / "artifacts/model"


@pytest.fixture(scope="module")
def model():
    return inference.model_fn(str(MODEL_DIR))


# ---------------------------------------------------------------- unitarias
def test_tc01_svd_aprende_patron_simple():
    rng = np.random.default_rng(0)
    u = rng.integers(0, 50, 3000); i = rng.integers(0, 40, 3000)
    r = np.where((u % 2) == (i % 2), 5.0, 1.0).astype(np.float32)
    m = SVDModel(n_factors=8, n_epochs=60, lr=0.02, reg=0.01, batch_size=16).fit(u, i, r, 50, 40, verbose=False)
    assert regression_metrics(r, m.predict(u, i))["rmse"] < 0.6


def test_tc02_prediccion_en_rango(model):
    p = model.predict(np.arange(100), np.arange(100))
    assert p.min() >= 1.0 and p.max() <= 5.0


def test_tc03_top_n_excluye_historial(model):
    excl = {i for i, _ in model.top_n(10, 5)}
    nuevos = {i for i, _ in model.top_n(10, 10, exclude=excl)}
    assert not excl & nuevos and len(nuevos) == 10


def test_tc04_metricas_clasificacion():
    m = classification_metrics(np.array([5, 4, 2, 1]), np.array([4.5, 2.0, 4.0, 1.0]))
    assert m["tp"] == 1 and m["fp"] == 1 and m["fn"] == 1 and m["tn"] == 1
    assert m["f1"] == pytest.approx(0.5)


def test_tc05_rate_limiter_bloquea_exceso():
    rl = RateLimiter(rate_per_min=100, burst=20)
    t = 1000.0
    ok = sum(rl.allow("k", now=t) for _ in range(130))
    assert ok == 120 and rl.allow("k", now=t + 1.0)  # recupera ~1,7 tokens/s


def test_tc06_api_key(monkeypatch):
    monkeypatch.setenv("API_KEYS", "a1,b2")
    assert valid_api_key("a1") and not valid_api_key("zz") and not valid_api_key(None)


def test_tc07_evento_valido_e_invalido():
    ev = EventPublisher.build_event("ab12cd34ef56", 15, "purchase")
    assert len(ev["event_id"]) == 36 and ev["type"] == "purchase"
    with pytest.raises(ValueError):
        EventPublisher.build_event("ab12cd34ef56", 15, "hack")


# ------------------------------------------------------------- integración
def test_tc08_handler_sagemaker_end_to_end(model):
    body, ctype = inference.output_fn(inference.predict_fn(
        inference.input_fn(json.dumps({"user_id": 42, "n": 10, "explain": True, "history": [1, 2]})), model))
    out = json.loads(body)
    assert ctype == "application/json" and out["strategy"] == "svd_hybrid" and len(out["items"]) == 10
    assert "because_you_interacted_with" in out["items"][0]["explanation"]


def test_tc09_cold_start_usa_best_sellers(model):
    out = inference.predict_fn({"user_id": 10_000_000, "n": 5}, model)
    assert out["strategy"] == "best_sellers" and len(out["items"]) == 5


def test_tc10_fallback_ante_falla_del_endpoint():
    c = ModelClient(mode="local", model_dir=str(MODEL_DIR))
    c._inf = type("Roto", (), {"predict_fn": staticmethod(lambda p, m: 1 / 0)})
    out = c.recommend({"user_id": 1, "n": 10})
    assert out["strategy"] == "best_sellers" and c.fallbacks == 1


def test_tc11_payload_invalido():
    with pytest.raises(ValueError):
        inference.input_fn(json.dumps({"n": 3}))
    with pytest.raises(ValueError):
        inference.input_fn("x", content_type="text/plain")


def test_tc12_latencia_inferencia_bajo_500ms(model):
    t0 = time.perf_counter()
    for u in range(200):
        inference.predict_fn({"user_id": u, "n": 10}, model)
    assert (time.perf_counter() - t0) / 200 * 1000 < 500


def test_tc13_persistencia_modelo(tmp_path, model):
    model.save(tmp_path)
    m2 = SVDModel.load(tmp_path)
    assert np.allclose(m2.P[:5], model.P[:5]) and m2.pop_weight == model.pop_weight


# ------------------------------------------------------------ dashboard web
def test_tc14_estadisticas_en_vivo():
    from app.core import LiveStats
    s = LiveStats()
    for i in range(100):
        s.add(float(i + 1), 200 if i < 95 else 503, "/v1/recommendations/1", now=1000.0 + i * 0.1)
    snap = s.snapshot(now=1010.0)
    assert snap["total_requests"] == 100 and snap["status_codes"]["503"] == 5
    assert snap["p50_ms"] <= snap["p95_ms"] <= snap["p99_ms"] and snap["error_rate_pct"] == 5.0


def test_tc15_datos_del_dashboard():
    from app import dashboard_data as dd
    ov = dd.overview()
    assert ov["kpis"]["interacciones"] > 0 and len(ov["por_categoria"]) == 10 and len(ov["top_productos"]) == 10
    users = dd.active_users(5)
    assert len(users) == 5 and dd.user_history(users[0]["user_id"])
    assert "v2" in dd.model_report() and dd.architecture.__doc__ is None
