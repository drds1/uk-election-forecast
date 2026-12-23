"""Unit tests for the national level: the poll average, filling in parties, the nation split and the error fit.

Each test builds a small synthetic input whose right answer is known, so a failure points at the rule that broke.
"""
import numpy as np
import pandas as pd
import pytest

from ukge.config import NATIONS, PARTIES
from ukge.national import (DF, average_at, complete, fit_error, nation_average, simulate_nations)

DAY = pd.Timestamp("2026-06-30")


def polls(rows):
    """rows: (days before DAY, pollster, sample size, {party: share in %})."""
    return pd.DataFrame([dict(end=DAY - pd.Timedelta(days=age), pollster=f, n=n, **v) for age, f, n, v in rows])


def test_recency_halves_a_polls_weight_every_seven_days():
    # Same firm, same size, so only recency differs: weights 1, 0.5 and 0.25 (the worked example in MODEL.md).
    p = polls([(0, "A", 2000, {"Lab": 28}), (7, "A", 2000, {"Lab": 30}), (14, "A", 2000, {"Lab": 26})])
    assert average_at(p, DAY, cols=("Lab",))["Lab"] == pytest.approx(49.5 / 1.75 / 100)


def test_a_prolific_pollster_is_damped():
    # Firm A has four identical polls on 40%, firm B one on 20%. Undamped, A would have 4/5 of the say.
    # Divided by the square root of each firm's total weight, A has 2 parts to B's 1.
    p = polls([(0, "A", 1000, {"Lab": 40})] * 4 + [(0, "B", 1000, {"Lab": 20})])
    assert average_at(p, DAY, cols=("Lab",))["Lab"] == pytest.approx((2 * 40 + 1 * 20) / 3 / 100)


def test_sample_size_counts_by_its_square_root_within_limits():
    # Sizes are held between 300 and 3000: 100 counts as 300 and 12000 as 3000, so the weights are sqrt(300) and
    # sqrt(3000), and the firms are damped equally because each has one poll.
    p = polls([(0, "A", 100, {"Lab": 30}), (0, "B", 12000, {"Lab": 40})])
    wa, wb = np.sqrt(np.sqrt(300)), np.sqrt(np.sqrt(3000))
    assert average_at(p, DAY, cols=("Lab",))["Lab"] == pytest.approx((wa * 30 + wb * 40) / (wa + wb) / 100)


def test_window_widens_when_polls_are_scarce_and_later_polls_are_ignored():
    p = polls([(80, "A", 1000, {"Lab": 30}), (85, "B", 1000, {"Lab": 32}), (88, "C", 1000, {"Lab": 34}),
               (-3, "D", 1000, {"Lab": 99})])          # a poll after the date of interest must not count
    a = average_at(p, DAY, cols=("Lab",))
    assert 0.30 <= a["Lab"] <= 0.34


def test_a_party_few_firms_report_is_left_out():
    p = polls([(0, "A", 1000, {"Lab": 30, "Grn": 10})] + [(0, f, 1000, {"Lab": 30}) for f in "BCDEFGH"])
    a = average_at(p, DAY, cols=("Lab", "Grn"))
    assert "Lab" in a and "Grn" not in a


def test_no_polls_gives_an_empty_average():
    assert average_at(polls([(400, "A", 1000, {"Lab": 30})]), DAY).empty


def test_complete_shares_out_the_remainder_by_the_last_result():
    prev = pd.Series([.3, .3, .1, .1, .05, .05, .05, .05], index=PARTIES)
    v = complete(pd.Series({"Con": .3, "Lab": .3, "LD": .1, "Ref": .1, "Grn": .05}), prev)
    assert v.sum() == pytest.approx(1)
    assert v[["SNP", "PC", "Oth"]].tolist() == pytest.approx([.05, .05, .05])   # 15% left, split equally as before


def test_nation_polls_are_none_before_any_exist():
    assert nation_average("Scotland", "2010-01-01") is None
    v = nation_average("Scotland", "2026-12-20")
    assert v.sum() == pytest.approx(1) and v["SNP"] > 0 and v["PC"] == 0


@pytest.fixture
def split():
    gb = pd.Series([.22, .30, .10, .20, .10, .03, .01, .04], index=PARTIES)
    nat = {"England": gb.copy(), "Scotland": gb.copy(), "Wales": gb.copy()}
    nat["Scotland"][["SNP", "PC"]] = [.30, 0]
    nat["Wales"][["SNP", "PC"]] = [0, .15]
    nat = {k: v / v.sum() for k, v in nat.items()}
    w = pd.Series({"England": .867, "Scotland": .086, "Wales": .047})
    err = dict(a=.064, b=.054, c=.8)
    return gb, nat, w, err


@pytest.mark.parametrize("nation_polls", [False, True])
def test_nations_add_up_to_great_britain(split, nation_polls):
    gb, nat, w, err = split
    pn = {"Scotland": nat["Scotland"], "Wales": nat["Wales"]} if nation_polls else {"Scotland": None, "Wales": None}
    out, G = simulate_nations(gb, gb, nat, w, err, 1.0, 2000, np.random.default_rng(0), pn)
    assert set(out) == set(NATIONS)
    for n in NATIONS:
        assert np.allclose(out[n].sum(1), 1) and (out[n] >= 0).all()
    assert (out["England"][:, [PARTIES.index("SNP"), PARTIES.index("PC")]] == 0).all()
    assert (out["Scotland"][:, PARTIES.index("PC")] == 0).all() and (out["Wales"][:, PARTIES.index("SNP")] == 0).all()
    assert np.allclose(G, sum(w[n] * out[n] for n in NATIONS))
    assert np.abs(G.mean(0) - gb.to_numpy()).max() < .01


def test_error_fit_recovers_known_parameters():
    # Simulate 60 past elections from the error model with a = 0.05, b = 0.06, c = 0.5, then fit it back.
    rng, a, b, c = np.random.default_rng(3), .05, .06, .5
    rows = []
    for e in range(60):
        for L in [0.005, .08, .25, .5, 1, 2]:
            for p in ["Con", "Lab", "LD", "Ref", "Grn"]:
                q, prev = rng.uniform(.05, .45), rng.uniform(.05, .45)
                m = q + c * L / (L + 1) * (prev - q)
                sd = np.sqrt((a * a + b * b * L) * m * (1 - m))
                rows.append((str(e), L, p, q, prev, m + sd * rng.standard_t(DF)))
    fit = fit_error(pd.DataFrame(rows, columns=["election", "lead", "party", "poll", "prev", "actual"]))
    assert fit["a"] == pytest.approx(a, rel=.25) and fit["b"] == pytest.approx(b, rel=.25) and fit["c"] == pytest.approx(c, abs=.15)


def test_error_fit_falls_back_to_priors_without_history():
    assert fit_error(pd.DataFrame(columns=["election", "lead", "party", "poll", "prev", "actual"])) == dict(a=.05, b=.06, c=.3)
