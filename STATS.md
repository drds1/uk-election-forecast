# The statistics behind the model

[MODEL.md](MODEL.md) explains what the forecast does, step by step. This page covers the basic statistics it leans on,
mainly where the term $\sqrt{m(1-m)}$ comes from, and lists the assumptions that come with it. You need school algebra
and nothing more. Shares are fractions here, as in the model, so 0.05 means 5%.

1. [Average, variance and standard deviation](#1-average-variance-and-standard-deviation)
2. [One voter](#2-one-voter)
3. [Many voters](#3-many-voters)
4. [The largest possible spread](#4-the-largest-possible-spread)
5. [From voters to polling misses](#5-from-voters-to-polling-misses)
6. [Several parties at once](#6-several-parties-at-once)
7. [What is assumed](#7-what-is-assumed)

## 1. Average, variance and standard deviation

Suppose a quantity $x$ can take several values, each with a known chance.

**The average** (or mean, or expected value) is each value multiplied by its chance, added up.

$$
E[x] = \sum_k \text{chance}_k \times x_k
$$

**The variance** is the average squared distance from the average. Squaring stops misses above and below from
cancelling out.

$$
\text{Var}(x) = E\left[(x - E[x])^2\right]
$$

**The standard deviation** is the square root of the variance. It is in the same units as $x$, so it can be read as the
typical size of a miss.

**Example.** A fair coin pays £0 or £10. The average is £5. Every outcome is £5 away from it, so the variance is 25 and
the standard deviation is £5.

Two rules are used below.

* **Scaling.** Multiplying $x$ by a number $c$ multiplies the variance by $c^2$ and the standard deviation by $c$ (for positive $c$).
* **Adding.** Variances of independent quantities add up. Standard deviations do not.

## 2. One voter

Pick one voter at random. Let $x = 1$ if they back the party and $x = 0$ if they do not. The party's true share is $m$,
so the chance of a 1 is $m$ and the chance of a 0 is $1 - m$.

The average is the share itself.

$$
E[x] = m \times 1 + (1 - m) \times 0 = m
$$

| Outcome | Chance | Distance from $m$ | Squared distance |
|---|---|---|---|
| Backs the party, $x = 1$ | $m$ | $1 - m$ | $(1 - m)^2$ |
| Does not, $x = 0$ | $1 - m$ | $-m$ | $m^2$ |

The variance is each squared distance multiplied by its chance, added up. Taking out the common factor $m(1-m)$
simplifies it.

$$
\text{Var}(x) = m(1-m)^2 + (1-m)m^2 = m(1-m)\big[(1-m) + m\big] = m(1-m)
$$

So the standard deviation for one voter is $\sqrt{m(1-m)}$. This is the formula for any yes or no outcome, known as a
**Bernoulli** variable.

| Share $m$ | $\sqrt{m(1-m)}$ |
|---|---|
| 0% or 100% | 0 |
| 5% or 95% | 0.22 |
| 30% or 70% | 0.46 |
| 50% | 0.50 |

It is zero at 0% and 100% because every voter then gives the same answer, and largest at 50%, where one voter is
hardest to predict.

## 3. Many voters

A poll asks $N$ voters and reports the average of their answers. If they are picked independently and at random, the
variances add up to $N \times m(1-m)$. Dividing the total by $N$ to get an average divides the variance by $N^2$.

$$
\text{Var}(\text{poll share}) = \frac{N\ m(1-m)}{N^2} = \frac{m(1-m)}{N},
\qquad
\text{sd}(\text{poll share}) = \frac{\sqrt{m(1-m)}}{\sqrt{N}}
$$

**Example.** For a party on 30% in a poll of 1,000 people, the standard deviation is $0.46 / 31.6 = 0.014$, or 1.4
points. About 95% of such polls would land within two standard deviations, so within about 3 points. That is the
familiar "margin of error".

## 4. The largest possible spread

A party expected to get 5% cannot fall by more than 5 points, but it could in principle rise by 95. So why should its
errors be small?

The floor at zero is not enough on its own. What matters is that 5% is the **average** outcome. Large misses upwards
must be rare, or the average would be higher than 5%.

Take the most extreme case, where the party gets either everything or nothing. For the average to be 5%, it must get
everything exactly one time in 20.

| Outcome | Chance | Miss |
|---|---|---|
| 100% | 5% | 95 points up |
| 0% | 95% | 5 points down |

This is the yes or no variable from section 2, so its standard deviation is $\sqrt{0.05 \times 0.95} = 0.22$, or 22 points.

**No share with an average of $m$ can have a larger standard deviation than $\sqrt{m(1-m)}$.** The proof is short. If $y$
lies between 0 and 1, then $y^2 \le y$, so $E[y^2] \le E[y] = m$. The variance can also be written as $E[y^2] - m^2$, so

$$
\text{Var}(y) \le m - m^2 = m(1-m).
$$

The limit is 22 points for a party on 5% and 50 points for a party on 50%.

## 5. From voters to polling misses

[Section 2 of MODEL.md](MODEL.md#2-how-wrong-the-poll-average-tends-to-be) sets the typical miss of the national poll
average to

$$
\text{sd}(y) = \kappa\ \sqrt{m(1-m)}.
$$

There are two ways to read $\kappa$.

**A fraction of the largest possible spread.** From section 4, $\kappa$ must lie between 0 and 1. The latest fit gives
0.064 on the eve of an election and 0.106 for May 2029.

| Expected share | Largest possible | Eve of election | May 2029 |
|---|---|---|---|
| 5% | 22 points | 1.4 points | 2.3 points |
| 30% | 46 points | 2.9 points | 4.9 points |
| 50% | 50 points | 3.2 points | 5.3 points |

**A poll of a certain size.** Comparing with section 3, $\kappa$ plays the part of $1/\sqrt{N}$, so $N = 1/\kappa^2$.
A value of 0.064 is as uncertain as one perfectly random poll of about 240 people, and 0.106 as one of about 90.

Real poll averages combine many thousands of interviews, so sampling alone would give a far smaller $\kappa$. The rest
comes from things that more interviews do not fix, such as who agrees to answer, who turns out to vote and people
changing their minds. This is why $\kappa$ is fitted to past misses and not worked out from sample sizes.

The same shape is used for single seats in [step 5.2 of MODEL.md](MODEL.md#step-52-put-big-and-small-parties-on-one-scale),
where it puts big and small parties on one scale.

## 6. Several parties at once

With several parties, give each voter a 1 for the party they back and a 0 for all the others. Each party's variance is
$m_p(1-m_p)$, as before.

The **covariance** measures how two quantities move together. It is the average of their product minus the product of
their averages. No voter backs two parties, so the product of any two parties' scores is always 0.

$$
\text{Cov}(x_p, x_q) = 0 - m_p m_q = -m_p m_q
$$

It is negative because a vote for one party is a vote the others did not get. This is the **multinomial** pattern.
Multiplied by $\kappa^2$, it is the covariance $\Sigma$ in
[step 3.1 of MODEL.md](MODEL.md#step-31-why-the-parties-errors-are-linked).

It also explains why the shape has to be symmetrical. In a two-party race, one party's gain is the other's loss, so a
party on 5% and its rival on 95% must have the same standard deviation. Swapping $m$ and $1-m$ in $\sqrt{m(1-m)}$
changes nothing.

## 7. What is assumed

The algebra in sections 1 to 4 is exact. Using it to describe polling misses is a choice, with these assumptions.

| Assumption | Why it is reasonable | Where it could fail |
|---|---|---|
| Misses follow the shape $\sqrt{m(1-m)}$ | It is zero at 0% and 100%, treats two rivals equally and keeps shares adding up to 1 | Polling misses are not random sampling, so nothing guarantees this shape |
| One $\kappa$ fits every party | There are few elections to learn from, so separate values would be poorly estimated | Some parties may be harder to poll than others, especially new ones |
| Votes move between parties in proportion to their sizes | It is the simplest pattern that keeps shares adding up to 1 | Voters may switch more often between similar parties |
| The poll average, after the drift in section 2 of MODEL.md, is right on average | No party is assumed to be over or under-stated in advance | Polls may lean the same way at several elections running |
| Misses up and down are equally likely | It is simple, and close to the truth for larger parties | A small party has more room above it than below, so its real misses may have a longer upward tail |
| Misses follow a Student-t distribution with 7 degrees of freedom | Large misses happen more often than a normal curve allows | The 7 is set by hand, not fitted |

**More on the up and down assumption.** The model draws symmetrical misses, then stops any share falling below a small
floor (at most 0.2%) and rescales so the total is 1. For a party on 5%, the floor is reached in about 0.2% of draws on
the eve of an election and about 2% of draws for May 2029. So the draws are almost symmetrical even for small parties.

In the backtest, the 90% seat ranges contain the result 82% of the time, and the shortfall is mostly among smaller
parties. The missing upward tail may be part of the reason, but this has not been tested.
