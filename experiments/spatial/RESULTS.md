# Results: correlated errors between neighbouring seats

Produced by `experiments/spatial/compare.py` under the rules in [PLAN.md](PLAN.md). 2,000 simulations, same seeds.

Sanity check, the current model reproduces the committed backtest scores (to their 4 decimal places): **yes**.

## Decision

| Rule | Met | Change |
|---|---|---|
| Coverage rises (party totals inside the 90% range) | no | 24 of 29 to 23 of 29 |
| Brier score no worse than +0.002 | yes | 0.1498 to 0.1496 |
| Seats called no worse than -0.3 points | yes | 89.54% to 89.46% |
| Vote error no worse than +0.05 points | yes | 3.394 to 3.393 |

**Verdict: DO NOT ADOPT.**

## By election

| Election | Seats right, current | spatial | Brier, current | spatial | Inside range, current | spatial | Vote error, current | spatial |
|---|---|---|---|---|---|---|---|---|
| 2015 | 89.2% | 89.2% | 0.1540 | 0.1532 | 6 of 8 | 6 of 8 | 3.56 | 3.56 |
| 2017 | 90.8% | 90.6% | 0.1336 | 0.1333 | 6 of 7 | 6 of 7 | 3.28 | 3.28 |
| 2019 | 92.2% | 92.2% | 0.0998 | 0.0999 | 6 of 6 | 6 of 6 | 2.58 | 2.58 |
| 2024 | 85.9% | 85.7% | 0.2118 | 0.2120 | 6 of 8 | 5 of 8 | 4.15 | 4.15 |
