"""Download public sources and turn them into tidy CSVs in data/processed.

Run:  python -m ukge ingest            (uses data/cache if present)
      python -m ukge ingest --refresh  (re-download everything)
"""
import json
import re
import sqlite3
import urllib.request
import warnings

import numpy as np
import pandas as pd

from .config import CACHE, DATA, DEMOGRAPHICS, ELECTION_DATES, ONS_BOUNDARIES, PARTIES, SOURCES

GB = PARTIES
NI_PARTIES = ["SF", "DUP", "APNI", "SDLP", "UUP", "TUV"]
ABBR = {"Con": "Con", "Lab": "Lab", "LD": "LD", "UKIP": "Ref", "BRX": "Ref", "RUK": "Ref",
        "Green": "Grn", "SNP": "SNP", "PC": "PC"}


def download(refresh=False, only=None):
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if only and name not in only:
            continue
        path = CACHE / name
        if path.exists() and not refresh:
            continue
        print("downloading", name)
        with urllib.request.urlopen(url, timeout=120) as r:
            body = r.read()
        if len(body) < 1000:
            raise RuntimeError(f"{name}: suspiciously small download ({len(body)} bytes)")
        path.write_bytes(body)


def _norm(s):
    return re.sub("[^a-z]", "", str(s).lower().replace("&", "and"))


def _region(s):
    return {"Eastern": "East of England", "East": "East of England"}.get(
        s, "Yorkshire and The Humber" if str(s).startswith("Yorkshire") else s)


# ---------------------------------------------------------------- results ---
def official_results():
    """2005 (notional) to 2024 from the House of Commons Library database."""
    con = sqlite3.connect(CACHE / "psephology.db")
    rows = pd.read_sql("""
        select e.id election_id, e.general_election_id geid, e.polling_on, e.valid_vote_count valid,
               el.population_count electorate, a.geographic_code seat_id, g.name seat,
               c.name nation, r.name region, p.abbreviation abbr,
               k.is_standing_as_commons_speaker spk, k.is_winning_candidacy won, k.vote_count votes,
               k.candidate_given_name || ' ' || k.candidate_family_name candidate
        from elections e
        join constituency_groups g on g.id = e.constituency_group_id
        join constituency_areas a on a.id = g.constituency_area_id
        join countries c on c.id = a.country_id
        left join english_regions r on r.id = a.english_region_id
        left join electorates el on el.id = e.electorate_id
        join candidacies k on k.election_id = e.id
        left join certifications z on z.candidacy_id = k.id and z.adjunct_to_certification_id is null
        left join political_parties p on p.id = z.political_party_id""", con)
    rows["region"] = rows.region.fillna(rows.nation)
    rows["votes"] = rows.votes.fillna(0)
    return rows


def _wide(rows, key):
    gb = rows[rows.nation != "Northern Ireland"].copy()
    gb["party"] = gb.abbr.map(ABBR).fillna("Oth")
    gb.loc[gb.spk == 1, "party"] = "Spk"
    idx = ["seat_id", "seat", "nation", "region"]
    v = gb.pivot_table(index=idx, columns="party", values="votes", aggfunc="sum").reindex(columns=GB + ["Spk"])
    out = v.fillna(0)
    # Best single "other" candidate decides whether an independent or minor party actually won.
    win = gb[gb.won == 1].drop_duplicates("seat_id").set_index("seat_id").party
    meta = gb.groupby(idx).agg(electorate=("electorate", "max"))
    out = out.join(meta).reset_index()
    out["winner"] = out.seat_id.map(win)
    out["oth_top"] = out.seat_id.map(gb[gb.party == "Oth"].groupby("seat_id").votes.max()).fillna(0)
    out.insert(0, "election", key)
    return out


