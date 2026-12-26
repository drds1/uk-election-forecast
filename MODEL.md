# How the model works, step by step

This guide walks through every equation in the forecast, in the order the code runs them. Each step says what goes in,
what comes out, why it is done that way and which function does it. Every symbol is defined where it is first used, and
most steps end with a worked example using real numbers from the latest run. You need school algebra and a rough idea
of what a normal distribution is. Anything beyond that is explained as it comes up.

The short version is in the [README](README.md#how-the-model-works). This is the long version. The basic statistics behind
it, such as variance and where $\sqrt{m(1-m)}$ comes from, are in [STATS.md](STATS.md).

## The whole pipeline at a glance

```mermaid
flowchart TD
    polls["Opinion polls"] --> s1["1. Poll average"]
    hist["Elections since 1951"] --> s2["2. Error model"]
    s1 --> s3["3. Draw 4,000 possible national results"]
    s2 --> s3
    s3 --> s4["4. Split each draw into England, Scotland and Wales"]
    past["Past seat results, census, by-elections"] --> s5["5 and 6. Constituency model, fitted by Gibbs sampling"]
    s4 --> s7["7. Simulate every seat in every draw"]
    s5 --> s7
    s7 --> s8["8. Make the seats add up to each nation's result"]
    s8 --> s9["9 and 10. Add Restore Britain, then pick each seat's winner"]
    ni["11. Northern Ireland, simulated separately"] --> s12
    s9 --> s12["12. Seat totals, chances and ranges"]
    s12 --> s13["13. Backtest scores, for past elections"]
```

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

### Indices and common symbols

| Symbol | Meaning |
|---|---|
| $p$ | A party. The Great Britain parties are Con, Lab, LD, Ref, Grn, SNP, PC and Oth (everyone else). |
| $i$ | A constituency (seat). |
| $e$ | A past election used for training. |
| $n$ | A nation of Great Britain (England, Scotland or Wales). |
| $d$ | One simulated election, called a "draw". The live forecast runs $D = 4000$ of them. |
| $L$ | Lead time, the number of **years** between the polls and polling day. |
| $y_{0}$, $y_{1}$ | A party's vote share in a seat at the previous and the next election. |
| $\bar y$ | A party's average share across a nation at the previous election, weighted by votes cast. |
| $\delta$ | The swing, the change in a party's nation-wide share from the previous election to the next. |
| $u$ | A fresh random number from a standard normal distribution (mean 0, standard deviation 1). Every $u$ is drawn independently unless the text says otherwise. |
| $V_i$ | The number of valid votes cast in seat $i$ at the previous election, used to weight seats by size. |

### Greek letters used

| Letter | Name | Used for |
|---|---|---|
| $\lambda$ | lambda | Drift back towards the last result (section 2) |
| $\kappa$ | kappa | Size of the national polling error (sections 2 to 4) |
| $\rho$ | rho | Ratio linking nations to Great Britain (section 4) |
| $\delta$ | delta | Swing (sections 5 and 7) |
| $\beta$ | beta | Regression coefficients (sections 5 to 7) |
| $\tau$ | tau | Spread of election-specific effects (sections 5 to 7) |
| $\sigma$ | sigma | Spread of leftover seat noise (sections 5 to 7) |
| $\varepsilon$ | epsilon | One seat's leftover noise (sections 5 to 7) |
| $\mu$ | mu | A mean, or the structured part of a seat's departure (sections 5 to 7) |
| $\Sigma$ | capital sigma | A covariance matrix (section 3). As $\sum$ it means "add up". |
| $\ell$ | ell | A seat's local strength for a party (section 5) |

### Conventions

**Shares are fractions inside the model.** 0.30 means 30%. The CSV files, JSON files and dashboards show them as
percentages (0 to 100). "Points" always means percentage points, so a change from 30% to 33% is 3 points.

**A vector** is just a list of numbers, here usually one per party. $\mathbf p = (p_{\text{Con}}, p_{\text{Lab}}, \dots)$
is a list of vote shares that adds up to 1.

**Normal draws.** Writing $x \sim N(\mu, \sigma^2)$ means that $x$ is drawn at random from a normal (bell-shaped)
distribution with mean $\mu$ and standard deviation $\sigma$. About 68% of draws land within $\sigma$ of $\mu$, and about 95% within $2\sigma$.
Equivalently, $x = \mu + \sigma u$.

**Variance and standard deviation.** The variance is the square of the standard deviation. Variances of independent
errors add up, which is why several formulas below add squared terms and then take a square root.

---

## 1. The poll average

*Implemented in `average_at` in [national.py](src/ukge/national.py).*

**Goal.** Turn hundreds of individual polls into one best estimate of each party's current national share.

**In.** Every published GB poll with its end date, sample size, pollster and party shares.
**Out.** One share per party, $\hat p$, as a fraction. This is $q$ in section 2.

### Step 1.1. Choose which polls count

Start with polls whose fieldwork ended in the 45 days before the date of interest. If fewer than three polls fall in
that window, double it (to 90, 180 and then 360 days). This matters for older elections, when polls were rarer.

### Step 1.2. Give each poll a weight

Each poll $j$ gets a weight built from three parts.

**Part 1. Recency.** A newer poll says more about opinion today, so a poll loses half its weight every $h$ days.

$$
\text{recency}_j = 0.5^{\ \text{age}_j / h'}
\qquad\text{with}\qquad
h' = h \times \frac{\text{window actually used}}{45}
$$

| Symbol | What it is |
|---|---|
| $\text{age}_j$ | Days between the end of poll $j$'s fieldwork and the date of interest |
| $h$ | The **half-life**, 7 days for the live forecast. After $h$ days a poll counts half as much, after $2h$ a quarter, and so on. |
| $h'$ | The half-life actually used. If the window had to be widened (step 1.1), the half-life is stretched by the same factor, so a sparse period is not dominated by one poll. Normally $h' = h$. |

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-recency-dark.svg">
    <img src="docs/img/model-recency-light.svg" alt="Chart of recency weight against poll age. It halves every 7 days, from 1 to 0.5 at 7 days, 0.25 at 14 and 0.125 at 21." width="720">
  </picture>
</p>

**Part 2. Sample size.** Bigger polls are more precise, but only up to a point, because the error from how a poll is
run (who answers, how questions are worded) does not shrink with sample size.

$$
\text{size}_j = \sqrt{N_j}
$$

$N_j$ is poll $j$'s number of respondents, first held between 300 and 3000. A missing sample size is treated as 1000.
The square root is used because the random error of a poll shrinks like $1/\sqrt{N}$, so a poll of 2000 is worth
$\sqrt{2}$ (about 1.4) times a poll of 1000, not twice as much.

Multiplying the two gives a provisional weight, $w_j = \text{recency}_j \times \text{size}_j$.

**Part 3. Damping prolific pollsters.** A firm that polls every day should not outvote a firm that polls monthly.

$$
w_j \leftarrow \frac{w_j}{\sqrt{W_{f(j)}}}
$$

| Symbol | What it is |
|---|---|
| $f(j)$ | The firm that ran poll $j$ |
| $W_f$ | The total provisional weight of all of firm $f$'s polls in the window |
| $\leftarrow$ | "Replace with". The weight on the left is overwritten by the value on the right. |

A firm's total influence then grows like $\sqrt{W_f}$ rather than $W_f$, so doing four times as much polling only
doubles its say. For example, if firm A has four equally weighted polls and firm B has one, without damping A would
have 4 out of 5 parts of the say. With damping, A's polls are each divided by $\sqrt 4 = 2$ and B's by $\sqrt 1 = 1$,
so A has 2 parts to B's 1.

### Step 1.3. Average

For each party, the average is the weighted mean of the polls that report it.

$$
\hat p = \frac{\sum_j w_j \ v_{j}}{\sum_j w_j}
$$

| Symbol | What it is |
|---|---|
| $v_j$ | That party's share in poll $j$ |
| $\sum_j$ | Add up over every poll $j$ in the window that reports the party |
| $\hat p$ | The poll average for the party. The hat means "an estimate". |

A party is left out if the polls that report it carry less than a quarter of the total weight, so a party that only one
firm prompts for is not given a misleading figure.

### Step 1.4. Fill in parties the polls do not report

*Implemented in `complete`.*

GB-wide polls do not reliably report the SNP, Plaid Cymru or "others". Whatever share is left after the reported
parties is shared out among the unreported ones in proportion to their previous general election result. The whole
vector is then scaled to add up to 1. The SNP and Plaid Cymru are later overwritten from Scottish and Welsh polls
(step 4.1), and Restore Britain is taken out before this step and handled separately (section 10).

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
| $\sqrt{m(1-m)}$ | The **shape**. It depends only on the party's expected share $m$. It is largest for a party on 50% and shrinks towards zero for very small or very large parties. If a party averages 5%, big misses upwards must be rare, or its average would be higher. $\sqrt{m(1-m)}$ is the largest standard deviation a share averaging $m$ can have, and $\kappa$ is the fraction of it the model uses. [STATS.md](STATS.md) derives it and lists the assumptions. |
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
-\sum_{\text{rows}} w \left[ -\log \text{sd} - \frac{8}{2}\log\left(1 + \frac{1}{7}\Big(\frac{y - m}{\text{sd}}\Big)^2\right) \right] +
\text{prior penalties},
$$

which is the weighted Student-t log-likelihood (with constants dropped) turned into something to minimise. The search
uses the Nelder-Mead method.

The worked examples and charts in step 2.2 use the values from the latest fit, $a = 0.064$, $b = 0.054$ and $c = 0.80$.

---

## 3. Drawing many possible national results

*Implemented in `draw_shares` and `simulate_nations` in [national.py](src/ukge/national.py).*

**Goal.** Produce thousands of plausible GB results whose spread matches section 2, with every party's share still
adding up to 1 in every draw.

**In.** The centre $m$ for every party (section 2), stacked into a vector $\mathbf m$, and the error size $\kappa$.
**Out.** $D = 4000$ vectors of GB shares, one per simulated election. Call draw $d$'s vector $\mathbf G_d$.

### Step 3.1. Why the parties' errors are linked

Errors between parties are not independent. If Labour does 3 points better than the polls said, those votes came from
somewhere, so other parties must do worse. The **covariance** says how two parties' errors move together. The model
uses

$$
\Sigma = \kappa^2 \left(\mathrm{diag}(\mathbf m) - \mathbf m \ \mathbf m^{\top}\right).
$$

| Symbol | What it is |
|---|---|
| $\Sigma$ | The covariance matrix, a table with one row and one column per party. Entry $(p, p)$ is party $p$'s variance and entry $(p, q)$ is the covariance between parties $p$ and $q$. |
| $\mathrm{diag}(\mathbf m)$ | A table with the shares $m_p$ down the diagonal and zeros elsewhere |
| $\mathbf m \ \mathbf m^{\top}$ | A table whose entry $(p, q)$ is $m_p \times m_q$ |
| $\kappa$ | The error size from section 2 |

So each party's own variance is $\kappa^2 m_p (1 - m_p)$, exactly the square of the standard deviation in section 2.
The covariance between two parties is $-\kappa^2 m_p m_q$. It is negative, so when one party is up the others tend to be
down, each in proportion to its size. Each row of $\Sigma$ adds up to zero, which is exactly the condition that a draw's
shares still add up to 1.

The **correlation** between two parties, their covariance divided by both standard deviations, works out as
$-\sqrt{m_p m_q / ((1 - m_p)(1 - m_q))}$. For Labour (30%) and the Conservatives (23%), it is about $-0.36$. That is a
mild trade-off, because the votes that move between them are only part of all the votes that move.

### Step 3.2. How one draw is made

1. Draw one standard normal number $u_p$ for each party.
2. Let $r_p = \sqrt{m_p}$. Remove the part of $\mathbf u$ that points along $\mathbf r$,
   $\ \mathbf u \leftarrow \mathbf u - (\mathbf u \cdot \mathbf r)\ \mathbf r$, where $\mathbf u \cdot \mathbf r = \sum_p u_p r_p$.
   Because $\sum_p r_p^2 = \sum_p m_p = 1$, this is a projection. It is what makes the shares sum to 1 at the end.
3. Draw one common scale $t = \sqrt{5 / \chi^2_7}$, where $\chi^2_7$ is a chi-squared random number with 7 degrees of
   freedom. Multiplying a normal number by this gives a Student-t with 7 degrees of freedom whose variance is still 1
   (section 2, part 3). The same $t$ is used for every party in a draw, so a "bad polling year" is bad for everyone at once.
4. Set $G_p = m_p + \kappa\ t\ u_p\ r_p$.
5. Keep every share above a small floor, $\min(0.15\ m_p,\ 0.002)$, and rescale so the shares add up to 1.

Steps 2 and 4 together give exactly the covariance $\Sigma$ above, because
$\mathrm{diag}(\mathbf r)\ (I - \mathbf r \mathbf r^{\top})\ \mathrm{diag}(\mathbf r) = \mathrm{diag}(\mathbf m) - \mathbf m \mathbf m^{\top}$,
where $I$ is the identity matrix (ones on the diagonal, zeros elsewhere).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-draws-dark.svg">
    <img src="docs/img/model-draws-light.svg" alt="Scatter of 1,000 simulated draws of Labour against Conservative share. The cloud slopes slightly downwards, and a few draws lie far from the centre." width="720">
  </picture>
</p>

The chart shows 1,000 draws made by the model's own function for "if the vote were now". The cloud slopes slightly
downwards (the negative correlation), and a few draws lie well away from the rest (the fat tails). Labour's centre is
30% rather than the 28.6% poll figure because Restore Britain is taken out first and everyone else scaled up
(section 10).

---

## 4. Splitting Great Britain into England, Scotland and Wales

*Implemented in `nation_average` and `simulate_nations` in [national.py](src/ukge/national.py).*

**Goal.** The constituency model works nation by nation, because Scotland and Wales have their own parties and often
move differently from England. This step turns each GB draw into three consistent sets of nation shares.

**In.** The GB draws $\mathbf G_d$ (section 3), the GB centre, Scottish and Welsh polls, and the 2024 nation results.
**Out.** For each draw, a share vector for England, Scotland and Wales that adds up exactly to the GB draw.

| Symbol | What it is | Latest values |
|---|---|---|
| $w_n$ | Nation $n$'s share of all GB votes in 2024 | England 0.867, Scotland 0.086, Wales 0.047 |
| $a_n$ | The poll average for Scotland or Wales | From `data/manual/polls_nations.csv` |
| $y_{\text{prev},n}$ | The party's share in nation $n$ in 2024 | Official results |
| $\text{gb}_p$ | The GB centre for party $p$ before drift, from sections 1 and 2 | |

### Step 4.1. Scotland and Wales

Scottish and Welsh polls from the past 200 days are averaged, with a 30-day half-life counted back from the newest of
them and $\sqrt{N}$ weights, much as in section 1. That average replaces the SNP's or Plaid's share in the GB vector,
scaled by the nation's share of GB voters (so the SNP's GB share is $w_{\text{Sco}}$ times its Scottish share).

Each nation then gets its own draws, with the same drift towards its previous result as in section 2.

$$
\text{centre}_n = a_n + \lambda\ (y_{\text{prev},n} - a_n),
\qquad
\kappa_n = \sqrt{0.05^2 + (0.6\ b)^2\ L}
$$

| Symbol | What it is |
|---|---|
| $\lambda$ | The same drift as section 2 |
| $\kappa_n$ | The error size for a single nation's poll average |
| 0.05 | Roughly how far single-nation poll averages missed from 2015 to 2024 on the eve of the poll |
| $0.6\ b$ | Growth with time, set at 0.6 times the GB rate $b$ from section 2 |

If a nation has no polls, its centre is its previous result plus 85% of the GB change since the last election (for
parties that got more than 0.5% there), with the SNP or Plaid held at their previous share and the error made 1.5 times
wider.

### Step 4.2. Keep the nations in step with Great Britain

A GB-wide polling miss should show up in every nation. For each draw $d$ and party $p$, the ratio between the GB draw
and the GB centre is

$$
\rho_{dp} = \frac{G_{dp}}{\text{gb}_p},
$$

kept between 0.3 and 3. If Labour does 10% better than expected across Great Britain in a draw ($\rho = 1.1$), then a
Scottish draw that had Labour on 20% is moved to 22% before rescaling. Each Scottish and Welsh draw is multiplied by
$\rho$ in this way, except the SNP and Plaid, whose errors come from their own nation's polls. The other nation's
nationalist party is set to zero (no SNP in Wales, no Plaid in Scotland), and the shares are rescaled to sum to 1.

### Step 4.3. England is what is left

Great Britain is England, Scotland and Wales added together in proportion to their votes, so England is what is left
once the other two are taken away.

$$
\text{England}_{d} = \frac{\mathbf G_d - w_{\text{Sco}}\ \text{Scotland}_d - w_{\text{Wal}}\ \text{Wales}_d}{w_{\text{Eng}}}
$$

The SNP and Plaid are set to zero in England, each share is kept above 0.2%, and the vector is rescaled. The GB draw is
then rebuilt from the three nations, $\mathbf G_d = \sum_n w_n\ \text{nation}_{n,d}$, so that everything is consistent.

**Worked example.** If a draw has Labour on 30% across Great Britain, 22% in Scotland and 35% in Wales, England gets
$(0.30 - 0.086 \times 0.22 - 0.047 \times 0.35) / 0.867 = (0.30 - 0.019 - 0.016) / 0.867 = 0.305$, or 30.5%.

---

## 5. The constituency model

*Implemented in [hier.py](src/ukge/hier.py) and `training_blocks` in [simulate.py](src/ukge/simulate.py).*

**Goal.** Given a nation's swing, predict how each seat departs from it, and how uncertain that is.

**In.** Pairs of consecutive general elections fought on the same boundaries, from February 1974 to 2024. Where the
boundaries changed, the previous result is a notional one, recalculated onto the new boundaries. For each seat, the
census profile, region, who held it, who came second, and any by-election since.
**Out.** For each party, a set of coefficients describing how seats depart from uniform swing, and how much those
patterns vary from one election to the next.

There is one model per party. Each training row is one seat at one election where the party stood both times. Speaker
seats are left out, the SNP is trained only on Scottish seats and Plaid only on Welsh ones, and "others" only on
elections from 2010.

### Step 5.1. The starting point is uniform swing

The simplest forecast is **uniform national swing**, where every seat in a nation moves by the nation's swing.

$$
y_1 = y_0 + \delta,
\qquad
\delta = P_n - \bar y
$$

| Symbol | What it is |
|---|---|
| $y_0$ | The party's share in the seat at the previous election |
| $y_1$ | Its share in the seat at the next election |
| $\bar y$ | The party's average share across the seat's nation at the previous election, weighting each seat by its votes $V_i$ and leaving out the Speaker's seat |
| $P_n$ | The party's share across the nation at the next election. In training this is the real result. In a forecast it is a draw from section 4. |
| $\delta$ | The **swing**, the change in the party's nation-wide share |

Everything in the constituency model is a correction to uniform swing.

### Step 5.2. Put big and small parties on one scale

A 3-point miss is huge for a party on 5% and modest for one on 45%. So every departure is divided by a scale

$$
s = \sqrt{m(1-m)},
\qquad
m = \min(\max(y_0 + \delta,\ 0.015),\ 0.90).
$$

$m$ is what uniform swing predicts, kept between 1.5% and 90% so that $s$ never gets too close to zero. $s$ is the same
shape as in section 2, largest at 50% and smaller for very small or very large shares.

The thing the model predicts is the **scaled departure from uniform swing**

$$
z = \frac{y_1 - y_0 - \delta}{s}.
$$

If $z = 0$ the seat moved exactly with uniform swing. If $z = 0.1$ and $s = 0.49$, the party did $0.1 \times 0.49 = 0.049$,
about 5 points, better than uniform swing said. In training, $z$ is clipped to $\pm 1.2$ so that a handful of
extraordinary results (a celebrity independent, a seat not contested) cannot dominate.

It also helps to know how strong the party was locally, on the same scale.

$$
\ell = \frac{y_0 - \bar y}{s}
$$

$\ell$ (called `c` in the code) is the party's **local strength**. It is positive where the party did better than its
nation average last time and negative where it did worse.

### Step 5.3. The predictors

For party $p$ in seat $i$ at training election $e$, the model is

$$
z_{i} =
\underbrace{\beta_1\ \text{fall}_i + \beta_2\ \text{rise}_i}_{\text{proportional swing}} +
\underbrace{\beta_3\ \text{held}_i + \beta_4\ \text{second}_i}_{\text{incumbency}} +
\underbrace{\beta_5\ \frac{\text{bye}_i}{s_i}}_{\text{by-election}} +
\underbrace{\sum_{k=1}^{11} (B_k + b_{e,k})\ x_{ik}}_{\text{demographics}} +
\underbrace{r_{e,\ \text{region}(i)}}_{\text{region}} +
\underbrace{g_e\ \ell_i}_{\text{polarisation}} +
\varepsilon_i .
$$

The terms $\beta$, $B$, $b$, $r$ and $g$ are **coefficients**, numbers learned from the data that say how much each
predictor matters. Each term in turn follows.

#### Proportional swing (fall and rise)

Under **proportional swing**, a party that loses a quarter of its national vote loses a quarter of its vote everywhere,
so it falls further where it was strong. Its change in a seat would be $\delta \times y_0 / \bar y$ instead of $\delta$.
The extra change compared with uniform swing is therefore

$$
\delta\ \frac{y_0}{\bar y} - \delta = \frac{\delta}{\bar y}\ (y_0 - \bar y) = \frac{\delta}{\bar y}\ \ell\ s .
$$

Dividing by $s$ (to put it on the $z$ scale) gives $(\delta / \bar y)\ \ell$. So the two predictors are

$$
\text{fall} = \max\left(\frac{\min(\delta, 0)}{\bar y},\ -1\right) \ell,
\qquad
\text{rise} = \min\left(\frac{\max(\delta, 0)}{\bar y},\ 1\right) \ell.
$$

`fall` is zero unless the party's national share went down, and `rise` is zero unless it went up. The fraction
$\delta / \bar y$ is the relative change in the party's vote (a quarter lost is $-0.25$), capped at $\pm 1$.

A coefficient of 1 means fully proportional swing and 0 means fully uniform. Falls and rises get separate coefficients
because history shows that losses are more proportional than gains. The latest fit gives Labour 0.58 for falls and
0.41 for rises.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-swing-dark.svg">
    <img src="docs/img/model-swing-light.svg" alt="Chart of the change in a seat against the party's share there last time, for a national fall of 5 points from 30%. Uniform swing is a flat line at minus 5. Proportional swing runs from 0 to minus 10. The model's line, with a fall coefficient of 0.6, lies between them." width="720">
  </picture>
</p>

The chart shows a party falling 5 points nationally from an average of 30%. Uniform swing takes 5 points from every seat.
Proportional swing takes nothing where the party had nothing and 10 points where it had 60%. With a fall coefficient of
0.6, the model goes 60% of the way from uniform to proportional. All three lines cross at the nation average, where
they agree.

#### Incumbency (held and second)

`held` is 1 if the party held the seat (after any by-election) and 0 otherwise. `second` is 1 if it came second last
time and 0 otherwise. They pick up the personal vote of a sitting MP and the tactical squeeze that helps the
challenger. Because they are added to $z$, their effect in points is the coefficient times $s$. Labour's fitted
$\beta_3 = 0.042$ is worth about 2 points in a seat where $s$ is near 0.49.

#### By-election

If a by-election has been held since the last general election, $\text{bye}$ is how far the party's by-election share
was from what uniform swing would have predicted at the time (using the poll average on the by-election date), capped
at $\pm 40$ points. It is divided by $s$ to put it on the $z$ scale. Its coefficient's prior mean is 0.25, meaning about a
quarter of a by-election surprise is expected to carry over to the general election.

#### Demographics

| Symbol | What it is |
|---|---|
| $x_{ik}$ | Seat $i$'s value of demographic variable $k$, **standardised within its nation** |
| $B_k$ | The **long-run slope** for variable $k$, shared by all elections |
| $b_{e,k}$ | The **extra slope** for variable $k$ in election $e$ alone |

The eleven variables are the share with a degree, aged 65 and over, aged 20 to 29, home owners, social renters, in
routine occupations, students, Muslim, White British, the log of population density, and the estimated 2016 Leave vote.

"Standardised within its nation" means each variable is converted to a **z-score**, how many standard deviations a seat
is from its nation's average, $x = (\text{raw} - \text{nation mean}) / \text{nation standard deviation}$. A seat with
$x = 1$ for degrees has one standard deviation more graduates than a typical seat in its nation. So a slope of 0.02 means
such a seat departs by $0.02\ s$ from uniform swing, about 1 point when $s$ is near 0.5.

Each demographic has two parts because elections differ. In 2017, for example, seats with many graduates swung to
Labour far more than usual. $B_k$ is the typical pattern and $b_{e,k}$ is that election's twist on it. For Labour the
largest long-run slopes are for the Leave vote ($-0.019$) and degrees ($-0.016$), and the election-to-election spread
of the slopes is larger still ($\tau_b = 0.032$, see step 5.4).

#### Region

$r_{e,\text{region}}$ lets every seat in one region move together in election $e$. There are 11 regions: the nine
English regions, Scotland and Wales.

#### Polarisation

$g_e\ \ell_i$ lets a party gain more (if $g_e \gt  0$) or less (if $g_e \lt  0$) where it was already strong, by an amount that
changes from election to election.

#### Leftover noise

$\varepsilon_i \sim N(0, \sigma^2)$ is what none of the above explains, such as local campaigns and candidates.

### Step 5.4. Why "hierarchical"

The election-specific terms ($b_{e,k}$, $r_{e,\cdot}$ and $g_e$) are not fixed numbers. They are treated as draws from a
common distribution whose spread is itself learned.

$$
B_k \sim N(0, \tau_B^2),
\qquad
b_{e,k} \sim N(0, \tau_b^2),
\qquad
r_{e,\text{reg}} \sim N(0, \tau_r^2),
\qquad
g_e \sim N(0, \tau_g^2)
$$

| Symbol | What it is | Labour, latest fit |
|---|---|---|
| $\tau_B$ | Typical size of a long-run demographic slope | |
| $\tau_b$ | How much a demographic slope varies from one election to the next | 0.032 |
| $\tau_r$ | How much regions move differently from one election to the next | 0.038 |
| $\tau_g$ | How much polarisation varies from one election to the next | 0.111 |
| $\sigma$ | Typical size of the leftover seat noise | 0.084 |

This is called **partial pooling**. Each election gets its own effects, but they are pulled towards zero by an amount
the data decide. If regions moved very differently in every past election, $\tau_r$ comes out large. If they rarely did,
it comes out small.

The reason this matters comes at forecast time (section 7). The next election will have its own regional and
demographic surprises, which nobody can know in advance. The model draws fresh values for them from $N(0, \tau^2)$ in
each simulation. In one simulation London might swing an extra 2 points to one party, in another graduates might move
as a block. Because those draws hit every similar seat at once, **similar seats miss together**, just as they do in
real elections. Without this, errors in 650 seats would cancel out and the seat ranges would be far too narrow.

### Step 5.5. The priors

A **prior** is what the model assumes about a coefficient before seeing the data. With plenty of data the prior
matters little. With little data it keeps estimates sensible.

| Parameter | Prior | In words |
|---|---|---|
| $\beta_1$ (fall) | $N(0.6,\ 0.3^2)$ | Losses are probably fairly proportional |
| $\beta_2$ (rise) | $N(0.2,\ 0.3^2)$ | Gains are probably closer to uniform |
| $\beta_3$ (held), $\beta_4$ (second) | $N(0,\ 0.06^2)$ each | Small effects either way |
| $\beta_5$ (by-election) | $N(0.25,\ 0.25^2)$ | About a quarter of a by-election surprise carries over |
| $\tau_B^2$, $\tau_b^2$ | Inverse-gamma, shape 3, scale $3 \times 0.02^2$ | Slopes are probably around 0.02 |
| $\tau_r^2$ | Inverse-gamma, shape 3, scale $3 \times 0.04^2$ | Regional effects are probably around 0.04 |
| $\tau_g^2$ | Inverse-gamma, shape 3, scale $3 \times 0.10^2$ | Polarisation effects are probably around 0.10 |
| $\sigma^2$ | Inverse-gamma, shape 10, scale $10 \times 0.075^2$ | Seat noise is probably around 0.075 |

An **inverse-gamma** prior with shape $\alpha$ and scale $\alpha s_0^2$ says "the variance is probably near $s_0^2$, with
confidence worth about $2\alpha$ observations". It is used because it makes the updates in section 6 exact.

---

## 6. Fitting the constituency model by Gibbs sampling

*Implemented in `PartyModel.fit` in [hier.py](src/ukge/hier.py).*

**Goal.** Find not one best set of coefficients but a large sample of plausible ones, called the **posterior
distribution**, so that uncertainty about the coefficients carries through to the forecast.

**In.** The training rows from section 5 for one party.
**Out.** 1,100 samples of the coefficients $\boldsymbol\beta$, the spreads $\tau$ and the noise $\sigma$.

### Step 6.1. Stack everything into one regression

Put every coefficient into one long vector $\boldsymbol\beta$. It holds the 5 fixed terms, the 11 long-run slopes, and
for each training election 11 extra slopes, 11 regions and one polarisation term. With 11 training elections that is
$5 + 11 + 11 \times 23 = 269$ numbers. Build a matching **design matrix** $X$ with one row per seat-election and one
column per coefficient. Each row holds that seat's predictors, with zeros in the columns of other elections. The model
of step 5.3 is then

$$
\mathbf z = X\boldsymbol\beta + \boldsymbol\varepsilon,
\qquad
\boldsymbol\varepsilon \sim N(0, \sigma^2 I),
\qquad
\beta_j \sim N(\mu_j,\ v_j).
$$

| Symbol | What it is |
|---|---|
| $\mathbf z$ | Every training row's scaled departure $z$, stacked into one long vector |
| $X\boldsymbol\beta$ | Each row's predictors multiplied by the coefficients and added up |
| $\mu_j$, $v_j$ | Coefficient $j$'s prior mean and prior variance. $v_j$ is fixed for the five $\beta$ terms and is the $\tau^2$ of its group otherwise. |

### Step 6.2. Repeat three updates

```mermaid
flowchart LR
    start["Start with rough values"] --> b["Draw the coefficients given the spreads and noise"]
    b --> s["Draw the noise variance given the coefficients"]
    s --> t["Draw each group's spread given the coefficients"]
    t -->|"repeat 1,500 times"| b
    t --> keep["Keep the last 1,100 rounds as the posterior sample"]
```

Gibbs sampling updates one block of unknowns at a time, each drawn at random given the current values of the others.
After enough rounds the draws behave like a sample from the full posterior. Each update here has an exact formula.

**Update the coefficients.** Given $\sigma^2$ and the $\tau^2$, the coefficients are normal,

$$
\boldsymbol\beta \mid \cdot \ \sim\  N\left(A^{-1}\Big(\frac{X^{\top}\mathbf z}{\sigma^2} + \Lambda_0 \boldsymbol\mu\Big),\ A^{-1}\right),
\qquad
A = \frac{X^{\top}X}{\sigma^2} + \Lambda_0 .
$$

| Symbol | What it is |
|---|---|
| $\mid \cdot$ | "Given everything else", read as "given the current values of all the other unknowns" |
| $\Lambda_0$ | A diagonal matrix of prior **precisions** $1/v_j$. Precision is one over variance, so a confident prior has a large precision. |
| $X^{\top}X$, $X^{\top}\mathbf z$ | What the data say, summed over all training rows |
| $A$ | The total precision, data plus prior |
| $A^{-1}$ | The inverse of $A$. It is the posterior covariance of the coefficients. |

In words, the mean is a weighted average of what the data say and what the prior says, each weighted by how precise it
is. In the code $A$ is factorised as $A = LL^\top$ (a **Cholesky decomposition**, a fast and stable way to work with
such matrices), both to solve for the mean and to draw the random part,
$\boldsymbol\beta = \text{mean} + (L^\top)^{-1}\mathbf u$ with $\mathbf u$ a vector of standard normals.

**Update the noise.** With $\text{RSS} = \lVert \mathbf z - X\boldsymbol\beta \rVert^2$, the **residual sum of
squares** (each row's leftover, squared and added up) over $n$ rows,

$$
\sigma^2 \mid \cdot \ \sim\  \text{Inverse-gamma}\left(10 + \tfrac{n}{2},\ \ 10 \times 0.075^2 + \tfrac{1}{2}\text{RSS}\right).
$$

The prior's 10 and $10 \times 0.075^2$ are simply added to what the data contribute. With thousands of rows the data
dominate.

**Update each group's spread.** For a group $G$ (long-run slopes, election slopes, regions or polarisation) with
$m$ coefficients currently equal to $\mathbf v$,

$$
\tau_G^2 \mid \cdot \ \sim\  \text{Inverse-gamma}\left(3 + \tfrac{m}{2},\ \ 3 s_0^2 + \tfrac12 \mathbf v^\top \mathbf v\right),
$$

where $\mathbf v^\top \mathbf v$ is the sum of the squared coefficients in the group and $s_0$ is its prior scale from
step 5.5. If the coefficients are large, the spread is drawn large, and vice versa. Demographic columns that are all
zero (the census data do not reach back before 2005) are left out of this count, because a coefficient with no data
would just echo its prior and drag $\tau$ down.

### Step 6.3. Keep the samples

The three updates are repeated 1,500 times. The first 400 rounds are thrown away (the **burn-in**) while the sampler
moves away from its rough starting values. The remaining 1,100 rounds are kept as the posterior sample.

### Step 6.4. Keep the leftovers for fat tails

After fitting, the residuals $\mathbf z - X\bar{\boldsymbol\beta}$ (using the posterior mean $\bar{\boldsymbol\beta}$)
are standardised to have standard deviation 1 and stored. When simulating, the noise term is drawn by picking from
these real leftovers at random, rather than from a normal curve. Real seats have more shock results than a normal curve
allows, and this keeps them.

---

## 7. Simulating a new election seat by seat

*Implemented in `PartyModel.new_election` in [hier.py](src/ukge/hier.py) and `simulate` in [simulate.py](src/ukge/simulate.py).*

**Goal.** Turn each national draw into a full set of 632 Great Britain seat results.

**In.** The nation draws (section 4), the fitted models (section 6), and each seat's 2024 result and profile.
**Out.** For every draw $d$, seat $i$ and party $p$, a share $y_{1,dip}$.

```mermaid
flowchart TD
    nat["Nation shares for draw d, from section 4"] --> sw["Swing in each seat, delta = nation share minus y-bar"]
    post["One posterior sample, from section 6"] --> fresh["Fresh election effects, slopes, regions and polarisation"]
    sw --> mu["Structured part for every seat"]
    fresh --> mu
    mu --> noise["Add leftover seat noise"]
    noise --> y1["New share = y0 + delta + s times the departure"]
    y1 --> rake["Rake to match the nation, section 8"]
```

These steps run for each of the $D$ simulations, and for each party separately.

**1. Take one national result.** Use draw $d$ of the nation's shares from section 4. The swing in each seat is
$\delta_d = \text{nation share}_d - \bar y$.

**2. Take one set of coefficients.** Pick one of the 1,100 posterior samples at random. This carries uncertainty about
the coefficients themselves into the forecast.

**3. Invent this election's surprises.** Draw fresh election-specific effects using that sample's spreads,

$$
\text{slope}_k = B_k + \tau_b\ u_k,
\qquad
r_{\text{reg}} = \tau_r\ u_{\text{reg}},
\qquad
g = \tau_g\ u,
$$

where each $u$ is a new standard normal number. One value per region and per demographic is shared by every seat
in the draw. This is what makes similar seats miss together.

**4. Compute the structured part** $\mu_i$ for every seat, using the formula of step 5.3 with $\delta_d$ in place of
the real swing and the fresh slopes, regions and polarisation from step 3.

**5. Add noise.** $\mu_i \leftarrow \mu_i + \sigma\ \varepsilon_i$, with $\varepsilon_i$ resampled from the stored
leftovers (step 6.4), separately for every seat.

**6. Convert back to a share.**

$$
y_{1,i} = \max\big(y_{0,i} + \delta_d + s_i\ \mu_i,\ 0.002\big)
$$

(0.004 for "others"). This is step 5.2 run backwards, $y_1 = y_0 + \delta + s\ z$. A party that is not standing in a
seat gets 0. The SNP only stands in Scotland and Plaid only in Wales.

The previous result $y_0$ is the 2024 result. For seats that changed boundaries, it is always the notional result
recalculated onto the current boundaries, never the old seat with the same name.

**Worked example.** Take an illustrative English seat where Labour won 45% in 2024 and holds the seat, using the real
fitted Labour coefficients. Labour's English average in 2024 was $\bar y = 0.345$. Suppose a draw has Labour on 29% in
England, so $\delta = 0.29 - 0.345 = -0.055$.

| Quantity | Calculation | Value |
|---|---|---|
| Uniform swing, $m$ | $0.45 - 0.055$ | 0.395 |
| Scale, $s$ | $\sqrt{0.395 \times 0.605}$ | 0.489 |
| Local strength, $\ell$ | $(0.45 - 0.345) / 0.489$ | 0.215 |
| fall | $(-0.055 / 0.345) \times 0.215$ | $-0.034$ |
| Proportional swing term | $0.584 \times -0.034$ | $-0.020$ |
| Incumbency term (held) | $0.042 \times 1$ | $+0.042$ |
| Demographics, say Leave 1 sd above average and degrees 0.5 sd below | $-0.019 \times 1 + -0.016 \times -0.5$ | $-0.011$ |
| Structured part $z$ | sum of the three terms | $+0.011$ |
| Change from uniform swing | $0.489 \times 0.011$ | $+0.005$, half a point |
| Expected share | $0.395 + 0.005$ | 40.0% |

On top of that, the random parts move the seat in each draw. One standard deviation of the regional effect is worth
about $0.038 \times 0.489 = 1.9$ points, and one standard deviation of seat noise about $0.084 \times 0.489 = 4.1$
points. Section 8 then rescales the result so England as a whole matches the draw.

**Missing baselines.** In 2019 the Brexit Party stood down in every Conservative-held seat, so $y_0$ there would be
misleadingly zero. Its "would have got" share is estimated by a **ridge regression** (a regression with a small penalty
that stops coefficients growing too large) on demographics and the Conservative and Labour shares. It is fitted on the
seats where the party did stand, weighted by votes, and the estimate is kept between 0.3% and the 97th percentile of
real shares (`features._impute`). The same is done for the Liberal Democrats and Greens where they did not stand.

---

## 8. Making the seats add up to the national result

*Implemented in `_rake` in [simulate.py](src/ukge/simulate.py).*

**Goal.** After section 7, each party's seat shares are close to the nation's target in each draw, but not exact, and
a seat's shares do not quite add up to 1. **Raking** fixes both.

**In.** The seat shares from section 7 and the nation shares from section 4, for every draw.
**Out.** Seat shares that add up to 1 in every seat and to the right nation total in every draw.

Two adjustments alternate, four times over.

**1. Each seat adds up to 1.** Divide every share in a seat by the seat's total.

**2. Each nation matches its target.** For nation $n$, party $p$ and draw $d$, compute the vote-weighted average share
across the nation's seats,

$$
\text{current}_{dp} = \sum_{i \in n} \frac{V_i}{\sum_{i' \in n} V_{i'}}\ y_{1,dip},
$$

then multiply the party's share in every seat of that nation by $\text{target} / \text{current}$, a factor
kept between 0.2 and 5.

| Symbol | What it is |
|---|---|
| $V_i$ | Valid votes cast in seat $i$ in 2024, so bigger seats count for more |
| $\sum_{i \in n}$ | Add up over every seat in nation $n$ (the Speaker's seat is left out) |
| $\text{target}_{dp}$ | The party's share in nation $n$ in draw $d$, from section 4 |

A final pass makes each seat add up to 1. Because raking multiplies every seat in a nation by the same factor, it keeps
the seat-to-seat pattern from section 7 and only corrects the level.

**Worked example.** Two equally sized seats have Labour on 40% and 30%, an average of 35%, but the draw says Labour
should be on 33%. The factor is $33 / 35 = 0.943$, giving 37.7% and 28.3%. The other parties' shares in those seats then
rise slightly when each seat is rescaled to add up to 1, and the cycle repeats until everything agrees.

---

## 9. Deciding who wins each seat

*Implemented at the end of `simulate` in [simulate.py](src/ukge/simulate.py), and again in `add_restore` in [forecast.py](src/ukge/forecast.py) once Restore Britain is added.*

**Goal.** Turn each simulated seat result into a winner.

In each draw, the winner is the party with the highest share, with two adjustments.

**"Others" is not one candidate.** The "Oth" share lumps together every independent and small party, which may be
several candidates splitting the vote. Before comparing, it is multiplied by the **strongest-other fraction** $f_i$,

$$
f_i = \min\left(\max\left(\frac{\text{votes for the strongest other candidate in 2024}}{\text{votes for all other candidates in 2024}},\ 0.35\right),\ 1\right).
$$

The limits keep it between 0.35 and 1. For example, if "others" are on 30% in a draw but the strongest of them won only 60% of the others' vote in 2024, the
share compared with the other parties is $0.30 \times 0.60 = 0.18$, or 18%.

**The Speaker** holds Chorley in every simulation. This is a **judgement** based on the convention that the main
parties do not stand against the Speaker.

---

## 10. Restore Britain and Great Yarmouth

*Implemented in `_without_restore` and `add_restore` in [forecast.py](src/ukge/forecast.py).*

**Goal.** Restore Britain had no candidates in 2024, so the seat model has no starting point for it. It is taken out
before the model runs and added back afterwards.

| Symbol | What it is | Latest value |
|---|---|---|
| $\text{rb}$ | Restore Britain's GB poll average | 4.6% |
| $\text{Ref}_{di}$ | Reform UK's share in seat $i$ in draw $d$, from section 8 | |
| $x_{di}$ | Restore Britain's share in seat $i$ in draw $d$ | |

### Step 10.1. Before the model runs

Restore Britain's share is taken out of the polls and the other parties are scaled up by $1 / (1 - \text{rb})$, so the
model sees a normal party system. With rb at 4.6%, Labour's 28.6% becomes $28.6 / 0.954 = 30.0$%. Restore Britain is
also taken out of the "others" in Scottish and Welsh polls.

### Step 10.2. After the model runs

In each draw:

**1. National share.** $\text{nat}_d = \max(\text{rb} \times (1 + 0.3\ u_d),\ 0.005)$. The 30% relative spread
reflects how uncertain a new party's polling is. With rb at 4.6%, two draws in three fall between about 3.2% and 6.0%.

**2. Where its vote is.** Its local strength is assumed to look like Reform UK's, a bit flattened, with some random
variation,

$$
g_{di} = \max(\text{Ref}_{di},\ 0.02)^{0.7} \times e^{0.3\ u_{di}}.
$$

The power 0.7 makes the pattern less extreme than Reform's. A seat where Reform is on 30% gets $0.30^{0.7} = 0.43$
and one where Reform is on 10% gets $0.10^{0.7} = 0.20$, so a 3 to 1 gap in Reform's vote becomes about 2 to 1 for
Restore Britain. The factor $e^{0.3 u}$ adds seat-by-seat variation of about 30% either way.

**3. Scale to the national share.**

$$
x_{di} = \text{nat}_d \times \frac{g_{di}}{\sum_{i'} \frac{V_{i'}}{\sum V}\ g_{di'}},
$$

capped at 35%. The bottom of the fraction is the vote-weighted average of $g$ across Great Britain, so the seats
average out to exactly $\text{nat}_d$.

**4. Take it from everyone.** Every other party's share in the seat is multiplied by $(1 - x_{di})$, so the seat still
adds up to 1.

### Step 10.3. Great Yarmouth

Great Yarmouth is a **judgement**, not an estimate (constant `LOWE`). Its sitting MP leads Restore Britain, and his
local party won every county division there in May 2026 with over 40%. His share is drawn from $N(0.42,\ 0.08^2)$, kept
between 10% and 70%. Reform UK's share there is cut by 45% before the remaining vote is shared out, on the view that most
of his vote comes from Reform's.

Winners are then picked again as in section 9.

---

## 11. Northern Ireland

*Implemented in [ni.py](src/ukge/ni.py).*

**Goal.** GB polls do not cover Northern Ireland and its parties are different, so its 18 seats use a simple
**persistence model**: start from the 2024 result and add random shifts of a realistic size.

$$
x_{dip} = v_{ip} + \text{scale} \times \sqrt{\frac{\min(\max(v_{ip}, 0.02), 0.6)}{0.3}} \times \left(0.045\ u_{dp} + 0.055 \times 0.77\ t_{dip}\right)
$$

| Symbol | What it is |
|---|---|
| $v_{ip}$ | Party $p$'s 2024 share in seat $i$ |
| $\sqrt{\min(\max(v, 0.02), 0.6) / 0.3}$ | A **size factor**. It is 1 for a party on 30%, about 0.41 for a party on 5% and 1.41 for a party on 60%, so small parties move less than big ones. |
| $0.045\ u_{dp}$ | A **party-wide shift**, the same in every seat in that draw ($u$ standard normal). A standard deviation of 4.5 points for a party on 30%. |
| $0.055 \times 0.77\ t_{dip}$ | A **seat-specific shift**. $t$ is a Student-t with 5 degrees of freedom, and the 0.77 scales it to roughly unit standard deviation, so this is about 5.5 points for a party on 30%, with fat tails. |
| $\text{scale}$ | 0.6 for "if the vote were now" and 1 for the 2029 view, since less can change in a day than in two years |

The sizes 0.045 and 0.055 come from how much shares moved between general elections from 2010 to 2024. Shares are then
kept above 0.2% and each seat rescaled to add up to 1. Parties that did not stand in a seat in 2024 are assumed not to
stand again (pacts and stand-asides repeat). The "NI other" group's share is halved when deciding the winner, unless it
won the seat last time, for the same reason as in section 9.

---

## 12. From simulations to the numbers you see

*Implemented in `summarise` and `_row` in [forecast.py](src/ukge/forecast.py).*

After $D$ simulations, each party has $D$ seat totals, one per simulated election.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-seats-dark.svg">
    <img src="docs/img/model-seats-light.svg" alt="Histogram of Labour's seat totals across 4,000 simulations if the vote were now. The middle is 306, the 90% range 196 to 398, and the 326 majority line lies just right of the middle." width="720">
  </picture>
</p>

The chart shows Labour's 4,000 totals for "if the vote were now", in bins of 10 seats. The darker bars are inside the
90% range. Every headline number is read off distributions like this one.

| Output | How it is worked out | Labour now |
|---|---|---|
| Middle seats | The **median** of the $D$ totals, the value with half the simulations above and half below | 306 |
| 90% range | The 5th and 95th **percentiles** of the totals, so 5% of simulations fall below the range and 5% above | 196 to 398 |
| Chance of a majority | Share of simulations where the party has at least 326 seats | 38% |
| Chance of a hung parliament | $1 -$ (sum of the Labour, Conservative and Reform UK majority chances) | 62% |
| Chance a seat is won by a party | Share of simulations in which it wins that seat | per seat |
| Favourite in a seat | The party with the highest chance there | per seat |
| Expected vote share in a seat | The mean of its $D$ simulated shares, with the 5th and 95th percentiles as the range | per seat |
| Rating | Safe ($\ge$ 95%), Likely ($\ge$ 80%), Lean ($\ge$ 60%) or Toss-up, from the favourite's chance | per seat |

**Middle seats are not the same as counting favourites.** If Labour is a 60% favourite in 100 seats, counting
favourites gives Labour all 100, but in a typical simulation Labour wins about 60 of them. The headline "middle" figure
is the median of the simulated totals. The dashboards say which one they are showing and never mix the two.

**The "now" view** sets the lead time to one day. It answers "what if the election were held on the date of the latest
poll", so there is no drift back towards 2024 and the national error is near its minimum.

**The 2029 view** sets the lead time to the days between the latest poll and the assumed election date (3 May 2029, a
**judgement** set by `ASSUMED_ELECTION` in [config.py](src/ukge/config.py)).

---

## 13. How the backtest scores the model

*Implemented in `score` and `headline` in [backtest.py](src/ukge/backtest.py).*

Each of nine past elections (1987 to 2024) is forecast using only earlier election results and polls published before
polling day. The forecasts are then scored in six ways.

**Seats called right.** The share of seats where the favourite won. Simple, but blind to confidence, since a 51% call
and a 99% call count the same.

**Vote error.** The mean absolute difference between forecast and actual shares, in points, over every party that stood
in every seat.

**Seats misallocated.** Half the sum, over the main parties, of the gap between each party's middle seat total and its
real total. Halving stops each wrongly called seat being counted twice (once for the party that lost it and once for
the party that gained it).

**Brier score.** It rewards being confident when right and cautious when unsure. For each seat,

$$
\text{Brier}_i = \sum_p (\pi_p - o_p)^2 ,
$$

averaged over seats.

| Symbol | What it is |
|---|---|
| $\pi_p$ | The forecast chance that party $p$ wins the seat |
| $o_p$ | The outcome, 1 for the party that actually won and 0 for every other party |

0 is perfect and 2 is the worst possible (certain of the wrong party). For example, a seat forecast as A 60%, B 30%,
C 10% scores $(0.6 - 1)^2 + 0.3^2 + 0.1^2 = 0.16 + 0.09 + 0.01 = 0.26$ if A wins, and
$0.6^2 + 0.3^2 + (0.1 - 1)^2 = 0.36 + 0.09 + 0.81 = 1.26$ if C wins.

**Coverage.** The share of party seat totals that fell inside the 90% range. If the ranges are honest this should be
about 90%. It is 82% (47 of 57), so the ranges are somewhat too narrow, mostly for smaller parties.

**Calibration.** Every seat-and-party probability from the nine elections is sorted into bins (0 to 5%, 5 to 15%,
15 to 25% and so on). For each bin, the average chance given is compared with how often those parties actually won.
A well-calibrated model lies on the diagonal.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/model-calibration-dark.svg">
    <img src="docs/img/model-calibration-light.svg" alt="Calibration chart from the backtest. The points lie close to the diagonal across the whole range." width="520">
  </picture>
</p>

**Benchmarks.** The same scores are worked out for uniform swing (given the same simulated polling error, so its
probabilities are a fair comparison) and for gradient-boosted trees (a standard machine-learning method that gives a
single answer per seat). Each method is also run with the true national shares, which separates how good the
constituency model is from how good the polls were.

---

## 14. Constants at a glance

| Constant | Value | Where | What it does |
|---|---|---|---|
| Poll half-life | 7 days | `average_at` | How fast old polls fade (section 1) |
| Poll window | 45 days, doubled up to 360 if needed | `average_at` | Which polls count |
| Sample size limits | 300 to 3000, 1000 if missing | `average_at` | Caps the advantage of huge polls |
| Minimum weight to report a party | A quarter of all poll weight | `average_at` | Leaves out parties few firms report |
| Student-t degrees of freedom | 7 | `DF` in national.py | Fat tails in national error (sections 2 and 3) |
| Share floor in a draw | $\min(0.15\ m,\ 0.002)$ | `draw_shares` | Stops shares going negative |
| Nation error floor | 0.05 | `NATION_KAPPA` | Single-nation poll error (section 4) |
| Nation error growth | 0.6 times $b$ | `simulate_nations` | |
| Nation polls | 200-day window, 30-day half-life | `nation_average` | |
| GB to nation ratio limits | 0.3 to 3 | `simulate_nations` | |
| Prior means for fall, rise, held, second, bye | 0.6, 0.2, 0, 0, 0.25 | `PRIOR_MEAN` in hier.py | Section 5.5 |
| Prior standard deviations for the same | 0.3, 0.3, 0.06, 0.06, 0.25 | `PRIOR_SD` | |
| Group spread priors $s_0$ | 0.02, 0.02, 0.04, 0.10 | `SCALES` | Long-run slopes, election slopes, regions, polarisation |
| Noise prior | 0.075 | `SIGMA0` | Typical leftover in scaled units |
| Training departure clip | $\pm 1.2$ | `training_blocks` | Stops freak results dominating |
| Gibbs iterations, burn-in | 1500, 400 | `PartyModel` | Section 6 |
| Seat share floor | 0.002 (0.004 for others) | `simulate` | Section 7 |
| Raking rounds, factor limits | 4, 0.2 to 5 | `_rake` | Section 8 |
| Strongest-other fraction limits | 0.35 to 1 | `simulate` | Section 9 |
| Restore Britain spreads | 0.3 national, 0.3 by seat, power 0.7, cap 0.35 | `add_restore` | Section 10 |
| Northern Ireland party and seat spreads | 0.045, 0.055 | `PARTY_SD`, `SEAT_SD` | Section 11 |
| Northern Ireland "now" scale | 0.6 | `forecast.run` | |
| Great Yarmouth (judgement) | mean 0.42, sd 0.08 | `LOWE` | |
| Assumed election date (judgement) | 3 May 2029 | `ASSUMED_ELECTION` | |

Several prior scales and the nation-level error floor were set with sight of recent elections, so the backtest is not
perfectly clean. The README lists this under known impurities.
