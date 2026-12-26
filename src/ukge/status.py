"""The animated status display shared by both dashboards. Everything that moves stands for a real figure.

The strip shows how fresh the data is, how the model scored in its backtest and how much the forecast has been moving.
The background (display.js, drawn on a canvas) shows the same kinds of figure as faint moving charts, and fills the
window when nobody is using the page. The accents are violet, pink and lime because no party on the dashboards has
them. Red, amber and green would read as party colours, as would the usual cyan."""
import base64
import json
from datetime import date
from pathlib import Path

import pandas as pd

from .config import DATA, OUT

CLOSE = .6                               # a favourite below this chance is a close contest, as on the maps
POLL_DAYS, RUN_DAYS = 14, 7              # older than this needs attention. The forecast reruns twice a week
GAP_LIMIT, COVER_TARGET = 3, 90          # points of calibration error, and the nominal coverage of the ranges
TREND_PARTIES = ["Con", "Lab", "LD", "Ref", "Grn"]
SHORT = {"Con": "Con", "Lab": "Lab", "LD": "Lib Dem", "Ref": "Reform", "Grn": "Green", "SNP": "SNP", "PC": "Plaid", "RB": "Restore",
         "Oth": "Other", "NIoth": "Other", "SF": "Sinn Féin", "APNI": "Alliance"}
SCRIPT = (Path(__file__).parent / "display.js").read_text()

CSS = """<style>
.st-strip{--v:#a970ff;--p:#ff4fd8;--l:#c6f432;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));background:#0c0716;color:#ece8f5;
  border:1px solid #4a3277;border-radius:8px;box-shadow:0 0 26px rgba(169,112,255,.28);font-size:13px;line-height:1.35;margin:12px 0 4px;overflow:hidden}
.st-cell{padding:11px 13px;border:solid #2c1d4a;border-width:0 0 0 1px;min-width:0}
.st-cell:nth-child(4n+1){border-left:0}.st-cell:nth-child(n+5){border-top-width:1px}
.st-top{display:flex;align-items:center;gap:7px;font:600 11px/1.3 ui-monospace,Menlo,Consolas,monospace;text-transform:uppercase;color:#c9b3f5}
.st-top em{margin-left:auto;font-style:normal;color:var(--l)}.st-check .st-top em{color:var(--p)}
.st-lamp{width:10px;height:10px;border-radius:50%;flex:none;border:2px solid var(--l);background:var(--l);box-shadow:0 0 9px var(--l);animation:st-breathe 4s ease-in-out infinite}
.st-check .st-lamp{border-color:var(--p);background:transparent;box-shadow:0 0 9px var(--p);animation:st-blink 1.6s ease-in-out infinite}
.st-cell b{display:block;font-size:19px;font-weight:800;line-height:1.2;margin-top:5px;font-variant-numeric:tabular-nums}
.st-note{color:#b9aed0}
.st-trace{position:relative;height:30px;margin:7px 0 6px;overflow:hidden}
.st-trace u{position:absolute;inset:0;background:linear-gradient(90deg,var(--v),var(--p))}
.st-trace s{position:absolute;inset:0;border-right:2px solid var(--l);background:linear-gradient(90deg,transparent 70%,rgba(198,244,50,.16));
  transform:translateX(-100%);animation:st-sweep 9s linear infinite}
.st-bars{display:flex;align-items:flex-end;gap:2px;height:30px;margin:7px 0 6px}
.st-bars i{flex:1;min-width:0;height:100%;display:flex;flex-direction:column-reverse;gap:1px;animation:st-wave 4s ease-in-out infinite}
.st-bars u{flex:1;background:var(--v)}.st-bars u.hit{background:var(--l)}.st-bars u.miss{background:var(--p)}
.st-meter{display:flex;gap:2px;height:8px;margin:14px 0}
.st-meter i{flex:1;background:#2c1d4a}.st-meter i.on{background:var(--l);animation:st-wave 4s ease-in-out infinite}.st-check .st-meter i.on{background:var(--p)}
.st-key{font-size:12.5px;opacity:.75;margin:6px 0 0;max-width:none}
.st-show{font:inherit;font-size:14px;font-weight:650;min-height:36px;padding:0 14px;margin:8px 8px 0 0;cursor:pointer;color:#ece8f5;background:#0c0716;border:1px solid #a970ff;border-radius:6px}
.st-show:hover{background:#2c1d4a}
.st-still *{animation:none!important}
@keyframes st-blink{0%,100%{opacity:1}50%{opacity:.08}}
@keyframes st-breathe{0%,100%{opacity:1}50%{opacity:.55}}
@keyframes st-wave{0%,30%,100%{opacity:.6}12%{opacity:1}}
@keyframes st-sweep{to{transform:none}}
@media (prefers-reduced-motion:reduce){.st-strip *{animation:none!important}}
@media(max-width:900px){.st-strip{grid-template-columns:repeat(2,minmax(0,1fr))}.st-cell:nth-child(odd){border-left:0}
  .st-cell:nth-child(n+3){border-top-width:1px}}
</style>"""