def national_results(df):
    """GB vote shares back to 1950, used to learn how wrong national polls tend to be."""
    import pyreadr
    d = pyreadr.read_r(CACHE / "constituency_results.rda")["constituency_results"]
    d = d[d.region != "Northern Ireland"].drop_duplicates(["date", "constituency", "region", "con", "lab"])
    d["date"] = d["date"].astype(str)
    old = d[(d.date >= "1950") & (d.date < "1974")].groupby("date")[["con", "lab", "lib", "nat", "oth"]].sum()
    old = old.rename(columns={"con": "Con", "lab": "Lab", "lib": "LD", "oth": "Oth"}).drop(columns="nat").join(
        d.groupby("date").nat.sum().rename("SNP"))
    old.index = pd.Index([x[:4] for x in old.index], name="election")
    old["date"] = sorted(x for x in d.date.unique() if "1950" <= x < "1974")
    new = df[~df.election.str.endswith("n")].groupby("election")[GB].sum()
    new["date"] = new.index.map(ELECTION_DATES)
    out = pd.concat([old, new]).fillna(0).sort_values("date")
    out[GB] = out[GB].div(out[GB].sum(axis=1), axis=0) * 100
    out.reset_index()[["election", "date"] + GB].round(3).to_csv(DATA / "national_results.csv", index=False)


def historic_results():
    """1974-2005 from the Commons Library 1918-2019 file, as packaged in {britpol}."""
    import pyreadr
    d = pyreadr.read_r(CACHE / "constituency_results.rda")["constituency_results"]
    date = d["date"].astype(str)
    inv = {v: k for k, v in ELECTION_DATES.items()}
    d["election"] = date.map(inv)
    d = d[d.election.isin(["197402", "197410", "1979", "1983", "1987", "1992", "1997", "2001", "2005"])]
    d = d[d.region != "Northern Ireland"].copy()
    d["region"] = d.region.map(_region)
    d["k"] = d.constituency.map(_norm)
    d = d.drop_duplicates(["election", "k", "region"])
    d["seat_id"] = np.where(d.election.isin(["197402", "197410", "1979"]), "p74_" + d.pano.astype(str),
                            np.where(d.election.isin(["1983", "1987", "1992"]), "n83_", "n97_") + d.k)
    scot05 = (d.election == "2005") & (d.region == "Scotland")
    d.loc[scot05, "seat_id"] = d.loc[scot05, "ons"]
    d["nation"] = np.where(d.region.isin(["Scotland", "Wales"]), d.region, "England")
    out = pd.DataFrame({"election": d.election, "seat_id": d.seat_id, "seat": d.constituency,
                        "nation": d.nation, "region": d.region, "electorate": d.electorate,
                        "Con": d.con, "Lab": d.lab, "LD": d.lib, "Ref": 0.0, "Grn": 0.0,
                        "SNP": np.where(d.nation == "Scotland", d.nat, 0),
                        "PC": np.where(d.nation == "Wales", d.nat, 0), "Oth": d.oth, "Spk": 0.0})
    out[GB] = out[GB].fillna(0)
    out["winner"] = out[GB].idxmax(axis=1)
    out["oth_top"] = out.Oth
    return out


def build_byelections(rows):
    by = rows[rows.geid.isna() & (rows.nation != "Northern Ireland")].copy()
    parts = []
    for (d_, s_), g in by.groupby(["polling_on", "seat_id"]):
        t = _wide(g, "by")
        t["date"] = d_
        parts.append(t)
    by = pd.concat(parts)
    by["valid"] = by[GB + ["Spk"]].sum(axis=1)
    by.drop(columns="election").to_csv(DATA / "byelections.csv", index=False)
    print("by-elections:", len(by), "latest", by.date.max())


def build_results():
    rows = official_results()
    ge = {1: "2010", 2: "2015", 3: "2017", 4: "2019", 5: "2019n", 6: "2024", 7: "2005n"}
    frames = [historic_results()]
    for i, key in ge.items():
        frames.append(_wide(rows[rows.geid == i], key))
    df = pd.concat(frames, ignore_index=True)
    # Scotland was not redrawn in 2010, so its real 2005 result completes the 2005 notionals.
    s = df[(df.election == "2005") & (df.nation == "Scotland")].copy()
    s["election"] = "2005n"
    df = pd.concat([df, s], ignore_index=True)
    df["valid"] = df[GB + ["Spk"]].sum(axis=1)
    df = df[df.valid > 0]
    df.to_csv(DATA / "results.csv", index=False)

    national_results(df)
    names = rows[(rows.geid == 6) & (rows.won == 1)].drop_duplicates("seat_id")
    names[["seat_id", "seat", "candidate"]].to_csv(DATA / "mps_2024.csv", index=False)

    ni = rows[(rows.nation == "Northern Ireland") & rows.geid.notna()].copy()
    ni["party"] = ni.abbr.where(ni.abbr.isin(NI_PARTIES), "NIoth")
    # A lone independent winner (North Down 2010-2015, 2024) counts under NIoth.
    ni["election"] = ni.geid.map(ge)
    w = ni.pivot_table(index=["election", "seat_id", "seat"], columns="party", values="votes",
                       aggfunc="sum").fillna(0)
    w = w.join(ni.groupby(["election", "seat_id", "seat"]).electorate.max()).reset_index()
    w.to_csv(DATA / "results_ni.csv", index=False)

    build_byelections(rows)
    print("results:", df.groupby("election").size().to_dict())


