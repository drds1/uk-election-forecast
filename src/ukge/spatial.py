"""Experiment (branch model-spatial): do neighbouring seats miss together? See experiments/spatial/PLAN.md.

Neighbours come from ONS boundary files: two seats are neighbours if their boundaries share a border. Only boundary sets
with known shapes are covered: 2010 (used 2010 to 2019) and 2024.
"""
import json
from collections import defaultdict
from urllib.parse import urlencode

import numpy as np
import pandas as pd

from .config import CACHE, DATA

ADJACENCY = DATA / "adjacency.csv"
ONS_2017 = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
            "Westminster_Parliamentary_Constituencies_Dec_2017_UK_BSC_2022/FeatureServer/0/query")


def neighbours(features, key="id"):
    """Seat id -> set of seat ids that share a border (at least two boundary points in common). Seats with no land
    neighbour, such as islands, are joined to the seat with the nearest centre so that every seat has one."""
    from .geo import _rings
    owners, centre = defaultdict(set), {}
    for f in features:
        sid = f[key] if key == "id" else f["properties"][key]
        pts = [p for _, _, r in _rings(f["geometry"]) for p in r]
        centre[sid] = np.mean(np.array(pts), axis=0)
        for p in set((round(x, 5), round(y, 5)) for x, y in pts):
            owners[p].add(sid)
    shared = defaultdict(int)
    for ids in owners.values():
        ids = sorted(ids)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                shared[ids[i], ids[j]] += 1
    nb = {s: set() for s in centre}
    for (a, b), n in shared.items():
        if n >= 2:
            nb[a].add(b)
            nb[b].add(a)
    ids = list(centre)
    xy = np.array([centre[s] for s in ids]) * [np.cos(np.radians(54)), 1]
    for i, s in enumerate(ids):
        if not nb[s]:
            d = np.hypot(*(xy - xy[i]).T)
            d[i] = np.inf
            t = ids[int(d.argmin())]
            nb[s].add(t)
            nb[t].add(s)
    return nb


