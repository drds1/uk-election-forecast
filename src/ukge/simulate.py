"""Join the national and seat levels: train on past pairs, then simulate an election."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import DEMOGRAPHICS, NATIONS, PAIRS, PARTIES
from .features import boundaries, by_election_signal, by_election_winners, nation_shares, results, seat_table, shares
from .hier import PartyModel, design

REGIONS = ["South East", "West Midlands", "North West", "East Midlands", "London", "Yorkshire and The Humber",
           "East of England", "South West", "North East", "Scotland", "Wales"]
RCODE = {r: i for i, r in enumerate(REGIONS)}


def _inputs(prev, nxt, use_leave):
    d, Y0 = seat_table(prev, nxt, use_leave)
    bye = by_election_signal(prev, nxt).reindex(d.index).astype(float).fillna(0) if prev in ("2010", "2015", "2017", "2019", "2024") \
        else pd.DataFrame(0.0, index=d.index, columns=PARTIES)
    if prev in ("2010", "2015", "2017", "2019", "2024"):
        d["held"] = by_election_winners(prev, nxt).reindex(d.index).fillna(d.held)
    w = d.valid.to_numpy(float)
    ybar = {n: pd.Series(np.average(Y0[(d.nation == n) & ~d.spk], axis=0, weights=w[(d.nation == n) & ~d.spk]), index=PARTIES)
            for n in NATIONS if (d.nation == n).any()}
    return d, Y0, bye, ybar


def training_blocks(party, target, use_leave):
    """Past elections strictly before `target`, in the form hier.PartyModel wants."""
    out = []
    order = [b for _, b in PAIRS]
    stop = order.index(target) if target in order else len(order)
    r = results()
    for prev, nxt in PAIRS[:stop]:
        d, Y0, bye, ybar = _inputs(prev, nxt, use_leave)
        P1, _ = nation_shares(prev, nxt)
        n1 = r[r.election == nxt].set_index("seat_id").loc[d.index]
        Y1 = shares(n1.assign(Con=n1.Con.where(n1[PARTIES].sum(axis=1) > 0, 1)))
        ok = ~d.spk & (n1.Spk == 0) & (Y1[party] > 0) & (Y0[party] > 0)
        if party in ("SNP", "PC"):
            ok &= d.nation == ("Scotland" if party == "SNP" else "Wales")
        if party == "Oth":   # only the modern party system has a comparable "other" group
            ok &= nxt in ("2010", "2015", "2017", "2019", "2024")
        if ok.sum() < 25:
            continue
        nat = d.nation
        delta = nat.map({n: P1.loc[n, party] - ybar[n][party] for n in ybar}).to_numpy()
        yb = nat.map({n: ybar[n][party] for n in ybar}).to_numpy()
        F, c, s = design(Y0[party].to_numpy(), delta, yb, None, (d.held == party).to_numpy(float),
                         (d.second == party).to_numpy(float), bye[party].to_numpy())
        z = (Y1[party].to_numpy() - Y0[party].to_numpy() - delta) / s
        k = ok.to_numpy()
        out.append(dict(election=nxt, F=F[k], c=c[k], demo=d[DEMOGRAPHICS].to_numpy()[k],
                        region=d.region.map(RCODE).to_numpy()[k], z=np.clip(z[k], -1.2, 1.2),
                        ids=d.index.to_numpy()[k], boundaries=boundaries(nxt)))
    return out


def train(target, use_leave=True, seed=0, iters=1500, spatial=False):
    """spatial=True adds the experimental neighbour-correlation fit (ukge.spatial, branch model-spatial)."""
    models = {}
    for i, p in enumerate(PARTIES):
        blocks = training_blocks(p, target, use_leave)
        m = models[p] = PartyModel(iters=iters, seed=seed + i).fit(blocks)
        if spatial:
            from .spatial import fit_car
            m.spatial = fit_car(blocks, m.block_resid)
    return models


def save_models(models, path):
    """Store fitted models so the Streamlit app can simulate without refitting (a minute locally, far longer
    on a small cloud machine)."""
    import io
    import zipfile
    # Written by hand rather than with np.savez so the bytes depend only on the models (no timestamps). The file then
    # changes in git only when the fitted models do, not on every scheduled forecast run.
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for p, m in sorted(models.items()):
            for k, v in sorted(m.state().items()):
                buf = io.BytesIO()
                np.lib.format.write_array(buf, np.asarray(v), allow_pickle=False)
                z.writestr(zipfile.ZipInfo(f"{p}__{k}.npy", date_time=(1980, 1, 1, 0, 0, 0)), buf.getvalue(),
                           compress_type=zipfile.ZIP_DEFLATED)


def load_models(path):
    with np.load(path, allow_pickle=False) as z:
        parts = {}
        for key in z.files:
            p, k = key.split("__", 1)
            parts.setdefault(p, {})[k] = z[key]
    return {p: PartyModel.from_state(s) for p, s in parts.items()}


@dataclass
class Simulation:
    seats: pd.DataFrame       # one row per seat (index seat_id)
    share: np.ndarray         # draws x seats x parties, float32
    winner: np.ndarray        # draws x seats, index into parties
    gb: np.ndarray            # draws x parties
    nations: dict
    parties: list


def simulate(prev, nxt, models, nation_draws, gb_draws, standing=None, use_leave=True, seed=1,
             structured=True, noise=True):
    """nation_draws: dict nation -> (D, parties). standing: bool frame seats x parties."""
    rng = np.random.default_rng(seed)
    d, Y0, bye, ybar = _inputs(prev, nxt, use_leave)
    D, S = len(gb_draws), len(d)
    nat = d.nation.to_numpy()
    if standing is None:
        standing = pd.DataFrame(True, index=d.index, columns=PARTIES)
    standing = standing.reindex(d.index).copy()
    standing.loc[d.nation != "Scotland", "SNP"] = False
    standing.loc[d.nation != "Wales", "PC"] = False
    out = np.zeros((D, S, len(PARTIES)), dtype=np.float32)
    rc = d.region.map(RCODE).to_numpy()
    demo = d[DEMOGRAPHICS].to_numpy()
    for j, p in enumerate(PARTIES):
        T = np.stack([nation_draws[n][:, j] for n in NATIONS], 1)[:, [NATIONS.index(n) for n in nat]]
        yb = np.array([ybar[n][p] for n in nat])
        y0 = Y0[p].to_numpy()
        delta = T - yb
        x = y0 + delta
        if structured:
            m = np.clip(x, 0.015, 0.90)
            s = np.sqrt(m * (1 - m))
            c = (y0 - yb) / s
            t = models[p].new_election(D, len(REGIONS), rng)
            f = t["fixed"]
            mu = f[:, [0]] * np.maximum(np.minimum(delta, 0) / np.maximum(yb, .01), -1) * c
            mu += f[:, [1]] * np.minimum(np.maximum(delta, 0) / np.maximum(yb, .01), 1) * c
            mu += f[:, [2]] * (d.held == p).to_numpy(float) + f[:, [3]] * (d.second == p).to_numpy(float)
            mu += f[:, [4]] * bye[p].to_numpy() / s
            mu += t["demo"] @ demo.T + t["region"][:, rc] + t["level"][:, None] * c
            if noise:
                sp = getattr(models[p], "spatial", None)
                eps = models[p].noise((D, S), rng)
                if sp and boundaries(nxt) in ("2010", "2024"):
                    # Rearrange the same noise so neighbouring seats miss together. Each seat's variance is unchanged.
                    from .spatial import unit_field, weights
                    L = unit_field(weights(boundaries(nxt), list(d.index)), sp["rho"])
                    eps = np.sqrt(sp["share"]) * (rng.standard_normal((D, S)) @ L.T) + np.sqrt(1 - sp["share"]) * eps
                mu += t["sigma"][:, None] * eps
            x = x + s * mu
        x = np.maximum(x, 0.002 if p != "Oth" else 0.004)
        out[:, :, j] = np.where(standing[p].to_numpy(), x, 0)
    w = d.valid.to_numpy(float)
    _rake(out, nation_draws, nat, w, d.spk.to_numpy())
    # "Other" is several candidates; only the strongest one can win the seat.
    comp = out.copy()
    comp[:, :, PARTIES.index("Oth")] *= np.clip(d.oth_frac.to_numpy(), 0.35, 1).astype(np.float32)
    win = comp.argmax(axis=2).astype(np.int8)
    win[:, d.spk.to_numpy()] = len(PARTIES)
    return Simulation(d, out, win, gb_draws, nation_draws, PARTIES + ["Spk"])


def _rake(x, targets, nat, w, spk, rounds=4):
    """Scale seats so that they add up to the simulated vote share in each nation."""
    for _ in range(rounds):
        x /= x.sum(axis=2, keepdims=True)
        for n in NATIONS:
            k = np.flatnonzero((nat == n) & ~spk)
            if len(k) == 0:
                continue
            cur = np.einsum("dsp,s->dp", x[:, k], (w[k] / w[k].sum()).astype(np.float32))
            f = np.where(cur > 1e-6, targets[n] / np.maximum(cur, 1e-6), 1)
            x[:, k] *= np.clip(f, .2, 5)[:, None, :].astype(np.float32)
    x /= x.sum(axis=2, keepdims=True)


def seat_totals(sim):
    n = len(sim.parties)
    return np.stack([(sim.winner == j).sum(axis=1) for j in range(n)], 1)
