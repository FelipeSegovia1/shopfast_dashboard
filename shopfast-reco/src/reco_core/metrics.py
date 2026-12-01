"""Métricas de evaluación del modelo (regresión, clasificación y ranking)."""
from __future__ import annotations

from collections import defaultdict

import numpy as np


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    err = y_true - y_pred
    return {"rmse": float(np.sqrt(np.mean(err ** 2))), "mae": float(np.mean(np.abs(err)))}


def classification_metrics(y_true: np.ndarray, y_pred: np.ndarray,
                           like_threshold: float = 4.0, decision_threshold: float = 3.5) -> dict:
    """Convierte el problema en binario: ¿le gustará el producto? (rating >= 4)."""
    t = y_true >= like_threshold
    p = y_pred >= decision_threshold
    tp = int(np.sum(t & p)); tn = int(np.sum(~t & ~p))
    fp = int(np.sum(~t & p)); fn = int(np.sum(t & ~p))
    acc = (tp + tn) / max(len(t), 1)
    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    f1 = 2 * prec * rec / max(prec + rec, 1e-9)
    return {"accuracy": acc, "precision": prec, "recall": rec, "f1": f1,
            "tp": tp, "tn": tn, "fp": fp, "fn": fn}


def ranking_metrics(model, train_u, train_i, test_u, test_i, test_r, k: int = 10,
                    like_threshold: float = 4.0, max_users: int = 2000, seed: int = 0) -> dict:
    """Precision@K, Recall@K y HitRate@K sobre usuarios con ≥1 producto relevante en test."""
    seen = defaultdict(set)
    for u, i in zip(train_u, train_i):
        seen[int(u)].add(int(i))
    relevant = defaultdict(set)
    for u, i, r in zip(test_u, test_i, test_r):
        if r >= like_threshold:
            relevant[int(u)].add(int(i))
    users = np.array(sorted(relevant))
    rng = np.random.default_rng(seed)
    if len(users) > max_users:
        users = rng.choice(users, max_users, replace=False)
    precs, recs, hits = [], [], []
    for u in users:
        top = {i for i, _ in model.top_n(int(u), k, exclude=seen[int(u)])}
        h = len(top & relevant[int(u)])
        precs.append(h / k); recs.append(h / len(relevant[int(u)])); hits.append(1.0 if h else 0.0)
    return {f"precision@{k}": float(np.mean(precs)), f"recall@{k}": float(np.mean(recs)),
            f"hitrate@{k}": float(np.mean(hits)), "users_evaluated": int(len(users))}


def popularity_baseline(train_i, train_r, n_items, train_u, test_u, test_i, test_r, k=10,
                        like_threshold=4.0, max_users=2000, seed=0) -> dict:
    """Línea base = best sellers (el mismo fallback de la API)."""
    pop = np.bincount(train_i, weights=(train_r >= like_threshold).astype(float), minlength=n_items)

    class _Pop:
        def top_n(self, u, n, exclude=None):
            s = pop.copy()
            if exclude:
                s[list(exclude)] = -1
            idx = np.argsort(-s)[:n]
            return [(int(i), float(s[i])) for i in idx]

    return ranking_metrics(_Pop(), train_u, train_i, test_u, test_i, test_r, k,
                           like_threshold, max_users, seed)
