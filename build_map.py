#!/usr/bin/env python3
"""
build_map.py - lay the episodes out on a 2D map by meaning.

Each episode becomes the mean of its chunk embeddings; t-SNE (cosine, PCA
init, fixed seed) turns those into x,y in 0..1. Writes map.json
({"H001": [x, y], ...}). No transcript text is stored. Run after the index
is built:  python build_map.py
"""
import json, os
import numpy as np
from sklearn.manifold import TSNE

HERE = os.path.dirname(os.path.abspath(__file__))
emb = np.load(os.path.join(HERE, "index.npy"))
meta = json.load(open(os.path.join(HERE, "index_meta.json"), encoding="utf-8"))
rows = {}
for i, m in enumerate(meta):
    rows.setdefault(m["episode"], []).append(i)
ids = sorted(rows)
cent = np.stack([emb[rows[e]].mean(axis=0) for e in ids])
cent /= np.linalg.norm(cent, axis=1, keepdims=True)
xy = TSNE(n_components=2, metric="cosine", init="pca", perplexity=25,
          random_state=0).fit_transform(cent)
xy = (xy - xy.min(0)) / (xy.max(0) - xy.min(0))
json.dump({e: [round(float(x), 4), round(float(y), 4)] for e, (x, y) in zip(ids, xy)},
          open(os.path.join(HERE, "map.json"), "w"))
print(f"Wrote map.json for {len(ids)} episodes")
