"""Checks against known, published election results."""
import json

import numpy as np
import pandas as pd
import pytest

from ukge.config import DATA, OUT, PARTIES, ROOT
from ukge.features import results

# Seats won in Great Britain (Speaker counted separately)
KNOWN = {"2010": dict(Con=306, Lab=258, LD=57, SNP=6, PC=3, Grn=1), "2015": dict(Con=330, Lab=232, LD=8, SNP=56, PC=3, Ref=1, Grn=1),
         "2017": dict(Con=317, Lab=262, LD=12, SNP=35, PC=4, Grn=1), "2019": dict(Con=365, Lab=202, LD=11, SNP=48, PC=4, Grn=1),
         "2024": dict(Con=121, Lab=411, LD=72, SNP=9, PC=4, Ref=5, Grn=4, Oth=5)}


@pytest.mark.parametrize("year", KNOWN)
def test_seat_totals_match_official_results(year):
    r = results()
    got = r[r.election == year].winner.value_counts()
    assert {k: int(got[k]) for k in KNOWN[year]} == KNOWN[year]
    assert len(r[r.election == year]) == 632


def test_current_polls_are_sane():
    p = pd.read_csv(DATA / "polls_current.csv")
    assert len(p) > 300 and (p.end > "2024-07-04").all()
    assert p[["Con", "Lab", "LD", "Ref", "Grn"]].sum(axis=1).between(75, 101).all()


def test_outputs_are_consistent():
    s = json.loads((OUT / "summary.json").read_text())["forecasts"]
    d = pd.read_csv(OUT / "seats.csv", keep_default_na=False)
    for mode, f in s.items():
        g = d[d["mode"] == mode]
        assert len(g) == 650
        p = g[[c for c in g if c.startswith("p_")]]
        assert np.allclose(p.sum(axis=1), 1, atol=.002)
        assert abs(sum(v["mean"] for v in f["seats"].values()) - 650) < 1
        for q, v in f["seats"].items():
            assert abs(p["p_" + q].sum() - v["mean"]) < 1, q


def test_site_matches_outputs():
    seats = json.loads((ROOT / "site/seats.json").read_text())
    s = json.loads((ROOT / "site/summary.json").read_text())
    assert len(seats) == 650 and s["forecasts"] == json.loads((OUT / "summary.json").read_text())["forecasts"]
    assert set(PARTIES) <= set(s["meta"]["names"])
