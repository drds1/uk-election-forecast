# How the model works, step by step

This guide walks through every equation in the forecast, in the order the code runs them. Each step says what goes in,
what comes out, why it is done that way and which function does it. You need school algebra and a rough idea of what a
normal distribution is. Anything beyond that is explained as it comes up.

The short version is in the [README](README.md#how-the-model-works). This is the long version.

## Contents

0. [Notation](#0-notation)
1. [The poll average](#1-the-poll-average)
2. [How wrong the poll average tends to be](#2-how-wrong-the-poll-average-tends-to-be)
3. [Drawing many possible national results](#3-drawing-many-possible-national-results)
4. [Splitting Great Britain into England, Scotland and Wales](#4-splitting-great-britain-into-england-scotland-and-wales)
5. [The constituency model](#5-the-constituency-model)
6. [Fitting the constituency model by Gibbs sampling](#6-fitting-the-constituency-model-by-gibbs-sampling)
7. [Simulating a new election seat by seat](#7-simulating-a-new-election-seat-by-seat)
8. [Making the seats add up to the national result](#8-making-the-seats-add-up-to-the-national-result)
9. [Deciding who wins each seat](#9-deciding-who-wins-each-seat)
10. [Restore Britain and Great Yarmouth](#10-restore-britain-and-great-yarmouth)
11. [Northern Ireland](#11-northern-ireland)
12. [From simulations to the numbers you see](#12-from-simulations-to-the-numbers-you-see)
13. [How the backtest scores the model](#13-how-the-backtest-scores-the-model)
14. [Constants at a glance](#14-constants-at-a-glance)

---

## 0. Notation

| Symbol | Meaning |
|---|---|
| $p$ | A party. The Great Britain parties are Con, Lab, LD, Ref, Grn, SNP, PC and Oth (everyone else). |
| $i$ | A constituency (seat). |
| $e$ | A past election used for training. |
| $n$ | A nation of Great Britain (England, Scotland or Wales). |
| $d$ | One simulated election ("draw"). The live forecast runs $D = 4000$ of them. |
| $L$ | Lead time, the number of **years** between the polls and polling day. |
| $y_{0}$, $y_{1}$ | A party's vote share in a seat at the previous and the next election. |
| $\bar y$ | A party's average share across a nation at the previous election, weighted by votes cast. |
| $\delta$ | The swing, the change in a party's nation-wide share from the previous election to the next. |

**Shares are fractions inside the model.** 0.30 means 30%. The CSV files, JSON files and dashboards show them as
percentages (0 to 100).

**A vector** is just a list of numbers, here usually one per party. $\mathbf p = (p_{\text{Con}}, p_{\text{Lab}}, \dots)$
is a list of vote shares that adds up to 1.

**$x \sim N(\mu, \sigma^2)$** means "$x$ is drawn at random from a normal (bell-shaped) distribution with mean $\mu$ and
standard deviation $\sigma$". About 68% of draws land within $\sigma$ of $\mu$, and about 95% within $2\sigma$.

---

## 1. The poll average

*Implemented in `average_at` in [national.py](src/ukge/national.py).*

**Goal.** Turn hundreds of individual polls into one best estimate of each party's current national share.

### Step 1.1. Choose which polls count

Start with polls that finished in the 45 days before the date of interest. If fewer than three polls fall in that window,
double it (to 90, then 180 days, and so on, up to four times). This matters for older elections, when polls were rarer.

### Step 1.2. Give each poll a weight

Each poll $j$ gets a weight built from three parts.

**Recency.** A poll loses half its weight every $h$ days. For the live forecast $h = 7$.

$$
\text{recency}_j = 0.5^{\ \text{age}_j / h'}
\qquad\text{where}\qquad
h' = h \times \frac{\text{window actually used}}{45}
$$

If the window had to be widened, the half-life is stretched by the same factor, so a sparse period is not dominated by
a single poll.

**Sample size.** Bigger polls are more precise, but only up to a point (the error from how a poll is run does not shrink
with sample size). The sample size $N_j$ is first held between 300 and 3000, and a missing size is treated as 1000.

$$
\text{size}_j = \sqrt{N_j}
$$

The square root is used because the random error of a poll shrinks like $1/\sqrt{N}$.

Multiplying gives a provisional weight $w_j = \text{recency}_j \times \text{size}_j$.

**Damping prolific pollsters.** A firm that polls every day should not outvote a firm that polls monthly. Let $W_f$ be the
total provisional weight of all polls from firm $f$. Each poll's weight is divided by $\sqrt{W_f}$.

$$
w_j \leftarrow \frac{w_j}{\sqrt{W_{f(j)}}}
$$

A firm's total influence then grows like $\sqrt{W_f}$ rather than $W_f$. Doing four times as much polling only doubles
its say.

### Step 1.3. Average

For each party, the average is the weighted mean of the polls that report it.

$$
\hat p = \frac{\sum_j w_j \  v_{j}}{\sum_j w_j}
$$

where $v_j$ is that party's share in poll $j$. A party is left out if the polls that report it carry less than a quarter
of the total weight, so a party that only one firm prompts for is not given a misleading figure.

### Step 1.4. Fill in parties the polls do not report

*Implemented in `complete`.*

GB-wide polls do not reliably report the SNP, Plaid Cymru or "others". Whatever share is left after the reported
parties is shared out in proportion to their previous general election result, then the whole vector is scaled to add
up to 1. The SNP and Plaid Cymru are then overwritten from Scottish and Welsh polls (step 4.1).

### Worked example

Three polls from the same firm finished 0, 7 and 14 days ago, each with 2000 respondents. Their recency
weights are 1, 0.5 and 0.25. If they show Labour on 28%, 30% and 26%, the average is

$$
\frac{1 \times 28 + 0.5 \times 30 + 0.25 \times 26}{1 + 0.5 + 0.25} = \frac{49.5}{1.75} = 28.3
$$

That is an average of 28.3%.

(The size and firm parts are identical for all three here, so they cancel out. Had the polls come from three different
firms, each would be divided by the square root of its own weight, giving weights of 1, 0.71 and 0.5 instead.)

---

## 2. How wrong the poll average tends to be

*Implemented in `error_history` and `fit_error` in [national.py](src/ukge/national.py).*

**Goal.** Polls are not results. This step learns from every general election since 1951 how far the poll average
missed, and how that depends on how long before the election the polls were taken.

### Step 2.1. Collect history

For each past election and each lead time (2 days, 30 days, 90 days, 6 months, 1 year, 2 years and about 2.7 years
before polling day), record for each main party three numbers.

* $q$, the poll average at that time,
* $y_{\text{prev}}$, the party's share at the previous election,
* $y$, what actually happened.

A lead time is skipped if there were no polls within the 120 days before it, so a stale average does not count.

### Step 2.2. The error model

The error model answers two questions about a poll average taken some time before an election.

1. **Where is the result likely to land?** This is the centre, written $m$.
2. **How far from that centre might it land?** This is the spread, written $\text{sd}(y)$.

Both answers depend on how long is left before polling day. The model is written for one party at a time.

#### The inputs

| Symbol | What it is | Where it comes from | Labour in the latest run |
|---|---|---|---|
| $q$ | The party's share in the **poll average** at the time the polls were taken, as a fraction | Step 1 | 0.286 (28.6%) |
| $y_{\text{prev}}$ | The party's share of the GB vote at the **previous general election** | Official results | 0.347 (34.7% in 2024) |
| $L$ | The **lead time**, the number of years between the polls and polling day, $L = \text{days to go} / 365.25$ | The poll date and the election date | 0.003 for "now" (one day) and 2.37 for May 2029 (867 days) |
| $y$ | The **actual result** | Official results, so only known for past elections | Not yet known |

$y$ is used only when fitting the model to history in step 2.3. For a forecast, the model turns $q$, $y_{\text{prev}}$ and
$L$ into a centre and a spread.

#### Part 1. Where the result is likely to land

$$
m = q + \lambda(L)\ (y_{\text{prev}} - q)
$$

Read this from left to right. Start at the poll average $q$. The bracket $y_{\text{prev}} - q$ is the **gap** between
the last election result and the polls. Then move a fraction $\lambda$ of the way across that gap.

* If $\lambda = 0$, then $m = q$. The polls are taken at face value.
* If $\lambda = 1$, then $m = y_{\text{prev}}$. The polls are ignored and the party is expected to repeat its last result.
* If $\lambda = 0.5$, the party is expected to land halfway between the two.

**Why drift back at all?** Polls taken long before an election tend to exaggerate change. Governments often recover
from mid-term slumps and protest votes often drift home. History shows that the further away the election, the more
of the gap between the polls and the last result tends to close by polling day.

**How much drift.** The fraction $\lambda$ depends on the lead time.

$$
\lambda(L) = c \times \frac{L}{L + 1}
$$

| Symbol | What it is |
|---|---|
| $\lambda(L)$ | The **drift**, the fraction of the gap expected to close by polling day. It lies between 0 and $c$. |
| $c$ | The **ceiling**, the largest fraction of the gap that would ever be expected to close, however far away the election is. It is one number between 0 and 1, the same for every party, fitted to past elections in step 2.3. The latest fit is $c = 0.80$, so even very early polls keep about a fifth of their lead or deficit. |
| $\frac{L}{L+1}$ | A **timing curve** that rises from 0 towards 1 as $L$ grows. It is 0 when $L = 0$, 0.5 at one year, 0.67 at two years and 0.75 at three years, and it never quite reaches 1. So the drift is halfway to its ceiling with a year to go. |

The timing curve was chosen because it has the right shape. It starts at zero (no drift on the eve of the poll),
rises steadily at first and then levels off, rather than growing for ever.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-drift-dark.svg">
    <img src="docs/img/model-drift-light.svg" alt="Chart of the drift lambda against lead time. It starts at 0, is 0.40 at one year and 0.56 at May 2029, and levels off below the ceiling c of 0.80." width="720">
  </picture>
</p>

**Worked example.** For May 2029, $L = 2.37$, so the timing curve is $2.37 / 3.37 = 0.70$ and the drift is
$\lambda = 0.80 \times 0.70 = 0.56$. Labour's gap is $34.7 - 28.6 = 6.1$ points, so

$$
m = 28.6 + 0.56 \times 6.1 = 28.6 + 3.4 = 32.0\text{ per cent}.
$$

For "if the vote were now", $L$ is one day, $\lambda$ is almost exactly 0, and $m$ is the poll average of 28.6%.

#### Part 2. How far the result might miss

$$
\text{sd}(y) = \kappa(L)\ \sqrt{m\ (1 - m)},
\qquad
\kappa(L) = \sqrt{a^2 + b^2 L}
$$

$\text{sd}(y)$ is the **standard deviation** of the result around the centre $m$, the typical size of a miss. It is the
product of two parts, a **shape** that depends on how big the party is and a **size** that depends on time.

| Symbol | What it is |
|---|---|
| $\sqrt{m(1-m)}$ | The **shape**. It depends only on the party's expected share $m$. It is largest for a party on 50% and shrinks towards zero for very small or very large parties. A party on 5% cannot miss by 10 points downwards, so its errors must be smaller. This is the same shape as the uncertainty in a share of coin tosses. |
| $\kappa(L)$ | The **size**, written with the Greek letter kappa. It is the same for every party and grows with lead time. |
| $a$ | The error that remains **on the eve of the election**, when $L = 0$. The latest fit is $a = 0.064$. For a party on 50%, that gives an eve-of-poll standard deviation of $0.064 \times 0.5 = 3.2$ points. |
| $b$ | How fast uncertainty **grows with time**. The latest fit is $b = 0.054$. Because $b^2 L$ is added to the variance, the variance grows in proportion to time, so the standard deviation grows like $\sqrt{L}$. Opinion behaves a little like a random walk, with each extra month adding a similar amount of uncertainty. |

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-shape-dark.svg">
    <img src="docs/img/model-shape-light.svg" alt="Chart of the error shape against expected share. It is 0.22 for a party on 5%, 0.45 for Labour on 28.6% and 0.50 for a party on 50%." width="720">
  </picture>
</p>

With the fitted values, $\kappa$ is 0.064 with no time to go, 0.084 at one year and 0.106 at May 2029.

**Worked example.** Labour now has $m = 0.286$, so the shape is $\sqrt{0.286 \times 0.714} = 0.45$.

* Now, $\text{sd} = 0.064 \times 0.45 = 0.029$, or 2.9 points.
* For May 2029, $m = 0.320$, so the shape is $\sqrt{0.320 \times 0.680} = 0.47$ and $\text{sd} = 0.106 \times 0.47 = 0.049$, or 4.9 points.

#### Part 3. Fat tails

A normal (bell-shaped) curve would treat big misses as almost impossible. Real polling misses, such as 1992 and 2015,
are bigger than a normal curve allows. So the model uses a **Student-t distribution with 7 degrees of freedom**,
scaled to have the same standard deviation. It looks almost the same in the middle but has heavier tails.

| Size of miss | Chance with a normal curve | Chance with the Student-t used here |
|---|---|---|
| More than 1 standard deviation | 32% | 28% |
| More than 2 standard deviations | 4.6% | 5.0% |
| More than 3 standard deviations | 0.27% | 0.93% |

A miss of three standard deviations is about three and a half times as likely as a normal curve says. Under this
distribution, 90% of outcomes fall within 1.60 standard deviations of the centre.

#### Putting it together

The chart below combines all three parts for Labour. The solid line is the centre $m$, drifting from the poll average
towards the 2024 result as the lead time grows. The shaded band is the 90% range, $m \pm 1.60\ \text{sd}$, which widens
with time because $\kappa$ grows.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-fan-dark.svg">
    <img src="docs/img/model-fan-light.svg" alt="Fan chart of Labour's share against lead time. The centre rises from 28.6% now to 32.0% at May 2029. The 90% range widens from 23.9 to 33.3% now to 24.1 to 39.9% at May 2029." width="720">
  </picture>
</p>

| | If the vote were now | Assumed May 2029 election |
|---|---|---|
| Centre $m$ | 28.6% | 32.0% |
| Standard deviation | 2.9 points | 4.9 points |
| 90% range | 23.9% to 33.3% | 24.1% to 39.9% |

This chart shows the error model for one party on its own. The full forecast draws every party at once so that their
shares add up to 100% (step 3), so the dashboards' ranges differ slightly. The charts are drawn by
`scripts/model_figures.py` from the fitted values in `outputs/summary.json`.

### Step 2.3. Fit $a$, $b$ and $c$

The three numbers are chosen to make the history as likely as possible (maximum likelihood), with three adjustments.

1. **Each election counts once per lead time**, not once per party. Each row is given weight
   $w = 2 / (n_{\text{parties}} \sqrt{n_{\text{leads}}})$ so that elections with more parties or more lead times are not
   over-counted.
2. **Gentle priors** keep the answer sensible when data are thin. On the log scale, $\log a \sim N(\log 0.045,\ 0.4^2)$
   and $\log b \sim N(\log 0.07,\ 0.5^2)$. For $c$, which must lie between 0 and 1, the prior is on the logit scale,
   $\log\frac{c}{1-c} \sim N(-0.5,\ 1)$.
3. **No leakage.** For a backtest, only elections before the one being forecast are used.

The quantity minimised is

$$
-\sum_{\text{rows}} w \left[ -\log \text{sd} - \frac{8}{2}\log\left(1 + \frac{1}{7}\Big(\frac{y - m}{\text{sd}}\Big)^2\right) \right]
+ \text{prior penalties},
$$

which is the weighted Student-t log-likelihood (with constants dropped) turned into something to minimise. The search
uses the Nelder-Mead method.

The worked examples and charts in step 2.2 use the values from the latest fit, $a = 0.064$, $b = 0.054$ and $c = 0.80$.

---

## 3. Drawing many possible national results

*Implemented in `draw_shares` in [national.py](src/ukge/national.py).*

**Goal.** Produce thousands of plausible national results whose spread matches step 2. All the parties' shares must
still add up to 1 in every draw.

Errors between parties are linked. If Labour is 3 points higher than the polls said, those votes came from somewhere.
The covariance (how two parties' errors move together) is

$$
\Sigma = \kappa^2 \left(\mathrm{diag}(\mathbf p) - \mathbf p\ \mathbf p^{\top}\right).
$$

In words, each party's own variance is $\kappa^2 p(1-p)$ (step 2) and the covariance between two parties $p$ and $q$ is
$-\kappa^2 p\ q$. That is negative, so when one party is up the others tend to be down, in proportion to their size.
Each row of $\Sigma$ adds up to zero, which is exactly the condition that the shares still add up to 1.

### Step 3.1. How a draw is made

1. Draw one standard normal number $z_k$ per party.
2. Let $r_k = \sqrt{p_k}$. Remove the part of $\mathbf z$ that points along $\mathbf r$,
   $\ \mathbf z \leftarrow \mathbf z - (\mathbf z \cdot \mathbf r)\ \mathbf r$.
   Because $\sum_k r_k^2 = 1$, this is a projection. It is what makes the shares sum to 1 later.
3. Draw a common scale $t = \sqrt{5/\chi^2_7}$, where $\chi^2_7$ is a chi-squared random number with 7 degrees of
   freedom. Multiplying a normal by this gives a Student-t with 7 degrees of freedom, scaled so its variance is still 1.
   The same $t$ is used for every party in a draw, so a "bad polling year" is bad for everyone at once.
4. Set $x_k = p_k + \kappa\  t\  z_k\  r_k$.
5. Keep every share above a small floor ($\min(0.15\ p_k,\ 0.002)$) and rescale so the shares add up to 1.

Steps 2 and 4 together give exactly the covariance $\Sigma$ above, since
$\mathrm{diag}(\mathbf r)\ (I - \mathbf r \mathbf r^{\top})\ \mathrm{diag}(\mathbf r) = \mathrm{diag}(\mathbf p) - \mathbf p \mathbf p^{\top}$.

The centre of the draws is $m$ from step 2.2, so the 2029 view already includes the drift back towards 2024.

---

## 4. Splitting Great Britain into England, Scotland and Wales

*Implemented in `simulate_nations` in [national.py](src/ukge/national.py).*

**Goal.** The seat model works nation by nation, because Scotland and Wales have their own parties and often move
differently from England.

### Step 4.1. Scotland and Wales

If there are recent Scottish or Welsh polls (hand-entered in `data/manual/polls_nations.csv`), they are averaged with
a 30-day half-life and $\sqrt{N}$ weights, much like step 1. That average replaces the SNP's or Plaid's share in the GB
vector, scaled by the nation's share of GB voters.

Each nation then gets its own draws around its own centre, with the same drift towards its previous result,

$$
\text{centre}_n = a_n + \lambda\ (y_{\text{prev},n} - a_n),
\qquad
\kappa_n^2 = 0.05^2 + (0.6\ b)^2 L,
$$

where $a_n$ is the nation's poll average. 0.05 is roughly how far single-nation poll averages missed from 2015 to 2024.

If a nation has no polls, its centre is its previous result plus 85% of the GB swing (for parties that got more than
0.5% there), with the SNP or Plaid held at their previous share and the error made 1.5 times wider.

### Step 4.2. Keep the nations in step with Great Britain

A GB-wide polling miss should show up in every nation. For each draw $d$ and party $k$, the ratio between the GB draw
and the GB centre is

$$
\rho_{dk} = \frac{G_{dk}}{\text{gb}_k},
$$

kept between 0.3 and 3. Each Scottish and Welsh draw is multiplied by $\rho$ (except the SNP and Plaid, whose errors come
from their own nation's polls), the other nation's nationalist party is set to zero, and the shares are rescaled to sum
to 1.

### Step 4.3. England is what is left

With $w_n$ the share of GB votes cast in each nation (from 2024),

$$
\text{England}_{d} = \frac{G_d - w_{\text{Sco}}\ \text{Scotland}_d - w_{\text{Wal}}\ \text{Wales}_d}{w_{\text{Eng}}}.
$$

The SNP and Plaid are set to zero in England, each share is kept above 0.2%, and the vector is rescaled. The GB draw is
then rebuilt from the three nations so that everything is consistent.

---

## 5. The constituency model

*Implemented in [hier.py](src/ukge/hier.py) and `training_blocks` in [simulate.py](src/ukge/simulate.py).*

**Goal.** Given a nation's swing, predict how each seat departs from it. There is one model per party. Each is trained on
pairs of consecutive elections fought on the same boundaries (or with notional results recalculated onto new ones),
from February 1974 onwards.

### Step 5.1. The starting point is uniform swing

The simplest forecast is uniform national swing, where every seat moves by the nation's swing.

$$
y_1 = y_0 + \delta,
\qquad
\delta = (\text{nation share next time}) - \bar y.
$$

Everything in the model is a correction to this.

### Step 5.2. Put big and small parties on one scale

A 3-point miss is huge for a party on 5% and modest for one on 45%. So every departure is divided by

$$
s = \sqrt{m(1-m)},
\qquad
m = \min(\max(y_0 + \delta,\ 0.015),\ 0.90),
$$

the same binomial shape as step 2. The thing the model predicts is the **scaled departure from uniform swing**

$$
z = \frac{y_1 - y_0 - \delta}{s}.
$$

In training, $z$ is clipped to $\pm 1.2$ so that a handful of extraordinary results (a celebrity independent, a seat
not contested) cannot dominate.

It also helps to know how strong the party was locally, on the same scale,

$$
c = \frac{y_0 - \bar y}{s}.
$$

$c$ is positive where the party is stronger than its nation average and negative where it is weaker.

### Step 5.3. The predictors

For party $p$ in seat $i$ at training election $e$, the model is

$$
z_{i} =
\underbrace{\beta_1\ \text{fall}_i + \beta_2\ \text{rise}_i}_{\text{proportional swing}}
+ \underbrace{\beta_3\ \text{held}_i + \beta_4\ \text{second}_i}_{\text{incumbency}}
+ \underbrace{\beta_5\ \frac{\text{bye}_i}{s_i}}_{\text{by-election}}
+ \underbrace{\sum_{k=1}^{11} (B_k + b_{e,k})\ x_{ik}}_{\text{demographics}}
+ \underbrace{r_{e,\ \text{region}(i)}}_{\text{region}}
+ \underbrace{g_e\ c_i}_{\text{polarisation}}
+ \varepsilon_i .
$$

Each term in turn.

**Proportional swing (fall, rise).** Under *proportional* swing a party that loses a quarter of its national vote loses
a quarter of its vote everywhere, so it falls further where it was strong. The extra change compared with uniform swing
is $(\delta/\bar y)(y_0 - \bar y)$. Dividing by $s$ gives $(\delta/\bar y)\ c$. So the predictor is

$$
\text{fall} = \max\left(\frac{\min(\delta, 0)}{\bar y},\ -1\right) c,
\qquad
\text{rise} = \min\left(\frac{\max(\delta, 0)}{\bar y},\ 1\right) c.
$$

A coefficient of 1 means fully proportional swing, and 0 means fully uniform. Falls and rises get separate coefficients
because history shows that losses are more proportional than gains. The priors reflect that, with means of 0.6 for falls
and 0.2 for rises.

**Incumbency.** `held` is 1 if the party held the seat (after any by-election) and 0 otherwise. `second` is 1 if it
came second last time. These pick up the personal vote and tactical squeeze.

**By-election.** If a by-election has been held since the last general election, `bye` is how far the party's
by-election share was from what uniform swing (using the polls at the time) would have predicted, capped at ±40 points.
Its coefficient's prior mean is 0.25, meaning about a quarter of a by-election surprise is expected to carry over.

**Demographics.** There are eleven census and referendum variables. They are the share with a degree, aged 65 and over, aged 20 to 29,
home owners, social renters, routine occupations, students, Muslim, White British, log population density, and the
estimated 2016 Leave vote. Each is standardised **within its nation** (mean 0, standard deviation 1), so a coefficient
describes the difference between seats in the same nation. A coefficient of 0.02 means a seat one standard deviation
above its nation's average departs by $0.02\ s$ from uniform swing.

Each demographic has two parts.

* $B_k$ is the long-run slope, shared by all elections.
* $b_{e,k}$ is the extra slope in election $e$. In 2017, for example, seats with many graduates swung to Labour far more
  than usual. These differ by election, and the model learns how much they typically differ.

**Region.** $r_{e,\text{region}}$ lets a whole region (London, Scotland, the North East and so on) move together in
election $e$.

**Polarisation.** $g_e\ c_i$ lets a party gain more (or less) where it was already strong, by an amount that changes
from election to election.

**Leftover noise.** $\varepsilon_i \sim N(0, \sigma^2)$ is what none of the above explains.

### Step 5.4. Why "hierarchical"

The election-specific terms ($b_{e,k}$, $r_{e,\cdot}$ and $g_e$) are not fixed numbers. They are treated as draws from a
common distribution whose spread is itself learned.

$$
b_{e,k} \sim N(0, \tau_b^2),
\qquad
r_{e,\text{reg}} \sim N(0, \tau_r^2),
\qquad
g_e \sim N(0, \tau_g^2),
\qquad
B_k \sim N(0, \tau_B^2).
$$

This is called **partial pooling**. Each election gets its own effects, but they are pulled towards zero by an amount
the data decide. If regions moved very differently in every past election, $\tau_r$ comes out large. If they rarely did,
it comes out small.

The reason this matters comes at forecast time (step 7). The next election will have its own regional and demographic
surprises, which nobody can know in advance. The model draws fresh values of them from $N(0, \tau^2)$ in each simulation.
In one simulation London might swing an extra 2 points to one party, in another graduates might move as a block. Because
those draws hit every similar seat at once, **similar seats miss together**, just as they do in real elections. Without
this, errors in 650 seats would cancel out and the seat ranges would be far too narrow.

### Step 5.5. The priors

| Parameter | Prior |
|---|---|
| $\beta_1$ (fall) | $N(0.6,\ 0.3^2)$ |
| $\beta_2$ (rise) | $N(0.2,\ 0.3^2)$ |
| $\beta_3$ (held), $\beta_4$ (second) | $N(0,\ 0.06^2)$ each |
| $\beta_5$ (by-election) | $N(0.25,\ 0.25^2)$ |
| $\tau_B^2$, $\tau_b^2$ | Inverse-gamma with shape 3 and scale $3 \times 0.02^2$ |
| $\tau_r^2$ | Inverse-gamma with shape 3 and scale $3 \times 0.04^2$ |
| $\tau_g^2$ | Inverse-gamma with shape 3 and scale $3 \times 0.10^2$ |
| $\sigma^2$ | Inverse-gamma with shape 10 and scale $10 \times 0.075^2$ |

An inverse-gamma prior with shape $\alpha$ and scale $\alpha s_0^2$ says "the variance is probably near $s_0^2$, with
confidence worth about $2\alpha$ observations". It is used because it makes the Gibbs updates in step 6 exact.

---

## 6. Fitting the constituency model by Gibbs sampling

*Implemented in `PartyModel.fit` in [hier.py](src/ukge/hier.py).*

**Goal.** Find not one best set of coefficients but a sample of plausible ones (the posterior distribution), so that
uncertainty about the coefficients carries through to the forecast.

### Step 6.1. Stack everything into one regression

Put every coefficient into one long vector $\boldsymbol\beta$ (5 fixed terms, 11 long-run slopes, and for each training
election 11 extra slopes, 11 regions and one polarisation term). Build a matching design matrix $X$ with one row per
seat-election and one column per coefficient. The model is then

$$
\mathbf z = X\boldsymbol\beta + \boldsymbol\varepsilon,
\qquad
\boldsymbol\varepsilon \sim N(0, \sigma^2 I),
\qquad
\beta_j \sim N(\mu_j,\ v_j),
$$

where each coefficient's prior variance $v_j$ is either fixed (the five $\beta$ terms) or is the $\tau^2$ of its group.

### Step 6.2. Repeat three updates

Gibbs sampling updates one block of unknowns at a time, each drawn given the current values of the others. Each update
has an exact formula.

**Update the coefficients.** Given $\sigma^2$ and the $\tau^2$, the coefficients are normal,

$$
\boldsymbol\beta \mid \cdot \ \sim\  N\left(A^{-1}\Big(\frac{X^{\top}\mathbf z}{\sigma^2} + \Lambda_0 \boldsymbol\mu\Big),\ A^{-1}\right),
\qquad
A = \frac{X^{\top}X}{\sigma^2} + \Lambda_0,
$$

where $\Lambda_0$ is a diagonal matrix of prior precisions $1/v_j$. In words, this is a weighted average of what the
data say ($X^\top X$, $X^\top \mathbf z$) and what the prior says ($\Lambda_0$, $\boldsymbol\mu$), each weighted by
how precise it is. In the code $A$ is factorised as $A = LL^\top$ (a Cholesky decomposition) both to solve for the mean
and to draw the random part, $\boldsymbol\beta = \text{mean} + (L^\top)^{-1}\mathbf u$ with $\mathbf u$ standard normal.

**Update the noise.** With $\text{RSS} = \lVert \mathbf z - X\boldsymbol\beta \rVert^2$ the residual sum of squares
over $n$ observations,

$$
\sigma^2 \mid \cdot \ \sim\  \text{Inverse-gamma}\left(10 + \tfrac{n}{2},\ \ 10 \times 0.075^2 + \tfrac{1}{2}\text{RSS}\right).
$$

**Update each group's spread.** For a group $G$ (long-run slopes, election slopes, regions or polarisation) with
$m$ coefficients currently equal to $\mathbf v$,

$$
\tau_G^2 \mid \cdot \ \sim\  \text{Inverse-gamma}\left(3 + \tfrac{m}{2},\ \ 3 s_0^2 + \tfrac12 \mathbf v^\top \mathbf v\right).
$$

Demographic columns that are all zero (the census data do not reach back before 2005) are left out of this count,
because a coefficient with no data would just echo its prior and drag $\tau$ down.

### Step 6.3. Keep the samples

The three updates are repeated 1500 times. The first 400 are thrown away (burn-in) while the sampler settles. The
remaining 1100 are kept as the posterior sample.

### Step 6.4. Keep the leftovers for fat tails

After fitting, the residuals $\mathbf z - X\bar{\boldsymbol\beta}$ (using the posterior mean) are standardised to have
standard deviation 1 and stored. When simulating, the noise term is drawn by picking from these real leftovers at
random, rather than from a normal curve. Real seats have more shock results than a normal curve allows, and this keeps
them.

---

## 7. Simulating a new election seat by seat

*Implemented in `PartyModel.new_election` in [hier.py](src/ukge/hier.py) and `simulate` in [simulate.py](src/ukge/simulate.py).*

These steps run for each of the $D$ simulations, and for each party separately.

1. **Take one national result.** Use draw $d$ of the nation's shares from step 4. The swing in each seat is
   $\delta_d = \text{nation share}_d - \bar y$.
2. **Take one set of coefficients.** Pick one of the 1100 posterior samples at random.
3. **Invent this election's surprises.** Draw fresh election-specific effects from that sample's spreads,
   $$
   \text{slope}_k = B_k + \tau_b\ u_k,
   \qquad
   r_{\text{reg}} = \tau_r\ u_{\text{reg}},
   \qquad
   g = \tau_g\ u,
   $$
   where each $u$ is a new standard normal number.
4. **Compute the structured part** $\mu_i$ for every seat using the formula of step 5.3, with $\delta_d$ in place of
   the real swing.
5. **Add noise.** $\mu_i \leftarrow \mu_i + \sigma\ \varepsilon_i$, with $\varepsilon_i$ resampled from the stored
   leftovers.
6. **Convert back to a share.**
   $$
   y_{1,i} = \max\big(y_{0,i} + \delta_d + s_i\ \mu_i,\ 0.002\big)
   $$
   (0.004 for "others"). A party that is not standing in a seat gets 0. The SNP only stands in Scotland and Plaid
   only in Wales.

The previous result $y_0$ is the 2024 result for the live forecast. For seats that changed boundaries, it is always the
notional result recalculated onto the current boundaries, never the old seat with the same name.

**Missing baselines.** In 2019 the Brexit Party stood down in every Conservative-held seat. Its "would have got" share
there is estimated by a ridge regression on demographics and the Conservative and Labour shares, fitted on the seats
where it did stand (`features._impute`). The same is done for the Liberal Democrats and Greens where they did not stand.

---

## 8. Making the seats add up to the national result

*Implemented in `_rake` in [simulate.py](src/ukge/simulate.py).*

After step 7, each party's seat shares are close to the nation's target, but not exact, and a seat's shares do not
quite sum to 1. **Raking** fixes both by alternating two adjustments four times.

1. **Each seat sums to 1.** Divide every share in a seat by the seat's total.
2. **Each nation matches its target.** For nation $n$, party $p$ and draw $d$, compute the vote-weighted average share
   across its seats,
   $$
   \text{current}_{dp} = \sum_{i \in n} \frac{V_i}{\sum_{i' \in n} V_{i'}}\  y_{1,dip},
   $$
   where $V_i$ is the number of valid votes cast in seat $i$ in 2024. Multiply the party's share in every seat of that
   nation by $\text{target}_{dp} / \text{current}_{dp}$, kept between 0.2 and 5.

A final pass makes each seat sum to 1. The Speaker's seat is left out of the nation totals.

Raking changes shares by a common factor within each nation, so it keeps the seat-to-seat pattern from step 7 and only
corrects the level.

---

## 9. Deciding who wins each seat

*Implemented in end of `simulate` in [simulate.py](src/ukge/simulate.py).*

In each simulation, the winner is the party with the highest share, with two adjustments.

* **"Others" is not one candidate.** The "Oth" share may be split between several independents and small parties. Its
  share is multiplied by the fraction of the 2024 "other" vote won by the strongest single other candidate in that seat,
  kept between 0.35 and 1, before comparing.
* **The Speaker** holds Chorley in every simulation. This is a **judgement** based on the convention that the main
  parties do not stand against the Speaker.

---

## 10. Restore Britain and Great Yarmouth

*Implemented in `_without_restore` and `add_restore` in [forecast.py](src/ukge/forecast.py).*

Restore Britain had no candidates in 2024, so the seat model has no starting point for it. It is added afterwards.

**Before the model runs**, its poll share $\text{rb}$ is taken out, and the other parties are scaled up by
$1/(1 - \text{rb})$ so the model sees a normal party system.

**After the model runs**, each draw goes through four steps.

1. **National share.** $\text{nat}_d = \text{rb} \times (1 + 0.3\ u_d)$, at least 0.5%. The 30% spread reflects how
   uncertain a new party's polling is.
2. **Where its vote is.** Its local strength is assumed to look like Reform UK's, a bit flattened, with some random
   variation,
   $$
   g_{di} = \max(\text{Ref}_{di},\ 0.02)^{0.7} \times e^{0.3\ u_{di}}.
   $$
   The power 0.7 (below 1) makes the pattern less extreme than Reform's.
3. **Scale to the national share.** $x_{di} = \text{nat}_d \cdot g_{di} \big/ \sum_{i'} \frac{V_{i'}}{\sum V} g_{di'}$,
   capped at 35%.
4. **Take it from everyone.** Every other party's share in the seat is multiplied by $(1 - x_{di})$.

**Great Yarmouth** is a **judgement**, not an estimate (constant `LOWE`). Its sitting MP leads Restore Britain, and his
local party won every county division there in May 2026 with over 40%. His share is drawn from $N(0.42,\ 0.08^2)$, kept
between 10% and 70%. Reform UK's share there is cut by 45% before the remaining vote is shared out, on the view that most
of his vote comes from Reform's.

---

## 11. Northern Ireland

*Implemented in [ni.py](src/ukge/ni.py).*

GB polls do not cover Northern Ireland and its parties are different, so its 18 seats use a simple persistence model.

$$
x_{dip} = v_{ip} + \text{scale} \times \sqrt{\frac{\min(\max(v_{ip}, 0.02), 0.6)}{0.3}} \times \left(0.045\ u_{dp} + 0.055 \times 0.77\ t_{dip}\right)
$$

Term by term.

* $v_{ip}$ is party $p$'s 2024 share in seat $i$.
* The square root factor makes small parties move less than big ones.
* $0.045\ u_{dp}$ is a party-wide shift, the same in every seat in that draw ($u$ standard normal).
* $0.055 \times 0.77\ t_{dip}$ is a seat-specific shift, with $t$ a Student-t with 5 degrees of freedom. The 0.77 scales a
  $t_5$ to roughly unit standard deviation.
* $\text{scale}$ is 0.6 for "if the vote were now" and 1 for the 2029 view.

The sizes 0.045 and 0.055 come from how much shares moved between general elections from 2010 to 2024. Parties that did
not stand in a seat in 2024 are assumed not to stand again (pacts and stand-asides repeat). The "NI other" group's share
is halved when deciding the winner, unless it won the seat last time, for the same reason as in step 9.

---

## 12. From simulations to the numbers you see

*Implemented in `summarise` and `_row` in [forecast.py](src/ukge/forecast.py).*

After $D$ simulations, each party has $D$ seat totals. They are summarised as follows.

| Output | Formula |
|---|---|
| Middle seats | The median of the $D$ totals |
| 90% range | The 5th and 95th percentiles of the totals |
| Chance of a majority | Share of simulations where the party has at least 326 seats |
| Chance of a hung parliament | $1 -$ (sum of the Labour, Conservative and Reform UK majority chances) |
| Chance a seat is won by a party | Share of simulations in which it wins that seat |
| Favourite in a seat | The party with the highest chance there |
| Expected vote share in a seat | The mean of its $D$ simulated shares, with the 5th and 95th percentiles as the range |
| Rating | Safe ($\ge$ 95%), Likely ($\ge$ 80%), Lean ($\ge$ 60%) or Toss-up, from the favourite's chance |

**Middle seats are not the same as counting favourites.** If Labour is a 60% favourite in 100 seats, counting
favourites gives Labour all 100, but in a typical simulation Labour wins about 60 of them. The headline "middle" figure
is the median of the simulated totals. The dashboards say which one they are showing and never mix the two.

**The "now" view** sets the lead time to one day. It answers "what if the election were held on the date of the latest
poll", so there is no drift back towards 2024 and the national error is near its minimum.

**The 2029 view** sets the lead time to the days between the latest poll and the assumed election date (3 May 2029, a
**judgement** set by `ASSUMED_ELECTION` in [config.py](src/ukge/config.py)).

---

## 13. How the backtest scores the model

*Implemented in `score` in [backtest.py](src/ukge/backtest.py).*

Each of nine past elections (1987 to 2024) is forecast using only earlier election results and polls published before
polling day. The forecasts are then scored in five ways.

**Seats called right.** The share of seats where the favourite won.

**Vote error.** The mean absolute difference between forecast and actual shares, in points, over parties that stood.

**Brier score.** For each seat, with $\pi_p$ the forecast chance of party $p$ and $o_p$ equal to 1 for the actual winner
and 0 otherwise,

$$
\text{Brier}_i = \sum_p (\pi_p - o_p)^2 ,
$$

averaged over seats. 0 is perfect and 2 is the worst possible. It rewards being confident when right and cautious when
unsure. A forecast that says 51% in every seat it calls right scores worse than one that says 95% in safe seats and 55%
in marginals.

**Coverage.** The share of party seat totals that fell inside the 90% range. If the ranges are honest this should be
about 90%. It is 82%, so the ranges are somewhat too narrow, mostly for smaller parties.

**Calibration.** Seat probabilities are grouped into bins (for example all the 70% calls) and compared with how often
those seats were actually won. A well-calibrated model lies on the diagonal of the calibration chart.

**Benchmarks.** The same scores are worked out for uniform swing (given the same simulated polling error, so its
probabilities are a fair comparison) and for gradient-boosted trees (a single answer per seat). Each method is also run
with the true national shares, which separates how good the constituency model is from how good the polls were.

---

## 14. Constants at a glance

| Constant | Value | Where | What it does |
|---|---|---|---|
| Poll half-life | 7 days | `average_at` | How fast old polls fade |
| Poll window | 45 days, doubled if needed | `average_at` | Which polls count |
| Sample size limits | 300 to 3000 | `average_at` | Caps the advantage of huge polls |
| Student-t degrees of freedom | 7 | `DF` in national.py | Fat tails in national error |
| Nation error floor | 0.05 | `NATION_KAPPA` | Single-nation poll error |
| Prior means for fall, rise, held, second, bye | 0.6, 0.2, 0, 0, 0.25 | `PRIOR_MEAN` in hier.py | |
| Prior standard deviations for the same | 0.3, 0.3, 0.06, 0.06, 0.25 | `PRIOR_SD` | |
| Group spread priors $s_0$ | 0.02, 0.02, 0.04, 0.10 | `SCALES` | Long-run slopes, election slopes, regions, polarisation |
| Noise prior | 0.075 | `SIGMA0` | Typical leftover in scaled units |
| Gibbs iterations, burn-in | 1500, 400 | `PartyModel` | |
| Raking rounds | 4 | `_rake` | |
| Northern Ireland party and seat spreads | 0.045, 0.055 | `PARTY_SD`, `SEAT_SD` | |
| Great Yarmouth (judgement) | mean 0.42, sd 0.08 | `LOWE` | |
| Assumed election date (judgement) | 3 May 2029 | `ASSUMED_ELECTION` | |

Several prior scales and the nation-level error floor were set with sight of recent elections, so the backtest is not
perfectly clean. The README lists this under known impurities.
