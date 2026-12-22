"""Northern Ireland: a deliberately simple persistence model for 18 seats.

GB-wide polls do not cover Northern Ireland and its parties are different, so each seat starts from
its 2024 result and gets a party-wide shift plus a seat-level shift, sized from how much shares
moved between general elections from 2010 to 2024.
"""
import numpy as np
import pandas as pd

from .config import DATA

P = ["SF", "DUP", "APNI", "SDLP", "UUP", "TUV", "NIoth"]
PARTY_SD, SEAT_SD = 0.045, 0.055


def simulate_ni(D, rng, scale=1.0):
    r = pd.read_csv(DATA / "results_ni.csv", dtype={"election": str})
    r = r[r.election == "2024"].reset_index(drop=True)
    v = r[P].div(r[P].sum(axis=1), axis=0).to_numpy()
    size = np.sqrt(np.clip(v, .02, .6) / 0.3)          # small parties move less
    x = v + scale * size * (rng.standard_normal((D, 1, len(P))) * PARTY_SD + rng.standard_t(5, (D, *v.shape)) * SEAT_SD * .77)
    x = np.where(v > 0, np.clip(x, .002, None), 0)     # assume pacts and stand-asides repeat
    x /= x.sum(axis=2, keepdims=True)
    c = x.copy()
    top = v.argmax(1)
    c[:, top != P.index("NIoth"), P.index("NIoth")] *= .5
    return r, x.astype(np.float32), c.argmax(2)
