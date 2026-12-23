# Data sources and licences

The code is licensed under the GNU AGPL v3.0 or later ([LICENSE](LICENSE)), and the project's own forecasts, charts
and writing under CC BY 4.0 ([LICENSE-CONTENT.md](LICENSE-CONTENT.md)). The data below keeps its own terms.

| Data | Source | Terms |
|---|---|---|
| Results 2010-2024, by-elections, notional 2005 and 2019 | [UK Parliament psephology database](https://github.com/ukparliament/psephology-datasette) | Open Parliament Licence v3.0 |
| Results 1950-2005 | House of Commons Library CBP-8647, as packaged in [britpol](https://github.com/jackobailey/britpol) | Library data: Open Parliament Licence. Package: GPL-3 |
| Polls 1950-2019 | [PollBase](https://www.markpack.org.uk/opinion-polls/) by Mark Pack, via britpol | Credit Mark Pack |
| Final 2024 polls; Scottish and Welsh polls to 2024 | Wikipedia polling articles, entered by hand in `data/manual` | CC BY-SA 4.0 |
| Current polls | Wikipedia, collected by [SamHusbands21/uk-polling-model](https://github.com/SamHusbands21/uk-polling-model) | Wikipedia content CC BY-SA 4.0. That repo states no licence of its own |
| Scottish and Welsh polls, 2026 | [PollCheck](https://www.pollcheck.co.uk/) listings of published polls | Figures credited to each pollster |
| Census 2021/22 by 2024 seat | [Ralph Scott](https://github.com/ralphascott/UKGE24_wpc_census_summaries) | CC BY-SA 4.0; census data under OGL v3 |
| Census 2011 by 2010 seat, Leave estimates | [parlitools](https://github.com/evanodell/parlitools); Leave estimates by Chris Hanretty | See the package; census under OGL |
| 2024 constituency boundaries for the maps | [ONS Open Geography Portal](https://geoportal.statistics.gov.uk/), Westminster Parliamentary Constituencies (July 2024) Boundaries UK BGC | Open Government Licence v3.0. Source: Office for National Statistics licensed under the OGL. Contains OS data © Crown copyright and database right 2024. Northern Ireland boundaries contain LPS Intellectual Property © Crown copyright and database right 2024 |
| Scottish tenure and qualifications; simplified 2024 boundaries | [gennytracks](https://github.com/NathanielJames97/gennytracks); NRS; boundaries from Automatic Knowledge | OGL; boundaries CC BY 4.0. Contains OS data (Crown copyright) |

## Fonts

The Streamlit app ships the Archivo typeface (`app/static/Archivo.ttf`), copyright 2020 The Archivo Project Authors,
under the SIL Open Font License 1.1 (`app/static/Archivo-OFL.txt`).

`data/processed` contains derivatives of CC BY-SA material, so treat that folder as CC BY-SA 4.0.
