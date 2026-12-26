"""End-to-end and unit tests for the forecast run, the static site build, Northern Ireland, the command line,
the backtest and the ingest helpers. Everything writes to temporary folders, and nothing downloads."""
import json
import sys
from functools import partial

import numpy as np
import pandas as pd
import pytest

import ukge.backtest as backtest
import ukge.forecast as forecast
import ukge.ingest as ingest
import ukge.site as site
from ukge.config import ALL, MAJORITY, NI_PARTIES, OUT, PARTIES, ROOT
from ukge.ni import simulate_ni
from ukge.simulate import load_models, train


@pytest.fixture(scope="module")
def forecast_run(tmp_path_factory):
    """A small live forecast written to a temporary outputs folder, using the saved models instead of refitting."""
    out = tmp_path_factory.mktemp("outputs")
    mp = pytest.MonkeyPatch()
    mp.setattr(forecast, "OUT", out)
    mp.setattr(forecast, "train", lambda *a, **k: load_models(OUT / "models.npz"))
    summaries, seats = forecast.run(D=300, history=False, verbose=False)
    mp.undo()
    return out, summaries, seats


def test_forecast_writes_every_output(forecast_run):
    out, *_ = forecast_run
    for f in ["seats.csv", "summary.json", "poll_trend.csv", "house_effects.csv", "models.npz"]:
        assert (out / f).exists(), f


def test_forecast_seat_probabilities_and_totals_are_consistent(forecast_run):
    _, summaries, seats = forecast_run
    for mode, s in summaries.items():
        g = seats[seats["mode"] == mode]
        assert len(g) == 650 and g.seat_id.is_unique
        assert np.allclose(g[[f"p_{p}" for p in ALL]].sum(axis=1), 1, atol=.002)
        assert abs(sum(v["mean"] for v in s["seats"].values()) - 650) < 1
        assert 0 <= s["hung"] <= 1 and s["hung"] == pytest.approx(1 - sum(s["majority"].values()))
        for p, v in s["seats"].items():
            assert v["lo"] <= v["median"] <= v["hi"], p
        assert s["draws"] == 300


def test_forecast_keeps_the_judgements(forecast_run):
    _, _, seats = forecast_run
    chorley = seats[seats.seat == "Chorley"]
    assert (chorley.winner == "Spk").all() and (chorley.v_Spk == 100).all()       # the Speaker holds Chorley
    gy = seats[(seats.seat == "Great Yarmouth") & (seats["mode"] == "now")].iloc[0]
    assert 30 < gy.v_RB < 55                                                       # Great Yarmouth share near 42%


def test_seat_rating_thresholds():
    parties = ["Con", "Lab"]
    sh = np.full((10, 2), .5)
    for chance, rating in [(.97, "Safe"), (.85, "Likely"), (.65, "Lean"), (.55, "Toss-up")]:
        row = forecast._row("X", "Seat", "England", "London", parties, np.array([chance, 1 - chance]), sh, None)
        assert row["rating"] == rating and row["winner"] == "Con"


def test_static_site_build_reproduces_the_committed_files(tmp_path, monkeypatch):
    (tmp_path / "site").mkdir()
    monkeypatch.setattr(site, "ROOT", tmp_path)
    def fake_map(out):                     # the real map build is tested in test_geo.py
        (tmp_path / "site" / "map.json").write_text("{}")
        return {"seats": [[r["id"], ""] for r in out]}
    monkeypatch.setattr(site, "build_map", fake_map)
    site.build()
    for f in ["seats.json", "summary.json", "status.json", "display.js"]:
        assert (tmp_path / "site" / f).read_bytes() == (ROOT / "site" / f).read_bytes(), f


@pytest.mark.parametrize("scale", [.6, 1.0])
def test_northern_ireland_draws_are_valid_shares(scale):
    r, x, win = simulate_ni(500, np.random.default_rng(0), scale)
    assert len(r) == 18 and x.shape == (500, 18, len(NI_PARTIES))
    assert np.allclose(x.sum(2), 1, atol=1e-5) and (x >= 0).all()
    stood = r[NI_PARTIES].to_numpy() > 0
    assert (x[:, ~stood] == 0).all()                       # parties that did not stand in 2024 stay out
    assert win.min() >= 0 and win.max() < len(NI_PARTIES)


def test_northern_ireland_now_view_moves_less_than_2029():
    spread = [simulate_ni(2000, np.random.default_rng(1), s)[1].std(0).mean() for s in (.6, 1.0)]
    assert spread[0] < spread[1]


