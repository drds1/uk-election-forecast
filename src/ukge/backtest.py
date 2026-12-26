"""Leave-future-out backtests: forecast each past election using only what came before it.

Three things are compared on identical inputs:
  * the hierarchical model;
  * uniform national swing (UNS), the standard benchmark, given the *same* simulated polling
    error as the model so that its probabilities are a fair comparison;
  * a gradient-boosting challenger, a more conventional machine-learning approach.
Each is run twice: from final polls (the real test) and from the true national shares, which
isolates how good the constituency part is from how good the polls were.
"""
import numpy as np
import pandas as pd

from .config import BACKTESTS, DEMOGRAPHICS, ELECTION_DATES, NATIONS, PAIRS, PARTIES, SEEDS
from .features import nation_shares, prev_key, results, seat_table, shares
from .national import (average_at, complete, error_history, fit_error, load_national, load_polls,
                       nation_average, simulate_nations)
from .simulate import seat_totals, simulate, train, training_blocks

EARLY = [180, 365, 730]
SHOW = ["Con", "Lab", "LD", "Ref", "Grn", "SNP", "PC", "Oth"]


def previous_of(e):
    return {b: a for a, b in PAIRS}[e]


def national_inputs(prev, nxt, date, polls, nat, D, rng, lead_days=0, before=None):
    """Simulated national and nation-level shares from polls available `lead_days` before `date`."""
    asof = pd.Timestamp(date) - pd.Timedelta(days=lead_days)
    avail = polls[polls.end < asof + pd.Timedelta(days=1 if lead_days else 0)]
    hl, win = (7, 45) if lead_days < 60 else (20, 90)
    avg = average_at(avail, asof, halflife=hl, window=win, cols=("Con", "Lab", "LD", "Ref", "Grn"))
    prev_gb = nat.loc[prev, PARTIES].astype(float)
    prev_nat, weights = nation_shares(None, prev_key(prev, nxt))
    pn = {n: nation_average(n, asof - pd.Timedelta(days=0 if lead_days else 1)) for n in ["Scotland", "Wales"]}
    gb = complete(avg, prev_gb)
    # Scottish and Welsh polls say more about the SNP and Plaid than GB-wide polls do.
    natp = {"Scotland": "SNP", "Wales": "PC"}
    for n, p in natp.items():
        gb[p] = weights[n] * (pn[n][p] if pn[n] is not None else prev_nat.loc[n, p])
    gb = gb / gb.sum()
    err = fit_error(error_history(polls, nat, before=before or date))
    pv = {n: prev_nat.loc[n] for n in NATIONS}
    draws, G = simulate_nations(gb, prev_gb, pv, weights, err, max(lead_days, 1) / 365.25, D, rng, pn)
    return draws, G, gb, err


def truth_inputs(nxt, D=1):
    P1, w = nation_shares(None, nxt)
    dr = {n: np.repeat(P1.loc[n].to_numpy()[None], D, 0) for n in NATIONS}
    return dr, sum(w[n] * dr[n] for n in NATIONS)


def _actual(nxt, idx):
    r = results()
    a = r[r.election == nxt].set_index("seat_id").loc[idx]
    return a, shares(a.assign(Con=a.Con.where(a[PARTIES].sum(axis=1) > 0, 1)))


