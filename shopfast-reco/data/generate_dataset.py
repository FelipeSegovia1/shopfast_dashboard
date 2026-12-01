"""Genera el dataset de interacciones de ShopFast a la escala del caso.

50.000 usuarios, 5.000 productos y 150.000 interacciones (compras = rating 1-5
implícito derivado de clics/compras/reseñas). Los user_id ya vienen anonimizados
(SHA-256 + sal) tal como exige la restricción de privacidad de EP1/EP2.
Si el equipo dispone del export real de MySQL, reemplazar por ese CSV con las
mismas columnas: user_hash, product_id, rating, ts.
"""
import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

CATEGORIES = ["Notebooks", "Smartphones", "Audio", "Gaming", "Accesorios",
              "Monitores", "Smart Home", "Componentes PC", "Tablets", "Cámaras"]


def main(out: Path, n_users=50_000, n_items=5_000, n_inter=150_000, seed=7):
    rng = np.random.default_rng(seed)
    k = 8
    cat = rng.integers(0, len(CATEGORIES), n_items)
    cat_vec = rng.normal(0, 1, (len(CATEGORIES), k))
    Q = cat_vec[cat] + rng.normal(0, 0.5, (n_items, k))
    user_pref = rng.integers(0, len(CATEGORIES), n_users)
    P = 0.8 * cat_vec[user_pref] + rng.normal(0, 0.6, (n_users, k))
    item_pop = rng.zipf(1.6, n_items).astype(float)
    item_pop = np.minimum(item_pop, 200)
    activity = rng.lognormal(0, 1.0, n_users)
    # usuarios: actividad log-normal; productos: popularidad Zipf + afinidad por categoría
    users = rng.choice(n_users, n_inter, p=activity / activity.sum())
    cat_items = [np.flatnonzero(cat == c) for c in range(len(CATEGORIES))]
    cat_p = [item_pop[ci] / item_pop[ci].sum() for ci in cat_items]
    items = np.empty(n_inter, dtype=int)
    for s in range(0, n_inter, 10_000):
        u = users[s:s + 10_000]
        # 60% elige dentro de su categoría preferida, 40% del catálogo general
        same = rng.random(len(u)) < 0.6
        gen = rng.choice(n_items, len(u), p=item_pop / item_pop.sum())
        by_cat = np.array([rng.choice(cat_items[user_pref[x]], p=cat_p[user_pref[x]]) for x in u])
        items[s:s + 10_000] = np.where(same, by_cat, gen)
    affinity = np.sum(P[users] * Q[items], axis=1) / np.sqrt(k)
    za = (affinity - affinity.mean()) / affinity.std()
    lp = np.log(item_pop[items]); lp = (lp - lp.mean()) / lp.std()
    raw = 3.7 + 0.9 * za + 0.25 * lp + rng.normal(0, 0.45, n_inter)
    rating = np.clip(np.rint(raw), 1, 5).astype(int)
    df = pd.DataFrame({"user_id": users, "product_id": items, "rating": rating})
    df = df.drop_duplicates(["user_id", "product_id"], keep="last")
    ts = pd.Timestamp("2025-11-01") + pd.to_timedelta(rng.integers(0, 365 * 24 * 3600, len(df)), unit="s")
    df["ts"] = ts.astype("datetime64[s]")
    salt = "shopfast-ep3"
    df["user_hash"] = [hashlib.sha256(f"{salt}{u}".encode()).hexdigest()[:16] for u in df.user_id]
    out.mkdir(parents=True, exist_ok=True)
    df[["user_id", "user_hash", "product_id", "rating", "ts"]].to_csv(out / "interactions.csv", index=False)
    price = np.round(np.exp(rng.normal(4.3, 0.8, n_items)), 2)
    pd.DataFrame({"product_id": np.arange(n_items),
                  "name": [f"{CATEGORIES[c]} #{i:04d}" for i, c in enumerate(cat)],
                  "category": [CATEGORIES[c] for c in cat],
                  "price_usd": price}).to_csv(out / "products.csv", index=False)
    print(f"interacciones={len(df):,} usuarios={df.user_id.nunique():,} productos={df.product_id.nunique():,}")
    print(df.rating.value_counts(normalize=True).sort_index().round(3).to_dict())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw")
    a = ap.parse_args()
    main(Path(a.out))
