"""rec-api: API REST de ShopFast (FastAPI). Documentación Swagger en /docs y OpenAPI en /openapi.json."""
from __future__ import annotations

import json
import logging
import time
import uuid

from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import dashboard_data as dd
from .core import EventPublisher, LiveStats, ModelClient, RateLimiter, is_loadtest_key, valid_api_key

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("rec-api")

TAGS = [
    {"name": "Recomendaciones", "description": "Recomendaciones personalizadas generadas por el modelo SVD desplegado en Amazon SageMaker."},
    {"name": "Eventos", "description": "Registro de clics y compras. Se publican en RabbitMQ y el event-consumer los guarda en MySQL."},
    {"name": "Operación", "description": "Estado del servicio, versión del modelo y métricas de rendimiento."},
    {"name": "Dashboard", "description": "Datos agregados que consume la página web del dashboard (/)."},
]
STATIC = Path(__file__).parent / "static"

app = FastAPI(
    title="API de Recomendaciones ShopFast",
    version="3.0.0",
    description=(
        "**Evaluación Parcial 3 – Equipo 10** (ITY1102, Duoc UC).\n\n"
        "API REST que entrega recomendaciones personalizadas de productos para la tienda ShopFast. "
        "Todas las rutas `/v1/` requieren la cabecera **x-api-key** (clave de prueba: `dev-key-shopfast`). "
        "Límite: 100 solicitudes por minuto por clave."
    ),
    openapi_tags=TAGS,
)
app.add_middleware(CORSMiddleware, allow_origins=["https://shopfast.example"], allow_methods=["GET", "POST"],
                   allow_headers=["x-api-key", "content-type"])

model = ModelClient()
publisher = EventPublisher()
limiter = RateLimiter(rate_per_min=100, burst=20)
live = LiveStats()
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class Item(BaseModel):
    product_id: int = Field(description="ID del producto recomendado")
    score: float | None = Field(default=None, description="Afinidad estimada (1 a 5). Vacío si es un producto más vendido")
    explanation: dict | None = Field(default=None, description="Explicación: componente de popularidad, componente personal y productos similares del historial")


class RecommendationResponse(BaseModel):
    user_id: int = Field(description="ID del usuario")
    model_version: str = Field(description="Versión del modelo que generó la respuesta")
    strategy: str = Field(description="svd_hybrid = personalizada · best_sellers = más vendidos (respaldo)")
    items: list[Item] = Field(description="Productos recomendados, de mayor a menor afinidad")
    latency_ms: float = Field(description="Tiempo de respuesta del modelo en milisegundos")


class InteractionIn(BaseModel):
    user_hash: str = Field(min_length=8, max_length=64, description="ID del usuario anonimizado (SHA-256 + sal)",
                           examples=["ab12cd34ef56aa00"])
    product_id: int = Field(ge=0, description="ID del producto", examples=[15])
    type: str = Field(pattern="^(click|purchase|view)$", description="Tipo de interacción: click, purchase (compra) o view (vista)",
                      examples=["purchase"])


def auth(request: Request, x_api_key: str | None = Header(default=None, description="Clave de acceso a la API (prueba: dev-key-shopfast)")):
    if not valid_api_key(x_api_key):
        raise HTTPException(401, "API Key inválida o ausente")
    # el rate limit protege los endpoints públicos de consumo (no el dashboard interno)
    publico = request.url.path.startswith(("/v1/recommendations", "/v1/interactions"))
    if publico and not is_loadtest_key(x_api_key) and not limiter.allow(x_api_key):
        raise HTTPException(429, "Límite de solicitudes excedido (100 por minuto)")
    return x_api_key


@app.middleware("http")
async def access_log(request: Request, call_next):
    rid = request.headers.get("x-request-id", str(uuid.uuid4()))
    t0 = time.perf_counter()
    resp = await call_next(request)
    ms = (time.perf_counter() - t0) * 1000
    if request.url.path.startswith("/v1/") and not request.url.path.startswith("/v1/dashboard") \
            and request.url.path != "/v1/stats":
        live.add(ms, resp.status_code, request.url.path)
    resp.headers["x-request-id"] = rid
    log.info(json.dumps({"request_id": rid, "path": request.url.path, "status": resp.status_code,
                         "latency_ms": round(ms, 2)}))  # sin datos personales
    return resp


@app.get("/health", tags=["Operación"], summary="Estado del servicio",
         description="Verificación de salud usada por el balanceador de carga (ALB). No requiere API Key.")
def health():
    return {"status": "ok", "model_mode": model.mode}


