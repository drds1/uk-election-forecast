# Bigger errors where a party is strong: a negative result

**Outcome: not adopted.** Smaller parties' seat results really are less predictable where they are strong, but scaling
the model's seat-level noise to match changes its seat ranges by almost nothing. This branch is kept as a record and
is not merged.

| File | What it is |
|---|---|
| [PLAN.md](PLAN.md) | The question, method and decision rule, committed before any results, with every later change recorded |
| [gamma_check.txt](gamma_check.txt) | The first check: how the leftover error grows with local strength, by party |
| [RESULTS.md](RESULTS.md) | The pre-registered comparison over all nine backtests, produced by `compare.py` |
| `scores_*.csv`, `seats_*.json` | Full backtest scores and seat ranges for both versions |
| `src/ukge/targets.py` | The fit of $\gamma$ and the noise scaling |

## What was found

1. **The effect is real and large.** In their strongest tenth of seats, compared with their weakest, the leftover error
   is 1.92 times as large for Plaid Cymru, 1.64 for the Greens, 1.38 for the Reform family, 1.18 for "others", 1.14 for
   the Liberal Democrats and 1.12 for the SNP. For the two largest parties it goes the other way, 0.91 for Labour and
   0.77 for the Conservatives: their safe seats really are safe. Every estimate has p below 0.01.
2. **Modelling it does not change the forecast.** Over all nine backtests, 47 of 57 party totals fell inside the 90%
   range with and without the change, and not one party total changed sides. The Brier score went from 0.1360 to
   0.1358, and seats called and vote error were unchanged. The Greens' average 90% range widened from 1.6 seats to 1.8.
3. **Why.** The leftover noise for a small party is worth a few percentage points in a seat. Scaling that by 1.6 still
   gives a few points. The seats that decide small parties' totals are won by large, coordinated swings in targets, such
   as the Greens' gains of 20 points and more in several seats at once in 2024, or Liberal Democrat tactical surges.
   That is not independent noise in individual seats.

## Two experiments, one lesson

This and the [neighbour-correlation experiment](https://github.com/drds1/uk-election-forecast/tree/model-spatial/experiments/spatial)
both found a real pattern in the residuals that made no difference to the seat totals. Changes to the seat-level noise
cannot fix the coverage problem, however well founded, because seat totals are driven by effects that hit many seats
together.

## What this suggests next

Make the targeting effect itself vary between elections. At present the model's incumbency and second-place terms are
fixed across all elections (MODEL.md step 5.3). Treating them like the region and demographic terms, with a fresh value
drawn for each election from a spread learned from history, would let a simulated election contain a coordinated
"target surge" for a party, hitting all its targets at once. That is a structured change to the model, aimed directly at
what decides small parties' totals.