def _uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def movement(trend):
    """Points of support that changed hands in the poll average each week, whichever party gained."""
    return (trend[TREND_PARTIES].diff().abs().sum(axis=1) / 2).iloc[1:]


def calibration_gap(cal):
    """Average gap, in points, between the chance given and how often it happened, weighted by the number of cases."""
    return 100 * sum(c["n"] * abs(c["p"] - c["won"]) for c in cal) / sum(c["n"] for c in cal)


def seat_movement(history):
    """Middle seats that changed hands between one point and the next in the rerun forecast, whichever party gained."""
    wide = history.pivot(index="date", columns="party", values="median").fillna(0)
    return (wide.diff().abs().sum(axis=1) / 2).iloc[1:]


def range_width(history):
    """Average width, in seats, of the main parties' 90% ranges at each point in the rerun forecast."""
    h = history[history.party.isin(TREND_PARTIES)]
    return (h.hi - h.lo).groupby(h.date).mean()


def coverage(bt):
    """For each backtest election, how many party totals fell inside the 90% range, and out of how many."""
    return [(r["election"], r["covered"], r["of"]) for r in bt["scores"] if r["national"] == "polls" and r["method"] == "model"]


def _say(d):
    return f"{d.day} {d:%B %Y}"


def _trace(values):
    top = max(values.max(), 1e-9)
    pts = " ".join(f"{100 * i / (len(values) - 1):.2f},{28 - 26 * v / top:.2f}" for i, v in enumerate(values))
    url = _uri('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 30" preserveAspectRatio="none"><polyline points="'
               f'{pts}" fill="none" stroke="#000" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>')
    mask = f"url({url}) 0 0/100% 100% no-repeat"
    return f'<div class="st-trace" aria-hidden="true"><u style="-webkit-mask:{mask};mask:{mask}"></u><s></s></div>'


def _wave(i, n):
    """Delays each bar a little more than the last, so a pulse runs along the chart."""
    return f"animation-delay:{4 * i / n - 4:.2f}s"


def _bars(values):
    top = max(max(values), 1e-9)
    return '<div class="st-bars" aria-hidden="true">' + "".join(
        f'<i style="{_wave(i, len(values))};height:{max(100 * v / top, 3):.0f}%"><u></u></i>' for i, v in enumerate(values)) + "</div>"


def _blocks(rows):
    """One column per election and one block per party total, lime inside the range and pink outside."""
    most = max(of for _, _, of in rows)
    return '<div class="st-bars" aria-hidden="true">' + "".join(
        f'<i style="{_wave(i, len(rows))};height:{100 * of / most:.0f}%">{"<u class=hit></u>" * inside}{"<u class=miss></u>" * (of - inside)}</i>'
        for i, (_, inside, of) in enumerate(rows)) + "</div>"


def _cell(label, value, note, ok=None, extra=""):
    """ok is None for a cell that only informs and has no limit to check."""
    state = "" if ok is None else " st-ok" if ok else " st-check"
    lamp = "" if ok is None else '<span class="st-lamp"></span>'
    word = "" if ok is None else f'<em>{"OK" if ok else "Check"}</em>'
    return f'<div class="st-cell{state}"{extra}><div class="st-top">{lamp}{label}{word}</div>{value}<div class="st-note">{note}</div></div>'


def _age(label, day, limit, note, today):
    """A cell that shows an age. The static page has no build-time clock, so its script fills these in from data-date.
    The meter has one block per day of the limit."""
    days = None if today is None else max((today - date.fromisoformat(day)).days, 0)
    text = "" if days is None else "Today" if days == 0 else "1 day ago" if days == 1 else f"{days} days ago"
    meter = "".join(f'<i{" class=on" if i < (days or 0) else ""} style="{_wave(i, limit)}"></i>' for i in range(limit))
    return _cell(label, f'<b>{text}</b><div class="st-meter" aria-hidden="true">{meter}</div>', note, days is None or days <= limit,
                 f' data-date="{day}" data-limit="{limit}"')


