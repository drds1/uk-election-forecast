"""Seat-level inputs for a pair of consecutive elections on the same boundaries."""
from functools import lru_cache

import numpy as np
import pandas as pd

from .config import DATA, DEMOGRAPHICS, NATIONS, PARTIES
from .national import average_at, load_national, load_polls


@lru_cache(maxsize=None)
def results():
    return pd.read_csv(DATA / "results.csv", dtype={"election": str})


@lru_cache(maxsize=None)
def demographics():
    return pd.read_csv(DATA / "demographics.csv", dtype={"boundaries": str})


def prev_key(prev, nxt):
    """Use the notional (re-estimated) result where boundaries changed in between."""
    return prev + "n" if (prev, nxt) in {("2005", "2010"), ("2019", "2024")} else prev


def boundaries(nxt):
    return "2024" if nxt in ("2024", "next") else "2010" if nxt in ("2010", "2015", "2017", "2019") else None


def shares(df):
    v = df[PARTIES].to_numpy(float)
    return pd.DataFrame(v / v.sum(axis=1, keepdims=True), index=df.index, columns=PARTIES)


def _impute(base, Y, stood, w):
    """Estimate what a party would have polled in seats it did not contest last time.

    Matters most for 2019, when the Brexit Party stood down in every Conservative-held seat.
    Ridge regression on demographics and the main parties' shares, fitted where it did stand.
    """
    out = Y.copy()
    X = np.c_[np.ones(len(base)), base[DEMOGRAPHICS].to_numpy(), Y[["Con", "Lab"]].to_numpy()]
    for p in ["LD", "Ref", "Grn"]:
        s, m = stood[p].to_numpy(), ~stood[p].to_numpy()
        if m.sum() == 0 or s.sum() < 60:
            continue
        A = X[s] * w[s, None]
        b = np.linalg.solve(A.T @ X[s] + np.eye(X.shape[1]) * 0.5 * w.mean(), A.T @ Y[p].to_numpy()[s])
        hat = np.clip(X[m] @ b, 0.003, np.quantile(Y[p][s], .97))
        out.loc[m, p] = np.maximum(hat, Y[p][m])
    return out


def seat_table(prev, nxt, use_leave=True):
    """Everything known about each seat before the `nxt` election."""
    r = results()
    k0 = prev_key(prev, nxt)
    a = r[r.election == k0].set_index("seat_id")
    if nxt != "next":
        a = a.loc[a.index.intersection(r[r.election == nxt].seat_id)]
    d = a[["seat", "nation", "region", "electorate", "valid", "winner", "oth_top", "Oth", "Spk"]].copy()
    d["spk"] = d.Spk > 0
    d["oth_frac"] = np.where(d.Oth > 0, d.oth_top / d.Oth.clip(lower=1), 0)
    b = boundaries(nxt)
    if b:
        x = demographics()
        x = x[x.boundaries == b].set_index("seat_id")[DEMOGRAPHICS].reindex(d.index).fillna(0)
    else:
        x = pd.DataFrame(0.0, index=d.index, columns=DEMOGRAPHICS)
    if not use_leave:
        x["leave"] = 0.0
    d[DEMOGRAPHICS] = x
    Y0 = shares(a.assign(**{p: a[p] for p in PARTIES}).where(a[PARTIES].sum(axis=1) > 0, np.nan))
    Y0 = Y0.fillna(0)
    stood0 = Y0 > 0
    if k0 == "2019n":
        stood0["Ref"] = d.winner != "Con"
    d["held"] = d.winner
    order = np.argsort(-Y0.to_numpy(), axis=1)
    d["second"] = np.array(PARTIES)[order[:, 1]]
    if b:
        Y0 = _impute(d, Y0, stood0, d.valid.to_numpy(float))
    return d, Y0


@lru_cache(maxsize=None)
def by_election_signal(prev, nxt):
    """How far each by-election landed from last result + national movement at the time."""
    f = pd.read_csv(DATA / "byelections.csv", parse_dates=["date"])
    nat, polls = load_national(), load_polls()
    lo = nat.date[prev]
    hi = nat.date[nxt] if nxt != "next" else pd.Timestamp("2100-01-01")
    f = f[(f.date > lo) & (f.date < hi) & (f.valid > 0) & (f.Spk == 0)].sort_values("date").drop_duplicates("seat_id", keep="last")
    r = results()
    y0 = r[r.election == prev_key(prev, nxt)].set_index("seat_id")
    f = f[f.seat_id.isin(y0.index)]
    out = {}
    for row in f.itertuples():
        a = average_at(polls, row.date, halflife=20)
        v0 = y0.loc[row.seat_id, PARTIES].astype(float)
        v0 = v0 / max(v0.sum(), 1)
        v1 = pd.Series({p: getattr(row, p) for p in PARTIES}) / row.valid
        sw = pd.Series({p: (a[p] - nat.loc[prev, p]) if p in a.index else 0.0 for p in PARTIES})
        out[row.seat_id] = (v1 - (v0 + sw).clip(lower=0)).clip(-.4, .4)
    return pd.DataFrame(out).T.reindex(columns=PARTIES).astype(float) if out else pd.DataFrame(columns=PARTIES)


@lru_cache(maxsize=None)
def by_election_winners(prev, nxt):
    """Party holding each seat that changed the record at a by-election since `prev`."""
    f = pd.read_csv(DATA / "byelections.csv")
    nat = load_national()
    hi = nat.date[nxt].date().isoformat() if nxt != "next" else "2100"
    f = f[(f.date > nat.date[prev].date().isoformat()) & (f.date < hi)].sort_values("date")
    return f.drop_duplicates("seat_id", keep="last").set_index("seat_id").winner


def nation_shares(prev, nxt):
    """Actual vote share by nation at `nxt`, and each nation's weight in the GB vote."""
    r = results()
    x = r[r.election == nxt]
    v = x.groupby("nation")[PARTIES].sum().reindex(NATIONS)
    return v.div(v.sum(axis=1), axis=0), v.sum(axis=1) / v.to_numpy().sum()
