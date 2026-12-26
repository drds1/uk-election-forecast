"""The animated status display shared by both dashboards. Everything that moves stands for a real figure.

The background holds one light per constituency, in alphabetical order. Close contests blink and safer seats stay lit.
The strip shows how fresh the data is and how the model scored in its backtest. Lamps are neutral ink, never red, amber
or green, because those would read as party colours."""
import base64
from datetime import date

import pandas as pd

from .config import OUT

COLS, ROWS = 34, 20                      # 680 places for 650 seats
CLOSE, LEAN = .6, .8                     # the same win chance steps as the paler colours on the maps
PHASES = {"close": 3, "lean": 2, "safe": 1}   # groups that blink out of step with each other
POLL_DAYS, RUN_DAYS = 14, 7              # older than this needs attention. The forecast reruns twice a week
GAP_LIMIT, COVER_TARGET = 3, 90          # points of calibration error, and the nominal coverage of the ranges
TREND_PARTIES = ["Con", "Lab", "LD", "Ref", "Grn"]

CSS = """<style>
.st-wall{position:fixed;inset:0;z-index:-1;pointer-events:none;overflow:hidden}
.st-wall i{position:absolute;inset:0;background:center/100% 100% no-repeat;opacity:.08}
.st-wall .lean{opacity:.12;animation:st-breathe 7s ease-in-out infinite}
.st-wall .close{opacity:.24;animation:st-glow 3.2s ease-in-out infinite}
.st-strip{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));border:1px solid rgba(128,136,142,.45);border-radius:6px;
  font-size:13px;line-height:1.35;margin:12px 0 4px}
.st-cell{padding:10px 12px;border-left:1px solid rgba(128,136,142,.45);min-width:0}.st-cell:first-child{border-left:0}
.st-top{display:flex;align-items:center;gap:7px;font:600 11px/1.3 ui-monospace,Menlo,Consolas,monospace;text-transform:uppercase}
.st-top em{margin-left:auto;font-style:normal;opacity:.75}
.st-lamp{width:9px;height:9px;border-radius:50%;flex:none;border:2px solid currentColor;background:currentColor}
.st-check .st-lamp{background:transparent;animation:st-blink 1.6s ease-in-out infinite}
.st-cell b{display:block;font-size:19px;font-weight:800;line-height:1.2;margin-top:5px;font-variant-numeric:tabular-nums}
.st-note{opacity:.75}
.st-trace{position:relative;height:25px;margin:4px 0 5px;overflow:hidden}
.st-trace u{position:absolute;inset:0;background:currentColor}
.st-trace s{position:absolute;inset:0;border-right:2px solid currentColor;opacity:.6;transform:translateX(-100%);
  animation:st-sweep 9s linear infinite}
.st-key{font-size:12.5px;opacity:.75;margin:6px 0 0;max-width:none}
.st-still *{animation:none!important}
@keyframes st-blink{0%,100%{opacity:1}50%{opacity:.08}}
@keyframes st-glow{0%,100%{opacity:.34}50%{opacity:.03}}
@keyframes st-breathe{0%,100%{opacity:.15}50%{opacity:.05}}
@keyframes st-sweep{to{transform:none}}
@media (prefers-reduced-motion:reduce){.st-wall *,.st-strip *{animation:none!important}}
@media(max-width:900px){.st-strip{grid-template-columns:repeat(2,minmax(0,1fr))}.st-cell{border-top:1px solid rgba(128,136,142,.45)}
  .st-cell:nth-child(odd){border-left:0}.st-cell:nth-child(-n+2){border-top:0}.st-cell:last-child{grid-column:1/-1}}
</style>"""


def _uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def groups(seats):
    """Split one forecast's seats by how close they are. Returns {(level, phase): [place in the alphabetical grid]}."""
    chance = seats.sort_values("seat").win_prob.to_numpy()
    out = {}
    for i, p in enumerate(chance):
        level = "close" if p < CLOSE else "lean" if p < LEAN else "safe"
        out.setdefault((level, i * 7 % PHASES[level]), []).append(i)
    return out


