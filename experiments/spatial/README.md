# Correlated errors between neighbouring seats: a negative result

**Outcome: not adopted.** The model's leftover errors do cluster geographically, but modelling that clustering barely
changes the forecast's seat ranges, so it does not fix the coverage problem it was aimed at. This branch is kept as a
record and is not merged.

| File | What it is |
|---|---|
| [PLAN.md](PLAN.md) | The question, method and decision rule, committed before any results, with every later change recorded |
| [moran_check.txt](moran_check.txt) | The first check: Moran's I of the current model's residuals by party and election |
| [RESULTS.md](RESULTS.md) | The pre-registered comparison, produced by `compare.py` |
| `scores_*.csv`, `seats_*.json` | Full backtest scores and seat ranges for both versions |
| `src/ukge/spatial.py` | Neighbour lists, Moran's I, the CAR fit and the simulated field |

## What was found

1. **The clustering is real.** For every major party (Conservative, Labour, Liberal Democrat, the Reform family and
   Green) the residuals cluster geographically in almost every election, with Moran's I around 0.1 to 0.2 and
   permutation p-values of 0.001. In 21 of 40 party-elections the clustering is significant at the 5% level. Fitted by
   maximum likelihood, a third to two-thirds of the leftover variance is spatial, with the CAR dependence parameter
   around 0.7 to 0.85 for the main parties. The SNP, Plaid Cymru and "others" show little or none.
2. **Modelling it does not change the forecast.** Over the four backtests it can affect, the share of party seat totals
   inside the 90% range went from 24 of 29 to 23 of 29. The Brier score, the share of seats called and the vote error
   were all unchanged to within a few thousandths. The 90% ranges themselves moved by no more than 4 seats.
3. **Why.** A party's seat total is dominated by the national polling error and by effects shared across the whole
   country, such as the election-specific demographic and regional terms, which the model already draws afresh in
   every simulation. Errors that are correlated across a seat's five or so neighbours add very little variance once
   hundreds of seats are added up.
4. **Where the misses actually are.** In these four elections the current model's ranges missed the 2015 Conservative
   and Labour totals, a national polling error, and small parties whose ranges were far too narrow: the Greens' 4 seats
   in 2024 against a range of 1 to 2, "others" 5 against 0 to 3, and Plaid Cymru's 4 in 2017 against 0 to 3. Small
   parties win by concentrating effort on a few targets. Nothing in the model represents that, with or without spatial
   correlation.

## What this suggests next

The coverage problem is about small parties' target seats, not about neighbours. A more promising experiment is a
heavier-tailed or targeting component for small parties: for example, letting each small party's seat-level error have
a larger spread in seats where it is already strong or recently gained ground, fitted and backtested under the same
pre-registered rules.

## Caveats

Only four backtests could be affected, because older boundary sets have no published shapes. The 1987 to 2010
backtests are unchanged by construction. The neighbour lists treat island seats as joined to the nearest mainland seat.