def score(sim, nxt):
    a, Y1 = _actual(nxt, sim.seats.index)
    ok = (~sim.seats.spk & (a.Spk == 0)).to_numpy()
    aw = a.winner.map({p: i for i, p in enumerate(sim.parties)}).to_numpy()
    probs = np.stack([(sim.winner == j).mean(0) for j in range(len(sim.parties))], 1)
    call = probs.argmax(1)
    tot = seat_totals(sim)
    med = np.median(tot, 0)
    act = np.array([(aw == j).sum() for j in range(len(sim.parties))])
    lo, hi = np.percentile(tot, [5, 95], axis=0)
    main = [i for i, p in enumerate(sim.parties) if p in SHOW and (act[i] > 0 or med[i] > 0)]
    p_true = probs[np.arange(len(aw)), aw][ok]
    onehot = np.eye(len(sim.parties))[aw]
    share = sim.share.mean(0)
    err = np.abs(share - Y1.to_numpy())[ok]
    real = Y1.to_numpy()[ok] > 0
    return dict(election=nxt, seats=int(ok.sum()),
                correct=float((call == aw)[ok].mean() * 100),
                seat_error=float(np.abs(med - act)[main].sum() / 2),
                largest_error=float(np.abs(med - act)[main].max()),
                covered=int(((act >= lo) & (act <= hi))[main].sum()), of=len(main),
                share_mae=float(err[real].mean() * 100),
                brier=float(((probs - onehot) ** 2).sum(1)[ok].mean()),
                logloss=float(-np.log(np.clip(p_true, 1e-3, 1)).mean())), \
        dict(actual=dict(zip(sim.parties, act.tolist())), median=dict(zip(sim.parties, med.tolist())),
             lo=dict(zip(sim.parties, lo.tolist())), hi=dict(zip(sim.parties, hi.tolist()))), \
        pd.DataFrame({"election": nxt, "p": probs[ok].ravel(), "won": onehot[ok].ravel()})


def standing_at(nxt, idx):
    """Who is on the ballot: public before polling day, so not leakage."""
    r = results()
    a = r[r.election == nxt].set_index("seat_id").loc[idx]
    return a[PARTIES] > 0


