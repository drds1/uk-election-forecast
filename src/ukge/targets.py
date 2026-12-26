"""Experiment (branch model-targets): is the leftover error bigger where a party is strong? See experiments/targets/PLAN.md.

Model for one party's training residuals r (scaled units) and local strength l (MODEL.md step 5.2):
    r_i ~ N(0, sigma^2 exp(gamma * l_i))
gamma > 0 means seats where the party is strong are less predictable than the scaling alone says.
"""
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import chi2


def _profile_nll(gamma, r, l):
    """Negative log-likelihood with sigma^2 profiled out at its best value for this gamma."""
    s2 = np.mean(r * r * np.exp(-gamma * l))
    return .5 * len(r) * np.log(s2) + .5 * gamma * l.sum()


def fit_gamma(blocks, resid):
    """Maximum likelihood gamma from training residuals, with a likelihood-ratio test of gamma = 0, and the mean of
    exp(gamma * l) over the training seats, used to keep the average noise variance unchanged."""
    if not blocks:
        return None
    r = np.concatenate([np.asarray(x) for x in resid])
    l = np.concatenate([np.asarray(b["c"]) for b in blocks])
    best = minimize_scalar(_profile_nll, bounds=(-10, 10), args=(r, l), method="bounded")
    lr = 2 * (_profile_nll(0.0, r, l) - best.fun)
    return dict(gamma=float(best.x), norm=float(np.mean(np.exp(best.x * l))), lr=float(lr), p=float(chi2.sf(max(lr, 0), 1)), n=len(r))


def scale(fit, l):
    """Multiplier for each seat's noise: exp(gamma * l / 2) / sqrt(mean training exp(gamma * l))."""
    return np.exp(fit["gamma"] * np.asarray(l) / 2) / np.sqrt(fit["norm"])
