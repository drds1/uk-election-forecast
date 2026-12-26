"""Interactive dashboard. Run: streamlit run app/streamlit_app.py"""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _fresh_package():
    """Streamlit reloads this script when the repo changes, but not the ukge package it imports from src/. A long-running
    server (Streamlit Community Cloud, after a push) would keep the old code and fail on anything new. When the package's
    source changes, drop the old modules and the caches built from them."""
    import hashlib
    stamp = hashlib.sha256(b"".join(f.read_bytes() for f in sorted((ROOT / "src" / "ukge").glob("*.[pj][ys]")))).hexdigest()
    loaded = [m for m in sys.modules if m == "ukge" or m.startswith("ukge.")]
    previous = getattr(sys, "_ukge_stamp", None)
    # Only when this server has seen different source before. A first run keeps whatever is already imported, which
    # matters when the app shares a process with other code, as it does under pytest.
    if loaded and previous is not None and previous != stamp:
        for name in loaded:
            del sys.modules[name]
        st.cache_data.clear()
        st.cache_resource.clear()
    sys._ukge_stamp = stamp


_fresh_package()
from ukge.config import ALL, DATA, MAJORITY, NATIONS, OUT, PARTIES, SEEDS  # noqa: E402
from ukge import status  # noqa: E402

COL = {"Con": "#0063BA", "Lab": "#E4003B", "LD": "#F29100", "Ref": "#12B6CF", "Grn": "#02964F", "SNP": "#D9B700",
       "PC": "#3F8F86", "RB": "#5A5FB0", "Oth": "#8B9197", "Spk": "#6B7278", "SF": "#3E7A72", "DUP": "#D46A4C",
       "APNI": "#E2B322", "SDLP": "#2AA82C", "UUP": "#48A5EE", "TUV": "#4C78A8", "NIoth": "#8B9197"}
MAIN = ["Lab", "Con", "Ref", "LD", "Grn"]
st.set_page_config("Six Fifty · UK general election forecast", page_icon=str(ROOT / "app" / "static" / "icon.png"), layout="wide")
SITE, REPO = "https://drds1.github.io/uk-election-forecast/", "https://github.com/drds1/uk-election-forecast"
# The logo is used as a CSS mask filled with the page's text colour, so it suits light and dark themes.
# (Streamlit strips inline SVG from HTML.)
import base64  # noqa: E402
LOGO_URL = "data:image/svg+xml;base64," + base64.b64encode((ROOT / "docs" / "img" / "logo-light.svg").read_bytes()).decode()
STYLE = """<style>
.sf-head{display:flex;justify-content:space-between;align-items:flex-end;gap:14px 24px;flex-wrap:wrap;padding:4px 0 16px;
  border-bottom:6px solid currentColor;margin-bottom:6px}
.sf-brand{display:flex;align-items:center;gap:16px}
.sf-logo{width:82px;height:42px;flex:none;background:currentColor;-webkit-mask:url(LOGO) center/contain no-repeat;mask:url(LOGO) center/contain no-repeat}
.sf-name{font-family:Archivo,Arial,sans-serif;font-weight:800;font-stretch:112%;font-size:42px;line-height:1;letter-spacing:-.01em}
.sf-tag{font-size:15px;opacity:.72;margin-top:6px}
.sf-links{display:flex;gap:8px;flex-wrap:wrap}
.sf-links a{border:1.5px solid currentColor;border-radius:6px;padding:7px 13px;font-weight:650;font-size:14px;text-decoration:none;
  color:inherit;white-space:nowrap}
.sf-links a:hover{background:rgba(128,128,128,.12)}
.sf-headline{font-family:Archivo,Arial,sans-serif;font-weight:800;font-stretch:112%;font-size:clamp(26px,3.2vw,38px);line-height:1.1;
  margin:18px 0 4px;text-wrap:balance}
.sf-foot{border-top:2px solid currentColor;margin-top:28px;padding-top:14px;font-size:13.5px;line-height:1.6;color:inherit}
.sf-foot a{color:inherit}
[data-testid="stApp"]{isolation:isolate}  /* keeps the background display in front of the page colour, behind the content */
</style>""".replace("LOGO", LOGO_URL)


