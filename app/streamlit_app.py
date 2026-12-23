"""Interactive dashboard. Run: streamlit run app/streamlit_app.py"""
import json
import sys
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
    stamp = hashlib.sha256(b"".join(f.read_bytes() for f in sorted((ROOT / "src" / "ukge").glob("*.py")))).hexdigest()
    loaded = [m for m in sys.modules if m == "ukge" or m.startswith("ukge.")]
    if loaded and getattr(sys, "_ukge_stamp", None) != stamp:
        for name in loaded:
            del sys.modules[name]
        st.cache_data.clear()
        st.cache_resource.clear()
    sys._ukge_stamp = stamp


_fresh_package()
from ukge.config import ALL, DATA, MAJORITY, NATIONS, OUT, PARTIES, SEEDS  # noqa: E402

COL = {"Con": "#0063BA", "Lab": "#E4003B", "LD": "#F29100", "Ref": "#12B6CF", "Grn": "#02964F", "SNP": "#D9B700",
       "PC": "#3F8F86", "RB": "#5A5FB0", "Oth": "#8B9197", "Spk": "#6B7278", "SF": "#3E7A72", "DUP": "#D46A4C",
       "APNI": "#E2B322", "SDLP": "#2AA82C", "UUP": "#48A5EE", "TUV": "#4C78A8", "NIoth": "#8B9197"}
MAIN = ["Lab", "Con", "Ref", "LD", "Grn"]
st.set_page_config("UK election forecast", layout="wide")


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

st.title("UK general election forecast")
mode = st.radio("Forecast", ["now", "election"], horizontal=True, label_visibility="collapsed",
                format_func=lambda m: "If the vote were now" if m == "now" else f"Projected to {pd.Timestamp(META['assumed_election']):%B %Y}")
F = S["forecasts"][mode]
D = SEATS[SEATS["mode"] == mode].copy()
D["Favourite"], D["Held by"] = D.winner.map(nm), D.holder.map(nm)
D["Chance"] = D.win_prob
st.caption(f"{META['n_polls']} polls to {pd.Timestamp(META['polls_to']):%d %B %Y}. {F['draws']:,} simulated elections. "
           + ("A snapshot of opinion, not a prediction of the next election." if mode == "now" else "The date is an assumption and the uncertainty is large."))
st.caption("**Six Fifty**, by [drds1](https://github.com/drds1/uk-election-forecast). Reuse the forecasts and charts freely under "
           "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with the credit \"Six Fifty forecast by drds1\". "
           "Not affiliated with any party or pollster.")
# Only the chosen section is built. Tabs would rebuild every section, the map included, on every click, which made
# the app crawl on Streamlit Community Cloud.
SECTIONS = ["Parliament", "Map", "Constituencies", "Regions", "Scenario", "Polls", "Backtest"]
section = st.segmented_control("Section", SECTIONS, default="Parliament", key="section", label_visibility="collapsed") or "Parliament"

