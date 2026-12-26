# Experiment: bigger errors where a party is strong

Written and committed **before** any results were produced, so the rules cannot be bent to fit them.

## Question

Is the constituency model's leftover error larger in seats where a party is locally strong, where campaigns
concentrate, than in seats where it is weak? If so, does letting the error grow with local strength make the forecast's
seat ranges more honest, especially for smaller parties, without making seat calls or probabilities worse?

## Why it might help

The previous experiment (branch `model-spatial`) found that the ranges miss mostly on smaller parties' totals: the
Greens' 4 seats in 2024 against a range of 1 to 2, "others" 5 against 0 to 3, and Plaid Cymru's 4 in 2017 against 0
to 3. Small parties win by concentrating effort on a few targets. The model gives every seat the same spread of leftover
error on its scaled scale (MODEL.md step 5.3), so it may be too sure of exactly the seats that decide small parties'
totals.

## Method

1. **Check first.** For each party, fit the current model and take its training residuals $r_i$ (scaled units) and
   each seat's local strength $\ell_i$ (MODEL.md step 5.2). Fit $r_i \sim N(0, \sigma^2 e^{\gamma \ell_i})$ by maximum
   likelihood and test $\gamma = 0$ with a likelihood-ratio test. If no party shows $\gamma > 0$ clearly (p below 0.01),
   stop and report that.
2. **Model.** Otherwise, for every party fit $\gamma$ in that way from the training residuals of elections before the
   one being forecast, the same rule as every other part of the model, so there is no leakage. In a simulated election,
   multiply seat $i$'s leftover noise by $e^{\gamma \ell_i / 2} / \sqrt{\overline{e^{\gamma \ell}}}$, where the average
   in the denominator is over the training seats. So the average noise variance stays as fitted, and only its split
   between strong and weak seats changes. $\gamma$ is fitted per party and may come out near zero.
3. **Scope.** This applies to every party and every backtest election, so all nine backtests can change.

## Decision rule

Run the full backtest (`python -m ukge backtest` settings: 2,000 simulations, the same seeds) for all nine elections with
and without the change. The change is **adopted** only if all of these hold:

- coverage of party seat totals (inside the 90% range) **rises**, summed over the nine elections;
- the average Brier score is **no worse than 0.002** above the current model's;
- the share of seats called correctly is **no worse than 0.3 points** below the current model's;
- the vote error is **no worse than 0.05 points** above the current model's.

Anything else is reported as a negative or inconclusive result, kept on this branch and not merged. No setting will be
changed after seeing the backtest. If a bug is found, it is fixed, the fix is recorded here, and the whole comparison is
rerun.

## Changes to this plan

1. **Before any backtest was run**, the search range for $\gamma$ was widened from $-3$ to $3$ to $-10$ to $10$. In the
   first check the Greens' estimate sat exactly on the edge at $+3$, so the true maximum was being cut off.
