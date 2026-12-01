"""Lógica de negocio de la API (independiente de FastAPI para poder testearla).

- RateLimiter: token bucket por API Key (100 req/min, igual que EP1/EP2).
- ModelClient: invoca el endpoint de SageMaker; en modo LOCAL carga el modelo
  en memoria. Aplica timeout de 2 s, 1 reintento y fallback a best sellers.
- EventPublisher: publica interacciones en RabbitMQ (exchange `interactions`).
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
import uuid
from collections import Counter, deque
from pathlib import Path

log = logging.getLogger("rec-api")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "sagemaker"))


class RateLimiter:
    def __init__(self, rate_per_min: int = 100, burst: int = 20):
        self.capacity = rate_per_min + burst
        self.refill = rate_per_min / 60.0
        self.buckets: dict[str, tuple[float, float]] = {}
        self.lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self.lock:
            tokens, last = self.buckets.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.refill)
            if tokens < 1:
                self.buckets[key] = (tokens, now)
                return False
            self.buckets[key] = (tokens - 1, now)
            return True


DEFAULT_KEYS = "dev-key-shopfast,loadtest-key,demo-ratelimit"


def valid_api_key(key: str | None) -> bool:
    keys = {k.strip() for k in os.environ.get("API_KEYS", DEFAULT_KEYS).split(",") if k.strip()}
    return bool(key) and key in keys


def is_loadtest_key(key: str | None) -> bool:
    """Claves para pruebas de carga: no se les aplica el rate limit (sólo entorno de demo)."""
    keys = {k.strip() for k in os.environ.get("LOADTEST_KEYS", "loadtest-key").split(",") if k.strip()}
    return bool(key) and key in keys


class LiveStats:
    """Métricas en vivo de la API: latencias, códigos HTTP, throughput y serie temporal."""

    def __init__(self, maxlen: int = 20000):
        self.records: deque = deque(maxlen=maxlen)   # (ts, latency_ms, status, path)
        self.total = 0
        self.status = Counter()
        self.started = time.time()
        self.lock = threading.Lock()

    def add(self, latency_ms: float, status: int, path: str, now: float | None = None):
        with self.lock:
            self.records.append((now or time.time(), latency_ms, status, path))
            self.total += 1
            self.status[str(status)] += 1

    @staticmethod
    def _pct(sorted_vals, p):
        if not sorted_vals:
            return 0.0
        return round(sorted_vals[min(len(sorted_vals) - 1, int(p / 100 * len(sorted_vals)))], 2)

    def snapshot(self, window_s: int = 300, bucket_s: int = 5, now: float | None = None) -> dict:
        now = now or time.time()
        with self.lock:
            recs = [r for r in self.records if r[0] >= now - window_s]
            status = dict(self.status)
            total = self.total
        lat = sorted(r[1] for r in recs if r[3].startswith("/v1/recommendations") and r[2] < 400)
        last60 = [r for r in recs if r[0] >= now - 60]
        errors5xx = sum(1 for r in recs if r[2] >= 500)
        series = []
        n_buckets = window_s // bucket_s
        for b in range(n_buckets):
            t0 = now - window_s + b * bucket_s
            rb = [r for r in recs if t0 <= r[0] < t0 + bucket_s]
            lr = sorted(r[1] for r in rb)
            series.append({"t": round(t0 - now), "rps": round(len(rb) / bucket_s, 2),
                           "p95": self._pct(lr, 95), "errores": sum(1 for r in rb if r[2] >= 400)})
        return {"total_requests": total, "window_requests": len(recs),
                "rps_last_60s": round(len(last60) / 60, 2),
                "p50_ms": self._pct(lat, 50), "p95_ms": self._pct(lat, 95), "p99_ms": self._pct(lat, 99),
                "error_rate_pct": round(100 * errors5xx / max(len(recs), 1), 2),
                "status_codes": status, "uptime_s": round(now - self.started), "series": series}


class ModelClient:
    def __init__(self, mode: str | None = None, endpoint: str | None = None,
                 model_dir: str | None = None, timeout_s: float = 2.0):
        self.mode = mode or os.environ.get("MODEL_MODE", "local")
        self.endpoint = endpoint or os.environ.get("SAGEMAKER_ENDPOINT", "shopfast-reco-endpoint")
        self.timeout_s = timeout_s
        self.fallbacks = 0
        if self.mode == "sagemaker":
            import boto3
            from botocore.config import Config
            cfg = Config(read_timeout=timeout_s, connect_timeout=1, retries={"max_attempts": 2})
            self.rt = boto3.client("sagemaker-runtime", config=cfg)
            bs = os.environ.get("BEST_SELLERS", "")
            self.best_sellers = [int(x) for x in bs.split(",") if x] or list(range(10))
        else:
            import inference  # handler SageMaker reutilizado en local
            self._inf = inference
            self.model = inference.model_fn(model_dir or os.environ.get("MODEL_DIR", str(ROOT / "artifacts/model")))
            self.best_sellers = self.model.best_sellers

    def fallback(self, user_id: int, n: int, reason: str) -> dict:
        self.fallbacks += 1
        log.warning(json.dumps({"event": "fallback", "user_id": user_id, "reason": reason}))
        return {"user_id": user_id, "model_version": "fallback", "strategy": "best_sellers",
                "items": [{"product_id": i, "score": None} for i in self.best_sellers[:n]]}

    def recommend(self, payload: dict) -> dict:
        try:
            if self.mode == "sagemaker":
                r = self.rt.invoke_endpoint(EndpointName=self.endpoint, ContentType="application/json",
                                            Body=json.dumps(payload))
                return json.loads(r["Body"].read())
            return self._inf.predict_fn(payload, self.model)
        except Exception as e:  # timeout, 5xx tras el reintento, throttling
            return self.fallback(int(payload.get("user_id", -1)), int(payload.get("n", 10)), type(e).__name__)


class EventPublisher:
    """Publica en RabbitMQ; si el broker no está disponible guarda en memoria
    (la ruta de inferencia nunca depende de la mensajería)."""

    def __init__(self, url: str | None = None):
        self.url = url or os.environ.get("RABBITMQ_URL")
        self.buffer: list[dict] = []
        self.recent: deque = deque(maxlen=50)   # últimos eventos (para el dashboard)
        self.counts = Counter()
        self._ch = None
        if self.url:
            try:
                import pika
                conn = pika.BlockingConnection(pika.URLParameters(self.url))
                self._ch = conn.channel()
                self._ch.exchange_declare("interactions", exchange_type="fanout", durable=True)
            except Exception as e:  # pragma: no cover
                log.error("RabbitMQ no disponible: %s", e)

    @staticmethod
    def build_event(user_hash: str, product_id: int, type_: str) -> dict:
        if type_ not in {"click", "purchase", "view"}:
            raise ValueError("type debe ser click | purchase | view")
        if product_id < 0:
            raise ValueError("product_id inválido")
        return {"event_id": str(uuid.uuid4()), "type": type_, "user_hash": user_hash,
                "product_id": int(product_id), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    @property
    def broker(self) -> str:
        return "RabbitMQ" if self._ch is not None else "memoria (sin RABBITMQ_URL)"

    def publish(self, event: dict) -> str:
        self.recent.appendleft(event)
        self.counts[event["type"]] += 1
        if self._ch is not None:
            import pika
            self._ch.basic_publish("interactions", "", json.dumps(event),
                                   pika.BasicProperties(delivery_mode=2, message_id=event["event_id"]))
            return "rabbitmq"
        self.buffer.append(event)
        return "memory"
