"""Datos que consume la página web del dashboard (independiente de FastAPI para poder testearlo)."""
from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("DATA_DIR", ROOT / "data/raw"))
ARTIFACTS = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
RESULTS = Path(os.environ.get("RESULTS_DIR", ROOT / "results"))

# Estimación mensual de costos AWS (us-east-1, precios de lista)
COSTOS_AWS = [
    {"recurso": "SageMaker endpoint ml.t2.medium", "usd": 40.88},
    {"recurso": "NAT Gateway", "usd": 32.85},
    {"recurso": "RDS MySQL Multi-AZ", "usd": 29.42},
    {"recurso": "Fargate rec-api (2 tareas)", "usd": 28.84},
    {"recurso": "Application Load Balancer", "usd": 22.27},
    {"recurso": "Fargate consumer + RabbitMQ + otros", "usd": 21.63},
    {"recurso": "CloudWatch, S3, ECR", "usd": 6.00},
    {"recurso": "SageMaker Training (semanal)", "usd": 0.08},
]

ENDPOINTS = [
    {"metodo": "GET", "ruta": "/v1/recommendations/{user_id}", "descripcion": "Top-N personalizado (n, explain, history)", "auth": "API Key"},
    {"metodo": "POST", "ruta": "/v1/interactions", "descripcion": "Registra clic / vista / compra → RabbitMQ", "auth": "API Key"},
    {"metodo": "GET", "ruta": "/v1/model/info", "descripcion": "Versión del modelo y respaldos", "auth": "API Key"},
    {"metodo": "GET", "ruta": "/v1/stats", "descripcion": "Latencias p50/p95/p99 y throughput en vivo", "auth": "API Key"},
    {"metodo": "GET", "ruta": "/v1/dashboard/*", "descripcion": "Datos agregados para este dashboard", "auth": "API Key"},
    {"metodo": "GET", "ruta": "/health", "descripcion": "Health check del balanceador (ALB)", "auth": "Pública"},
    {"metodo": "GET", "ruta": "/docs", "descripcion": "Documentación Swagger / OpenAPI", "auth": "Pública"},
]


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@lru_cache(maxsize=1)
def _frames():
    inter = pd.read_csv(DATA / "interactions.csv")
    prods = pd.read_csv(DATA / "products.csv")
    return inter.merge(prods, on="product_id", how="left"), prods


def products() -> list[dict]:
    _, prods = _frames()
    return prods.rename(columns={"price_usd": "price"}).to_dict(orient="records")


def overview() -> dict:
    df, prods = _frames()
    pos = df[df.rating >= 4]
    mes = pd.to_datetime(df.ts).dt.to_period("M").astype(str)
    por_cat = (df.groupby("category").agg(interacciones=("rating", "size"), rating=("rating", "mean"))
               .reset_index().sort_values("interacciones", ascending=False))
    top = (pos.groupby(["product_id", "name", "category"]).size().nlargest(10)
           .reset_index(name="positivas"))
    act = df.groupby("user_id").size()
    bins = [0, 1, 2, 3, 5, 10, 10_000]
    labels = ["1", "2", "3", "4-5", "6-10", "11+"]
    seg = pd.cut(act, bins=bins, labels=labels).value_counts().reindex(labels).fillna(0).astype(int)
    return {
        "kpis": {"usuarios": int(df.user_id.nunique()), "productos": int(len(prods)),
                 "interacciones": int(len(df)), "rating_promedio": round(float(df.rating.mean()), 2),
                 "pct_positivas": round(float((df.rating >= 4).mean() * 100), 1),
                 "precio_promedio": round(float(prods.price_usd.mean()), 1),
                 "categorias": int(prods.category.nunique())},
        "por_categoria": [{"categoria": r.category, "interacciones": int(r.interacciones), "rating": round(float(r.rating), 2)}
                          for r in por_cat.itertuples()],
        "ratings": [{"rating": int(k), "cantidad": int(v)} for k, v in df.rating.value_counts().sort_index().items()],
        "por_mes": [{"mes": k, "interacciones": int(v)} for k, v in mes.value_counts().sort_index().items()],
        "top_productos": [{"product_id": int(r.product_id), "nombre": r.name, "categoria": r.category, "positivas": int(r.positivas)}
                          for r in top.itertuples()],
        "actividad_usuarios": [{"interacciones": k, "usuarios": int(v)} for k, v in seg.items()],
    }


