"""The animated status display must show real figures, and its lamps must follow the stated limits."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest

from ukge import status
from ukge.config import OUT

S = json.loads((OUT / "summary.json").read_text())
BT = json.loads((OUT / "backtest.json").read_text())
SEATS = pd.read_csv(OUT / "seats.csv", keep_default_na=False)
TREND = pd.read_csv(OUT / "poll_trend.csv", parse_dates=["date"])


def strip(today, bt=BT, mode="now"):
    return status.strip(S["meta"], S["forecasts"][mode], SEATS[SEATS["mode"] == mode], bt, TREND, today)


@pytest.mark.parametrize("mode", ["now", "election"])
def test_every_seat_has_one_light_and_close_seats_blink(mode):
    g = SEATS[SEATS["mode"] == mode]
    lights = status.groups(g)
    assert sorted(i for places in lights.values() for i in places) == list(range(650))
    close = sum(len(v) for (level, _), v in lights.items() if level == "close")
    assert close == (g.win_prob < status.CLOSE).sum()
    assert f"The {close} that blink" in strip(None, mode=mode)
    assert status.COLS * status.ROWS >= 650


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
