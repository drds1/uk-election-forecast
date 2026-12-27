<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.svg">
    <img src="docs/img/logo-light.svg" alt="Six Fifty logo, a semicircle of 650 seats split by a dashed line at 326" width="200">
  </picture>
</p>

<h1 align="center">Six Fifty</h1>

<p align="center"><b>Every seat. Every simulation. The next UK general election, forecast constituency by constituency.</b></p>

<p align="center">
  650 constituencies · thousands of simulated elections · nine past elections backtested · two dashboards
</p>

<p align="center">
  <a href="https://drds1.github.io/uk-election-forecast/"><b>Open the live dashboard →</b></a>
  &nbsp;·&nbsp; <a href="https://six-fifty.streamlit.app/"><b>Run your own scenarios in the app →</b></a>
  &nbsp;·&nbsp; <a href="MODEL.md">How the model works</a>
</p>

<p align="center">
  <a href="https://drds1.github.io/uk-election-forecast/">
  <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/img/hero-dark.png">
      <img src="docs/img/hero-light.png" alt="The static dashboard. A dark panel of data and model checks with small moving charts, then a headline forecast and seat ranges beside a map of every constituency drawn to its 2024 boundary." width="900">
    </picture>
  </a>
</p>

Six Fifty forecasts the next UK general election in all 650 constituencies, with honest ranges and a backtest over nine
past elections. It comes with two dashboards, a [static site on GitHub Pages](https://drds1.github.io/uk-election-forecast/) and a
[Streamlit app](https://six-fifty.streamlit.app/) that can rerun the model on your own vote shares.

**Latest run** (polls to 17 December 2026). Middle outcome, with the range holding 90% of simulations.

| | If the vote were now | Assumed May 2029 election |
|---|---|---|
| Labour | 306 (196-398) | 361 (195-469) |
| Conservative | 132 (56-216) | 136 (32-260) |
| Reform UK | 69 (13-178) | 23 (2-140) |
| Liberal Democrat | 66 (26-81) | 71 (18-89) |
| SNP | 32 (17-45) | 13 (4-34) |
| Chance of a hung parliament | 62% | 31% |

`outputs/` and the dashboards are refreshed by the workflow. This table and the screenshots are not.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
streamlit run app/streamlit_app.py            # processed data and outputs are committed
```

```bash
python -m ukge ingest --polls-only   # refresh polls and by-elections
python -m ukge forecast              # about 1 minute
python -m ukge backtest              # about 4 minutes
python -m ukge site                  # rebuild the static dashboard's data and map
python -m pytest -q                  # 99 tests, about a minute
python -m http.server -d site        # view the static dashboard at localhost:8000
```

`python -m ukge ingest --refresh` rebuilds every input from its original source. `python -m ukge ingest --map-only`
rebuilds only the map boundaries (one download from the ONS, then cached).

## What you can do with it

**See what the Commons could look like.** The middle outcome as a chamber, every party's 90% range, and the chance that
any combination of parties reaches 326.

<p align="center"><img src="docs/img/commons.png" alt="Parliament chart of 650 seats with party labels" width="820"></p>

**Look up any seat.** Search, filter by region or likely winner, or sort by the closest contests. Each seat shows every
party's expected vote, its 90% range and the 2024 result.

<p align="center"><img src="docs/img/constituency.png" alt="Constituency finder with a list of the closest seats and a detail panel" width="820"></p>

**Check how it would have done before.** Every past election from 1987 was forecast blind, using only what was known
beforehand. When it says 70%, it has been right about 70% of the time.

<p align="center"><img src="docs/img/backtest.png" alt="Backtest table for nine elections and a calibration chart" width="820"></p>

## The status display

Both dashboards have a **live status display**. A panel near the top shows the age of the latest poll and forecast run, the
backtest calibration and range coverage, how much the polls and the projected seats have been moving, how wide the ranges
are and how many seats are close. A hollow, blinking lamp marks a check outside its limit.

Behind the page, faint moving charts show the forecast, the polls and the backtest, and a radar sweeps a map of every
constituency, each drawn to its 2024 boundary.
After a minute without use they fill the screen, with labels, until someone moves the mouse or presses a key. The "Full
screen display" button opens the same view straight away. Everything that moves is drawn from the published figures.
The accents are violet, pink and lime, because no party shown has those colours. The animation can be paused, and it
stays still for anyone whose device asks for reduced motion.

<p align="center"><img src="docs/img/display.png" alt="The full screen display. A radar sweeps over a map of all 650 constituencies, each in its real shape and coloured by its likely winner, between charts of the polls, the simulated seats and the backtest, with a ticker of the closest seats below." width="820"></p>

## The maps

Both dashboards open on a **geographic map**. Every constituency is drawn to its 2024 boundary, coloured by the most
likely winner, with closer contests paler. Northern Ireland, Orkney and Shetland are in their true positions.

<table>
  <tr>
    <td width="50%"><img src="docs/img/london-zoom.png" alt="Zoomed into London with Battersea selected and its summary showing"></td>
    <td width="50%"><img src="docs/img/phone.png" alt="The map on a phone, geographic and equal-seats views side by side"></td>
  </tr>
  <tr>
    <td align="center"><sub>Zoom right into a city. Hover for a summary, click for the full detail.</sub></td>
    <td align="center"><sub>On a phone, with the Equal seats view beside it.</sub></td>
  </tr>
</table>

- **Projection.** British National Grid in the static site (a transverse Mercator on the Ordnance Survey's datum), and a
  transverse Mercator centred on 2°W in Streamlit. Neither uses raw longitude and latitude, so Scotland is not stretched.
- **Zoom.** In the static site, use the + / − / reset buttons, pinch with two fingers on a phone, or hold Ctrl (⌘ on a Mac)
  and scroll. Drag to move once zoomed in. One finger still scrolls the page on a phone, and a plain scroll still
  scrolls the page on a computer. London also has an enlarged inset.
- **Equal seats.** A second view gives every seat the same-sized circle. Large rural seats look more important on a
  geographic map than they are, since each elects one MP, so this is the fairer picture of the Commons.
- **Boundaries.** From the ONS (generalised to 20 m, clipped to the coastline). `ingest --map-only` simplifies them into
  `data/processed/boundaries_2024_map.geojson`, and `site` simplifies that again into `site/map.json` (about 450 KB).
  Each stretch of border between two seats is simplified once and shared by both, so no gaps or overlaps open up.
  The model itself still reads `boundaries_2024.geojson`, for Scottish population density and the equal-seats layout.

## Put it online

**Scheduled refresh.** The "update and publish" workflow refreshes polls every Monday and Thursday, reruns the model,
runs the tests and commits the new `outputs/` and `site/`. This works on a private repo with no further set-up.

**Static site (GitHub Pages).** This repo publishes the static dashboard at
**[drds1.github.io/uk-election-forecast](https://drds1.github.io/uk-election-forecast/)**. Each scheduled run and each
push to `main` that changes `site/` republishes it. To republish without rerunning the forecast, run the "update and
publish" workflow by hand with *refresh* unticked.

In a fork, publishing is off until you switch it on, so that nothing goes public by accident. Set Settings > Pages >
Source to *GitHub Actions*, then add a repository variable `ENABLE_PAGES` with the value `true` (Settings > Secrets and
variables > Actions > Variables). Without the variable, the scheduled refresh still runs and pushes to `site/` do
nothing. Pages on a private repo needs a paid GitHub plan, and the published site may be public even when the repo is
private.

**Streamlit app (Community Cloud).** This repo's app runs at **[six-fifty.streamlit.app](https://six-fifty.streamlit.app/)**.
It redeploys on every push, including the workflow's commits. To run your own copy, choose the repo and
`app/streamlit_app.py` at [share.streamlit.io](https://share.streamlit.io). After a quiet spell the app sleeps, and
the next visitor waits about a minute while it wakes. As well as the map it has
regional breakdowns, a downloadable table of all 650 seats, and a scenario tab that reruns the full constituency model
on vote shares you choose.

<table>
  <tr>
    <td width="50%"><a href="https://six-fifty.streamlit.app/"><picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/img/streamlit-dark.png">
      <img src="docs/img/streamlit-light.png" alt="The Six Fifty app. A dark panel of data and model checks with small moving charts, a headline, a choice between the vote now and May 2029, a bar of sections to explore, cards with each party's seats and range, and a parliament chart with one dot per seat.">
    </picture></a></td>
    <td width="50%"><a href="https://six-fifty.streamlit.app/"><img src="docs/img/streamlit-scenario.png" alt="The app's Scenario section, with vote shares entered for five parties and the resulting seat ranges from the full constituency model."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Pick the vote now or May 2029, then explore by section.</sub></td>
    <td align="center"><sub>Scenario: set your own vote shares and rerun the full constituency model.</sub></td>
  </tr>
</table>

## How the model works

For every equation, explained step by step with worked examples, see **[MODEL.md](MODEL.md)**.
For the basic statistics and assumptions behind it, see **[STATS.md](STATS.md)**.

1. **Poll average.** Newer and larger polls count more; prolific pollsters are damped. Scottish and Welsh polls set those nations' shares.
2. **Polling error.** Fitted on elections from 1951: how far averages missed, how that grows with time to go, and how far opinion
   tends to drift back towards the last result. Draws are Student-t with multinomial-shaped covariance (`national.py`).
3. **Constituency model.** For each party, a hierarchical Bayesian regression of how a seat departs from its nation's swing:
   proportional swing, incumbency, challenger status, by-elections, region, and 11 demographic variables (`hier.py`).
   Region and demographic effects differ by election and are partially pooled. A new election draws fresh values, so similar
   seats miss together. Fitted by Gibbs sampling in NumPy.
4. **Simulation.** Thousands of elections, with seats scaled to match each draw's national shares (`simulate.py`).
5. **Special cases.** Northern Ireland is a persistence model with no polls (`ni.py`). Restore Britain, which had no 2024 vote,
   is spread like Reform UK's support; its Great Yarmouth share is a **judgement** (`LOWE` in `forecast.py`). The Speaker holds Chorley.

## Backtest

Every election is forecast from earlier elections and pre-vote polls only.

| Average over 1987-2024 | Seats called right | Vote error | Brier score | Totals inside 90% range |
|---|---|---|---|---|
| This model | 90.8% | 3.38 pts | 0.136 | 47 of 57 |
| Uniform swing with the same polling error | 90.3% | 3.50 pts | 0.148 | 41 of 58 |
| Gradient-boosted trees (single answer) | 90.3% | 3.45 pts | 0.195 | n/a |

What that shows, plainly:

- The gain over uniform swing in seats called is **small**. The gain in probabilities and ranges is larger.
- 82% of totals fell in a nominal 90% range, so the ranges are **a little too narrow**, mostly for smaller parties.
- **2015 was missed**: the polls had the two main parties level and the Conservatives won by 6 to 7 points.
- **2024 flatters the model.** It called 86% of seats from polls that overstated Labour by about 4.5 points, but only 77% when given the
  true national shares. Labour's vote was unusually efficient and the polling error happened to offset that.
- Forecasts a year or two out are much weaker, and miss new surges such as the SNP in 2015 or late collapses such as 2019.

Known impurities: Census 2011 is used for 2010; some prior scales and the nation-level error were set with sight of recent
elections; 2005 leaves out Scotland, redrawn that year; there is no 2020-23 poll file, so 2024 has no early-forecast test.

## Limits

- May 2029 is an assumption (`ASSUMED_ELECTION` in `config.py`). The latest legal date is 15 August 2029.
- The drift towards the last result is learned mostly from Labour, Conservative and Liberal history. It may not suit Reform UK or the Greens.
- Not modelled: pacts, candidates standing down, tactical voting campaigns, defections, local issues, leader ratings.
- Current polls depend on one volunteer-run archive of Wikipedia's tables. If it stops, add rows to `data/processed/polls_current.csv` or point
  `SOURCES` elsewhere. Scottish and Welsh polls are typed into `data/manual/polls_nations.csv` and **need adding by hand**.

## Tests and coverage

99 tests run in about a minute with `python -m pytest -q`, and on every push and pull request in the "tests" workflow,
whose run page shows a coverage table. Add `--cov=ukge` for a coverage report locally.

| Module | What it does | Coverage |
|---|---|---|
| `national.py` | Poll average, polling-error model, nation split | 100% |
| `hier.py` | Hierarchical model and Gibbs sampler | 100% |
| `geo.py` | Map projection, shared-border simplification, map files | 100% |
| `site.py` | Static dashboard data | 100% |
| `status.py` | Animated status display | 100% |
| `ni.py` | Northern Ireland | 100% |
| `simulate.py` | Training and seat simulation | 99% |
| `features.py` | Seat inputs | 97% |
| `cli.py` | Command line | 97% |
| `forecast.py` | Live forecast run | 95% |
| `backtest.py` | Backtest | 93% |
| `ingest.py` | Downloads and data building | 29% |
| **Total** | | **84%** (98% without `ingest.py`) |

What the tests check:

- **Against reality.** Seat totals match the official results for 2010 to 2024, and the backtest reproduces the real
  2017 result.
- **No leakage.** Backtests and the error model never see polls or results from after the election being forecast.
- **Known answers.** The poll average, firm damping, the error-model fit and the Gibbs sampler are each run on
  synthetic data with a known right answer, and must recover it.
- **Things that must always hold.** Shares add up to 1, nations add up to Great Britain, ranges contain their middle,
  neighbouring seats share identical borders, and every seat has exactly one shape on the map.
- **Reproducibility.** Rebuilding the static site and the map reproduces the committed files byte for byte.
- **The Streamlit app.** Every section runs in both forecast modes, the headline figures match the forecast, and a
  scenario runs the full model.
- **No side effects.** A safety check fails the whole run if any test changes a committed output or data file.

`ingest.py` is mostly untested on purpose, because testing it would mean downloading from outside services. Its pure
helpers and safety checks (truncated downloads, a boundary file without all 650 seats) are tested.

## Contributing

Contributions are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up, the rules every change must
follow (no leakage, real data only, backtest any modelling change, stay neutral) and how to propose a change.

## Credit and licence

Six Fifty is by **[drds1](https://github.com/drds1)**. You are welcome to use the forecasts, charts and maps, in news
reports, articles, posts or research, as long as you credit them with this line.

> Six Fifty forecast by drds1, https://github.com/drds1/uk-election-forecast

- **Forecasts, charts, dashboards and writing** are licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Anyone may reuse them, including commercially, but only
  with that credit. Details in [LICENSE-CONTENT.md](LICENSE-CONTENT.md).
- **Code** is licensed under the [GNU AGPL v3.0 or later](LICENSE). Anyone who copies or adapts it, including to run
  it as a website or service, must keep this copyright notice and publish their own source code under the same licence.
- **Data** from other sources keeps its own terms. See [DATA_LICENCES.md](DATA_LICENCES.md).
- **The Six Fifty name and logo** may be used only to credit this project.

To cite it in academic work, use GitHub's "Cite this repository" button, which reads [CITATION.cff](CITATION.cff).

Copyright © 2026 drds1. Not affiliated with any party or pollster. Not betting advice.