def gbm_point(prev, nxt, nat_draw, standing, use_leave):
    """Challenger: boosted trees predicting the same quantity from the same inputs."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from .simulate import RCODE, _inputs, _rake
    from .hier import design
    d, Y0, bye, ybar = _inputs(prev, nxt, use_leave)
    x = np.zeros((1, len(d), len(PARTIES)), np.float32)
    for j, p in enumerate(PARTIES):
        T = d.nation.map({n: nat_draw[n][0, j] for n in NATIONS}).to_numpy()
        yb = d.nation.map({n: ybar[n][p] for n in ybar}).to_numpy()
        y0 = Y0[p].to_numpy()
        bl = training_blocks(p, nxt, use_leave)
        F, c, s = design(y0, T - yb, yb, None, (d.held == p).to_numpy(float), (d.second == p).to_numpy(float), bye[p].to_numpy())
        mu = 0
        if bl:
            X = np.concatenate([np.c_[b["F"], b["c"], b["demo"], b["region"]] for b in bl])
            z = np.concatenate([b["z"] for b in bl])
            g = HistGradientBoostingRegressor(max_iter=150, learning_rate=.05, max_leaf_nodes=12,
                                              min_samples_leaf=40, l2_regularization=5, random_state=0).fit(X, z)
            mu = g.predict(np.c_[F, c, d[DEMOGRAPHICS].to_numpy(), d.region.map(RCODE).to_numpy()])
        x[0, :, j] = np.maximum(y0 + T - yb + s * mu, .002)
    st = standing.to_numpy() & np.c_[np.ones((len(d), 5), bool), d.nation == "Scotland", d.nation == "Wales", np.ones(len(d), bool)]
    x *= st[None]
    _rake(x, nat_draw, d.nation.to_numpy(), d.valid.to_numpy(float), d.spk.to_numpy())
    return d, x


def as_point(d, x):
    from .simulate import Simulation
    comp = x.copy()
    comp[:, :, PARTIES.index("Oth")] *= np.clip(d.oth_frac.to_numpy(), .35, 1)
    win = comp.argmax(2).astype(np.int8)
    win[:, d.spk.to_numpy()] = len(PARTIES)
    return Simulation(d, x, win, None, None, PARTIES + ["Spk"])


def run(elections=BACKTESTS, D=2000, verbose=True, spatial=False):
    polls, nat = load_polls(), load_national()
    rows, seats, cal = [], {}, []
    for e in elections:
        prev = previous_of(e)
        use_leave = e not in ("1987", "1992", "2001", "2005", "2010", "2015")   # the referendum was in 2016
        models = train(e, use_leave, seed=SEEDS["backtest"], spatial=spatial)
        d, _ = seat_table(prev, e, use_leave)
        st = standing_at(e, d.index)
        rng = np.random.default_rng(SEEDS["backtest"])
        dr, G, gb, err = national_inputs(prev, e, ELECTION_DATES[e], polls, nat, D, rng)
        tr, TG = truth_inputs(e, D)
        t1, T1 = truth_inputs(e)
        c1 = {n: dr[n].mean(0, keepdims=True) for n in NATIONS}
        kw = dict(standing=st, use_leave=use_leave)
        runs = {
            ("polls", "model"): simulate(prev, e, models, dr, G, **kw),
            ("polls", "uns"): simulate(prev, e, models, dr, G, structured=False, **kw),
            ("polls", "gbm"): as_point(*gbm_point(prev, e, c1, st, use_leave)),
            ("truth", "model"): simulate(prev, e, models, tr, TG, **kw),
            ("truth", "uns"): simulate(prev, e, models, t1, T1, structured=False, **kw),
            ("truth", "gbm"): as_point(*gbm_point(prev, e, t1, st, use_leave)),
        }
        for (nm, method), sim in runs.items():
            s, detail, c = score(sim, e)
            rows.append(dict(national=nm, method=method, **s))
            if (nm, method) == ("polls", "model"):
                seats[e] = dict(detail, polls=(gb * 100).round(1).to_dict(), kappa=err)
                cal.append(c)
            if (nm, method) == ("polls", "uns"):
                seats_uns = detail["median"]
        seats[e]["uns"] = seats_uns
        seats[e]["early"] = {}
        for days in EARLY:
            if e == "2024" or pd.Timestamp(ELECTION_DATES[e]) - pd.Timedelta(days=days) < nat.date[prev] + pd.Timedelta(days=60):
                continue    # no open 2020-24 poll file in this repo; or too soon after the last vote
            dr2, G2, *_ = national_inputs(prev, e, ELECTION_DATES[e], polls, nat, D, rng, lead_days=days)
            s, detail, _ = score(simulate(prev, e, models, dr2, G2, **kw), e)
            rows.append(dict(national=f"polls {days}d before", method="model", **s))
            seats[e]["early"][days] = detail
        if verbose:
            r = pd.DataFrame(rows).query("election==@e")
            print(e, r[["national", "method", "correct", "seat_error", "covered", "of", "share_mae", "brier"]].round(2).to_string(index=False, header=e == elections[0]))
    return pd.DataFrame(rows), seats, pd.concat(cal)


def headline(rows, cal):
    """Averages across elections, plus calibration, in the shape the dashboards use."""
    m = rows.groupby(["national", "method"])[["correct", "seat_error", "share_mae", "brier", "logloss", "covered", "of"]].agg(
        {"correct": "mean", "seat_error": "mean", "share_mae": "mean", "brier": "mean", "logloss": "mean", "covered": "sum", "of": "sum"})
    c = cal.copy()
    c["bin"] = pd.cut(c.p, [0, .05, .15, .25, .35, .45, .55, .65, .75, .85, .95, 1], include_lowest=True)
    c = c[c.p > 0].groupby("bin", observed=True).agg(p=("p", "mean"), won=("won", "mean"), n=("p", "size"))
    return m.round(4).reset_index(), c.round(4).reset_index(drop=True)


def write(D=2000):
    import json
    from .config import OUT
    rows, seats, cal = run(D=D)
    m, c = headline(rows, cal)
    OUT.mkdir(exist_ok=True)
    rows.round(4).to_csv(OUT / "backtest_scores.csv", index=False)
    (OUT / "backtest.json").write_text(json.dumps(dict(
        average=m.to_dict("records"), scores=rows.round(4).to_dict("records"), seats=seats,
        calibration=c.to_dict("records")), indent=1))
    return rows, seats, c