# ----------------------------------------------------------- demographics ---
def build_demographics():
    import pyreadr
    c = pyreadr.read_r(CACHE / "census_11.rda")["census_11"]
    lv = pyreadr.read_r(CACHE / "leave_11.rda")["leave_votes_west"].set_index("ons_const_id").figure_to_use
    a = pd.DataFrame({
        "seat_id": c.ons_const_id, "nation": c.country,
        "degree": c.qual_level_4,
        "age65": c.age_65_to_74 + c.age_75_to_84 + c.age_85_to_89 + c.age_90_plus,
        "age20_29": c.age_20_to_24 + c.age_25_to_29, "owner": c.house_owned,
        "social_rent": c.house_social, "routine": c.nssecsemi_routine + c.nssecroutine,
        "student": c.fulltime_student, "muslim": c.muslim, "white_british": c.ethnicity_white_british,
        "density": np.log(c.population_density.clip(lower=0.05)),
        "leave": c.ons_const_id.map(lv) * 100})
    a.insert(0, "boundaries", "2010")

    d = pd.read_csv(CACHE / "census_21.csv", encoding="latin1")
    g = lambda *cols: d[[f"c21{x}" for x in cols]].sum(axis=1, min_count=1)
    b = pd.DataFrame({
        "seat_id": d.ONSConstID, "nation": d.Country,
        "degree": g("QualLevel4"), "age65": g("Age65to69", "Age70to74", "Age75to79", "Age80to84", "Age85plus"),
        "age20_29": g("Age20to24", "Age25to29"), "owner": g("HouseOutright", "HouseMortgage"),
        "social_rent": g("HouseSocialLA", "HouseSocialOther"), "routine": g("NSSECSemiRoutine", "NSSECRoutine"),
        "student": g("NSSECFulltimeStudent"),
        "muslim": g(*[x[3:] for x in d.columns if x.startswith("c21") and "Muslim" in x]),
        "white_british": g("EthnicityWhiteBritish"),
        "density": np.log(d.c21PopulationDensity.clip(lower=0.05)), "leave": d.HanrettyLeave})
    # The main census file has no tenure, qualifications or density for Scotland; fill from NRS
    # tables aggregated by seat, and work density out from the published boundary.
    extra = {r["gss"]: r["census"] for r in json.loads((CACHE / "seats_2024.json").read_text())["results"]
             if r["country"] == "Scotland"}
    area = {f["properties"]["gss"]: _km2(f["geometry"])
            for f in json.loads((CACHE / "boundaries.geojson").read_text())["features"]}
    sc = b.nation == "Scotland"
    b.loc[sc, "owner"] = b.seat_id[sc].map(lambda s: extra[s]["ownerOccupiedShare"] * 100)
    b.loc[sc, "degree"] = b.seat_id[sc].map(lambda s: extra[s]["scotlandDegreeShare"] * 100)
    b.loc[sc, "density"] = b.seat_id[sc].map(lambda s: np.log(extra[s]["population"] / area[s] / 100))
    b.insert(0, "boundaries", "2024")
    df = pd.concat([a, b], ignore_index=True)
    # Standardise within nation: the coefficients describe differences between seats in the same
    # nation, and the Scottish census publishes several variables differently (some not at all).
    z = df.groupby(["boundaries", "nation"])[DEMOGRAPHICS].transform(lambda x: (x - x.mean()) / x.std())
    df[DEMOGRAPHICS] = z.clip(-4, 4).fillna(0).round(4)
    miss = z.isna().groupby([df.boundaries, df.nation]).mean()
    print("demographics missing (filled with nation mean):\n", miss.loc[:, (miss > 0).any()].round(2))
    df.to_csv(DATA / "demographics.csv", index=False)