def strip(meta, forecast, seats, bt, trend, history, today=None):
    score = next(r for r in bt["average"] if r["national"] == "polls" and r["method"] == "model")
    cover, gap = 100 * score["covered"] / score["of"], calibration_gap(bt["calibration"])
    move, shift, width = movement(trend), seat_movement(history), range_width(history)
    close = int((seats.win_prob < CLOSE).sum())
    spread = pd.cut(seats.win_prob, [i / 20 for i in range(21)]).value_counts(sort=False).tolist()
    first = next(i for i, n in enumerate(spread) if n)
    cells = [
        _age("Latest poll", meta["polls_to"], POLL_DAYS, f"{meta['n_polls']} polls, to {_say(date.fromisoformat(meta['polls_to']))}. Limit {POLL_DAYS} days", today),
        _age("Forecast run", meta["generated"], RUN_DAYS, f"{forecast['draws']:,} simulated elections. Limit {RUN_DAYS} days", today),
        _cell("Calibration", f"<b>{gap:.1f} pts out</b>{_bars([100 * abs(c['p'] - c['won']) for c in bt['calibration']])}",
              "Gap between chance given and outcome, from unlikely to near certain. Backtest", gap <= GAP_LIMIT),
        _cell("Range coverage", f"<b>{cover:.0f}%</b>{_blocks(coverage(bt))}",
              f"Party totals inside the 90% range at {len(coverage(bt))} elections. Target {COVER_TARGET}%", cover >= COVER_TARGET),
        _cell("Poll movement", f"<b>{move.iloc[-1]:.1f} pts</b>{_trace(move)}",
              f"Support that moved in the last week. At most {move.max():.1f} since {trend.date.iloc[0]:%B %Y}"),
        _cell("Seat movement", f"<b>{shift.iloc[-1]:.0f} seats</b>{_trace(shift)}",
              f"Changed party in the forecast since {_say(shift.index[-2])}. At most {shift.max():.0f} since {history.date.min():%B %Y}"),
        _cell("Forecast spread", f"<b>{width.iloc[-1]:.0f} seats</b>{_trace(width)}", "Average width of the main parties' 90% ranges, if the vote were now"),
        _cell("Seat certainty", f"<b>{close} close</b>{_bars(spread[first:])}",
              f"Seats by the favourite's chance, up to 100%. Close means under {CLOSE:.0%}")]
    key = ("A hollow, blinking lamp marks a check outside its limit. The faint charts behind the page show the forecast, the polls and the "
           "backtest, and a radar sweeping a map of every constituency. They fill the screen after a minute without use.")
    return f'<div class="st-strip" role="group" aria-label="Data and model status">{"".join(cells)}</div><p class="st-key">{key}</p>'


def geography(order):
    """The radar view's map: one coarse path and centre per seat, in the same order as the display's seats, or None
    if the shapes have not been built. Shared by both forecasts, so the static page loads it once."""
    from .geo import DISPLAY_SHAPES
    if not DISPLAY_SHAPES.exists():
        return None
    g = json.loads(DISPLAY_SHAPES.read_text())
    return dict(view=g["view"], shapes=[[g["paths"][i], *g["centres"][i]] for i in order])


def display(summary, mode, seats, bt, trend, history, house, geo=True):
    """Everything display.js draws, for one forecast. geo=False leaves out the map shapes, for a page that has them."""
    f, meta, move = summary["forecasts"][mode], summary["meta"], movement(trend)
    xy = pd.read_csv(DATA / "cartogram.csv").set_index("seat_id")
    order = seats.sort_values("seat")
    election = date.fromisoformat(meta["assumed_election"])
    iso = lambda dates: [f"{d:%Y-%m-%d}" for d in dates]
    return dict(
        label="If the vote were now" if mode == "now" else f"Projected to {election:%B %Y}, an assumed date",
        names=meta["names"], short={p: SHORT.get(p, p) for p in meta["names"]}, close=CLOSE, hung=f["hung"], hist=f["hist"],
        seats=[[r.seat, round(float(xy.x[r.seat_id]), 1), round(float(xy.y[r.seat_id]), 1), r.winner, round(float(r.win_prob), 3)]
               for r in order.itertuples()],
        geo=geography(order.seat_id) if geo else None,
        trend={p: trend[p].round(1).tolist() for p in TREND_PARTIES}, dates=iso(trend.date),
        move=move.round(2).tolist(), moveDates=iso(trend.date.iloc[1:]),
        cal=[[c["p"], c["won"]] for c in bt["calibration"]], cover=coverage(bt),
        house=[dict(name=r["pollster"], gaps={p: r[p] for p in TREND_PARTIES}) for r in house.to_dict("records")])


def script(data, moving=True):
    """The tag that starts the display or updates it. "<" is escaped so that no name could close the tag early."""
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    return f"<script>{SCRIPT}\nsfDisplay({payload},{{moving:{str(bool(moving)).lower()}}})</script>"


def pack(summary, seats, bt):
    """What the static page loads. Built without today's date, so the same outputs always give the same file."""
    trend, history = (pd.read_csv(OUT / f, parse_dates=["date"]) for f in ("poll_trend.csv", "history.csv"))
    house = pd.read_csv(OUT / "house_effects.csv")
    by = {m: seats[seats["mode"] == m] for m in summary["forecasts"]}
    first = next(iter(by.values()))
    return dict(css=CSS, geo=geography(first.sort_values("seat").seat_id),
                modes={m: dict(strip=strip(summary["meta"], summary["forecasts"][m], g, bt, trend, history),
                               display=display(summary, m, g, bt, trend, history, house, geo=False)) for m, g in by.items()})
