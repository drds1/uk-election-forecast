"""The live forecast. Writes everything both dashboards read to outputs/."""
import json

import numpy as np
import pandas as pd

from .backtest import national_inputs
from .config import ASSUMED_ELECTION, DATA, MAJORITY, NAMES, OUT, PARTIES, SEEDS
from .features import by_election_signal, results, shares
from .national import average_at, error_history, fit_error, load_national, load_polls
from .ni import P as NI_P
from .ni import simulate_ni
from .simulate import save_models, simulate, train

ALL = ["Con", "Lab", "LD", "Ref", "Grn", "SNP", "PC", "RB", "Oth", "Spk"] + NI_P
# Judgement, not estimated: Rupert Lowe's seat. His local party won every county division there in
# May 2026 with over 40% in each. Mean and standard deviation of his share.
LOWE = ("Great Yarmouth", 0.42, 0.08)


def _without_restore(polls, rb):
    """Restore Britain is reported inside 'others'; the party model has no 2024 baseline for it."""
    p = polls.copy()
    for c in ["Con", "Lab", "LD", "Ref", "Grn"]:
        p[c] = p[c] / (1 - rb)
    return p


def add_restore(sim, rb, rng):
    """Insert Restore Britain: spread like Reform's vote, taken pro rata from everyone."""
    D, S, _ = sim.share.shape
    ref = sim.share[:, :, PARTIES.index("Ref")]
    w = sim.seats.valid.to_numpy(float)
    w = w / w.sum()
    nat = np.clip(rb * (1 + 0.30 * rng.standard_normal(D)), 0.005, None)
    g = np.clip(ref, .02, None) ** 0.7 * np.exp(0.30 * rng.standard_normal((D, S)))
    x = np.clip(nat[:, None] * g / (g @ w)[:, None], 0, .35)
    x[:, sim.seats.spk.to_numpy()] = 0
    others = sim.share * (1 - x)[:, :, None]
    i = np.flatnonzero(sim.seats.seat == LOWE[0])
    if len(i):
        i = i[0]
        low = np.clip(LOWE[1] + LOWE[2] * rng.standard_normal(D), .1, .7)
        base = sim.share[:, i].copy()
        base[:, PARTIES.index("Ref")] *= 0.55          # most of his vote comes out of Reform's
        base /= base.sum(1, keepdims=True)
        x[:, i] = low
        others[:, i] = base * (1 - low)[:, None]
    share = np.concatenate([others, x[:, :, None].astype(np.float32)], 2)
    comp = share.copy()
    comp[:, :, PARTIES.index("Oth")] *= np.clip(sim.seats.oth_frac.to_numpy(), .35, 1).astype(np.float32)
    win = comp.argmax(2)
    win[:, sim.seats.spk.to_numpy()] = len(PARTIES) + 1
    return share, win, PARTIES + ["RB", "Spk"]


def run_one(models, polls, nat, asof, lead_days, D, seed):
    """lead_days = 1 gives 'if the vote were now'; larger values project ahead to polling day."""
    rng = np.random.default_rng(seed)
    asof = pd.Timestamp(asof)
    avail = polls[polls.end <= asof]
    a = average_at(avail, asof)
    rb = float(a.get("RB", 0) or 0)
    hist_err = fit_error(error_history(polls, nat, before="2026-01-01"))
    # national_inputs works out the poll date as `date - lead`, so hand it the assumed polling day.
    p2 = _without_restore(avail, rb)
    dr, G, gb, _ = _inputs_now(p2, nat, asof, lead_days, D, rng, hist_err, rb)
    sim = simulate("2024", "next", models, dr, G, seed=seed + 1)
    share, win, parties = add_restore(sim, rb, rng)
    return sim, share, win, parties, gb, rb, G, hist_err