# ------------------------------------------------------------------ polls ---
def _pollbase_xlsx():
    import openpyxl
    warnings.filterwarnings("ignore", module="openpyxl")
    wb = openpyxl.load_workbook(CACHE / "PollBase.xlsx", data_only=True)
    out = []
    for sheet in ["10-15", "15-17", "17-19", "19-"]:
        it = wb[sheet].iter_rows(values_only=True)
        head = [str(h).strip() if h is not None else "" for h in next(it)]
        col = {h.lower(): i for i, h in reversed(list(enumerate(head[:22])))}
        for r in it:
            d = r[3]
            if not hasattr(d, "year"):
                continue
            get = lambda k: r[col[k]] if k in col and isinstance(r[col[k]], (int, float)) else np.nan
            ref = np.nansum([get("ukip"), get("bxp")]) if not np.isnan([get("ukip"), get("bxp")]).all() else np.nan
            out.append(dict(end=pd.Timestamp(d), pollster=r[col["polling"]] if "polling" in col else r[5],
                            Con=get("con"), Lab=get("lab"), LD=get("ld"), Ref=ref, Grn=get("green")))
    return pd.DataFrame(out).dropna(subset=["Con", "Lab"])


def build_polls():
    import pyreadr
    pb = pyreadr.read_r(CACHE / "pollbase.rda")["pollbase"]
    a = pd.DataFrame({"end": pd.to_datetime(pb["end"].astype(str)), "pollster": pb.pollster, "n": pb.n,
                      "Con": pb.con * 100, "Lab": pb.lab * 100, "LD": pb.lib * 100})
    a = a[(a.end >= "1950-03-01") & (a.end < "2010-05-07")]
    b = _pollbase_xlsx()
    h = pd.concat([a, b[b.end < "2020-01-01"], pd.read_csv(CACHE.parent / "manual/polls_2024_final.csv", parse_dates=["end"])])
    # In-poll "election result" rows would leak the answer.
    h = h[~h.pollster.astype(str).str.contains("result|election", case=False)]
    h.sort_values("end").to_csv(DATA / "polls_history.csv", index=False)
    build_current_polls()
    print("historic polls:", len(h))


def build_current_polls():
    p = pd.read_csv(CACHE / "polls_archive.csv")
    p = p[(p.is_mrp == False) & p.area.isin(["GB", "UK"])]  # noqa: E712
    ren = {"fieldwork_start": "start", "fieldwork_end": "end", "sample_size": "n", "lab": "Lab", "con": "Con",
           "ld": "LD", "reform": "Ref", "green": "Grn", "snp": "SNP", "pc": "PC", "others": "Oth", "rb": "RB"}
    p = p.rename(columns=ren)[["pollster", "start", "end", "n", "Con", "Lab", "LD", "Ref", "Grn", "SNP", "PC", "Oth", "RB"]]
    ok = p[["Con", "Lab", "LD", "Ref", "Grn"]].sum(axis=1).between(75, 101) & (p.end > "2024-07-04")
    if len(p) < 300 or ok.mean() < 0.97:
        raise RuntimeError("current polls failed sanity checks; keeping the previous file")
    p[ok].sort_values("end").to_csv(DATA / "polls_current.csv", index=False)
    print("current polls:", int(ok.sum()), "latest", p.end.max())