def active_users(top: int = 30) -> list[dict]:
    df, _ = _frames()
    g = df.groupby("user_id").agg(interacciones=("rating", "size"), rating=("rating", "mean"),
                                  categoria=("category", lambda s: s.mode().iat[0]))
    g = g.sort_values("interacciones", ascending=False).head(top).reset_index()
    return [{"user_id": int(r.user_id), "interacciones": int(r.interacciones), "rating": round(float(r.rating), 2),
             "categoria_favorita": r.categoria} for r in g.itertuples()]


def user_history(user_id: int) -> list[dict]:
    df, _ = _frames()
    h = df[df.user_id == user_id].sort_values("rating", ascending=False)
    return [{"product_id": int(r.product_id), "nombre": r.name, "categoria": r.category,
             "precio": float(r.price_usd), "rating": int(r.rating)} for r in h.itertuples()]


def model_report() -> dict:
    out = {}
    for key, folder in [("v2", "model"), ("v1", "model_v1")]:
        meta = _json(ARTIFACTS / folder / "metadata.json")
        if meta:
            out[key] = {"version": meta.get("version"), "n_factors": meta.get("n_factors"), "n_epochs": meta.get("n_epochs"),
                        "lr": meta.get("lr"), "reg": meta.get("reg"), "pop_weight": meta.get("pop_weight", 0),
                        "history": meta.get("history", []), "metrics": meta.get("metrics", {})}
    return out


def performance_report() -> dict:
    return {"carga": _json(RESULTS / "load_local.json"), "carga_antes": _json(RESULTS / "load_local_backlog5.json"),
            "latencia_modelo": _json(RESULTS / "model_latency.json")}


def tests_report() -> dict:
    """Lee results/junit.xml (py -m pytest --junitxml=results/junit.xml)."""
    path = RESULTS / "junit.xml"
    if not path.exists():
        return {"disponible": False, "casos": []}
    root = ET.parse(path).getroot()
    casos = []
    for tc in root.iter("testcase"):
        estado = "aprobada"
        if tc.find("failure") is not None or tc.find("error") is not None:
            estado = "fallida"
        elif tc.find("skipped") is not None:
            estado = "omitida"
        casos.append({"archivo": tc.get("classname", "").split(".")[-1], "nombre": tc.get("name"),
                      "segundos": round(float(tc.get("time", 0)), 3), "estado": estado})
    resumen = {e: sum(1 for c in casos if c["estado"] == e) for e in ["aprobada", "fallida", "omitida"]}
    return {"disponible": True, "casos": casos, "resumen": resumen,
            "fecha": pd.Timestamp(path.stat().st_mtime, unit="s").strftime("%Y-%m-%d %H:%M")}


def architecture(model_client, publisher) -> dict:
    m = getattr(model_client, "model", None)
    return {
        "servicios": [
            {"nombre": "rec-api (FastAPI)", "estado": "activo", "detalle": "API REST + este dashboard"},
            {"nombre": "Modelo de IA", "estado": "activo",
             "detalle": (f"Endpoint SageMaker «{model_client.endpoint}»" if model_client.mode == "sagemaker"
                         else f"Local en memoria · {getattr(m, 'version', '?')}")},
            {"nombre": "Mensajería", "estado": "activo" if publisher.broker == "RabbitMQ" else "simulado",
             "detalle": publisher.broker},
            {"nombre": "Base de datos (RDS MySQL)", "estado": "activo" if publisher.broker == "RabbitMQ" else "simulado",
             "detalle": "Persistida por event-consumer" if publisher.broker == "RabbitMQ" else "Requiere RabbitMQ + consumer"},
        ],
        "endpoints": ENDPOINTS,
        "costos": COSTOS_AWS,
        "costo_total": round(sum(c["usd"] for c in COSTOS_AWS), 2),
        "presupuesto": 200,
    }


def events(publisher) -> dict:
    return {"broker": publisher.broker, "conteo": dict(publisher.counts), "recientes": list(publisher.recent)[:20]}
