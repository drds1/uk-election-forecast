"""Draw the charts used in MODEL.md as light and dark SVGs in docs/img/.

Run: python scripts/model_figures.py
Formula charts plot the model's equations exactly, using the fitted values in outputs/summary.json.
The seat-total and calibration charts plot outputs/summary.json and outputs/backtest.json.
The share-draws chart runs the model's own draw function and is labelled as simulated.
"""
import json
import sys
from math import sqrt
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "docs" / "img"
SUMMARY = json.loads((ROOT / "outputs" / "summary.json").read_text())
BACKTEST = json.loads((ROOT / "outputs" / "backtest.json").read_text())
ERR = SUMMARY["meta"]["error"]
A, B, C = ERR["a"], ERR["b"], ERR["c"]
POLL, PREV = 0.286, 0.34669        # Labour: GB poll average in the latest run, and its 2024 GB share
L_2029 = 867 / 365.25               # 17 December 2026 to 3 May 2029
T90 = 1.8946 * sqrt(5 / 7)          # 95th percentile of a Student-t (7 d.f.) scaled to unit variance

MODES = {
    "light": dict(ink="#191919", mut="#666666", grid="#e3e3e3", ref="#8c8c8c", s1="#257de0", band="#257de0"),
    "dark": dict(ink="#efefef", mut="#9c9c9c", grid="#333333", ref="#7a7a7a", s1="#338ced", band="#338ced"),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


class Chart:
    def __init__(self, w, h, x0, x1, y0, y1, pad=(58, 24, 30, 52)):
        self.w, self.h, self.x0, self.x1, self.y0, self.y1 = w, h, x0, x1, y0, y1
        self.l, self.r, self.t, self.b = pad
        self.parts = []

    def X(self, v):
        return self.l + (v - self.x0) / (self.x1 - self.x0) * (self.w - self.l - self.r)

    def Y(self, v):
        return self.h - self.b - (v - self.y0) / (self.y1 - self.y0) * (self.h - self.t - self.b)

    def add(self, s):
        self.parts.append(s)

    def axes(self, xt, yt, xfmt, yfmt, xlabel, ylabel, c):
        for v in yt:
            y = self.Y(v)
            self.add(f'<line x1="{self.l}" x2="{self.w - self.r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{c["grid"]}" stroke-width="1"/>')
            self.add(f'<text x="{self.l - 8}" y="{y + 4:.1f}" font-size="12" fill="{c["mut"]}" text-anchor="end">{yfmt(v)}</text>')
        for v in xt:
            self.add(f'<text x="{self.X(v):.1f}" y="{self.h - self.b + 18}" font-size="12" fill="{c["mut"]}" text-anchor="middle">{xfmt(v)}</text>')
        self.add(f'<line x1="{self.l}" x2="{self.w - self.r}" y1="{self.Y(self.y0):.1f}" y2="{self.Y(self.y0):.1f}" stroke="{c["mut"]}" stroke-width="1"/>')
        self.add(f'<text x="{(self.l + self.w - self.r) / 2:.1f}" y="{self.h - 10}" font-size="13" fill="{c["ink"]}" text-anchor="middle">{xlabel}</text>')
        self.add(f'<text x="{self.l - 46}" y="{self.t - 12}" font-size="13" fill="{c["ink"]}">{ylabel}</text>')

    def line(self, xs, ys, colour, width=2, dash=None):
        d = "M" + "L".join(f"{self.X(x):.1f} {self.Y(y):.1f}" for x, y in zip(xs, ys))
        self.add(f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linejoin="round"'
                 + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

    def dot(self, x, y, colour, bg):
        self.add(f'<circle cx="{self.X(x):.1f}" cy="{self.Y(y):.1f}" r="5" fill="{colour}" stroke="{bg}" stroke-width="2"/>')

    def text(self, x, y, s, colour, anchor="start", size=12, weight=400, dx=0, dy=0):
        self.add(f'<text x="{self.X(x) + dx:.1f}" y="{self.Y(y) + dy:.1f}" font-size="{size}" font-weight="{weight}" '
                 f'fill="{colour}" text-anchor="{anchor}">{s}</text>')

    def svg(self, label):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" '
                f'role="img" aria-label="{label}" font-family="{FONT}">' + "".join(self.parts) + "</svg>\n")


def lam(L):
    return C * L / (L + 1)


def drift(c, bg):
    ch = Chart(720, 360, 0, 4, 0, 1)
    ch.axes([0, 1, 2, 3, 4], [0, .25, .5, .75, 1], lambda v: f"{v:g}", lambda v: f"{v:g}",
            "Lead time L, years before polling day", "Drift λ(L), share of the gap closed", c)
    ch.line([0, 4], [C, C], c["ref"], 1.5, "6 5")
    ch.text(4, C, f"ceiling c = {C:.2f}", c["mut"], "end", dy=-8)
    L = np.linspace(0, 4, 200)
    ch.line(L, lam(L), c["s1"], 2.5)
    for x, name in [(0, "Vote held now"), (1, "One year out"), (L_2029, "May 2029")]:
        ch.dot(x, lam(x), c["s1"], bg)
        ch.text(x, lam(x), f"{name}: λ = {lam(x):.2f}", c["ink"], "start", dx=12, dy=20 if x else -12)
    return ch.svg("Line chart: the drift lambda rises from 0 with no time to go towards its ceiling c as the lead time grows")


def shape(c, bg):
    ch = Chart(720, 330, 0, 1, 0, .55)
    ch.axes([0, .25, .5, .75, 1], [0, .1, .2, .3, .4, .5], lambda v: f"{v * 100:g}%", lambda v: f"{v:g}",
            "Expected vote share m", "Shape of the error, √(m(1 − m))", c)
    m = np.linspace(0, 1, 300)
    ch.line(m, np.sqrt(m * (1 - m)), c["s1"], 2.5)
    for v, name in [(.05, "A party on 5%"), (POLL, "Labour now"), (.5, "A party on 50%")]:
        s = sqrt(v * (1 - v))
        ch.dot(v, s, c["s1"], bg)
        ch.text(v, s, f"{name}: {s:.2f}", c["ink"], "middle" if v == .5 else "start", dx=0 if v == .5 else 10, dy=22 if v == .5 else 16)
    return ch.svg("Line chart: the error shape square root of m times one minus m is zero at 0% and 100% and largest at 50%")


def fan(c, bg):
    L = np.linspace(0, 3, 240)
    m = POLL + lam(L) * (PREV - POLL)
    sd = np.sqrt(A * A + B * B * L) * np.sqrt(m * (1 - m))
    lo, hi = m - T90 * sd, m + T90 * sd
    ch = Chart(720, 400, 0, 3, .15, .45)
    ch.axes([0, 1, 2, 3], [.2, .3, .4], lambda v: f"{v:g}", lambda v: f"{v * 100:g}%",
            "Lead time L, years before polling day", "Labour share of the GB vote", c)
    d = "M" + "L".join(f"{ch.X(x):.1f} {ch.Y(y):.1f}" for x, y in zip(L, hi)) + "L" + \
        "L".join(f"{ch.X(x):.1f} {ch.Y(y):.1f}" for x, y in zip(L[::-1], lo[::-1])) + "Z"
    ch.add(f'<path d="{d}" fill="{c["band"]}" fill-opacity=".18"/>')
    ch.line([0, 3], [PREV, PREV], c["ref"], 1.5, "6 5")
    ch.text(.3, PREV, f"2024 result, y_prev = {PREV * 100:.1f}%", c["mut"], "start", dy=-8)
    ch.line([0, 3], [POLL, POLL], c["ref"], 1.5, "2 4")
    ch.text(.3, POLL, f"Poll average, q = {POLL * 100:.1f}%", c["mut"], "start", dy=16)
    ch.line(L, m, c["s1"], 2.5)
    ch.text(1.55, float(np.interp(1.55, L, hi)), "90% range", c["s1"], "middle", weight=600, dy=-8)
    for x, name in [(0, "Now"), (L_2029, "May 2029")]:
        mi = POLL + lam(x) * (PREV - POLL)
        s = sqrt(A * A + B * B * x) * sqrt(mi * (1 - mi))
        ch.add(f'<line x1="{ch.X(x):.1f}" x2="{ch.X(x):.1f}" y1="{ch.Y(mi - T90 * s):.1f}" y2="{ch.Y(mi + T90 * s):.1f}" '
               f'stroke="{c["s1"]}" stroke-width="2"/>')
        ch.dot(x, mi, c["s1"], bg)
        ch.text(x, mi - T90 * s, f"{name}: m = {mi * 100:.1f}%, range {100 * (mi - T90 * s):.1f}% to {100 * (mi + T90 * s):.1f}%",
                c["ink"], "start" if x < 1 else "middle", dx=8 if x < 1 else 0, dy=18)
    return ch.svg("Fan chart: Labour's expected share drifts from the poll average towards its 2024 result and the 90% range widens with lead time")


def recency(c, bg):
    ch = Chart(720, 320, 0, 42, 0, 1.05)
    ch.axes([0, 7, 14, 21, 28, 35, 42], [0, .25, .5, .75, 1], lambda v: f"{v:g}", lambda v: f"{v:g}",
            "Age of the poll, days", "Recency weight", c)
    a = np.linspace(0, 42, 200)
    ch.line(a, 0.5 ** (a / 7), c["s1"], 2.5)
    for d in [0, 7, 14, 21]:
        w = 0.5 ** (d / 7)
        ch.dot(d, w, c["s1"], bg)
        ch.text(d, w, f"{d} days: {w:g}", c["ink"], "start", dx=10, dy=-8)
    return ch.svg("Line chart: a poll's recency weight halves every 7 days, from 1 when new to 0.125 at three weeks old")


def draws(c, bg):
    from ukge.national import draw_shares
    a = SUMMARY["meta"]["poll_average"]
    parties = ["Con", "Lab", "LD", "Ref", "Grn"]
    p = np.array([a[k] for k in parties] + [100 - sum(a[k] for k in parties) - a["RB"]]) / (100 - a["RB"])
    x = draw_shares(p, np.full(1000, A), 1000, np.random.default_rng(1))
    lab, con = x[:, 1], x[:, 0]
    ch = Chart(720, 440, .14, .46, .10, .38)
    ch.axes([.15, .2, .25, .3, .35, .4, .45], [.1, .15, .2, .25, .3, .35], lambda v: f"{v * 100:g}%", lambda v: f"{v * 100:g}%",
            "Labour share in the draw", "Conservative share in the draw", c)
    ch.add(f'<clipPath id="plot"><rect x="{ch.l}" y="{ch.t}" width="{ch.w - ch.l - ch.r}" height="{ch.h - ch.t - ch.b}"/></clipPath><g clip-path="url(#plot)">')
    for u, v in zip(lab, con):
        ch.add(f'<circle cx="{ch.X(u):.1f}" cy="{ch.Y(v):.1f}" r="2.6" fill="{c["s1"]}" fill-opacity=".45"/>')
    ch.add("</g>")
    ch.dot(p[1], p[0], c["ink"], bg)
    ch.text(p[1], p[0], "the centre", c["ink"], "start", dx=10, dy=-10, weight=600)
    ch.text(.46, .375, "1,000 simulated draws, if the vote were now", c["mut"], "end")
    return ch.svg("Scatter of 1,000 simulated draws of Labour against Conservative share, sloping slightly downwards")


def swing(c, bg):
    ybar, dlt = .30, -.05
    ch = Chart(720, 360, 0, .6, -.11, .01)
    ch.axes([0, .1, .2, .3, .4, .5, .6], [-.1, -.075, -.05, -.025, 0], lambda v: f"{v * 100:g}%", lambda v: f"{v * 100:+g}".replace("+0", "0"),
            "Party's share in the seat last time, y0", "Change in the seat, points", c)
    y0 = np.linspace(0, .6, 50)
    ch.line(y0, np.full_like(y0, dlt), c["ref"], 2, "6 5")
    ch.text(.6, dlt, "uniform swing", c["mut"], "end", dy=-8)
    ch.line(y0, dlt * y0 / ybar, c["ink"], 1.5, "2 4")
    ch.text(.6, dlt * .6 / ybar, "proportional swing", c["mut"], "end", dy=16)
    ch.line(y0, dlt + .6 * (dlt * y0 / ybar - dlt), c["s1"], 2.5)
    ch.text(.04, dlt + .6 * (dlt * .04 / ybar - dlt), "the model", c["s1"], "start", weight=600, dy=20)
    ch.add(f'<line x1="{ch.X(ybar):.1f}" x2="{ch.X(ybar):.1f}" y1="{ch.Y(-.11):.1f}" y2="{ch.Y(.01):.1f}" stroke="{c["grid"]}" stroke-width="1"/>')
    ch.text(ybar, .005, "nation average, ȳ = 30%", c["mut"], "middle")
    return ch.svg("Line chart: with a national fall of 5 points, uniform swing takes 5 points from every seat, proportional swing takes more where the party was strong, and the model sits in between")


def seats(c, bg):
    h = SUMMARY["forecasts"]["now"]["hist"]["Lab"]
    s = SUMMARY["forecasts"]["now"]["seats"]["Lab"]
    ch = Chart(720, 360, 100, 460, 0, max(h) * 1.15)
    ch.axes([100, 200, 300, 400], [], lambda v: f"{v:g}", lambda v: "", "Labour seats in a simulated election (bins of 10)", "Simulations", c)
    for k, n in enumerate(h):
        x0 = k * 10
        if x0 < 100 or x0 >= 460 or not n:
            continue
        inside = s["lo"] <= x0 + 5 <= s["hi"]
        ch.add(f'<rect x="{ch.X(x0) + 1:.1f}" y="{ch.Y(n):.1f}" width="{ch.X(10) - ch.X(0) - 2:.1f}" height="{ch.Y(0) - ch.Y(n):.1f}" '
               f'fill="{c["s1"]}" fill-opacity="{1 if inside else .35}" rx="1.5"/>')
    for v, name, dy in [(326, "326 for a majority", -6), (s["median"], f"middle {s['median']}", -22)]:
        ch.add(f'<line x1="{ch.X(v):.1f}" x2="{ch.X(v):.1f}" y1="{ch.Y(0):.1f}" y2="{ch.t:.1f}" stroke="{c["ink"]}" stroke-width="1.5"'
               + (' stroke-dasharray="5 4"' if v == 326 else "") + "/>")
        ch.text(v, max(h) * 1.15, name, c["ink"], "start" if v == 326 else "end", dx=6 if v == 326 else -6, dy=-dy + 4)
    ch.text(s["lo"], max(h) * .1, f"5th percentile {s['lo']}", c["mut"], "end", dx=-4)
    ch.text(s["hi"], max(h) * .1, f"95th percentile {s['hi']}", c["mut"], "start", dx=4)
    return ch.svg(f"Histogram of Labour seat totals across 4,000 simulations. Middle {s['median']}, 90% range {s['lo']} to {s['hi']}.")


def calibration(c, bg):
    cal = BACKTEST["calibration"]
    ch = Chart(520, 460, 0, 1, 0, 1)
    ch.axes([0, .25, .5, .75, 1], [0, .25, .5, .75, 1], lambda v: f"{v * 100:g}%", lambda v: f"{v * 100:g}%",
            "Chance the model gave", "How often it happened", c)
    ch.line([0, 1], [0, 1], c["ref"], 1.5, "6 5")
    ch.text(.97, .9, "perfect calibration", c["mut"], "end")
    for r in cal:
        ch.dot(r["p"], r["won"], c["s1"], bg)
    return ch.svg("Calibration chart from the backtest: the points lie close to the diagonal")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for mode, c in MODES.items():
        bg = "#ffffff" if mode == "light" else "#0d1117"
        for name, f in [("drift", drift), ("shape", shape), ("fan", fan), ("recency", recency), ("draws", draws),
                        ("swing", swing), ("seats", seats), ("calibration", calibration)]:
            (OUT / f"model-{name}-{mode}.svg").write_text(f(c, bg))
    print(f"a={A:.3f} b={B:.3f} c={C:.3f}; wrote", sorted(p.name for p in OUT.glob("model-*.svg")))
