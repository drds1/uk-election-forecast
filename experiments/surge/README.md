# Incumbency and challenger effects that vary between elections: a negative result, and what the misses really are

**Outcome: not adopted.** Letting each election have its own incumbency and second-place effects widened the seat
ranges a little, but no party total moved inside its range, and seats called and the Brier score got slightly worse.
This branch is kept as a record and is not merged.

| File | What it is |
|---|---|
| [PLAN.md](PLAN.md) | The question, method and decision rule, committed before any results |
| [fitted_spreads.txt](fitted_spreads.txt) | What the model learned: the spread of the election-specific effects, by party |
| [RESULTS.md](RESULTS.md) | The pre-registered comparison over all nine backtests, produced by `compare.py` |
| `scores_*.csv`, `seats_*.json` | Full backtest scores and seat ranges for both versions |

## What was found

1. **The model learned real swings.** For example, seats the Liberal Democrats were second in swung an extra 0.21 on the
   scaled scale in 2024, roughly 8 to 10 points in a typical target. Green held and target seats vary most between
   elections.
2. **It did not change coverage.** Over all nine backtests, 47 of 57 party totals fell inside the 90% range with and
   without it. The ranges widened by about 4 seats for the two largest parties and 2 for the Liberal Democrats, but the
   Greens' did not widen at all: they hold or come second in too few seats for the new terms to reach their totals.
   Seats called fell from 90.82% to 90.53% and the Brier score rose from 0.1360 to 0.1368.

## What the misses really are

Three experiments aimed at the coverage problem have now failed in the same way, so the problem itself was examined.
These are all ten party totals outside the current model's 90% range in the nine backtests:

| Election | Party | Actual | Range | National vote: polls, result |
|---|---|---|---|---|
| 1992 | Plaid Cymru | 4 | 1 to 3 | 0.4%, 0.5% |
| 2005 | Others | 3 | 1 to 2 | 4.4%, 5.8% |
| 2010 | Liberal Democrat | 57 | 71 to 162 | 27.8%, 23.6% |
| 2010 | Green | 1 | 0 to 0 | 0.1%, 1.0% |
| 2010 | Others | 0 | 4 to 12 | 7.2%, 3.4% |
| 2015 | Conservative | 330 | 222 to 323 | 33.0%, 37.7% |
| 2015 | Labour | 232 | 235 to 336 | 32.3%, 31.2% |
| 2017 | Plaid Cymru | 4 | 0 to 3 | 0.4%, 0.5% |
| 2024 | Green | 4 | 1 to 2 | 6.6%, 6.9% |
| 2024 | Others | 5 | 0 to 3 | 1.2%, 3.5% |

- **Large parties are already on target.** For parties with 10 or more seats, 29 of 32 totals (91%) fell inside the 90%
  range. The three misses come from two national polling errors, 2010 and 2015, which no constituency-level change can
  fix.
- **The shortfall is all in tiny parties.** For parties with fewer than 10 seats, 22 of 29 (76%) fell inside. Their
  ranges are one to three seats wide, so a single unexpected seat counts as a full miss, and some of these wins, such as
  the Greens' first ever seat in 2010, have no precedent in the history the model learns from. (This split counts 61
  totals, slightly more than the backtest's 57, because of a simpler rule for which small parties to include.)

## What this means

- The headline "82% coverage against a 90% target" is accurate but misleading. The ranges for the parties that decide
  who governs are already honest. A better report would give coverage separately for large and small parties.
- Seat-level changes cannot fix either remaining problem. The large-party misses belong to the national polling-error
  model. The small-party misses are about rare breakthroughs, for which a seat-count range of one or two seats is a poor
  summary in any case.
- Worthwhile next steps are a party-specific polling bias in the national error model (the Liberal Democrats were
  overstated in 2010, the Conservatives understated in 2015 and 1992), and reporting small parties' chances as
  probabilities of winning any seats rather than as narrow ranges.