def build_adjacency(refresh=False):
    """Write data/processed/adjacency.csv for the Great Britain seats of the 2010 and 2024 boundary sets."""
    import urllib.request
    raw = CACHE / "boundaries_2017_bsc.geojson"
    if refresh or not raw.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        feats = []
        while True:
            q = dict(where="1=1", outFields="PCON17CD,PCON17NM", outSR=4326, f="geojson", orderByFields="OBJECTID",
                     resultOffset=len(feats), resultRecordCount=200)
            with urllib.request.urlopen(ONS_2017 + "?" + urlencode(q), timeout=120) as r:
                page = json.loads(r.read())["features"]
            feats += page
            if len(page) < 200:
                break
        raw.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    rows = []
    sets = {"2010": ([f for f in json.loads(raw.read_text())["features"]], "PCON17CD"),
            "2024": (json.loads((DATA / "boundaries_2024_map.geojson").read_text())["features"], "id")}
    for b, (feats, key) in sets.items():
        feats = [f for f in feats if not (f["id"] if key == "id" else f["properties"][key]).startswith("N")]   # GB only
        if len(feats) != 632:
            raise RuntimeError(f"expected 632 Great Britain seats on the {b} boundaries, got {len(feats)}")
        for s, ns in sorted(neighbours(feats, key).items()):
            rows += [(b, s, n) for n in sorted(ns)]
    pd.DataFrame(rows, columns=["boundaries", "seat_id", "neighbour"]).to_csv(ADJACENCY, index=False)
    print("adjacency:", len(rows) // 2, "borders")


def weights(boundaries, ids):
    """Binary neighbour matrix W for the seats `ids` (in that order) on one boundary set. Seats missing from the list
    (for example the Speaker's seat, left out of training) are simply absent."""
    a = pd.read_csv(ADJACENCY, dtype=str)
    a = a[a.boundaries == boundaries]
    pos = {s: i for i, s in enumerate(ids)}
    W = np.zeros((len(ids), len(ids)))
    for s, n in zip(a.seat_id, a.neighbour):
        if s in pos and n in pos:
            W[pos[s], pos[n]] = 1
    return W


def morans_i(x, W):
    """Moran's I: about 0 for no clustering, positive when neighbours have similar values."""
    z = np.asarray(x, float) - np.mean(x)
    return len(z) / W.sum() * (z @ W @ z) / (z @ z)


def moran_test(x, W, n=999, seed=0):
    """Moran's I and a one-sided permutation p-value (chance of at least this much clustering if values were shuffled)."""
    rng, i = np.random.default_rng(seed), morans_i(x, W)
    null = np.array([morans_i(rng.permutation(x), W) for _ in range(n)])
    return i, (1 + (null >= i).sum()) / (n + 1)


# ------------------------------------------------------------------ the model ---
# Each seat's leftover error is split into a spatial part, a proper conditional autoregressive (CAR) field on the
# neighbour graph, and an independent part: covariance  sigma_s^2 (D - rho W)^-1 + sigma_eta^2 I. The fitted share of
# variance that is spatial, and rho, are then used to rearrange the model's existing noise in simulation. Each seat's
# total noise variance is unchanged, so only the correlation between seats changes.


def _car(W, rho):
    """(D - rho W)^-1 for a neighbour matrix whose rows all have at least one neighbour."""
    d = W.sum(1)
    return np.linalg.inv(np.diag(d) - rho * W)


def fit_car(blocks, resid):
    """Maximum likelihood fit of the spatial share and rho to training residuals (scaled units), pooled over the
    elections whose boundaries have known shapes. Returns None if there are none."""
    from scipy.optimize import minimize
    data = []
    for b, r in zip(blocks, resid):
        if b.get("boundaries") not in ("2010", "2024") or len(r) < 30:
            continue
        W = weights(b["boundaries"], list(b["ids"]))
        keep = W.sum(1) > 0
        W, r = W[np.ix_(keep, keep)], np.asarray(r)[keep]
        d = W.sum(1)
        lam, U = np.linalg.eigh(W / np.sqrt(np.outer(d, d)))      # D^-1/2 W D^-1/2, so (D - rho W)^-1 is cheap for any rho
        data.append((r - r.mean(), U / np.sqrt(d)[:, None], lam))
    if not data:
        return None

    def nll(t):
        s2, e2, rho = np.exp(2 * t[0]), np.exp(2 * t[1]), .99 * np.tanh(t[2])
        out = 0.0
        for r, A, lam in data:
            S = s2 * (A / (1 - rho * lam)) @ A.T + e2 * np.eye(len(r))
            L = np.linalg.cholesky(S)
            v = np.linalg.solve(L, r)
            out += np.log(np.diag(L)).sum() + .5 * v @ v
        return out
    sd = np.std(np.concatenate([r for r, *_ in data]))
    t = minimize(nll, [np.log(sd * .5), np.log(sd * .8), .5], method="Nelder-Mead", options=dict(xatol=1e-3, fatol=1e-3)).x
    s2, e2, rho = np.exp(2 * t[0]), np.exp(2 * t[1]), .99 * np.tanh(t[2])
    cbar = np.mean([np.mean((A / (1 - rho * lam) * A).sum(1)) for _, A, lam in data])   # average CAR variance per seat
    return dict(rho=float(rho), share=float(s2 * cbar / (s2 * cbar + e2)), n=len(data))


def unit_field(W, rho):
    """A matrix L such that L @ u, for standard normal u, is a CAR field scaled to variance exactly 1 in every seat (a
    correlation matrix), so the field changes how seats move together but never how much any one seat moves. Seats
    with no neighbour in W get an independent unit draw."""
    n, has = len(W), W.sum(1) > 0
    C = np.eye(n)
    if has.any():
        sub = _car(W[np.ix_(has, has)], rho)
        s = np.sqrt(np.diag(sub))
        C[np.ix_(has, has)] = sub / np.outer(s, s)
    return np.linalg.cholesky(C + 1e-9 * np.eye(n))
