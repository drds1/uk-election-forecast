"""Smoke tests for the Streamlit app, run headless with Streamlit's own test harness."""
import json
import re

import pytest
from streamlit.testing.v1 import AppTest

from ukge.config import OUT, ROOT

APP = str(ROOT / "app" / "streamlit_app.py")
SECTIONS = ["Parliament", "Map", "Constituencies", "Regions", "Scenario", "Polls", "Backtest"]


def run(section="Parliament", mode="now", **state):
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["section"], at.session_state["mode"] = section, mode
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


@pytest.mark.parametrize("mode", ["now", "election"])
@pytest.mark.parametrize("section", SECTIONS)
def test_every_section_runs_without_error(section, mode):
    at = run(section, mode)
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("mode", ["now", "election"])
def test_headline_figures_match_the_forecast(mode):
    f = json.loads((OUT / "summary.json").read_text())["forecasts"][mode]
    at = run("Parliament", mode)
    values = [m.value for m in at.metric]
    assert values[0] == f"{f['hung']:.0%}"
    assert str(f["seats"]["Lab"]["median"]) in values


@pytest.mark.parametrize("mode", ["now", "election"])
def test_parliament_chart_has_one_dot_per_seat(mode):
    f = json.loads((OUT / "summary.json").read_text())["forecasts"][mode]
    html = next(h.proto.body for h in run("Parliament", mode).get("html") if 'class="hc"' in h.proto.body)
    assert html.count("<i ") == 650
    for p, name in [("Con", "Conservative"), ("Lab", "Labour"), ("Ref", "Reform UK")]:
        assert abs(html.count(f'title="{name}: ') - f["seats"][p]["mean"]) < 1
    order = json.loads("[" + re.search(r"BENCH=\[(.*?)\]", (ROOT / "site" / "index.html").read_text())[1].replace("'", '"') + "]")
    assert f"BENCH = {json.dumps(order)}" in (ROOT / "app" / "streamlit_app.py").read_text()


def test_branding_and_credit_are_shown():
    at = run()
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "Six Fifty" in html and "by drds1" in html and "CC BY 4.0" in html


def test_status_display_is_shown_and_can_be_paused():
    body = lambda at: next(h.proto.body for h in at.get("html") if "st-strip" in h.proto.body)
    at = run()
    assert 'class="st-still"' not in body(at) and "Latest poll" in body(at)
    script = lambda at: next(h.proto for h in at.get("html") if "sfDisplay(" in h.proto.body)
    assert script(at).unsafe_allow_javascript and script(at).body.endswith("{moving:true})</script>")
    at.toggle(key="motion").set_value(False).run()
    assert 'class="st-still"' in body(at) and script(at).body.endswith("{moving:false})</script>")


def test_equal_seats_map_runs():
    at = run("Map", kind="Equal seats")
    assert not at.exception


def test_scenario_runs_the_model_and_shows_seat_ranges():
    at = run("Scenario")
    next(b for b in at.button if b.label == "Run scenario").click().run()
    assert not at.exception, [e.value for e in at.exception]
    table = at.dataframe[0].value
    assert {"Party", "Low (5%)", "Middle", "High (95%)"} <= set(table.columns)
    assert (table["Low (5%)"] <= table["Middle"]).all() and (table["Middle"] <= table["High (95%)"]).all()


def test_app_reloads_the_package_after_the_source_changes(monkeypatch):
    """On a long-running server, a git pull changes src/ukge but not the imported modules. The app must notice."""
    import sys
    import ukge.config
    original = {k: v for k, v in sys.modules.items() if k == "ukge" or k.startswith("ukge.")}
    try:
        run()                                              # records the current source fingerprint
        assert sys.modules["ukge.config"] is ukge.config   # unchanged source: nothing reloaded
        monkeypatch.setattr(sys, "_ukge_stamp", "an older version", raising=False)
        run()
        assert sys.modules["ukge.config"] is not ukge.config
    finally:
        # Put the original modules back so later tests patch the same objects the code uses.
        for k in [k for k in sys.modules if k == "ukge" or k.startswith("ukge.")]:
            del sys.modules[k]
        sys.modules.update(original)


def test_app_keeps_modules_when_nothing_has_changed():
    import sys
    import ukge.config
    run()
    run()
    assert sys.modules["ukge.config"] is ukge.config
