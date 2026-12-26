# Experiment: correlated errors between neighbouring seats

Written and committed **before** any results were produced, so the rules cannot be bent to fit them.

## Question

Do the constituency model's leftover errors cluster geographically, beyond what its region and demographic terms already
capture? If so, does modelling that clustering make the forecast's ranges more honest without making its seat calls or
probabilities worse?

## Why it might help

Coverage is the model's clearest weakness. Only 82% of party seat totals fell inside the nominal 90% ranges in the
backtest. One possible cause is that the model treats each seat's leftover error (the noise term in MODEL.md step 5.3)
as independent, so the 600 or so errors largely cancel out when seats are added up. If neighbouring seats in fact miss
together, the real uncertainty in seat totals is larger than the model says.

## Method

1. **Neighbours.** Two seats are neighbours if their boundaries share a border, from ONS boundary files: the Dec 2017
   super-generalised set for the 2010 to 2019 boundaries, and the 2024 map boundaries already in the repo. Seats with no
   land neighbour (islands) are joined to their nearest seat. Geography is known in advance, so this is not leakage.
2. **Check first.** Compute Moran's I, a standard measure of spatial clustering, for the current model's training
   residuals, by party and election, with a permutation test. If the residuals show no meaningful clustering, stop and
   report that.
3. **Model.** If they do, split the leftover error into a spatial part and an independent part.
   $\varepsilon = \phi + \eta$, where $\phi$ follows a proper conditional autoregressive model on the neighbour graph
   (precision $(D - \rho W) / \sigma_s^2$) and $\eta$ is independent with spread $\sigma_\eta$. For each party,
   $\sigma_s$, $\sigma_\eta$ and $\rho$ are fitted by maximum likelihood to the training residuals of elections fought on
   boundaries with known shapes, using only elections before the one being forecast. In a simulated election, $\phi$ is
   drawn afresh from that model, so neighbouring seats miss together.
4. **Scope.** Only elections from 2010 have boundary shapes, so the spatial part can be learned from the 2005 to 2010,
   2010 to 2015, 2015 to 2017, 2017 to 2019 and 2019 to 2024 pairs, and can change only the 2015, 2017, 2019 and 2024
   backtests. The 1987 to 2010 backtests are unchanged by construction. That is a small test, and the write-up will say so.

## Decision rule

Run the full backtest (`python -m ukge backtest`, 2,000 simulations, the same seeds) with and without the spatial part,
and compare on the four elections it can affect.

The spatial model is **adopted** only if all of these hold:

- coverage of party seat totals (inside the 90% range) **rises**, summed over the four elections;
- the average Brier score is **no worse than 0.002** above the current model's;
- the share of seats called correctly is **no worse than 0.3 points** below the current model's;
- the vote error is **no worse than 0.05 points** above the current model's.

Anything else is reported as a negative or inconclusive result, kept on this branch and not merged. No setting will be
changed after seeing the backtest. If a bug is found, it is fixed, the fix is recorded here, and the whole comparison is
rerun.

## Changes to this plan

1. **Before any backtest was run**, the simulated field was changed from "scaled to average variance 1" to "variance
   exactly 1 in every seat" (a correlation matrix). A CAR field's variance differs between seats, so the first version
   would have moved noise from seats with many neighbours to seats with few, not only correlated it. The fix keeps every
   seat's noise exactly as the current model fits it, as the plan intends.
2. **After the first comparison run**, its sanity check failed. The current model's rerun differed from the committed
   backtest scores by at most 0.00005, because the committed file stores scores rounded to 4 decimal places while the
   check compared 6. The check now allows for that rounding. Nothing in the model changed. As the plan requires, the
   whole comparison was rerun after the fix.
