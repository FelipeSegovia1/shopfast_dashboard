"""Núcleo del modelo de recomendación ShopFast.

Factorización matricial con sesgos (SVD estilo Funk, igual que Surprise.SVD)
implementada en NumPy para que la imagen de inferencia no dependa de Surprise.
Se usa tanto en el training job de SageMaker como en el contenedor de inferencia.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class SVDModel:
    n_factors: int = 50
    n_epochs: int = 20
    lr: float = 0.01
    reg: float = 0.05
    batch_size: int = 1024
    seed: int = 42
    # parámetros aprendidos
    mu: float = 0.0
    bu: np.ndarray | None = None
    bi: np.ndarray | None = None
    P: np.ndarray | None = None
    Q: np.ndarray | None = None
    history: list = field(default_factory=list)
    version: str = "v0"
    pop_weight: float = 0.0            # peso del prior de popularidad en el ranking (modelo híbrido)
    item_pop: np.ndarray | None = None  # log-popularidad estandarizada por producto

    # ------------------------------------------------------------------ train
    def fit(self, users: np.ndarray, items: np.ndarray, ratings: np.ndarray,
            n_users: int, n_items: int, verbose: bool = True) -> "SVDModel":
        rng = np.random.default_rng(self.seed)
        self.mu = float(ratings.mean())
        self.bu = np.zeros(n_users, dtype=np.float32)
        self.bi = np.zeros(n_items, dtype=np.float32)
        self.P = rng.normal(0, 0.1, (n_users, self.n_factors)).astype(np.float32)
        self.Q = rng.normal(0, 0.1, (n_items, self.n_factors)).astype(np.float32)
        n = len(ratings)
        for epoch in range(self.n_epochs):
            t0 = time.time()
            order = rng.permutation(n)
            sq = 0.0
            for s in range(0, n, self.batch_size):
                idx = order[s:s + self.batch_size]
                u, i, r = users[idx], items[idx], ratings[idx]
                pu, qi = self.P[u], self.Q[i]
                pred = self.mu + self.bu[u] + self.bi[i] + np.sum(pu * qi, axis=1)
                err = (r - pred).astype(np.float32)
                sq += float(np.sum(err ** 2))
                np.add.at(self.bu, u, self.lr * (err - self.reg * self.bu[u]))
                np.add.at(self.bi, i, self.lr * (err - self.reg * self.bi[i]))
                np.add.at(self.P, u, self.lr * (err[:, None] * qi - self.reg * pu))
                np.add.at(self.Q, i, self.lr * (err[:, None] * pu - self.reg * qi))
            rmse = (sq / n) ** 0.5
            self.history.append({"epoch": epoch + 1, "train_rmse": round(rmse, 4),
                                 "seconds": round(time.time() - t0, 2)})
            if verbose:
                print(f"epoch {epoch + 1:02d} train_rmse={rmse:.4f}")
        return self

    # -------------------------------------------------------------- inference
    def predict(self, users: np.ndarray, items: np.ndarray) -> np.ndarray:
        pred = self.mu + self.bu[users] + self.bi[items] + np.sum(self.P[users] * self.Q[items], axis=1)
        return np.clip(pred, 1.0, 5.0)

    def set_popularity(self, items: np.ndarray, ratings: np.ndarray, n_items: int, like: float = 4.0):
        cnt = np.bincount(items, weights=(ratings >= like).astype(float), minlength=n_items)
        lp = np.log1p(cnt)
        self.item_pop = ((lp - lp.mean()) / (lp.std() + 1e-9)).astype(np.float32)

    def score_all(self, user: int) -> np.ndarray:
        return self.mu + self.bu[user] + self.bi + self.Q @ self.P[user]

    def rank_scores(self, user: int) -> np.ndarray:
        s = self.score_all(user)
        if self.pop_weight and self.item_pop is not None:
            s = s + self.pop_weight * self.item_pop
        return s

    def top_n(self, user: int, n: int = 10, exclude: set[int] | None = None) -> list[tuple[int, float]]:
        scores = self.rank_scores(user)
        rating = self.score_all(user)
        if exclude:
            scores[list(exclude)] = -np.inf
        k = min(n, len(scores))
        idx = np.argpartition(-scores, k - 1)[:k]
        idx = idx[np.argsort(-scores[idx])]
        return [(int(i), float(np.clip(rating[i], 1.0, 5.0))) for i in idx]

    def explain(self, user: int, item: int, history: list[int], k: int = 2) -> dict:
        """Interpretabilidad: descompone el puntaje y busca los productos del
        historial más parecidos (coseno entre factores latentes)."""
        base = self.mu + float(self.bi[item])
        personal = float(self.bu[user] + self.Q[item] @ self.P[user])
        similar = []
        if history:
            h = np.array(history)
            qi = self.Q[item]
            sims = (self.Q[h] @ qi) / (np.linalg.norm(self.Q[h], axis=1) * np.linalg.norm(qi) + 1e-9)
            order = np.argsort(-sims)[:k]
            similar = [{"product_id": int(h[o]), "similarity": round(float(sims[o]), 3)} for o in order]
        return {"popularity_component": round(base, 3),
                "personal_component": round(personal, 3),
                "because_you_interacted_with": similar}

    # ------------------------------------------------------------ persistence
    def save(self, model_dir: str | Path, metrics: dict | None = None) -> Path:
        model_dir = Path(model_dir)
        model_dir.mkdir(parents=True, exist_ok=True)
        path = model_dir / "factors.npz"
        np.savez_compressed(path, P=self.P, Q=self.Q, bu=self.bu, bi=self.bi,
                            mu=np.array([self.mu], dtype=np.float32),
                            item_pop=self.item_pop if self.item_pop is not None else np.zeros(0))
        meta = {"version": self.version, "n_factors": self.n_factors, "n_epochs": self.n_epochs,
                "lr": self.lr, "reg": self.reg, "pop_weight": self.pop_weight, "history": self.history, "metrics": metrics or {}}
        (model_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
        return path

    @classmethod
    def load(cls, model_dir: str | Path) -> "SVDModel":
        model_dir = Path(model_dir)
        data = np.load(model_dir / "factors.npz")
        meta = json.loads((model_dir / "metadata.json").read_text())
        m = cls(n_factors=meta["n_factors"], n_epochs=meta["n_epochs"], lr=meta["lr"], reg=meta["reg"])
        m.P, m.Q, m.bu, m.bi = data["P"], data["Q"], data["bu"], data["bi"]
        m.mu = float(data["mu"][0])
        m.version = meta.get("version", "v0")
        m.pop_weight = meta.get("pop_weight", 0.0)
        m.item_pop = data["item_pop"] if data["item_pop"].size else None
        m.history = meta.get("history", [])
        return m