@st.cache_data
def load(stamp):
    s = json.loads((OUT / "summary.json").read_text())
    return s, pd.read_csv(OUT / "seats.csv", keep_default_na=False), json.loads((OUT / "backtest.json").read_text()), \
        pd.read_csv(OUT / "poll_trend.csv", parse_dates=["date"]), pd.read_csv(OUT / "history.csv", parse_dates=["date"]), \
        pd.read_csv(OUT / "house_effects.csv"), pd.read_csv(DATA / "cartogram.csv")


@st.cache_data
def shapes(stamp):
    """2024 boundaries for the map, simplified ahead of time by `python -m ukge site` (see ukge.geo)."""
    return json.loads((OUT / "map_shapes.geojson").read_text())


@st.cache_resource(show_spinner="Loading the constituency model")
def models():
    """The models fitted by the latest forecast run. Refitting here would take minutes on a small cloud machine."""
    from ukge.simulate import load_models, train
    path = OUT / "models.npz"
    return load_models(path) if path.exists() else train("next", seed=SEEDS["forecast"])


S, SEATS, BT, TREND, HIST, HOUSE, XY = load((OUT / "summary.json").stat().st_mtime)
META, NAMES = S["meta"], S["meta"]["names"]
nm = lambda p: NAMES.get(p, p)

st.html(STYLE + f"""<div class="sf-head"><div class="sf-brand"><div class="sf-logo"></div><div><div class="sf-name">Six Fifty</div>
<div class="sf-tag">UK general election forecast, every seat and every simulation · by drds1</div></div></div>
<nav class="sf-links"><a href="{SITE}" target="_blank">Dashboard</a><a href="{REPO}/blob/main/MODEL.md" target="_blank">How it works</a>
<a href="{REPO}" target="_blank">GitHub</a></nav></div>""")

ELECTION = f"{pd.Timestamp(META['assumed_election']):%B %Y}"
mode = st.segmented_control("Forecast", ["now", "election"], default="now", key="mode",
                            format_func=lambda m: "If the vote were now" if m == "now" else f"Projected to {ELECTION}") or "now"
F = S["forecasts"][mode]
D = SEATS[SEATS["mode"] == mode].copy()
D["Favourite"], D["Held by"] = D.winner.map(nm), D.holder.map(nm)
D["Chance"] = D.win_prob
moving = st.session_state.get("motion", True)
st.html(f'{status.CSS}<div class="{"" if moving else "st-still"}">{status.strip(META, F, D, BT, TREND, HIST, date.today())}'
        '<button type="button" class="st-show" data-st-show>Full screen display</button></div>')
# Only our own figures go into this script, never anything a visitor types.
# The radar's map shapes (about 100 KB) go with the first run only. The display keeps them for later updates.
st.html(status.script(status.display(S, mode, D, BT, TREND, HIST, HOUSE, geo="geo_sent" not in st.session_state), moving),
        unsafe_allow_javascript=True)
st.session_state["geo_sent"] = True
st.toggle("Animate the status display", value=True, key="motion")


# The page's own colours (.streamlit/config.toml), for charts that draw their own background.
DARK = st.context.theme.type == "dark"
BACK, FAINT, EDGE = ("#101214", "#1b1f22", "#33393e") if DARK else ("#ffffff", "#f1f2f3", "#c5cacd")
# The seating order on both dashboards' parliament charts (BENCH in site/index.html).
BENCH = ["SF", "SDLP", "PC", "SNP", "Grn", "Lab", "LD", "APNI", "Spk", "Oth", "NIoth", "UUP", "Con", "DUP", "TUV", "Ref", "RB"]
CHAMBER = """<style>
.hc{container-type:inline-size;max-width:1020px;margin:4px auto 10px}.hc-in{position:relative;aspect-ratio:35/14.8;background:BACK}
.hc i{position:absolute;width:1.37%;aspect-ratio:1;border-radius:50%;transform:translate(-50%,-50%)}
.hc span{position:absolute;font-weight:700;white-space:nowrap;line-height:1;font-size:max(1.5cqw,10px);transform:translate(var(--s,-50%),-50%)}
.hc .hc-n{font-weight:800;font-size:4.9cqw;left:50%;top:87%}.hc .hc-t{font-weight:400;font-size:max(1.7cqw,9px);left:50%;top:98%}
.hc em{font-style:normal}.hc .hc-s{display:none}
@container (max-width:560px){.hc .hc-small,.hc .hc-l{display:none}.hc .hc-s{display:inline}}
</style>"""


