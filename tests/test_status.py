"""The animated status display must show real figures, and its lamps must follow the stated limits."""
import colorsys
import json
import re
from datetime import date, timedelta

import pandas as pd
import pytest

from ukge import status
from ukge.config import OUT, ROOT

S = json.loads((OUT / "summary.json").read_text())
BT = json.loads((OUT / "backtest.json").read_text())
SEATS = pd.read_csv(OUT / "seats.csv", keep_default_na=False)
TREND = pd.read_csv(OUT / "poll_trend.csv", parse_dates=["date"])


HISTORY = pd.read_csv(OUT / "history.csv", parse_dates=["date"])
HOUSE = pd.read_csv(OUT / "house_effects.csv")


def strip(today, bt=BT, mode="now"):
    return status.strip(S["meta"], S["forecasts"][mode], SEATS[SEATS["mode"] == mode], bt, TREND, HISTORY, today)


def display(mode="now"):
    return status.display(S, mode, SEATS[SEATS["mode"] == mode], BT, TREND, HISTORY, HOUSE)


@pytest.mark.parametrize("mode", ["now", "election"])
def test_every_seat_has_one_light_with_its_own_forecast(mode):
    g = SEATS[SEATS["mode"] == mode].set_index("seat")
    lights = display(mode)["seats"]
    assert len({(x, y) for _, x, y, _, _ in lights}) == 650 and {r[0] for r in lights} == set(g.index)
    assert all(winner == g.winner[name] and chance == pytest.approx(g.win_prob[name], abs=6e-4) for name, _, _, winner, chance in lights)
    assert f"<b>{(g.win_prob < status.CLOSE).sum()} close</b>" in strip(None, mode=mode)


def test_the_script_tag_cannot_be_closed_by_the_data():
    html = status.script(dict(name="</script><b>"), moving=False)
    assert html.count("</script>") == 1 and "{moving:false}" in html
    assert json.loads(html.rsplit("sfDisplay(", 1)[1].split(",{moving")[0]) == dict(name="</script><b>")


def test_accents_are_not_party_colours():
    app = (ROOT / "app" / "streamlit_app.py").read_text() + (ROOT / "site" / "index.html").read_text()
    party = {c.lower() for c in re.findall(r'(?:"[A-Za-z]+": "|--[A-Z][A-Za-z]+:(?:light-dark\()?|#[0-9a-f]{6},)(#[0-9A-Fa-f]{6})', app)}
    assert len(party) > 17
    hue = lambda c: 360 * colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))[0]
    vivid = [c for c in party if max(int(c[i:i + 2], 16) for i in (1, 3, 5)) - min(int(c[i:i + 2], 16) for i in (1, 3, 5)) > 60]
    for accent in re.search(r"--v:(#\w+);--p:(#\w+);--l:(#\w+)", status.CSS).groups():
        assert accent in status.SCRIPT                       # both files use the same three
        assert min(abs((hue(accent) - hue(c) + 180) % 360 - 180) for c in vivid) > 15, accent


@pytest.mark.parametrize("extra, state, word", [(0, "st-ok", "OK"), (1, "st-check", "Check")])
def test_poll_lamp_changes_once_the_limit_is_passed(extra, state, word):
    today = date.fromisoformat(S["meta"]["polls_to"]) + timedelta(days=status.POLL_DAYS + extra)
    cell = strip(today).split('<div class="st-cell ')[1]
    assert cell.startswith(state) and f"<em>{word}</em>" in cell and f"{status.POLL_DAYS + extra} days ago" in cell


def test_scores_come_from_the_backtest():
    assert status.calibration_gap([dict(p=.5, won=.6, n=1), dict(p=.2, won=.2, n=3)]) == pytest.approx(2.5)
    row = next(r for r in BT["average"] if r["national"] == "polls" and r["method"] == "model")
    assert f"<b>{100 * row['covered'] / row['of']:.0f}%</b>" in strip(None)
    better = dict(BT, average=[dict(row, covered=row["of"])])
    assert strip(None, better).count("st-check") == 0


def test_poll_movement_counts_each_switch_once():
    t = pd.DataFrame(dict(Con=[20., 22], Lab=[30., 28], LD=[10., 10], Ref=[20., 20], Grn=[10., 10]))
    assert status.movement(t).tolist() == [2]


def test_seat_movement_counts_each_switch_once():
    h = pd.DataFrame([("a", "Con", 100), ("a", "Lab", 200), ("b", "Con", 110), ("b", "Lab", 185), ("b", "LD", 5)], columns=["date", "party", "median"])
    assert status.seat_movement(h).tolist() == [15]


def test_coverage_blocks_add_up_to_the_headline_figure():
    row = next(r for r in BT["average"] if r["national"] == "polls" and r["method"] == "model")
    html = strip(None)
    assert (html.count("class=hit"), html.count("class=miss")) == (row["covered"], row["of"] - row["covered"])


def test_radar_map_has_one_shape_per_seat_in_the_display_order():
    d, shapes = display(), json.loads((status.OUT / "display_shapes.json").read_text())
    g = SEATS[SEATS["mode"] == "now"].sort_values("seat")
    assert [s[0] for s in d["seats"]] == g.seat.tolist()
    assert [s[0] for s in d["geo"]["shapes"]] == [shapes["paths"][i] for i in g.seat_id]   # aligned with the seat list
    assert d["geo"]["view"] == shapes["view"] and len(set(s[0] for s in d["geo"]["shapes"])) == 650


def test_radar_map_is_sent_once():
    assert status.display(S, "now", SEATS[SEATS["mode"] == "now"], BT, TREND, HISTORY, HOUSE, geo=False)["geo"] is None
    p = status.pack(S, SEATS, BT)
    assert p["geo"] and len(p["geo"]["shapes"]) == 650
    assert all(m["display"]["geo"] is None for m in p["modes"].values())                   # not repeated per forecast


def test_display_keeps_the_map_when_an_update_leaves_it_out():
    js = status.SCRIPT
    assert "data.geo || !D || !D.geo ? data : Object.assign({}, data, {geo: D.geo})" in js