if section == "Parliament":
    c = st.columns(4)
    c[0].metric("Hung parliament", f"{F['hung']:.0%}")
    for x, p in zip(c[1:], sorted(["Lab", "Con", "Ref"], key=lambda p: -F["seats"][p]["median"])):
        q = F["seats"][p]
        x.metric(f"{nm(p)} seats", q["median"], f"{q['median'] - META['seats2024'].get(p, 0):+d} on 2024")
        x.caption(f"90% range {q['lo']} to {q['hi']}. Majority chance {F['majority'][p]:.0%}.")
    show = [p for p in ALL if F["seats"][p]["hi"] > 0]
    t = pd.DataFrame([dict(Party=nm(p), code=p, **F["seats"][p], y24=META["seats2024"].get(p, 0), vote=F["vote"].get(p, {}).get("mean")) for p in show])
    big = t[t.hi >= 5].iloc[::-1]
    fig = go.Figure(go.Bar(x=big["median"], y=big.Party, orientation="h", marker_color=big.code.map(COL), text=big["median"], textposition="inside",
                           error_x=dict(type="data", symmetric=False, array=big.hi - big["median"], arrayminus=big["median"] - big.lo, color="#888"),
                           hovertemplate="%{y}: %{x} seats<extra></extra>"))
    fig.add_vline(MAJORITY, line_dash="dash", annotation_text="326 for a majority")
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
    kind = a.radio("Map", ["Geographic", "Equal seats"], horizontal=True)
    by = b.selectbox("Colour by", ["Favourite"] + [f"{nm(p)} vote share" for p in MAIN + ["SNP", "PC"]])
    M = D.merge(XY[["seat_id", "x", "y"]], on="seat_id")
    share = None if by == "Favourite" else [p for p in ALL if by.startswith(nm(p))][0]
    if kind == "Geographic":
        pc = lambda x: "over 99%" if x >= .995 else "under 1%" if 0 < x < .01 else f"{x:.0%}"
        cd = np.c_[M.seat, M.Favourite, M.Chance.map(pc), M["Held by"]]
        tip = "<b>%{customdata[0]}</b><br>%{customdata[1]} %{customdata[2]}<br>Held by %{customdata[3]}<extra></extra>"
        line = dict(width=.4, color="white")
        if share is None:
            # One trace for all seats (one per party would send the boundaries once per party). Plotly ignores
            # per-seat opacity on choropleths, so closer contests are drawn in a colour mixed towards white.
            def pale(hexc, a):
                c = np.array([int(hexc[i:i + 2], 16) for i in (1, 3, 5)])
                return "#%02x%02x%02x" % tuple(np.rint(a * c + (1 - a) * 255).astype(int))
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
                                    colorscale=["#f1f2f3", COL[share]], zmin=0, colorbar=dict(title="Vote %", thickness=12, len=.5, y=.5),
                                    marker=dict(line=dict(width=.4, color="#c5cacd")), customdata=cd, hovertemplate=tip)]
        fig = go.Figure(traces)
        # Transverse Mercator centred on 2 degrees west, the same family as the British National Grid. Plotly's
        # fitbounds does not work with this projection, so the UK's extent is given directly.
        fig.update_geos(projection=dict(type="transverse mercator", rotation=dict(lon=-2, lat=55)),
                        lonaxis_range=[-8.8, 2], lataxis_range=[49.8, 61], visible=False)
        fig.update_layout(legend=dict(title="Favourite", itemclick=False, itemdoubleclick=False, y=.92))
        st.caption("Each seat drawn to its 2024 boundary. " + ("Paler seats are closer contests. " if share is None else "")
                   + "Large rural seats look more important on this map than they are, since each elects one MP. "
                   "Equal seats gives every seat the same space. Scroll or pinch on the map to zoom.")
    else:
        kw = dict(hover_name="seat", hover_data={"Favourite": True, "Chance": ":.0%", "Held by": True, "x": False, "y": False, "seat_id": False})
        colour = dict(color="Favourite", color_discrete_map={nm(p): COL[p] for p in ALL}) if share is None else \
            dict(color=f"v_{share}", color_continuous_scale=["#f1f2f3", COL[share]], labels={f"v_{share}": "Vote %"})
        fig = px.scatter(M, x="x", y="y", **colour, **kw)
        fig.update_traces(marker=dict(size=10, line=dict(width=.5, color="white")))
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
    st.write("Set Great Britain vote shares and run the full constituency model on them. Scotland and Wales move in line with the GB change; "
             "the result assumes these shares are exactly right, so ranges show constituency uncertainty only.")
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
    fig.add_hline(MAJORITY, line_dash="dash")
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
    st.caption("'truth' feeds in the real national result, which tests the constituency model without polling error. Averages cover nine elections; the early-poll rows cover fewer.")
    e = st.selectbox("Election", list(BT["seats"])[::-1])
    x = BT["seats"][e]
    st.dataframe(pd.DataFrame([{"Party": nm(p), "Low (5%)": int(x["lo"][p]), "Middle": int(x["median"][p]), "High (95%)": int(x["hi"][p]), "Uniform swing": int(x["uns"][p]), "Actual": x["actual"][p]}
                               for p in x["actual"] if x["actual"][p] or x["hi"][p]]), hide_index=True)
    cal = pd.DataFrame(BT["calibration"])
    fig = go.Figure([go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash", color="#888"), showlegend=False),
                     go.Scatter(x=cal.p, y=cal.won, mode="markers", marker=dict(size=11, color=COL["Lab"]), text=cal.n, hovertemplate="Given %{x:.0%}, happened %{y:.0%} (%{text} cases)<extra></extra>", showlegend=False)])
    fig.update_layout(height=460, width=520, xaxis_title="Chance the model gave", yaxis_title="How often it happened", xaxis_tickformat=".0%", yaxis_tickformat=".0%")
    st.plotly_chart(fig, width="content")