@pytest.mark.parametrize("argv, called", [
    (["site"], {"site"}), (["forecast", "--draws", "10", "--no-history"], {"forecast"}),
    (["backtest", "--draws", "5"], {"backtest"}), (["all"], {"forecast", "backtest", "site"}),
    (["ingest", "--map-only"], {"ingest"}),
])
def test_command_line_dispatches(monkeypatch, argv, called):
    import importlib
    # Fetch the modules now, so the patches land on the same objects the command line will import.
    mod = {k: importlib.import_module(f"ukge.{k}") for k in ("cli", "site", "forecast", "backtest", "ingest")}
    seen = {}
    monkeypatch.setattr(mod["site"], "build", lambda: seen.setdefault("site", True))
    monkeypatch.setattr(mod["forecast"], "run", lambda **k: seen.setdefault("forecast", k))
    monkeypatch.setattr(mod["backtest"], "write", lambda **k: seen.setdefault("backtest", k))
    monkeypatch.setattr(mod["ingest"], "run", lambda **k: seen.setdefault("ingest", k))
    cli = mod["cli"]
    monkeypatch.setattr(sys, "argv", ["ukge"] + argv)
    cli.main()
    assert set(seen) == called
    if argv[0] == "forecast":
        assert seen["forecast"] == dict(D=10, history=False)
    if argv[0] == "ingest":
        assert seen["ingest"] == dict(refresh=False, polls_only=False, map_only=True)


@pytest.fixture(scope="module")
def backtest_2017():
    """The full backtest for one election, with a short sampler run to keep it quick."""
    mp = pytest.MonkeyPatch()
    mp.setattr(backtest, "train", partial(train, iters=450))
    rows, seats, cal = backtest.run(elections=["2017"], D=150, verbose=False)
    mp.undo()
    return rows, seats, cal


def test_backtest_scores_every_method(backtest_2017):
    rows, seats, cal = backtest_2017
    got = set(zip(rows.national, rows.method))
    assert {("polls", m) for m in ("model", "uns", "gbm")} | {("truth", m) for m in ("model", "uns", "gbm")} <= got
    assert rows.correct.between(50, 100).all() and rows.brier.between(0, 2).all() and (rows.covered <= rows["of"]).all()
    s = seats["2017"]
    assert s["actual"]["Con"] == 317 and s["actual"]["Lab"] == 262            # the real 2017 result
    # 2017 came two years after 2015, so a forecast 730 days out would fall too soon after the last vote and is skipped
    assert set(s["early"]) == {180, 365}


def test_backtest_headline_and_calibration(backtest_2017):
    rows, _, cal = backtest_2017
    m, c = backtest.headline(rows, cal)
    assert {"model", "uns", "gbm"} <= set(m.method)
    assert c.p.between(0, 1).all() and c.won.between(0, 1).all() and (c.n > 0).all()


def test_brier_score_on_a_hand_worked_seat():
    # One seat, three parties, forecast A 60% B 30% C 10% (MODEL.md section 13): 0.26 if A wins, 1.26 if C wins.
    probs, onehot = np.array([.6, .3, .1]), np.eye(3)
    assert ((probs - onehot[0]) ** 2).sum() == pytest.approx(.26)
    assert ((probs - onehot[2]) ** 2).sum() == pytest.approx(1.26)


def test_ingest_name_helpers():
    assert ingest._norm("Ynys Môn & Holyhead!") == ingest._norm("ynys mn and holyhead")
    assert ingest._region("Eastern") == "East of England" and ingest._region("Yorkshire & the Humber") == "Yorkshire and The Humber"
    assert ingest._region("London") == "London"


def test_ingest_area_and_cartogram():
    assert ingest._area([[0, 0], [0, 2], [3, 2], [3, 0], [0, 0]]) == pytest.approx(6)
    rng = np.random.default_rng(0)
    c = pd.DataFrame({"seat_id": [f"S{k}" for k in range(60)], "lon": rng.uniform(-3, -1, 60), "lat": rng.uniform(52, 54, 60)})
    xy = ingest.cartogram(c, iters=200)
    d = np.hypot(*(xy[["x", "y"]].to_numpy()[:, None] - xy[["x", "y"]].to_numpy()[None]).transpose(2, 0, 1))
    assert d[np.triu_indices(60, 1)].min() > 1.6             # circles of radius 1 barely overlap after relaxing


def test_ingest_refuses_a_truncated_download(tmp_path, monkeypatch):
    class Tiny:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"<html>error</html>"
    monkeypatch.setattr(ingest, "CACHE", tmp_path)
    monkeypatch.setattr(ingest.urllib.request, "urlopen", lambda *a, **k: Tiny())
    with pytest.raises(RuntimeError, match="suspiciously small"):
        ingest.download(refresh=True, only=["polls_archive.csv"])


def test_map_boundaries_need_all_650_seats(tmp_path, monkeypatch):
    raw = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"PCON24CD": "E1", "PCON24NM": "X"},
                                                      "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [0, 0]]]}}]}
    monkeypatch.setattr(ingest, "CACHE", tmp_path)
    (tmp_path / "boundaries_ons_bgc.geojson").write_text(json.dumps(raw))
    with pytest.raises(RuntimeError, match="650"):
        ingest.build_map()


def test_sampler_refuses_a_run_that_keeps_no_draws():
    from ukge.hier import PartyModel
    with pytest.raises(ValueError, match="must exceed burn"):
        PartyModel(iters=300, burn=400)


def test_majority_is_326():
    assert MAJORITY == 326 and len(PARTIES) == 8