def _inputs_now(p2, nat, asof, lead_days, D, rng, err, rb):
    from .backtest import NATIONS, complete, nation_average, nation_shares, simulate_nations
    avg = average_at(p2, asof, cols=("Con", "Lab", "LD", "Ref", "Grn"))
    prev_gb = nat.loc["2024", PARTIES].astype(float)
    prev_nat, w = nation_shares(None, "2024")
    pn = {}
    for n in ["Scotland", "Wales"]:
        v = nation_average(n, asof)
        if v is not None:
            v["Oth"] = max(v["Oth"] - rb, 0.012)
            v = v / v.sum()
        pn[n] = v
    gb = complete(avg, prev_gb)
    for n, p in {"Scotland": "SNP", "Wales": "PC"}.items():
        gb[p] = w[n] * (pn[n][p] if pn[n] is not None else prev_nat.loc[n, p])
    gb = gb / gb.sum()
    dr, G = simulate_nations(gb, prev_gb, {n: prev_nat.loc[n] for n in NATIONS}, w, err,
                             max(lead_days, 1) / 365.25, D, rng, pn)
    return dr, G, gb, err


def _pct(a, q):
    return np.percentile(a, q, axis=0)


def summarise(mode, sim, share, win, parties, ni, rng, lead_days):
    r, xni, wni = ni
    D = len(win)
    tot = np.zeros((D, len(ALL)), int)
    for j, p in enumerate(parties):
        tot[:, ALL.index(p)] = (win == j).sum(1)
    for j, p in enumerate(NI_P):
        tot[:, ALL.index(p)] += (wni == j).sum(1)
    c = {p: tot[:, i] for i, p in enumerate(ALL)}
    maj = {p: float((c[p] >= MAJORITY).mean()) for p in ["Lab", "Con", "Ref"]}
    big = tot.argmax(1)
    w = sim.seats.valid.to_numpy(float)
    vote = np.einsum("dsp,s->dp", share, w / w.sum())
    combos = {"Labour alone": ["Lab"], "Labour + Lib Dem": ["Lab", "LD"],
              "Labour + Lib Dem + Green": ["Lab", "LD", "Grn"],
              "Labour + Lib Dem + Green + SNP + Plaid": ["Lab", "LD", "Grn", "SNP", "PC"],
              "Conservative alone": ["Con"], "Reform UK alone": ["Ref"],
              "Conservative + Reform UK": ["Con", "Ref"],
              "Conservative + Lib Dem": ["Con", "LD"],
              "Conservative + Reform UK + DUP + TUV + UUP": ["Con", "Ref", "DUP", "TUV", "UUP"]}
    summary = {
        "mode": mode, "lead_days": lead_days, "draws": D,
        "seats": {p: dict(median=int(np.median(c[p])), mean=round(float(c[p].mean()), 1),
                          lo=int(_pct(c[p], 5)), hi=int(_pct(c[p], 95)), lo50=int(_pct(c[p], 25)), hi50=int(_pct(c[p], 75)))
                  for p in ALL},
        "vote": {p: dict(mean=round(float(vote[:, j].mean() * 100), 1), lo=round(float(_pct(vote[:, j], 5) * 100), 1),
                         hi=round(float(_pct(vote[:, j], 95) * 100), 1)) for j, p in enumerate(parties[:-1])},
        "majority": maj, "hung": float(1 - sum(maj.values())),
        "largest": {p: float((big == ALL.index(p)).mean()) for p in ["Lab", "Con", "Ref"]},
        "coalitions": [dict(name=k, parties=v, prob=float((sum(c[p] for p in v) >= MAJORITY).mean()),
                            median=int(np.median(sum(c[p] for p in v)))) for k, v in combos.items()],
        "hist": {p: np.bincount(np.minimum(c[p] // 10, 60), minlength=61).tolist() for p in ["Lab", "Con", "Ref", "LD", "SNP"]},
    }
    rows = []
    for i, (sid, s) in enumerate(sim.seats.iterrows()):
        pr = np.bincount(win[:, i], minlength=len(parties)) / D
        rows.append(_row(sid, s.seat, s.nation, s.region, parties, pr, share[:, i], None))
    for i, s in r.iterrows():
        pr = np.bincount(wni[:, i], minlength=len(NI_P)) / D
        rows.append(_row(s.seat_id, s.seat, "Northern Ireland", "Northern Ireland", NI_P, pr, xni[:, i], None))
    return summary, pd.DataFrame(rows)


def _row(sid, seat, nation, region, parties, pr, sh, _):
    out = dict(seat_id=sid, seat=seat, nation=nation, region=region)
    for p in ALL:
        j = parties.index(p) if p in parties else None
        out["p_" + p] = round(float(pr[j]), 4) if j is not None else 0.0
        ok = j is not None and j < sh.shape[1]
        out["v_" + p] = round(float(sh[:, j].mean() * 100), 1) if ok else 0.0
        out["lo_" + p], out["hi_" + p] = ([round(float(z * 100), 1) for z in _pct(sh[:, j], [5, 95])] if ok else (0.0, 0.0))
    if out["p_Spk"] > .5:       # the main parties traditionally do not oppose the Speaker
        for p in ALL:
            out["v_" + p] = out["lo_" + p] = out["hi_" + p] = 0.0
        out["v_Spk"] = 100.0
    q = sorted(((out["p_" + p], out["v_" + p], p) for p in ALL), reverse=True)
    out["winner"], out["win_prob"], out["second"] = q[0][2], q[0][0], q[1][2] if q[1][0] > 0 else ""
    vs = sorted((out["v_" + p] for p in ALL), reverse=True)
    out["margin"] = round(vs[0] - vs[1], 1)
    out["rating"] = "Safe" if q[0][0] >= .95 else "Likely" if q[0][0] >= .8 else "Lean" if q[0][0] >= .6 else "Toss-up"
    return out


def baseline_2024():
    r = results()
    a = r[r.election == "2024"].set_index("seat_id")
    y = (shares(a.assign(Con=a.Con.where(a[PARTIES].sum(axis=1) > 0, 1))) * 100).round(1).add_prefix("y24_")
    y.loc[a.Spk > 0] = 0
    y["winner24"], y["electorate"], y["valid24"] = a.winner, a.electorate.astype(int), a.valid.astype(int)
    n = pd.read_csv(DATA / "results_ni.csv", dtype={"election": str})
    n = n[n.election == "2024"].set_index("seat_id")
    z = (n[NI_P].div(n[NI_P].sum(axis=1), axis=0) * 100).round(1).add_prefix("y24_")
    z["winner24"] = n[NI_P].idxmax(axis=1)
    z["electorate"], z["valid24"] = n.electorate.astype(int), n[NI_P].sum(axis=1).astype(int)
    y = pd.concat([y, z]).fillna({f"y24_{p}": 0 for p in PARTIES + NI_P})
    by = pd.read_csv(DATA / "byelections.csv")
    by = by[(by.date > "2024-07-04") & by.seat_id.isin(y.index)].sort_values("date").drop_duplicates("seat_id", keep="last").set_index("seat_id")
    y["holder"] = y.winner24
    y.loc[by.index, "holder"] = by.winner
    y.loc[y.index[y.index.isin(r[(r.election == "2024") & (r.seat == LOWE[0])].seat_id)], "holder"] = "RB"
    y["byelection"] = by.date.reindex(y.index).fillna("")
    y["mp24"] = pd.read_csv(DATA / "mps_2024.csv").set_index("seat_id").candidate.reindex(y.index)
    return y


def poll_trend(polls, start="2024-08-01"):
    end = polls.end.max()
    rows = []
    for d in pd.date_range(start, end, freq="7D").union([end]):
        a = average_at(polls, d, halflife=12, window=60)
        rows.append({"date": d.date().isoformat(), **{k: round(v * 100, 2) for k, v in a.items()}})
    return pd.DataFrame(rows)


def house_effects(polls, trend, months=9):
    p = polls[polls.end > polls.end.max() - pd.DateOffset(months=months)]
    t = trend.set_index(pd.to_datetime(trend.date)).drop(columns="date")
    base = t.reindex(t.index.union(p.end.unique())).interpolate("time").loc[p.end]
    d = p[["Con", "Lab", "LD", "Ref", "Grn"]].reset_index(drop=True) - base[["Con", "Lab", "LD", "Ref", "Grn"]].reset_index(drop=True)
    d["pollster"] = p.pollster.to_numpy()
    g = d.groupby("pollster").agg(["mean", "size"])
    out = pd.DataFrame({c: g[c]["mean"].round(1) for c in ["Con", "Lab", "LD", "Ref", "Grn"]})
    out["polls"] = g["Con"]["size"]
    return out[out.polls >= 4].sort_values("polls", ascending=False).reset_index()


def run(D=4000, history=True, verbose=True):
    OUT.mkdir(exist_ok=True)
    polls, nat = load_polls(), load_national()
    cur = polls[polls.end > "2024-07-04"]
    asof = cur.end.max()
    models = train("next", seed=SEEDS["forecast"])
    save_models(models, OUT / "models.npz")       # lets the Streamlit app's scenario tab skip refitting
    base = baseline_2024()
    lead = max((pd.Timestamp(ASSUMED_ELECTION) - asof).days, 1)
    summaries, frames = {}, []
    for mode, days in [("now", 1), ("election", lead)]:
        sim, share, win, parties, gb, rb, G, err = run_one(models, polls, nat, asof, days, D, SEEDS["forecast"])
        rng = np.random.default_rng(SEEDS["forecast"] + 9)
        s, df = summarise(mode, sim, share, win, parties, simulate_ni(D, rng, .6 if mode == "now" else 1), rng, days)
        summaries[mode] = s
        frames.append(df.assign(mode=mode).merge(base, left_on="seat_id", right_index=True))
        if verbose:
            print(mode, {k: (v["lo"], v["median"], v["hi"]) for k, v in s["seats"].items() if v["hi"] > 0})
            print("   majority", s["majority"], "hung", round(s["hung"], 3), "largest", s["largest"])
    seats = pd.concat(frames)
    seats.to_csv(OUT / "seats.csv", index=False)
    trend = poll_trend(cur)
    trend.to_csv(OUT / "poll_trend.csv", index=False)
    house_effects(cur, trend).to_csv(OUT / "house_effects.csv", index=False)
    a = average_at(cur, asof)
    meta = dict(polls_to=asof.date().isoformat(), generated=pd.Timestamp.now("UTC").date().isoformat(),
                assumed_election=ASSUMED_ELECTION, poll_average={k: round(v * 100, 1) for k, v in a.items()},
                n_polls=int(len(cur)), n_recent=int((cur.end > asof - pd.Timedelta(days=45)).sum()), error=err, names=NAMES,
                seats2024=base.winner24.value_counts().to_dict(), holders=base.holder.value_counts().to_dict(),
                byelection_seats=len(by_election_signal("2024", "next")))
    (OUT / "summary.json").write_text(json.dumps(dict(meta=meta, forecasts=summaries), indent=1))
    if history:
        rows = []
        for d in pd.date_range("2026-04-01", asof, freq="14D").union([asof]):
            sim, share, win, parties, *_ = run_one(models, polls, nat, d, 1, 600, SEEDS["forecast"])
            for j, p in enumerate(parties):
                t = (win == j).sum(1)
                rows.append(dict(date=d.date().isoformat(), party=p, median=float(np.median(t)), lo=float(_pct(t, 5)), hi=float(_pct(t, 95))))
        pd.DataFrame(rows).to_csv(OUT / "history.csv", index=False)
    return summaries, seats