def chamber(seats):
    """The average chamber as 650 dots, one per seat, laid out exactly as on the static dashboard."""
    mean = [seats[p]["mean"] for p in BENCH]
    count = [int(m) for m in mean]
    for i in sorted(range(len(BENCH)), key=lambda i: count[i] - mean[i])[:650 - sum(count)]:
        count[i] += 1                                    # the largest remainders round up, so the dots add up to 650
    radii = [5.2 + i * .62 for i in range(13)]
    row = [int(650 * r / sum(radii) + .5) for r in radii]
    row[-1] += 650 - sum(row)
    dots = sorted(((np.pi * (1 - k / (n - 1)), r) for r, n in zip(radii, row) for k in range(n)), key=lambda d: -d[0])
    spot = lambda angle, r: f"left:{50 + np.cos(angle) * r / .35:.2f}%;top:{(14.2 - np.sin(angle) * r) / .148:.2f}%"
    html, at = [], 0
    for p, n in zip(BENCH, count):
        html += [f'<i style="{spot(*d)};background:{COL[p]}" title="{nm(p)}: {n} on average"></i>' for d in dots[at:at + n]]
        if n >= 25:
            angle = dots[at + n // 2][0]
            side = "-50%" if abs(np.cos(angle)) < .25 else "-100%" if np.cos(angle) < 0 else "0%"
            html.append(f'<span{"" if n >= 60 else " class=hc-small"} style="{spot(angle, 13.3)};--s:{side}">'
                        f'<em class=hc-l>{"Lib Dem" if p == "LD" else nm(p)}</em><em class=hc-s>{status.SHORT.get(p, p)}</em> {n}</span>')
        at += n
    label = ", ".join(f"{nm(p)} {n}" for p, n in zip(BENCH, count) if n)
    # The solid background hides the moving one, which could be misread as seats.
    return (f'{CHAMBER.replace("BACK", BACK)}<div class="hc"><div class="hc-in" role="img" aria-label="Parliament chart of average seats. {label}">{"".join(html)}'
            f'<span class="hc-n">650</span><span class="hc-t">seats, 326 to win</span></div></div>')


def headline(f, now):
    """The same wording rules as the static dashboard's headline."""
    big = max(f["largest"], key=f["largest"].get)
    n, m, sure = nm(big), f["majority"][big], "would" if f["largest"][big] > .8 else "might"
    if m > .75:
        return f"{n} {'would probably' if now else 'is likely to'} win a majority"
    if m > .5:
        return f"{n} is more likely than not to win a majority"
    aux = f"{sure} be the largest party" if now else f"{'is favoured' if sure == 'would' else 'is narrowly favoured'} to be the largest party"
    return f"{n} {aux}, but {'a majority looks unlikely' if m < .2 else 'a majority is less likely than not'}"


st.html(f'<div class="sf-headline">{headline(F, mode == "now")}</div>')
st.caption(f"Based on {META['n_polls']} polls up to {pd.Timestamp(META['polls_to']):%-d %B %Y} and {F['draws']:,} simulated elections. "
           + ("A snapshot of opinion, not a prediction of the next election." if mode == "now"
              else "Assumes a vote in " + ELECTION + ". The date is an assumption and the uncertainty is large."))
# Only the chosen section is built. Tabs would rebuild every section, the map included, on every click, which made
# the app crawl on Streamlit Community Cloud.
SECTIONS = ["Parliament", "Map", "Constituencies", "Regions", "Scenario", "Polls", "Backtest"]
section = st.segmented_control("Explore", SECTIONS, default="Parliament", key="section") or "Parliament"

if section == "Parliament":
    c = st.columns(4)
    with c[0].container(border=True, height="stretch"):
        st.metric("Hung parliament", f"{F['hung']:.0%}")
        st.caption("Chance that no party reaches 326 seats.")
    for x, p in zip(c[1:], sorted(["Lab", "Con", "Ref"], key=lambda p: -F["seats"][p]["median"])):
        q = F["seats"][p]
        with x.container(border=True, height="stretch"):
            # Changes are shown in grey: red and green would read as bad and good, which is not neutral.
            st.metric(f"{nm(p)} seats", q["median"], f"{q['median'] - META['seats2024'].get(p, 0):+d} on 2024", delta_color="off")
            st.caption(f"90% range {q['lo']} to {q['hi']}. Majority chance {F['majority'][p]:.0%}.")
    st.subheader("What the Commons could look like")
    st.caption(f"One dot per seat, averaging every simulation. No single simulation looks exactly like it, and {F['hung']:.0%} end with no party on 326.")
    st.html(chamber(F["seats"]))
    st.subheader("Middle outcome and range")
    show = [p for p in ALL if F["seats"][p]["hi"] > 0]
    t = pd.DataFrame([dict(Party=nm(p), code=p, **F["seats"][p], y24=META["seats2024"].get(p, 0), vote=F["vote"].get(p, {}).get("mean")) for p in show])
    big = t[t.hi >= 5].iloc[::-1]
    fig = go.Figure(go.Bar(x=big["median"], y=big.Party, orientation="h", marker_color=big.code.map(COL), text=big["median"], textposition="inside", insidetextanchor="start",
                           error_x=dict(type="data", symmetric=False, array=big.hi - big["median"], arrayminus=big["median"] - big.lo, color="#888"),
                           hovertemplate="%{y}: %{x} seats<extra></extra>"))
    fig.add_vline(MAJORITY, line_dash="dash", line_color="#8b9197", annotation_text="326 for a majority")
    fig.update_layout(height=430, margin=dict(l=0, r=0, t=30, b=0), xaxis_title="Seats: middle outcome and 90% range")
    st.plotly_chart(fig, width="stretch")
    a, b = st.columns(2)
    a.dataframe(t.rename(columns={"median": "Middle", "lo": "Low (5%)", "hi": "High (95%)", "y24": "2024", "vote": "GB vote %"})
                [["Party", "2024", "Low (5%)", "Middle", "High (95%)", "GB vote %"]], hide_index=True, width="stretch")
    b.write("**Chance that parties' seats add up to 326**")
    b.dataframe(pd.DataFrame([{"Combination": k["name"], "Chance": k["prob"], "Middle seats": k["median"]} for k in F["coalitions"]]).sort_values("Chance", ascending=False),
                hide_index=True, width="stretch", column_config={"Chance": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
    b.caption("Arithmetic only. It does not mean these parties would work together. Sinn Féin does not take its seats, so a working majority is slightly lower.")

if section == "Map":
    a, b = st.columns(2)
    kind = a.segmented_control("Map", ["Geographic", "Equal seats"], default="Geographic", key="kind") or "Geographic"
    by = b.selectbox("Colour by", ["Favourite"] + [f"{nm(p)} vote share" for p in MAIN + ["SNP", "PC"]])
    M = D.merge(XY[["seat_id", "x", "y"]], on="seat_id")
    share = None if by == "Favourite" else [p for p in ALL if by.startswith(nm(p))][0]
    if kind == "Geographic":
        pc = lambda x: "over 99%" if x >= .995 else "under 1%" if 0 < x < .01 else f"{x:.0%}"
        cd = np.c_[M.seat, M.Favourite, M.Chance.map(pc), M["Held by"]]
        tip = "<b>%{customdata[0]}</b><br>%{customdata[1]} %{customdata[2]}<br>Held by %{customdata[3]}<extra></extra>"
        line = dict(width=.4, color=BACK)
        if share is None:
            # One trace for all seats (one per party would send the boundaries once per party). Plotly ignores
            # per-seat opacity on choropleths, so closer contests are drawn in a colour mixed towards the background.
            def pale(hexc, a):
                c, back = (np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) for h in (hexc, BACK))
                return "#%02x%02x%02x" % tuple(np.rint(a * c + (1 - a) * back).astype(int))
            level = np.where(M.win_prob >= .8, 1, np.where(M.win_prob >= .6, .68, .38))
            keys = sorted(set(zip(M.winner, level)), key=lambda k: (ALL.index(k[0]), -k[1]))
            code = np.array([keys.index(k) for k in zip(M.winner, level)])
            n = len(keys)
            scale = [x for i, (p, a) in enumerate(keys) for x in ([i / n, pale(COL[p], a)], [(i + 1) / n, pale(COL[p], a)])]
            traces = [go.Choropleth(geojson=shapes((OUT / "map_shapes.geojson").stat().st_mtime), locations=M.seat_id, featureidkey="id", z=code, zmin=-.5, zmax=n - .5,
                                    colorscale=scale, showscale=False, marker=dict(line=line),
                                    customdata=cd, hovertemplate=tip, showlegend=False)]
            traces += [go.Scattergeo(lon=[None], lat=[None], mode="markers", name=nm(p), marker=dict(size=11, symbol="square", color=COL[p]))
                       for p in ALL if (M.winner == p).any()]
        else:
            traces = [go.Choropleth(geojson=shapes((OUT / "map_shapes.geojson").stat().st_mtime), locations=M.seat_id, featureidkey="id", z=M[f"v_{share}"],
                                    colorscale=[FAINT, COL[share]], zmin=0, colorbar=dict(title="Vote %", thickness=12, len=.5, y=.5),
                                    marker=dict(line=dict(width=.4, color=EDGE)), customdata=cd, hovertemplate=tip)]
        fig = go.Figure(traces)
        # Transverse Mercator centred on 2 degrees west, the same family as the British National Grid. Plotly's
        # fitbounds does not work with this projection, so the UK's extent is given directly.
        fig.update_geos(projection=dict(type="transverse mercator", rotation=dict(lon=-2, lat=55)),
                        lonaxis_range=[-8.8, 2], lataxis_range=[49.8, 61], visible=False, bgcolor=BACK)
        fig.update_layout(legend=dict(title="Favourite", itemclick=False, itemdoubleclick=False, y=.92))
        st.caption("Each seat drawn to its 2024 boundary. " + ("Fainter seats are closer contests. " if share is None else "")
                   + "Large rural seats look more important on this map than they are, since each elects one MP. "
                   "Equal seats gives every seat the same space. Scroll or pinch on the map to zoom.")
    else:
        kw = dict(hover_name="seat", hover_data={"Favourite": True, "Chance": ":.0%", "Held by": True, "x": False, "y": False, "seat_id": False})
        colour = dict(color="Favourite", color_discrete_map={nm(p): COL[p] for p in ALL}) if share is None else \
            dict(color=f"v_{share}", color_continuous_scale=[FAINT, COL[share]], labels={f"v_{share}": "Vote %"})
        fig = px.scatter(M, x="x", y="y", **colour, **kw)
        fig.update_traces(marker=dict(size=10, line=dict(width=.5, color=BACK)))
        fig.update_yaxes(scaleanchor="x", visible=False)
        fig.update_xaxes(visible=False)
    fig.update_layout(height=820, margin=dict(l=0, r=0, t=0, b=0))
    st.plotly_chart(fig, width="stretch")

if section == "Constituencies":
    seat = st.selectbox("Constituency", sorted(D.seat), index=None, placeholder="Type a name")
    if seat:
        r = D[D.seat == seat].iloc[0]
        st.subheader(seat)
        st.write(f"{r.region}. Held by {r['Held by']}. **{r.Favourite}** is the favourite ({r.win_prob:.0%}).")
        if r.winner != "Spk":
            v = pd.DataFrame([dict(Party=nm(p), code=p, share=r["v_" + p], lo=r["lo_" + p], hi=r["hi_" + p], y24=float(r.get("y24_" + p, 0) or 0), chance=r["p_" + p])
                              for p in ALL if r["v_" + p] >= .5]).sort_values("share")
            fig = go.Figure([go.Bar(x=v.y24, y=v.Party, orientation="h", name="2024 result", marker_color="#c5cacd"),
                             go.Bar(x=v.share, y=v.Party, orientation="h", name="Forecast", marker_color=v.code.map(COL),
                                    error_x=dict(type="data", symmetric=False, array=v.hi - v.share, arrayminus=v.share - v.lo, color="#888"))])
            fig.update_layout(barmode="group", height=70 + 55 * len(v), margin=dict(l=0, r=0, t=10, b=0), xaxis_title="Vote share, %")
            st.plotly_chart(fig, width="stretch")
    c = st.columns(3)
    reg = c[0].multiselect("Region", sorted(D.region.unique()))
    fav = c[1].multiselect("Favourite", sorted(D.Favourite.unique()))
    only = c[2].toggle("Changing hands only")
    T = D[(D.region.isin(reg) | (not reg)) & (D.Favourite.isin(fav) | (not fav)) & ((D.winner != D.holder) | (not only))].sort_values("win_prob")
    cols = ["seat", "region", "Held by", "Favourite", "Chance", "rating", "margin"] + ["v_" + p for p in MAIN + ["SNP", "PC", "RB", "Oth"]]
    st.dataframe(T[cols].rename(columns={"seat": "Constituency", "region": "Region", "rating": "Rating", "margin": "Lead, pts"} | {"v_" + p: nm(p) for p in ALL}),
                 hide_index=True, width="stretch", height=560, column_config={"Chance": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
    st.download_button("Download all 650 seats (CSV)", D.drop(columns=["Favourite", "Held by", "Chance"]).to_csv(index=False), f"uk-forecast-{mode}.csv")

if section == "Regions":
    st.write("**Average seats by region**")
    st.dataframe(D.groupby("region")[["p_" + p for p in ALL]].sum().rename(columns=lambda c: nm(c[2:])).round(1).loc[:, lambda x: x.max() > .4], width="stretch")
    st.write("**Average vote share by region, %** (weighted by votes cast in 2024)")
    v = D.set_index("region")[["v_" + p for p in PARTIES + ["RB"]]].mul(D.set_index("region").valid24, axis=0).groupby("region").sum()
    st.dataframe(v.div(D.groupby("region").valid24.sum(), axis=0).rename(columns=lambda c: nm(c[2:])).round(1).drop("Northern Ireland"), width="stretch")

if section == "Scenario":
    st.write("Set Great Britain vote shares and run the full constituency model on them. Scotland and Wales move in line with the GB change. "
             "The result assumes these shares are exactly right, so ranges show constituency uncertainty only.")
    c = st.columns(5)
    want = {p: c[i].number_input(nm(p), 0.0, 60.0, float(round(F["vote"][p]["mean"])), 0.5) for i, p in enumerate(MAIN)}
    if sum(want.values()) > 97:
        st.error("These add up to more than 97%. Leave some room for the SNP, Plaid Cymru and others.")
    elif st.button("Run scenario", type="primary"):
        from ukge.forecast import _inputs_now, _without_restore, add_restore
        from ukge.national import average_at, error_history, fit_error, load_national, load_polls
        from ukge.simulate import simulate
        polls, nat = load_polls(), load_national()
        asof = polls.end.max()
        rb = float(average_at(polls, asof).get("RB", 0))
        rng = np.random.default_rng(1)
        dr, G, gb, _ = _inputs_now(_without_restore(polls, rb), nat, asof, 1, 400, rng, fit_error(error_history(polls, nat, before="2026-01-01")), rb)
        dr = {n: np.repeat(x.mean(0, keepdims=True), 400, 0) for n, x in dr.items()}
        now = G.mean(0)
        for p in MAIN:
            j = PARTIES.index(p)
            for n in NATIONS:
                dr[n][:, j] *= max(want[p] / 100 / (1 - rb), .003) / now[j]
        for n in NATIONS:   # everyone else absorbs the difference
            j = [PARTIES.index(p) for p in MAIN]
            rest = [k for k in range(len(PARTIES)) if k not in j]
            left = np.maximum(1 - dr[n][:, j].sum(1), .02)
            dr[n][:, rest] *= (left / dr[n][:, rest].sum(1))[:, None]
            dr[n] /= dr[n].sum(1, keepdims=True)
        sim = simulate("2024", "next", models(), dr, G, seed=2)
        share, win, names = add_restore(sim, rb, rng)
        tot = np.stack([(win == j).sum(1) for j in range(len(names))], 1)
        o = pd.DataFrame({"Party": [nm(p) for p in names], "Low (5%)": np.percentile(tot, 5, 0).astype(int), "Middle": np.median(tot, 0).astype(int),
                          "High (95%)": np.percentile(tot, 95, 0).astype(int)}).sort_values("Middle", ascending=False)
        st.dataframe(o, hide_index=True)
        st.caption("Great Britain only: Northern Ireland's 18 seats are not affected.")

if section == "Polls":
    ln = TREND.melt("date", MAIN + ["RB"], "p", "share").dropna()
    fig = px.line(ln.assign(Party=ln.p.map(nm)), x="date", y="share", color="Party", color_discrete_map={nm(p): COL[p] for p in ALL}, labels={"share": "Poll average, %", "date": ""})
    st.plotly_chart(fig, width="stretch")
    h = HIST[HIST.party.isin(["Lab", "Con", "Ref", "LD", "SNP"])]
    fig = px.line(h.assign(Party=h.party.map(nm)), x="date", y="median", color="Party", color_discrete_map={nm(p): COL[p] for p in ALL}, labels={"median": "Seats if the vote were then", "date": ""})
    fig.add_hline(MAJORITY, line_dash="dash", line_color="#8b9197")
    st.plotly_chart(fig, width="stretch")
    st.write("**Average gap between each pollster and the trend, in points** (last nine months)")
    st.dataframe(HOUSE.rename(columns={p: nm(p) for p in MAIN} | {"pollster": "Pollster", "polls": "Polls"}), hide_index=True)

if section == "Backtest":
    st.write("Each election is forecast using only earlier elections and polls published before the vote.")
    av = pd.DataFrame(BT["average"])
    av["Method"] = av.method.map({"model": "This model", "uns": "Uniform swing", "gbm": "Boosted trees"})
    st.dataframe(av.rename(columns={"national": "National shares from", "correct": "Seats right, %", "seat_error": "Seats misallocated", "share_mae": "Vote error, pts",
                                    "brier": "Brier score", "covered": "Totals in 90% range", "of": "Out of"})
                 [["National shares from", "Method", "Seats right, %", "Seats misallocated", "Vote error, pts", "Brier score", "Totals in 90% range", "Out of"]], hide_index=True, width="stretch")
    st.caption("'truth' feeds in the real national result, which tests the constituency model without polling error. Averages cover nine elections, and the early-poll rows cover fewer.")
    e = st.selectbox("Election", list(BT["seats"])[::-1])
    x = BT["seats"][e]
    st.dataframe(pd.DataFrame([{"Party": nm(p), "Low (5%)": int(x["lo"][p]), "Middle": int(x["median"][p]), "High (95%)": int(x["hi"][p]), "Uniform swing": int(x["uns"][p]), "Actual": x["actual"][p]}
                               for p in x["actual"] if x["actual"][p] or x["hi"][p]]), hide_index=True)
    cal = pd.DataFrame(BT["calibration"])
    fig = go.Figure([go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash", color="#888"), showlegend=False),
                     go.Scatter(x=cal.p, y=cal.won, mode="markers", marker=dict(size=11, color=COL["Lab"]), text=cal.n, hovertemplate="Given %{x:.0%}, happened %{y:.0%} (%{text} cases)<extra></extra>", showlegend=False)])
    fig.update_layout(height=460, width=520, xaxis_title="Chance the model gave", yaxis_title="How often it happened", xaxis_tickformat=".0%", yaxis_tickformat=".0%")
    st.plotly_chart(fig, width="content")


st.html(f"""<div class="sf-foot"><b>Six Fifty</b>, by <a href="https://github.com/drds1" target="_blank">drds1</a>.
Reuse the forecasts, charts and maps freely under <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank">CC BY 4.0</a>
with the credit "Six Fifty forecast by drds1" and a link to <a href="{REPO}" target="_blank">github.com/drds1/uk-election-forecast</a>.
Code under the <a href="{REPO}/blob/main/LICENSE" target="_blank">GNU AGPL v3.0</a>.<br>
An independent model, not affiliated with any party or pollster, and not advice on how to vote or bet. Sources: UK Parliament
and House of Commons Library results, PollBase, Wikipedia poll tables, census summaries and ONS boundaries, listed in full in
<a href="{REPO}/blob/main/DATA_LICENCES.md" target="_blank">DATA_LICENCES.md</a>.</div>""")
