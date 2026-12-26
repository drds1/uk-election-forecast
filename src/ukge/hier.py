"""Hierarchical Bayesian model of how each seat departs from its nation's average swing.

For party p in seat i at election e:

    share_new = share_old + national swing + s_i * (structured part + noise)

    structured part =  proportional-swing terms           (shared across elections)
                     + incumbency / challenger terms      (shared)
                     + by-election signal                 (shared)
                     + demographics      B_k + b_{e,k}    (long-run slope + election-specific slope)
                     + region            r_{e,region}     (election-specific)
                     + polarisation      g_e              (election-specific)

s_i = sqrt(m(1-m)) puts big and small parties on one scale. The election-specific terms are
partially pooled: their variance is learned from past elections, and a *new* election draws fresh
values from that distribution. That is what makes seats of the same type miss together, and why
the seat totals have honest ranges. Fitted by Gibbs sampling, one party at a time.
"""
import numpy as np

from .config import DEMOGRAPHICS

FIXED = ["prop_fall", "prop_rise", "held", "second", "byelection"]
PRIOR_MEAN = np.array([0.6, 0.2, 0.0, 0.0, 0.25])
PRIOR_SD = np.array([0.3, 0.3, 0.06, 0.06, 0.25])
# prior standard deviation of each group of effects: (typical size, prior weight)
SCALES = {"B": (0.020, 3.0), "b": (0.020, 3.0), "r": (0.040, 3.0), "g": (0.10, 3.0)}
SIGMA0 = 0.075
SURGE_SCALE = (0.05, 3.0)   # experiment model-surge: spread of election-specific held and second effects


def design(y0, delta, ybar, demo, held, second, bye):
    """Fixed features for one party and one election. delta and ybar are per seat (nation level)."""
    m = np.clip(y0 + delta, 0.015, 0.90)
    s = np.sqrt(m * (1 - m))
    c = (y0 - ybar) / s
    fall = np.maximum(np.minimum(delta, 0) / np.maximum(ybar, .01), -1) * c
    rise = np.minimum(np.maximum(delta, 0) / np.maximum(ybar, .01), 1) * c
    return np.c_[fall, rise, held, second, bye / s], c, s


