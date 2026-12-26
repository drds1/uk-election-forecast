# Experiment: incumbency and challenger effects that vary between elections

Written and committed **before** any results were produced, so the rules cannot be bent to fit them.

## Question

Does letting the incumbency and second-place effects differ from one election to the next, with a fresh draw for an
election not yet held, give more honest seat ranges, especially for smaller parties, without making seat calls or
probabilities worse?

## Why it might help

Two earlier experiments (branches `model-spatial` and `model-targets`) changed only the seat-level noise and made no
difference to the seat totals. Seat totals move with effects that hit many seats together. For smaller parties the
decisive one is a coordinated swing in the seats they hold or are targeting, which varies a lot between elections: the
Liberal Democrats' tactical surge in 2024, the Greens' gains in several targets at once, or a collapse in seats a party
holds. At present the model's `held` and `second` coefficients (MODEL.md step 5.3) are the same in every election, so a
simulated election can never contain such a surge.

## Method

1. For each party, add two election-specific coefficients for every training election, one on `held` and one on
   `second`, in a new group with its own learned spread $\tau_s$, exactly as the region and demographic terms are
   treated. The fixed `held` and `second` coefficients stay, so the new terms are deviations from the long-run effect.
2. Prior: $\tau_s^2 \sim$ Inverse-gamma with shape 3 and scale $3 \times 0.05^2$, a typical deviation of 0.05 on the
   scaled scale, a little larger than the fixed `held` prior of 0.06 standard deviation implies for one election.
3. In a simulated election, draw a fresh pair of deviations per party from $N(0, \tau_s^2)$, shared by every seat the
   party holds or came second in. So a party's targets rise or fall together.
4. Fitted, like everything else, only from elections before the one being forecast. With the switch off, the model and
   its random number sequence are exactly as now.

## Decision rule

Run the full backtest (2,000 simulations, the same seeds) for all nine elections with and without the change. It is
**adopted** only if all of these hold:

- coverage of party seat totals (inside the 90% range) **rises**, summed over the nine elections;
- the average Brier score is **no worse than 0.002** above the current model's;
- the share of seats called correctly is **no worse than 0.3 points** below the current model's;
- the vote error is **no worse than 0.05 points** above the current model's.

Anything else is reported as a negative or inconclusive result, kept on this branch and not merged. No setting will be
changed after seeing the backtest. If a bug is found, it is fixed, the fix is recorded here, and the whole comparison is
rerun.

## Changes to this plan

None yet.
