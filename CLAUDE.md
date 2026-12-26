# CLAUDE.md

UK general election forecast: polls + hierarchical constituency model -> `outputs/` -> two dashboards.

## Commands
- `PYTHONPATH=src python -m ukge {ingest|forecast|backtest|site|all}` (or `pip install -e .`). `ingest --map-only` rebuilds only the map boundaries
- `python -m pytest -q` before every commit (about a minute). `--cov=ukge` adds coverage. `tests/conftest.py` fails the run if a test writes to outputs/, site/ or data/
- `streamlit run app/streamlit_app.py`; `python -m http.server -d site`

## Map
- `config.py` paths, party codes, dates, source URLs, `ASSUMED_ELECTION`
- `ingest.py` downloads to `data/cache` (ignored), writes `data/processed` (committed)
- `national.py` poll average, error model, nation split · `features.py` seat inputs · `hier.py` Gibbs sampler
- `simulate.py` train + simulate · `forecast.py` live run · `backtest.py` · `ni.py` · `site.py` JSON for the static page
- `status.py` the animated status display for both dashboards. `site` writes it to `site/status.json`, the app calls it directly. `display.js` draws the moving background and full screen view on a canvas. Its radar draws the seats from `outputs/display_shapes.json` (very coarse, about 100 KB), which `site` builds, so `site` writes `map.json` before `status.json` (`site` copies it to `site/display.js`, so edit the one in `src/ukge`). Everything that moves must stand for a real figure. Accents are violet, pink and lime, which no party has (a test checks)
- `.streamlit/config.toml` the app's theme (Archivo, ink on white, light and dark). Header, footer and CSS are at the top of `app/streamlit_app.py`. Keep page accents neutral, never a party colour. Only the status display has its own
- `geo.py` map geometry: British National Grid projection, shared-border simplification, writes `site/map.json`
- `MODEL.md` explains every equation step by step. Update it with any modelling change. Its charts come from `python scripts/model_figures.py`
- `STATS.md` the basic statistics behind `MODEL.md` (variance, where sqrt(m(1-m)) comes from) and the assumptions. Update it if the error model changes
- `data/manual/` hand-entered polls: add new Scottish and Welsh polls here, with real published figures only

## Rules
- **No leakage.** A backtest for election T may use only results and polls dated before T. Tests enforce this; extend them if you add inputs.
- Any modelling change needs a full backtest, compared on Brier score and coverage as well as seats called. Do not tune to one election; there are only nine.
- Shares are 0-1 inside the model and 0-100 in CSVs, JSON and the UI.
- `Ref` is a family: UKIP, Brexit Party, Reform UK. The Brexit Party stood down in Conservative seats in 2019, so `features._impute` fills that baseline.
- Boundary changes: use the notional keys `2005n` and `2019n` as the *previous* result. Never join 2019 to 2024 by seat id.
- "Middle" seats are the median of simulations. Counting each seat's favourite gives a different, larger total for the leader. Do not mix them.
- Judgements (Great Yarmouth, Speaker, assumed date) stay labelled as judgements in code, README and both dashboards.
- Run `site` after `forecast` or `backtest`; a test checks they match. The README results tables are updated by hand.
- Maps: simplify shared borders once (`geo.simplify`), never polygon by polygon, or gaps open between neighbours. GeoJSON for Plotly needs outer rings clockwise (a test checks). `boundaries_2024_map.geojson` (ONS) is for maps only. The model reads `boundaries_2024.geojson`, so do not swap them.
- The static map is geographic by default with an "Equal seats" option. Keep the note that big rural seats look more important than they are.
- Stay neutral: describe parties identically, and make no recommendation on how to vote.
- Credit: keep "Six Fifty, by drds1" and the CC BY 4.0 credit line on both dashboards and in the README. Code is AGPL-3.0-or-later. Forecasts, charts and docs are CC BY 4.0 (`LICENSE-CONTENT.md`).

## Ideas, in order of likely value
1. Scottish and Welsh poll feed, so nothing is typed by hand
2. Demographic slopes informed by published MRP seat estimates or poll cross-breaks, in place of history alone
3. Wider ranges for smaller parties (coverage is 82% against a 90% target)
4. Better vote-efficiency modelling (2024 with true shares: 77% of seats right)
5. Local election results as a seat-level signal
