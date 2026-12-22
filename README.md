# UK election forecast

Forecasts the next UK general election in all 650 constituencies, with honest ranges, a backtest over nine past
elections and two dashboards: a Streamlit app and a static site that GitHub Pages can host (publishing is off by default, see below).

**Latest run** (polls to 17 December 2026). Middle outcome, with the range holding 90% of simulations.

| | If the vote were now | Assumed May 2029 election |
|---|---|---|
| Labour | 306 (196-398) | 361 (195-469) |
| Conservative | 132 (56-216) | 136 (32-260) |
| Reform UK | 69 (13-178) | 23 (2-140) |
| Liberal Democrat | 66 (26-81) | 71 (18-89) |
| SNP | 32 (17-45) | 13 (4-34) |
| Chance of a hung parliament | 62% | 31% |

`outputs/` and the dashboards are refreshed by the workflow; this table is not.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest
streamlit run app/streamlit_app.py            # processed data and outputs are committed
```

```bash
python -m ukge ingest --polls-only   # refresh polls and by-elections
python -m ukge forecast              # about 1 minute
python -m ukge backtest              # about 4 minutes
python -m ukge site                  # rebuild the static dashboard's data and map
python -m pytest
python -m http.server -d site        # view the static dashboard at localhost:8000
```

`python -m ukge ingest --refresh` rebuilds every input from its original source. `python -m ukge ingest --map-only`
rebuilds only the map boundaries (one download from the ONS, then cached).

## The maps

Both dashboards open on a **geographic map**: every constituency drawn to its 2024 boundary, coloured by the most
likely winner, with closer contests paler. Northern Ireland, Orkney and Shetland are in their true positions.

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

**Static site (GitHub Pages), off by default.** Publishing is switched off so that nothing goes public by accident.
Pages on a private repo needs a paid GitHub plan, and the published site may be public even when the repo is private.
To turn it on, set Settings > Pages > Source to *GitHub Actions*, then add a repository variable `ENABLE_PAGES` with
the value `true` (Settings > Secrets and variables > Actions > Variables). After that, each scheduled run and each push
to `main` that changes `site/` republishes the page. Without the variable, pushes to `site/` do nothing.

**Streamlit app (Community Cloud).** At [share.streamlit.io](https://share.streamlit.io), choose the repo and
`app/streamlit_app.py`. It redeploys on every push, including the workflow's commits.

## How the model works

For every equation, explained step by step with worked examples, see **[MODEL.md](MODEL.md)**.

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

Not affiliated with any party or pollster. Not betting advice. Code: MIT. Data: see [DATA_LICENCES.md](DATA_LICENCES.md).