@app.get("/v1/recommendations/{user_id}", response_model=RecommendationResponse, tags=["Recomendaciones"],
         summary="Obtener recomendaciones para un usuario",
         description="Devuelve el Top-N de productos recomendados. Si el modelo no responde en 2 segundos o el usuario es "
                     "nuevo, entrega los productos más vendidos (estrategia best_sellers).",
         responses={401: {"description": "API Key inválida o ausente"}, 422: {"description": "Parámetros inválidos"},
                    429: {"description": "Límite de solicitudes excedido"}})
def recommendations(user_id: int,
                    n: int = Query(10, description="Cantidad de productos a recomendar (1 a 50)"),
                    explain: bool = Query(False, description="true = incluir la explicación de cada recomendación"),
                    history: str = Query("", description="Productos ya vistos o comprados, separados por coma (ej: 15,230). Se excluyen y se usan para explicar"),
                    _: str = Depends(auth)):
    if not 1 <= n <= 50:
        raise HTTPException(422, "n debe estar entre 1 y 50")
    hist = [int(x) for x in history.split(",") if x.strip().isdigit()]
    t0 = time.perf_counter()
    out = model.recommend({"user_id": user_id, "n": n, "history": hist, "explain": explain})
    out["latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return out


@app.post("/v1/interactions", status_code=202, tags=["Eventos"], summary="Registrar una interacción",
          description="Registra un clic, vista o compra. El evento se publica en RabbitMQ y se guarda de forma asíncrona en MySQL.",
          responses={202: {"description": "Interacción aceptada"}, 401: {"description": "API Key inválida o ausente"},
                     422: {"description": "Datos inválidos"}})
def interactions(ev: InteractionIn, _: str = Depends(auth)):
    event = EventPublisher.build_event(ev.user_hash, ev.product_id, ev.type)
    sink = publisher.publish(event)
    return {"accepted": True, "event_id": event["event_id"], "sink": sink}


@app.get("/v1/model/info", tags=["Operación"], summary="Información del modelo",
         description="Versión del modelo en uso, modo de ejecución (local o SageMaker) y cantidad de respuestas de respaldo.")
def model_info(_: str = Depends(auth)):
    m = getattr(model, "model", None)
    return {"mode": model.mode, "version": getattr(m, "version", "sagemaker"),
            "fallbacks": model.fallbacks}


@app.get("/v1/stats", tags=["Operación"], summary="Métricas de rendimiento en vivo",
         description="Total de solicitudes, throughput, códigos HTTP, latencias p50/p95/p99 (ms) y serie de los últimos 5 minutos.")
def stats(_: str = Depends(auth)):
    snap = live.snapshot()
    snap["fallbacks"] = model.fallbacks
    return snap


# ------------------------------------------------------------------ dashboard web
@app.get("/", include_in_schema=False)
def dashboard_page():
    return FileResponse(STATIC / "index.html")


@app.get("/v1/dashboard/overview", tags=["Dashboard"], summary="KPIs y gráficos del negocio")
def dash_overview(_: str = Depends(auth)):
    return dd.overview()


@app.get("/v1/dashboard/products", tags=["Dashboard"], summary="Catálogo de productos")
def dash_products(_: str = Depends(auth)):
    return dd.products()


@app.get("/v1/dashboard/users", tags=["Dashboard"], summary="Usuarios más activos")
def dash_users(top: int = Query(30, ge=1, le=200), _: str = Depends(auth)):
    return dd.active_users(top)


@app.get("/v1/dashboard/users/{user_id}/history", tags=["Dashboard"], summary="Historial de un usuario")
def dash_history(user_id: int, _: str = Depends(auth)):
    return dd.user_history(user_id)


@app.get("/v1/dashboard/model", tags=["Dashboard"], summary="Métricas y entrenamiento del modelo")
def dash_model(_: str = Depends(auth)):
    return dd.model_report()


@app.get("/v1/dashboard/performance", tags=["Dashboard"], summary="Resultados de pruebas de carga")
def dash_perf(_: str = Depends(auth)):
    return dd.performance_report()


@app.get("/v1/dashboard/tests", tags=["Dashboard"], summary="Resultados de las pruebas automatizadas")
def dash_tests(_: str = Depends(auth)):
    return dd.tests_report()


@app.get("/v1/dashboard/architecture", tags=["Dashboard"], summary="Servicios, endpoints y costos")
def dash_arch(_: str = Depends(auth)):
    return dd.architecture(model, publisher)


@app.get("/v1/dashboard/events", tags=["Dashboard"], summary="Últimos eventos publicados en la mensajería")
def dash_events(_: str = Depends(auth)):
    return dd.events(publisher)
