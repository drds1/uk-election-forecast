# Results: bigger errors where a party is strong

Produced by `experiments/targets/compare.py` under the rules in [PLAN.md](PLAN.md). 2,000 simulations, same seeds.

Sanity check, the current model reproduces the committed backtest scores (to their 4 decimal places): **yes**.

## Decision

| Rule | Met | Change |
|---|---|---|
| Coverage rises (party totals inside the 90% range) | no | 47 of 57 to 47 of 57 |
| Brier score no worse than +0.002 | yes | 0.1360 to 0.1358 |
| Seats called no worse than -0.3 points | yes | 90.82% to 90.82% |
| Vote error no worse than +0.05 points | yes | 3.382 to 3.383 |

**Verdict: DO NOT ADOPT.**

## By election

| Election | Seats right, current | targets | Brier, current | targets | Inside range, current | targets | Vote error, current | targets |
|---|---|---|---|---|---|---|---|---|
| 1987 | 92.4% | 92.4% | 0.1055 | 0.1055 | 5 of 5 | 5 of 5 | 2.88 | 2.88 |
| 1992 | 91.3% | 91.3% | 0.1268 | 0.1267 | 4 of 5 | 4 of 5 | 3.62 | 3.62 |
| 2001 | 95.0% | 95.2% | 0.0813 | 0.0808 | 6 of 6 | 6 of 6 | 3.57 | 3.57 |
| 2005 | 91.7% | 91.7% | 0.1207 | 0.1206 | 4 of 5 | 4 of 5 | 2.91 | 2.91 |
| 2010 | 88.7% | 88.6% | 0.1903 | 0.1902 | 4 of 7 | 4 of 7 | 3.89 | 3.89 |
| 2015 | 89.2% | 89.2% | 0.1540 | 0.1543 | 6 of 8 | 6 of 8 | 3.56 | 3.56 |
| 2017 | 90.8% | 90.8% | 0.1336 | 0.1334 | 6 of 7 | 6 of 7 | 3.28 | 3.28 |
| 2019 | 92.2% | 92.2% | 0.0998 | 0.0997 | 6 of 6 | 6 of 6 | 2.58 | 2.58 |
| 2024 | 85.9% | 85.9% | 0.2118 | 0.2113 | 6 of 8 | 6 of 8 | 4.15 | 4.16 |