def wall(seats):
    """The background. Each group is a still image whose opacity is animated, which costs the browser very little."""
    layers = []
    for (level, phase), places in sorted(groups(seats).items()):
        # The lights are much larger and fainter than punctuation, so they cannot be misread as part of the text.
        # Zero-length lines with round caps stay circular however the grid is stretched to fill the window.
        d = "".join(f"M{i % COLS + .5} {i // COLS + .5}h0" for i in places)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {COLS} {ROWS}" preserveAspectRatio="none"><style>path{{stroke-width:15px}}@media(max-width:700px){{path{{stroke-width:8px}}}}</style>'
               f'<path d="{d}" fill="none" stroke="#80888e" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>')
        layers.append(f'<i class="{level}" style="background-image:url({_uri(svg)});animation-delay:-{phase * 1.1:.1f}s"></i>')
    return f'<div class="st-wall" aria-hidden="true">{"".join(layers)}</div>'


def movement(trend):
    """Points of support that changed hands in the poll average each week, whichever party gained."""
    return (trend[TREND_PARTIES].diff().abs().sum(axis=1) / 2).iloc[1:]


def calibration_gap(cal):
    """Average gap, in points, between the chance given and how often it happened, weighted by the number of cases."""
    return 100 * sum(c["n"] * abs(c["p"] - c["won"]) for c in cal) / sum(c["n"] for c in cal)


def _trace(values):
    top = max(values.max(), 1e-9)
    pts = " ".join(f"{100 * i / (len(values) - 1):.2f},{23 - 21 * v / top:.2f}" for i, v in enumerate(values))
    url = _uri('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 25" preserveAspectRatio="none"><polyline points="'
               f'{pts}" fill="none" stroke="#000" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>')
    mask = f"url({url}) 0 0/100% 100% no-repeat"
    return f'<div class="st-trace" aria-hidden="true"><u style="-webkit-mask:{mask};mask:{mask}"></u><s></s></div>'


def _cell(label, value, note, ok, extra=""):
    return (f'<div class="st-cell {"st-ok" if ok else "st-check"}"{extra}><div class="st-top"><span class="st-lamp"></span>{label}'
            f'<em>{"OK" if ok else "Check"}</em></div>{value}<div class="st-note">{note}</div></div>')


def _age(label, day, limit, note, today):
    """A cell that shows an age. The static page has no build-time clock, so its script fills these in from data-date."""
    days = None if today is None else max((today - date.fromisoformat(day)).days, 0)
    text = "" if days is None else "Today" if days == 0 else "1 day ago" if days == 1 else f"{days} days ago"
    return _cell(label, f"<b>{text}</b>", note, days is None or days <= limit, f' data-date="{day}" data-limit="{limit}"')


def strip(meta, forecast, seats, bt, trend, today=None):
    say = lambda d: f"{date.fromisoformat(d).day} {date.fromisoformat(d):%B %Y}"
    score = next(r for r in bt["average"] if r["national"] == "polls" and r["method"] == "model")
    cover, gap = 100 * score["covered"] / score["of"], calibration_gap(bt["calibration"])
    move, close = movement(trend), int((seats.win_prob < CLOSE).sum())
    cells = [
        _age("Latest poll", meta["polls_to"], POLL_DAYS, f"{meta['n_polls']} polls, to {say(meta['polls_to'])}", today),
        _age("Forecast run", meta["generated"], RUN_DAYS, f"{forecast['draws']:,} simulated elections", today),
        _cell("Calibration", f"<b>{gap:.1f} pts out</b>", "Average gap between chance given and outcome, backtest", gap <= GAP_LIMIT),
        _cell("Range coverage", f"<b>{cover:.0f}%</b>", f"Party totals inside the 90% range, backtest. Target {COVER_TARGET}%",
              cover >= COVER_TARGET),
        f'<div class="st-cell"><div class="st-top">Poll movement</div>{_trace(move)}'
        f'<div class="st-note">{move.iloc[-1]:.1f} pts in the last week, {move.max():.1f} at most since {trend.date.iloc[0]:%B %Y}</div></div>']
    key = (f"Each background light is a constituency. The {close} that blink are the closest, where the favourite has less than a "
           f"{CLOSE:.0%} chance. A hollow, blinking lamp marks a check outside its limit.")
    return f'<div class="st-strip" role="group" aria-label="Data and model status">{"".join(cells)}</div><p class="st-key">{key}</p>'


def pack(summary, seats, bt):
    """What the static page loads. Built without today's date, so the same outputs always give the same file."""
    trend = pd.read_csv(OUT / "poll_trend.csv", parse_dates=["date"])
    by = {m: seats[seats["mode"] == m] for m in summary["forecasts"]}
    return dict(css=CSS, modes={m: dict(wall=wall(g), strip=strip(summary["meta"], summary["forecasts"][m], g, bt, trend))
                                for m, g in by.items()})