# -------------------------------------------------------------- geography ---
def build_geo():
    g = json.loads((CACHE / "boundaries.geojson").read_text())

    def rnd(x):
        return [rnd(i) for i in x] if isinstance(x[0], list) else [round(x[0], 4), round(x[1], 4)]
    feats, cent = [], []
    for f in g["features"]:
        geom = f["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        polys = [[rnd(ring) for ring in poly if len(ring) > 3] for poly in polys]
        big = max(polys, key=lambda q: _area(q[0]))
        cent.append((f["properties"]["gss"], *np.mean(big[0], axis=0)))
        feats.append({"type": "Feature", "id": f["properties"]["gss"],
                      "properties": {"seat": f["properties"]["name"]},
                      "geometry": {"type": "MultiPolygon", "coordinates": polys}})
    (DATA / "boundaries_2024.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    c = pd.DataFrame(cent, columns=["seat_id", "lon", "lat"])
    cartogram(c).to_csv(DATA / "cartogram.csv", index=False)


def build_map(refresh=False):
    """Boundaries for the geographic maps, from the ONS. Shared borders stay identical after simplifying."""
    from urllib.parse import urlencode

    from .geo import MAP_SOURCE, to_geojson
    raw = CACHE / "boundaries_ons_bgc.geojson"
    if refresh or not raw.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        feats = []
        while True:
            q = dict(where="1=1", outFields="PCON24CD,PCON24NM", outSR=4326, f="geojson", orderByFields="FID",
                     resultOffset=len(feats), resultRecordCount=100)
            print("downloading ONS boundaries from", len(feats))
            with urllib.request.urlopen(ONS_BOUNDARIES + "?" + urlencode(q), timeout=300) as r:
                page = json.loads(r.read())["features"]
            feats += page
            if len(page) < 100:
                break
        raw.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    feats = json.loads(raw.read_text())["features"]
    feats = [{**f, "id": f["properties"]["PCON24CD"], "properties": {"seat": f["properties"]["PCON24NM"]}} for f in feats]
    if len(feats) != 650 or len({f["id"] for f in feats}) != 650:
        raise RuntimeError(f"expected 650 distinct ONS boundaries, got {len(feats)}")
    MAP_SOURCE.write_text(json.dumps(to_geojson(feats), separators=(",", ":"), ensure_ascii=False) + "\n")
    print("map boundaries:", MAP_SOURCE.stat().st_size // 1024, "KB")


def _area(ring):
    r = np.array(ring)
    return abs(np.dot(r[:-1, 0], r[1:, 1]) - np.dot(r[1:, 0], r[:-1, 1])) / 2


def _km2(geom):
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    lat = np.radians(np.mean(np.array(polys[0][0])[:, 1]))
    return sum(_area(q[0]) for q in polys) * 111.2 ** 2 * np.cos(lat)


def cartogram(c, r=1.0, iters=1100):
    """One equal circle per seat: push overlapping circles apart, pull neighbours together (Dorling)."""
    from scipy.spatial import cKDTree
    xy0 = np.c_[(c.lon + 2) * np.cos(np.radians(54)), c.lat - 54]
    xy0 = xy0 * 9.0
    x = xy0 + np.random.default_rng(0).normal(0, 1e-3, xy0.shape)
    nb = cKDTree(xy0).query(xy0, k=7)[1][:, 1:]
    for t in range(iters):
        pull = 0.10 * (1 - t / iters) + 0.004
        x += pull * 0.5 * (xy0 - x)
        mean_nb = x[nb].mean(1)
        x += pull * 0.45 * (mean_nb - x)
        for _ in range(6):
            pairs = cKDTree(x).query_pairs(2 * r, output_type="ndarray")
            if not len(pairs):
                break
            d = x[pairs[:, 0]] - x[pairs[:, 1]]
            dist = np.linalg.norm(d, axis=1) + 1e-9
            push = (d / dist[:, None]) * ((2 * r - dist) / 2)[:, None]
            mv, cnt = np.zeros_like(x), np.zeros(len(x))
            np.add.at(mv, pairs[:, 0], push)
            np.add.at(mv, pairs[:, 1], -push)
            np.add.at(cnt, pairs.ravel(), 1)
            x += mv / np.maximum(cnt, 1)[:, None] * 1.3
    out = c.copy()
    out["x"], out["y"] = x[:, 0].round(2), x[:, 1].round(2)
    return out


def run(refresh=False, polls_only=False, map_only=False):
    DATA.mkdir(parents=True, exist_ok=True)
    if map_only:
        build_map(refresh)
        return
    if polls_only:
        download(refresh=True, only=["polls_archive.csv", "psephology.db"])
        build_current_polls()
        build_byelections(official_results())
        return
    download(refresh)
    build_results()
    build_demographics()
    build_polls()
    build_geo()
    build_map(refresh)