class PartyModel:
    def __init__(self, iters=1500, burn=400, seed=0, surge=False):
        self.surge = surge
        if iters <= burn:
            raise ValueError(f"iters ({iters}) must exceed burn ({burn}), or no posterior draws are kept")
        self.iters, self.burn, self.rng = iters, burn, np.random.default_rng(seed)

    def fit(self, blocks):
        """blocks: list of dicts (one per past election) with F, c, demo, region (int codes), z."""
        K, R = len(DEMOGRAPHICS), 1 + max([int(b["region"].max()) for b in blocks], default=0)
        self.K, nE = K, len(blocks)
        nf = len(FIXED)
        E = K + R + 1 + (2 if self.surge else 0)          # columns per training election
        p = nf + K + nE * E
        XtX, Xty, yty, n = np.zeros((p, p)), np.zeros(p), 0.0, 0
        self._X = []
        for e, b in enumerate(blocks):
            X = np.zeros((len(b["z"]), p))
            X[:, :nf] = b["F"]
            X[:, nf:nf + K] = b["demo"]
            o = nf + K + e * E
            X[:, o:o + K] = b["demo"]
            X[np.arange(len(X)), o + K + b["region"]] = 1
            X[:, o + K + R] = b["c"]
            if self.surge:
                X[:, o + K + R + 1:o + K + R + 3] = b["F"][:, 2:4]     # this election's own held and second effects
            XtX += X.T @ X
            Xty += X.T @ b["z"]
            yty += b["z"] @ b["z"]
            n += len(X)
            self._X.append(X)
        grp = np.array(["f"] * nf + ["B"] * K + (["b"] * K + ["r"] * R + ["g"] + ["s"] * (2 if self.surge else 0)) * nE)
        scales = SCALES | ({"s": SURGE_SCALE} if self.surge else {})   # unchanged, random draws included, when off
        # Demographic columns that are identically zero (pre-2005) must not feed the variances.
        live = np.diag(XtX) > 1e-9
        mu = np.zeros(p)
        mu[:nf] = PRIOR_MEAN
        var = {k: v[0] ** 2 for k, v in scales.items()}
        s2 = SIGMA0 ** 2
        draws = {k: [] for k in ["fixed", "B", "tau_b", "tau_r", "tau_g", "sigma"] + (["tau_s"] if self.surge else [])}
        for it in range(self.iters):
            prec0 = np.where(grp == "f", 0, 0.0)
            prec0[:nf] = 1 / PRIOR_SD ** 2
            for k in var:
                prec0[grp == k] = 1 / var[k]
            A = XtX / s2
            A[np.diag_indices(p)] += prec0
            L = np.linalg.cholesky(A)
            m = np.linalg.solve(L.T, np.linalg.solve(L, Xty / s2 + prec0 * mu))
            beta = m + np.linalg.solve(L.T, self.rng.standard_normal(p))
            rss = yty - 2 * beta @ Xty + beta @ XtX @ beta
            s2 = (0.5 * rss + 10 * SIGMA0 ** 2) / self.rng.gamma(0.5 * n + 10)
            for k, (s0, a0) in scales.items():
                v = beta[(grp == k) & live]
                var[k] = (0.5 * v @ v + a0 * s0 ** 2) / self.rng.gamma(0.5 * len(v) + a0)
            if it >= self.burn:
                draws["fixed"].append(beta[:nf])
                draws["B"].append(np.where(live[nf:nf + K] | (n == 0), beta[nf:nf + K], 0))
                for k in "brgs" if self.surge else "brg":
                    draws["tau_" + k].append(np.sqrt(var[k]))
                draws["sigma"].append(np.sqrt(s2))
                self._sum = getattr(self, "_sum", 0) + beta
        self.d = {k: np.array(v) for k, v in draws.items()}
        mean = self._sum / (self.iters - self.burn)
        # Standardised leftovers: resampled later so that simulated seats keep realistic fat tails.
        res = np.concatenate([b["z"] - X @ mean for X, b in zip(self._X, blocks)]) if blocks else np.zeros(0)
        self.resid = res / res.std() if len(res) > 300 else None
        self.election_effects = [mean[nf + K + e * E:][:K] for e in range(nE)]
        if self.surge:
            self.surge_effects = [mean[nf + K + e * E + K + R + 1:][:2] for e in range(nE)]
        self.n, self._X = n, None
        return self

    def state(self):
        """Everything a simulation needs from a fitted model, as plain arrays."""
        out = {"K": np.array(self.K)} | {"d_" + k: v for k, v in self.d.items()}
        return out | ({"resid": self.resid} if self.resid is not None else {})

    @classmethod
    def from_state(cls, s):
        """Rebuild a fitted model from `state()` without refitting."""
        m = cls()
        m.K = int(s["K"])
        m.d = {k[2:]: np.asarray(v) for k, v in s.items() if k.startswith("d_")}
        m.resid = np.asarray(s["resid"]) if "resid" in s else None
        return m

    def new_election(self, D, R, rng):
        """Posterior draws, with fresh election-specific effects for an election not yet held."""
        i = rng.integers(0, len(self.d["sigma"]), D)
        t = {k: v[i] for k, v in self.d.items()}
        t["demo"] = t["B"] + rng.standard_normal((D, self.K)) * t["tau_b"][:, None]
        t["region"] = rng.standard_normal((D, R)) * t["tau_r"][:, None]
        t["level"] = rng.standard_normal(D) * t["tau_g"]
        if "tau_s" in t:      # drawn last, so the other draws are unchanged
            t["surge"] = rng.standard_normal((D, 2)) * t["tau_s"][:, None]
        return t

    def noise(self, shape, rng):
        return rng.standard_normal(shape) if self.resid is None else rng.choice(self.resid, shape)
