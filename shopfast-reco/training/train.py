"""Training job (entry point compatible con SageMaker Script Mode).

SageMaker monta el canal 'train' en /opt/ml/input/data/train y espera los
artefactos en /opt/ml/model (se empaquetan como model.tar.gz en S3).
Uso local:  python training/train.py --train data/raw --model-dir artifacts/model
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from reco_core.metrics import (classification_metrics, popularity_baseline,  # noqa: E402
                               ranking_metrics, regression_metrics)
from reco_core.model import SVDModel  # noqa: E402


def parse():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-factors", type=int, default=50)
    ap.add_argument("--n-epochs", type=int, default=30)
    ap.add_argument("--lr", type=float, default=0.03)
    ap.add_argument("--reg", type=float, default=0.08)
    ap.add_argument("--pop-weight", type=float, default=1.0)
    ap.add_argument("--test-size", type=float, default=0.2)
    ap.add_argument("--version", default=time.strftime("v%Y%m%d"))
    ap.add_argument("--train", default=os.environ.get("SM_CHANNEL_TRAIN", "data/raw"))
    ap.add_argument("--model-dir", default=os.environ.get("SM_MODEL_DIR", "artifacts/model"))
    return ap.parse_args()


def main():
    a = parse()
    df = pd.read_csv(Path(a.train) / "interactions.csv")
    n_users, n_items = int(df.user_id.max()) + 1, 5000
    rng = np.random.default_rng(42)
    mask = rng.random(len(df)) < a.test_size
    tr, te = df[~mask], df[mask]
    u, i, r = tr.user_id.values, tr.product_id.values, tr.rating.values.astype(np.float32)
    t0 = time.time()
    model = SVDModel(n_factors=a.n_factors, n_epochs=a.n_epochs, lr=a.lr, reg=a.reg, version=a.version)
    model.fit(u, i, r, n_users, n_items)
    model.set_popularity(i, r, n_items)
    model.pop_weight = a.pop_weight
    train_s = time.time() - t0
    pred = model.predict(te.user_id.values, te.product_id.values)
    metrics = {"train_seconds": round(train_s, 1), "n_train": int(len(tr)), "n_test": int(len(te))}
    metrics.update(regression_metrics(te.rating.values, pred))
    metrics.update(classification_metrics(te.rating.values, pred))
    metrics.update(ranking_metrics(model, u, i, te.user_id.values, te.product_id.values, te.rating.values))
    base = popularity_baseline(i, r, n_items, u, te.user_id.values, te.product_id.values, te.rating.values)
    metrics["baseline_best_sellers"] = base
    # línea base trivial para RMSE: predecir siempre la media global
    metrics["baseline_global_mean_rmse"] = float(np.sqrt(np.mean((te.rating.values - r.mean()) ** 2)))
    model.save(a.model_dir, metrics)
    # best sellers para el fallback de la API
    best = (tr[tr.rating >= 4].product_id.value_counts().head(50).index.tolist())
    (Path(a.model_dir) / "best_sellers.json").write_text(json.dumps(best))
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in metrics.items()}, indent=2))


if __name__ == "__main__":
    main()
