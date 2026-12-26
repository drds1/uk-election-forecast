"""Turn outputs/ into the JSON files the static dashboard (site/index.html) loads, and build its map."""
import json

import pandas as pd

from .config import ALL, DATA, OUT, ROOT
from .geo import build as build_map
from .status import SCRIPT, pack as status_pack


def build():
    s = pd.read_csv(OUT / "seats.csv", keep_default_na=False)
    xy = pd.read_csv(DATA / "cartogram.csv").set_index("seat_id")
    by = {m: g.set_index("seat_id") for m, g in s.groupby("mode")}
    out = []
    for sid, a in by["now"].iterrows():
        rec = dict(id=sid, n=a.seat, na=a.nation, r=a.region, x=round(float(xy.x[sid]), 1), y=round(float(xy.y[sid]), 1),
                   h=a.holder, w=a.winner24, by=a.byelection, e=int(a.electorate),
                   y24={p: a["y24_" + p] for p in ALL if "y24_" + p in a and a["y24_" + p] > 0})
        for m in ("now", "election"):
            f = by[m].loc[sid]
            rec[m] = dict(w=f.winner, p={p: round(float(f["p_" + p]), 3) for p in ALL if f["p_" + p] >= .001},
                          v={p: [float(f["v_" + p]), float(f["lo_" + p]), float(f["hi_" + p])] for p in ALL if f["v_" + p] > 0})
        out.append(rec)
    site = ROOT / "site"
    (site / "seats.json").write_text("[\n" + ",\n".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) for r in out) + "\n]\n")
    summ = json.loads((OUT / "summary.json").read_text())
    bt = json.loads((OUT / "backtest.json").read_text())
    trend = pd.read_csv(OUT / "poll_trend.csv")
    hist = pd.read_csv(OUT / "history.csv")
    pack = dict(meta=summ["meta"], forecasts=summ["forecasts"],
                trend=json.loads(trend.to_json(orient="records")),
                history=json.loads(hist[hist.party.isin(["Lab", "Con", "Ref", "LD", "SNP"])].to_json(orient="records")),
                house=json.loads(pd.read_csv(OUT / "house_effects.csv").to_json(orient="records")),
                backtest=dict(average=bt["average"], calibration=bt["calibration"],
                              seats={e: {k: v[k] for k in ("actual", "median", "lo", "hi")} for e, v in bt["seats"].items()},
                              scores=[r for r in bt["scores"] if r["national"] == "polls"]))
    (site / "summary.json").write_text(json.dumps(pack, separators=(",", ":"), ensure_ascii=False) + "\n")
    m = build_map(out)                     # first, because the status display's radar uses the shapes it writes
    (site / "status.json").write_text(json.dumps(status_pack(summ, s, bt), separators=(",", ":"), ensure_ascii=False) + "\n")
    (site / "display.js").write_text(SCRIPT)
    print("site:", len(out), "seats,", len(m["seats"]), "map shapes,", (site / "map.json").stat().st_size // 1024, "KB map")
