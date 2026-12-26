"""Run the pre-registered comparison in experiments/spatial/PLAN.md and write RESULTS.md beside this file.

python experiments/spatial/compare.py      (about 15 minutes)
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from ukge import backtest  # noqa: E402
from ukge.config import OUT  # noqa: E402

ELECTIONS = ["2015", "2017", "2019", "2024"]          # the only backtests the spatial part can change
COLS = ["correct", "brier", "share_mae", "covered", "of", "seat_error", "logloss"]


def model_rows(rows):
    return rows[(rows.national == "polls") & (rows.method == "model")].set_index("election")[COLS]


if __name__ == "__main__":
    runs = {}
    for name, spatial in [("current", False), ("spatial", True)]:
        rows, seats, _ = backtest.run(elections=ELECTIONS, D=2000, verbose=True, spatial=spatial)
        rows.to_csv(HERE / f"scores_{name}.csv", index=False)
        (HERE / f"seats_{name}.json").write_text(json.dumps(seats, indent=1, default=float))
        runs[name] = model_rows(rows)

    # Sanity check: without the spatial part, the backtest must reproduce the committed scores. The committed file
    # stores scores to 4 decimal places, so they must agree to within rounding.
    committed = pd.read_csv(OUT / "backtest_scores.csv", dtype={"election": str})
    ref = model_rows(committed[committed.election.isin(ELECTIONS)])
    same = ((runs["current"][COLS] - ref[COLS]).abs() <= 5e-5 + 1e-9).all().all()

    a, b = runs["current"], runs["spatial"]
    tot = lambda r: dict(correct=r.correct.mean(), brier=r.brier.mean(), share_mae=r.share_mae.mean(),
                         covered=int(r.covered.sum()), of=int(r["of"].sum()), seat_error=r.seat_error.mean())
    A, B = tot(a), tot(b)
    rules = [("Coverage rises (party totals inside the 90% range)", B["covered"] > A["covered"], f"{A['covered']} of {A['of']} to {B['covered']} of {B['of']}"),
             ("Brier score no worse than +0.002", B["brier"] <= A["brier"] + .002, f"{A['brier']:.4f} to {B['brier']:.4f}"),
             ("Seats called no worse than -0.3 points", B["correct"] >= A["correct"] - .3, f"{A['correct']:.2f}% to {B['correct']:.2f}%"),
             ("Vote error no worse than +0.05 points", B["share_mae"] <= A["share_mae"] + .05, f"{A['share_mae']:.3f} to {B['share_mae']:.3f}")]
    verdict = "ADOPT" if all(ok for _, ok, _ in rules) else "DO NOT ADOPT"

    by = pd.concat({"current": a, "spatial": b}, axis=1).swaplevel(axis=1).sort_index(axis=1)
    lines = ["# Results: correlated errors between neighbouring seats", "",
             "Produced by `experiments/spatial/compare.py` under the rules in [PLAN.md](PLAN.md). 2,000 simulations, same seeds.", "",
             f"Sanity check, the current model reproduces the committed backtest scores (to their 4 decimal places): **{'yes' if same else 'NO'}**.", "",
             "## Decision", "", "| Rule | Met | Change |", "|---|---|---|"]
    lines += [f"| {r} | {'yes' if ok else 'no'} | {c} |" for r, ok, c in rules]
    lines += ["", f"**Verdict: {verdict}.**", "", "## By election", "",
              "| Election | Seats right, current | spatial | Brier, current | spatial | Inside range, current | spatial | Vote error, current | spatial |",
              "|---|---|---|---|---|---|---|---|---|"]
    for e in ELECTIONS:
        x, y = a.loc[e], b.loc[e]
        lines.append(f"| {e} | {x.correct:.1f}% | {y.correct:.1f}% | {x.brier:.4f} | {y.brier:.4f} | {x.covered:.0f} of {x['of']:.0f} | "
                     f"{y.covered:.0f} of {y['of']:.0f} | {x.share_mae:.2f} | {y.share_mae:.2f} |")
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
