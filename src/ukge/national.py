"""National level: average the polls, then learn from history how wrong that average tends to be.

Error model for GB vote shares p (a vector over parties), L years before polling day:

    centre  = poll + lam(L) * (previous result - poll)          lam(L) = c * L / (L + 1)
    spread  = kappa(L)^2 * (diag(p) - p p')                     kappa(L)^2 = a^2 + b^2 * L
    tails   = multivariate Student-t, 7 d.f.

The multinomial-shaped covariance makes shares trade off against each other and gives big
parties bigger errors. a, b and c are fitted on earlier elections only.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .config import DATA, MANUAL, PARTIES

DF = 7
LEADS = [2, 30, 90, 180, 365, 730, 1000]


def load_polls():
    h = pd.read_csv(DATA / "polls_history.csv", parse_dates=["end"])
    c = pd.read_csv(DATA / "polls_current.csv", parse_dates=["end"])
    return pd.concat([h, c], ignore_index=True).sort_values("end")


def load_national():
    d = pd.read_csv(DATA / "national_results.csv", dtype={"election": str}, parse_dates=["date"])
    d[PARTIES] /= 100
    return d.set_index("election")


def average_at(polls, date, halflife=7.0, window=45, cols=("Con", "Lab", "LD", "Ref", "Grn", "RB")):
    """Recency- and size-weighted average, with prolific pollsters damped. Returns shares in 0-1."""
    date = pd.Timestamp(date)
    w = window
    for _ in range(4):
        x = polls[(polls.end <= date) & (polls.end > date - pd.Timedelta(days=w))]
        if len(x) >= 3:
            break
        w *= 2
    if not len(x):
        return pd.Series(dtype=float)
    age = (date - x.end).dt.days.to_numpy()
    n = pd.to_numeric(x.n, errors="coerce").fillna(1000).clip(300, 3000).to_numpy()
    wt = 0.5 ** (age / halflife * window / w) * np.sqrt(n)
    share = pd.Series(wt).groupby(x.pollster.to_numpy()).transform("sum").to_numpy()
    wt = wt / np.sqrt(share)
    out = {}
    for c in cols:
        if c in x:
            v = pd.to_numeric(x[c], errors="coerce").to_numpy()
            ok = ~np.isnan(v)
            if ok.any() and wt[ok].sum() > 0.25 * wt.sum():
                out[c] = (v[ok] * wt[ok]).sum() / wt[ok].sum() / 100
    return pd.Series(out)


def complete(avg, prev):
    """Turn a poll average into a full GB vector; unpolled parties share what is left pro rata."""
    v = pd.Series(0.0, index=PARTIES)
    known = [p for p in PARTIES if p in avg.index]
    v[known] = avg[known]
    rest = [p for p in PARTIES if p not in known]
    left = max(1 - v.sum(), 0.01)
    base = prev[rest].clip(lower=0.001)
    v[rest] = left * base / base.sum()
    return v / v.sum()


def error_history(polls, nat, before=None):
    """One row per past election x lead time x party: poll average, previous result, outcome."""
    rows = []
    keys = list(nat.index)
    for prev, e in zip(keys, keys[1:]):
        d, d0 = nat.date[e], nat.date[prev]
        if before is not None and d >= pd.Timestamp(before):
            break
        for lead in LEADS:
            at = d - pd.Timedelta(days=lead)
            if at < d0 + pd.Timedelta(days=60):
                continue
            a = average_at(polls, at, halflife=7 if lead < 60 else 20, window=45 if lead < 60 else 90)
            # Without polls near that date the average would be stale.
            if a.empty or polls[(polls.end <= at) & (polls.end > at - pd.Timedelta(days=120))].empty:
                continue
            for p in ["Con", "Lab", "LD", "Ref", "Grn"]:
                if p in a.index and nat.loc[e, p] > 0:
                    rows.append((e, lead / 365.25, p, a[p], nat.loc[prev, p], nat.loc[e, p]))
    return pd.DataFrame(rows, columns=["election", "lead", "party", "poll", "prev", "actual"])


def fit_error(hist):
    """Penalised maximum likelihood. Each election counts once per lead, not once per party."""
    if hist.empty:
        return dict(a=0.05, b=0.06, c=0.3)
    n = hist.groupby(["election", "lead"]).party.transform("size").to_numpy()
    leads_per = hist.groupby("election").lead.transform("nunique").to_numpy()
    w = 2 / n / np.sqrt(leads_per)
    L, q, prev, y = (hist[k].to_numpy() for k in ["lead", "poll", "prev", "actual"])

    def nll(t):
        a, b, c = np.exp(t[0]), np.exp(t[1]), 1 / (1 + np.exp(-t[2]))
        m = q + c * L / (L + 1) * (prev - q)
        sd = np.sqrt((a * a + b * b * L) * np.clip(m, .02, .98) * (1 - np.clip(m, .02, .98)))
        ll = -np.log(sd) - (DF + 1) / 2 * np.log1p(((y - m) / sd) ** 2 / DF)
        prior = ((t[0] - np.log(.045)) / .4) ** 2 / 2 + ((t[1] - np.log(.07)) / .5) ** 2 / 2 + (t[2] + .5) ** 2 / 2
        return -(w * ll).sum() + prior
    t = minimize(nll, [np.log(.045), np.log(.07), -.5], method="Nelder-Mead").x
    return dict(a=float(np.exp(t[0])), b=float(np.exp(t[1])), c=float(1 / (1 + np.exp(-t[2]))))


def draw_shares(p, kappa, D, rng, shocks=None):
    """Draw D share vectors around p with covariance kappa^2 (diag p - p p')."""
    p = np.asarray(p, float)
    r = np.sqrt(p)
    z = rng.standard_normal((D, len(p))) if shocks is None else shocks
    z = z - (z @ r)[:, None] * r
    t = np.sqrt((DF - 2) / rng.chisquare(DF, D))[:, None]
    x = p + np.atleast_1d(kappa)[:, None] * t * z * r
    x = np.clip(x, np.minimum(p * 0.15, 0.002), None)
    return x / x.sum(axis=1, keepdims=True)


# ------------------------------------------------------------- the nations ---
NATION_KAPPA = 0.05        # single-nation poll averages missed by about this much in 2015-2024
PARTY = {p: i for i, p in enumerate(PARTIES)}


def nation_average(nation, date, window=200):
    d = pd.read_csv(MANUAL / "polls_nations.csv", parse_dates=["end"])
    d = d[(d.nation == nation) & (d.end <= pd.Timestamp(date)) & (d.end > pd.Timestamp(date) - pd.Timedelta(days=window))]
    if d.empty:
        return None
    age = (d.end.max() - d.end).dt.days.to_numpy()
    w = 0.5 ** (age / 30) * np.sqrt(d.n)
    v = pd.Series(0.0, index=PARTIES)
    for p in ["Con", "Lab", "Nat", "LD", "Ref", "Grn", "Oth"]:
        x = d[p]
        ok = x.notna()
        code = ({"Scotland": "SNP", "Wales": "PC"}[nation]) if p == "Nat" else p
        v[code] = (x[ok] * w[ok]).sum() / w[ok].sum() if ok.any() else 0.5
    v = v.clip(lower=0)
    return v / v.sum()


def simulate_nations(gb, prev_gb, prev_nat, weights, err, lead, D, rng, polls_nat):
    """Draws of vote share by nation, consistent with a GB total.

    gb / prev_gb: Series over PARTIES. prev_nat: dict nation -> Series. weights: share of GB votes.
    Returns dict nation -> array (D, parties) and the GB draws.
    """
    lam = err["c"] * lead / (lead + 1)
    kap = np.sqrt(err["a"] ** 2 + err["b"] ** 2 * lead)
    kap_n = np.sqrt(NATION_KAPPA ** 2 + (0.6 * err["b"]) ** 2 * lead)
    centre = gb + lam * (prev_gb - gb)
    G = draw_shares(centre.to_numpy(), np.full(D, kap), D, rng)
    ratio = np.clip(G / gb.clip(lower=.002).to_numpy(), 0.3, 3)
    out = {}
    for n in ["Scotland", "Wales"]:
        a = polls_nat.get(n)
        if a is not None:
            c = a + lam * (prev_nat[n] - a)
            k = kap_n
        else:   # no polls for that nation: apply the GB change to the last result
            c = (prev_nat[n] + (gb - prev_gb).where(prev_nat[n] > .005, 0) * 0.85).clip(lower=.002)
            c["SNP" if n == "Scotland" else "PC"] = prev_nat[n]["SNP" if n == "Scotland" else "PC"]
            c, k = c / c.sum(), kap_n * 1.5
        x = draw_shares(c.clip(lower=1e-5).to_numpy(), np.full(D, k), D, rng)
        rr = ratio.copy()
        rr[:, [PARTY["SNP"], PARTY["PC"]]] = 1
        x = x * rr
        x[:, PARTY["PC" if n == "Scotland" else "SNP"]] = 0
        out[n] = x / x.sum(axis=1, keepdims=True)
    E = (G - weights["Scotland"] * out["Scotland"] - weights["Wales"] * out["Wales"]) / weights["England"]
    E[:, [PARTY["SNP"], PARTY["PC"]]] = 0
    E = np.clip(E, 0.002, None)
    E[:, [PARTY["SNP"], PARTY["PC"]]] = 0
    out["England"] = E / E.sum(axis=1, keepdims=True)
    G = sum(weights[n] * out[n] for n in out)
    return out, G
