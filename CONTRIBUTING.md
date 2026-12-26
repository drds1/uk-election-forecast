# Contributing to Six Fifty

Thank you for helping. Six Fifty is a forecast that people may quote, so every change has to keep it honest, neutral
and reproducible. This guide explains how to set up, what the rules are and how to propose a change.

## Ways to help

- **Report a problem.** Open an issue with what you saw, what you expected, and where (a constituency, a chart, a
  number). For a wrong figure, say which source disagrees.
- **Add polls.** Scottish and Welsh polls are entered by hand in `data/manual/polls_nations.csv`. Add only real,
  published figures, and give the pollster, fieldwork end date and sample size.
- **Improve the code, dashboards or documentation.** See "Ideas" at the end of [CLAUDE.md](CLAUDE.md) for the changes
  most likely to help.
- **Improve the model.** Read [MODEL.md](MODEL.md) first. Modelling changes need a full backtest (below).

## Setting up

```bash
git clone https://github.com/drds1/uk-election-forecast.git
cd uk-election-forecast
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q
```

Python 3.11 or later. Processed data and model outputs are committed, so the tests and both dashboards work straight
away with no downloads.

```bash
streamlit run app/streamlit_app.py      # the Streamlit app
python -m http.server -d site           # the static dashboard at localhost:8000
```

## Tests and coverage

Run the full suite before every commit, and add tests with every change.

```bash
python -m pytest -q                                          # 92 tests, about a minute
python -m pytest -q --cov=ukge --cov-report=term-missing      # with a coverage report (slower)
```

| File | What it checks |
|---|---|
| `tests/test_data.py` | Processed data against official results, and that outputs, the site and the map files agree |
| `tests/test_model.py` | No leakage of future data, the share draws, the Gibbs sampler and seat raking |
| `tests/test_national.py` | The poll average, the nation split and the polling-error fit, on synthetic inputs with known answers |
| `tests/test_geo.py` | Map geometry: shared borders, island dropping, winding and reproducible map files |
| `tests/test_pipeline.py` | The forecast run, the site build, Northern Ireland, the command line, the backtest and ingest helpers |
| `tests/test_status.py` | The status display, its lamp limits, one radar shape per seat in the right order, and accents that match no party |
| `tests/test_app.py` | Every section of the Streamlit app in both forecast modes, and a scenario run |
| `tests/conftest.py` | Fails the whole run if any test changes a committed file in `outputs/`, `site/` or `data/` |

Good tests here build a small input whose right answer you can work out by hand, or check a property that must always
hold (shares add up to 1, a range contains its middle, the 2017 result is 317 Conservative seats). Tests must not
download anything and must not write into the repository: use pytest's `tmp_path` and `monkeypatch`.

The download code in `ingest.py` is mostly untested on purpose, because testing it would mean calling outside
services. Its pure helpers and its safety checks are tested.

## Rules for every change

These are not style preferences. A change that breaks one will not be merged.

1. **No leakage.** A backtest for an election may use only results and polls dated before it. If you add an input,
   extend the leakage tests in `tests/test_model.py`.
2. **Backtest modelling changes.** Anything that changes the model needs `python -m ukge backtest` and a comparison
   with the current model on Brier score and coverage, as well as seats called, across all nine elections. Do not tune
   to one election. Put the before and after numbers in the pull request.
3. **Real data only.** Never invent, estimate or "fill in" a poll or a result. Every figure needs a public source,
   recorded in [DATA_LICENCES.md](DATA_LICENCES.md) if the source is new.
4. **Stay neutral.** Describe every party the same way, use party colours only for data, and never suggest how to vote.
5. **Label judgements.** Anything set by hand rather than estimated (the Great Yarmouth share, the Speaker, the assumed
   election date) stays labelled as a judgement in the code, the README and both dashboards.
6. **Keep outputs in step.** After `forecast` or `backtest`, run `python -m ukge site`. A test checks they match.
7. **Keep the maths guide in step.** If you change an equation or a constant, update [MODEL.md](MODEL.md) (and
   [STATS.md](STATS.md) if the error model changes), and run
   `python scripts/model_figures.py` if a chart depends on it.
8. **Keep the credit.** The "Six Fifty, by drds1" credit and licence lines stay on both dashboards and in the README.

## Style

- **British English** everywhere: code comments, docs, commit messages and the interface (colour, organise, licence as
  a noun, programme for anything other than software).
- **Plain sentences.** In docs and on the dashboards, avoid em dashes, colons and semicolons in running text.
- **Code.** Follow the existing style: short, direct functions with a docstring saying what and why. Shares are
  fractions (0 to 1) inside the model and percentages (0 to 100) in CSV, JSON and the interface.
- **Commits.** One logical change per commit, with a message whose first line says what changed and whose body says why.

## Proposing a change

1. Fork the repository and create a branch from `main`.
2. Make the change with tests, and run `python -m pytest -q`.
3. For a modelling change, run the backtest and record the results.
4. Open a pull request that explains what changed and why, how you checked it, and any effect on the forecast. Include
   screenshots for anything visible on a dashboard, in light and dark mode and at phone width.
5. The "tests" workflow must pass.

## Licensing of contributions

By contributing you agree that your contribution is licensed under the same terms as the project: code under the
[GNU AGPL v3.0 or later](LICENSE), and documentation, charts and other content under
[CC BY 4.0](LICENSE-CONTENT.md). You keep the copyright in your contribution. Only contribute work you have the right
to contribute, and do not add data whose licence does not allow it.
