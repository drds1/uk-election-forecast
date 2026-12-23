"""Single place for paths, party codes and modelling constants."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "cache"          # raw downloads, git-ignored
DATA = ROOT / "data" / "processed"       # tidy inputs, committed
MANUAL = ROOT / "data" / "manual"        # hand-entered, sourced inputs, committed
OUT = ROOT / "outputs"                   # model outputs read by both dashboards

# "Ref" is a party *family*: UKIP (2010-17), UKIP + Brexit Party (2019), Reform UK (2024-).
PARTIES = ["Con", "Lab", "LD", "Ref", "Grn", "SNP", "PC", "Oth"]
NATIONS = ["England", "Scotland", "Wales"]
NI_PARTIES = ["SF", "DUP", "APNI", "SDLP", "UUP", "TUV", "NIoth"]
# Every code that can win a seat, in display order: GB parties, Restore Britain, the Speaker, then Northern Ireland.
ALL = ["Con", "Lab", "LD", "Ref", "Grn", "SNP", "PC", "RB", "Oth", "Spk"] + NI_PARTIES
SEEDS = {"forecast": 20261222, "backtest": 7}

NAMES = {
    "Con": "Conservative", "Lab": "Labour", "LD": "Liberal Democrat", "Ref": "Reform UK",
    "Grn": "Green", "SNP": "SNP", "PC": "Plaid Cymru", "RB": "Restore Britain",
    "Oth": "Independent / other", "Spk": "Speaker", "SF": "Sinn Féin", "DUP": "DUP",
    "APNI": "Alliance", "SDLP": "SDLP", "UUP": "UUP", "TUV": "TUV", "NIoth": "NI other",
}

MAJORITY = 326
# The law sets the latest possible date (15 Aug 2029). The working assumption is the first
# Thursday in May 2029, five weeks after the usual end-of-term dissolution. Change it here.
ASSUMED_ELECTION = "2029-05-03"

ELECTION_DATES = {
    "197402": "1974-02-28", "197410": "1974-10-10", "1979": "1979-05-03", "1983": "1983-06-09",
    "1987": "1987-06-11", "1992": "1992-04-09", "1997": "1997-05-01", "2001": "2001-06-07",
    "2005": "2005-05-05", "2010": "2010-05-06", "2015": "2015-05-07", "2017": "2017-06-08",
    "2019": "2019-12-12", "2024": "2024-07-04",
}

# Pairs of consecutive elections fought (or re-estimated) on the *same* boundaries.
PAIRS = [("197402", "197410"), ("197410", "1979"), ("1983", "1987"), ("1987", "1992"),
         ("1997", "2001"), ("2001", "2005"), ("2005", "2010"), ("2010", "2015"),
         ("2015", "2017"), ("2017", "2019"), ("2019", "2024")]
BACKTESTS = ["1987", "1992", "2001", "2005", "2010", "2015", "2017", "2019", "2024"]

DEMOGRAPHICS = ["degree", "age65", "age20_29", "owner", "social_rent", "routine", "student",
                "muslim", "white_british", "density", "leave"]

_GH = "https://raw.githubusercontent.com"
SOURCES = {
    "psephology.db": f"{_GH}/ukparliament/psephology-datasette/main/psephology.db",
    "polls_archive.csv": f"{_GH}/SamHusbands21/uk-polling-model/master/history/polls_archive.csv",
    "constituency_results.rda": f"{_GH}/jackobailey/britpol/master/data/constituency_results.rda",
    "pollbase.rda": f"{_GH}/jackobailey/britpol/master/data/pollbase.rda",
    "PollBase.xlsx": f"{_GH}/jackobailey/britpol/master/inst/extdata/PollBase-Q4-2020.xlsx",
    "census_11.rda": f"{_GH}/cran/parlitools/master/data/census_11.rda",
    "leave_11.rda": f"{_GH}/cran/parlitools/master/data/leave_votes_west.rda",
    "census_21.csv": f"{_GH}/ralphascott/UKGE24_wpc_census_summaries/main/"
                     "2024-UK-General-Election-Census-Constituency-Summaries-File-v1.1.csv",
    "seats_2024.json": f"{_GH}/NathanielJames97/gennytracks/main/public/data/lab-releases/v1/2024.json",
    "boundaries.geojson": f"{_GH}/NathanielJames97/gennytracks/main/public/data/lab-releases/v1/"
                          "2024-boundaries.geojson",
}
# ONS 2024 constituency boundaries, generalised (20 m) and clipped to the coastline, all four nations.
# Open Government Licence. Used only for the geographic maps (`ingest --map-only`), not by the model.
ONS_BOUNDARIES = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                  "Westminster_Parliamentary_Constituencies_July_2024_Boundaries_UK_BGC/FeatureServer/0/query")
