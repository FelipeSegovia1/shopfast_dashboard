"""Handler de inferencia para el endpoint de Amazon SageMaker.

Se despliega con el contenedor SKLearn de SageMaker (trae NumPy), por lo que
no hace falta construir una imagen propia para el modelo. SageMaker llama a:
model_fn -> input_fn -> predict_fn -> output_fn
Payload de entrada (JSON):
  {"user_id": 123, "n": 10, "exclude": [1, 2], "history": [1, 2], "explain": true}
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from reco_core.model import SVDModel  # noqa: E402


def model_fn(model_dir):
    model = SVDModel.load(model_dir)
    with open(os.path.join(model_dir, "best_sellers.json")) as f:
        model.best_sellers = json.load(f)
    return model


def input_fn(body, content_type="application/json"):
    if content_type != "application/json":
        raise ValueError(f"Content-Type no soportado: {content_type}")
    data = json.loads(body)
    if "user_id" not in data:
        raise ValueError("Falta user_id")
    return data


def predict_fn(data, model):
    user = int(data["user_id"])
    n = max(1, min(int(data.get("n", 10)), 50))
    history = [int(x) for x in data.get("history", [])]
    exclude = set(int(x) for x in data.get("exclude", history))
    if user < 0 or user >= model.P.shape[0]:
        # usuario nuevo (cold start): best sellers
        items = [i for i in model.best_sellers if i not in exclude][:n]
        return {"user_id": user, "model_version": model.version, "strategy": "best_sellers",
                "items": [{"product_id": i, "score": None} for i in items]}
    recs = model.top_n(user, n, exclude=exclude)
    items = []
    for pid, score in recs:
        it = {"product_id": pid, "score": round(score, 3)}
        if data.get("explain"):
            it["explanation"] = model.explain(user, pid, history)
        items.append(it)
    return {"user_id": user, "model_version": model.version, "strategy": "svd_hybrid", "items": items}


def output_fn(prediction, accept="application/json"):
    return json.dumps(prediction), "application/json"
