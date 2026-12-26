"""Constituency boundaries for the geographic maps.

Two products, both built without simplifying any polygon on its own:

* data/processed/boundaries_2024_map.geojson, written by `ingest --map-only` from the ONS
  2024 boundaries (generalised, clipped to the coastline). Lightly simplified, WGS84.
* site/map.json, written by `site`: one SVG path per seat in British National Grid coordinates,
  plus the placement of the London inset.
* outputs/map_shapes.geojson, also written by `site`: coarser WGS84 shapes for the Streamlit app's Plotly map,
  so the app does no simplifying of its own.
* outputs/display_shapes.json, also written by `site`: very coarse SVG paths, with a centre point per seat, for the
  radar view of the animated status display (display.js). Small enough to send with the page.

Each is made in three steps:

1. Project to British National Grid (EPSG:27700). A Helmert transformation moves WGS84 to the
   OSGB36 datum, then the Ordnance Survey's transverse Mercator projects onto the Airy 1830
   ellipsoid. Accurate to a few metres, far below what the map can show.
2. Split every ring into arcs at the points where neighbouring seats meet, as TopoJSON does,
   so each stretch of shared border is handled once.
3. Simplify each arc once (Douglas-Peucker), then rebuild the rings from the simplified arcs.
   Both neighbours use the same simplified border, so no slivers or overlaps appear.

The page fills paths with fill-rule evenodd, so ring winding order does not matter there. The GeoJSON
is written with outer rings clockwise, as d3-geo and Plotly need.
"""
import json
from collections import defaultdict

import numpy as np

from .config import DATA, OUT, ROOT

MAP_SOURCE = DATA / "boundaries_2024_map.geojson"
APP_SHAPES = OUT / "map_shapes.geojson"   # for the Streamlit app
DISPLAY_SHAPES = OUT / "display_shapes.json"   # for the status display's radar view
DISPLAY_UNIT = 5        # path units of UNIT (100 m), so 500 m
UNIT = 100              # metres per path unit in site/map.json, which holds integers
TOLERANCE = 100         # Douglas-Peucker tolerance in metres for borders between seats
COAST_TOLERANCE = 250   # and for coastline, which only one seat uses
MIN_ISLAND = 1e6        # unshared islands smaller than this (square metres) are dropped from the page
INSET_SCALE = 3.2       # London inset magnification
INSET_AT = (452e3, 590e3)   # BNG (easting, northing) of the inset's bottom-left corner, in the North Sea

# ---------------------------------------------------------------- projection ---


def _ellipsoid_to_xyz(lat, lon, a, b):
    e2 = 1 - (b * b) / (a * a)
    nu = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    return (nu * np.cos(lat) * np.cos(lon), nu * np.cos(lat) * np.sin(lon), (1 - e2) * nu * np.sin(lat))


def _xyz_to_ellipsoid(x, y, z, a, b):
    e2 = 1 - (b * b) / (a * a)
    p = np.hypot(x, y)
    lat = np.arctan2(z, p * (1 - e2))
    for _ in range(6):
        nu = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
        lat = np.arctan2(z + e2 * nu * np.sin(lat), p)
    return lat, np.arctan2(y, x)


def to_bng(lon, lat):
    """WGS84 degrees to British National Grid metres (easting, northing). Vectorised."""
    lat, lon = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    # WGS84 (GRS80 ellipsoid) to OSGB36 (Airy 1830) by the Ordnance Survey's seven-parameter Helmert transformation.
    x, y, z = _ellipsoid_to_xyz(lat, lon, 6378137.0, 6356752.314245)
    tx, ty, tz, s = -446.448, 125.157, -542.060, 20.4894e-6
    rx, ry, rz = (np.radians(v / 3600) for v in (-0.1502, -0.2470, -0.8421))
    x, y, z = (tx + (1 + s) * x - rz * y + ry * z, ty + rz * x + (1 + s) * y - rx * z, tz - ry * x + rx * y + (1 + s) * z)
    a, b = 6377563.396, 6356256.909
    lat, lon = _xyz_to_ellipsoid(x, y, z, a, b)
    # Transverse Mercator with the National Grid's true origin (49N, 2W), scale and false origin.
    F0, lat0, lon0, E0, N0 = 0.9996012717, np.radians(49), np.radians(-2), 400000, -100000
    e2, n = 1 - b * b / (a * a), (a - b) / (a + b)
    sl, cl, tl = np.sin(lat), np.cos(lat), np.tan(lat)
    nu = a * F0 / np.sqrt(1 - e2 * sl ** 2)
    rho = a * F0 * (1 - e2) / (1 - e2 * sl ** 2) ** 1.5
    eta2 = nu / rho - 1
    dl, dp, sp = lat - lat0, lat - lat0, lat + lat0
    M = b * F0 * ((1 + n + 5 / 4 * n ** 2 + 5 / 4 * n ** 3) * dl
                  - (3 * n + 3 * n ** 2 + 21 / 8 * n ** 3) * np.sin(dp) * np.cos(sp)
                  + (15 / 8 * n ** 2 + 15 / 8 * n ** 3) * np.sin(2 * dp) * np.cos(2 * sp)
                  - 35 / 24 * n ** 3 * np.sin(3 * dp) * np.cos(3 * sp))
    I, II = M + N0, nu / 2 * sl * cl
    III = nu / 24 * sl * cl ** 3 * (5 - tl ** 2 + 9 * eta2)
    IIIA = nu / 720 * sl * cl ** 5 * (61 - 58 * tl ** 2 + tl ** 4)
    IV = nu * cl
    V = nu / 6 * cl ** 3 * (nu / rho - tl ** 2)
    VI = nu / 120 * cl ** 5 * (5 - 18 * tl ** 2 + tl ** 4 + 14 * eta2 - 58 * tl ** 2 * eta2)
    d = lon - lon0
    return E0 + IV * d + V * d ** 3 + VI * d ** 5, I + II * d ** 2 + III * d ** 4 + IIIA * d ** 6

# ------------------------------------------------------------------ topology ---


def _rings(geom):
    """Yield (polygon number, is outer ring, points) for each usable ring."""
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    for k, poly in enumerate(polys):
        for j, ring in enumerate(poly):
            pts = [tuple(p[:2]) for p in ring]
            if pts[0] == pts[-1]:
                pts = pts[:-1]
            # Drop consecutive repeats, which would confuse the junction test.
            pts = [p for i, p in enumerate(pts) if p != pts[i - 1]] if len(pts) > 1 else pts
            if len(pts) >= 3:
                yield k, j == 0, pts


def _junctions(rings):
    """Points where a ring meets a different neighbour: three-way corners and coast/border ends."""
    nbr = defaultdict(set)
    for r in rings:
        for k, p in enumerate(r):
            nbr[p].add(r[k - 1])
            nbr[p].add(r[(k + 1) % len(r)])
    junc = {p for p, s in nbr.items() if len(s) != 2}
    # A ring with no junction (an island, or a seat wholly inside another) is one closed arc. Starting it at its
    # smallest point means the seat and the hole around it are cut in the same place.
    for r in rings:
        if not any(p in junc for p in r):
            junc.add(min(r))
    return junc


def _split(ring, junc):
    """Cut a ring into arcs that start and end at junctions."""
    k0 = next(k for k, p in enumerate(ring) if p in junc)
    r = ring[k0:] + ring[:k0] + [ring[k0]]
    arcs, cur = [], [r[0]]
    for p in r[1:]:
        cur.append(p)
        if p in junc:
            arcs.append(cur)
            cur = [p]
    return arcs


def _douglas_peucker(xy, tol):
    """Indices of the points kept. Endpoints are always kept. Iterative, so long coastlines do not recurse."""
    n = len(xy)
    if n <= 2:
        return np.arange(n)
    keep = np.zeros(n, bool)
    keep[[0, -1]] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b, seg = xy[i], xy[j], xy[i + 1:j]
        ab = b - a
        L = np.hypot(*ab)
        if L == 0:
            d = np.hypot(*(seg - a).T)
        else:
            d = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / L
        k = int(d.argmax())
        if d[k] > tol:
            m = i + 1 + k
            keep[m] = True
            stack += [(i, m), (m, j)]
    return np.flatnonzero(keep)


def _area(xy):
    x, y = xy[:, 0], xy[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def simplify(features, tol, coast_tol, min_island):
    """Seat id -> list of polygons, each a list of rings (outer first), each a list of the original
    (lon, lat) points that survive simplification."""
    seat_rings = {f["id"]: list(_rings(f["geometry"])) for f in features}
    every = [r for rs in seat_rings.values() for _, _, r in rs]
    junc = _junctions(every)
    pts = sorted({p for r in every for p in r})
    E, N = to_bng([p[0] for p in pts], [p[1] for p in pts])
    xy = dict(zip(pts, np.c_[E, N]))
    simple, uses = {}, defaultdict(int)

    def arc_key(a):
        t = tuple(a)
        return min(t, t[::-1])

    for r in every:
        for a in _split(r, junc):
            uses[arc_key(a)] += 1
    out = {}
    for sid, rings in seat_rings.items():
        done = []
        for k, outer, r in rings:
            ring, shared = [], False
            for a in _split(r, junc):
                key = arc_key(a)
                shared |= uses[key] > 1
                if key not in simple:
                    c = np.array([xy[p] for p in key])
                    simple[key] = [key[i] for i in _douglas_peucker(c, tol if uses[key] > 1 else coast_tol)]
                c = simple[key] if tuple(a) == key else simple[key][::-1]
                ring.extend(c[:-1])
            area = _area(np.array([xy[p] for p in ring])) if len(ring) >= 3 else 0.0
            done.append((k, outer, ring, shared, area))
        outers = [d for d in done if d[1]]
        biggest = max(outers, key=lambda d: d[4])[0]
        # Drop small islands that touch no other seat. Their holes, if any, go with them.
        keep = {d[0] for d in outers if len(d[2]) >= 3 and (d[3] or d[0] == biggest or d[4] >= min_island)}
        polys = defaultdict(list)
        for k, outer, ring, *_ in done:
            if k in keep and len(ring) >= 3:
                polys[k].append(ring)
        out[sid] = [polys[k] for k in sorted(polys)]
    return out


def to_geojson(features, tol=50, coast_tol=150, min_island=2e5, digits=4):
    """Lightly simplified copy of `features` that keeps shared borders identical. Used by ingest."""
    polys = simplify(features, tol, coast_tol, min_island)

    def wind(r, outer):
        # d3-geo (and so Plotly) reads a ring by its direction on the sphere: an anticlockwise outer ring
        # means "everything except this shape" and floods the globe. Force outer rings clockwise and holes
        # anticlockwise. This is the reverse of RFC 7946, which d3-geo does not follow.
        a = np.array(r)
        signed = np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1])
        return r[::-1] if (signed > 0) == outer else r

    def clean(r):
        # Round first, then drop repeats. Rounding can squash a tiny ring flat, and a flat ring has no winding.
        q = [(round(x, digits), round(y, digits)) for x, y in r]
        q = [pt for k, pt in enumerate(q) if pt != q[k - 1]]
        return q if len(set(q)) >= 3 and np.sum(np.array(q)[:, 0] * np.roll(np.array(q)[:, 1], -1)
                                                 - np.roll(np.array(q)[:, 0], -1) * np.array(q)[:, 1]) != 0 else None

    out = []
    for f in features:
        cs = []
        for poly in polys[f["id"]]:
            rings = [clean(r) for r in poly]
            if rings[0] is None:                 # the outer ring vanished, so the whole polygon goes
                continue
            cs.append([[list(pt) for pt in wind(r, j == 0) + wind(r, j == 0)[:1]]
                       for j, r in enumerate(rings) if r is not None])
        assert cs, f"{f['id']} lost every polygon when rounded"
        out.append({"type": "Feature", "id": f["id"], "properties": f.get("properties", {}),
                    "geometry": {"type": "MultiPolygon", "coordinates": cs}})
    return {"type": "FeatureCollection", "features": out}


def build_paths(features, tol=TOLERANCE, coast_tol=COAST_TOLERANCE, min_island=MIN_ISLAND):
    """Seat id -> list of simplified rings, each an (n, 2) integer array in UNIT, x east and y north."""
    out = {}
    for sid, polys in simplify(features, tol, coast_tol, min_island).items():
        rs = []
        for r in (r for poly in polys for r in poly):
            E, N = to_bng([p[0] for p in r], [p[1] for p in r])
            q = np.rint(np.c_[E, N] / UNIT).astype(int)
            q = q[np.any(q != np.roll(q, 1, 0), axis=1)]
            if len(q) >= 3:
                rs.append(q)
        out[sid] = rs
    return out


def svg_path(rings, top):
    """Compact SVG path. y is flipped so north is up: svg_y = top - northing."""
    parts = []
    for r in rings:
        p = np.c_[r[:, 0], top - r[:, 1]]
        d = np.diff(p, axis=0)
        rel = "".join(f"{'' if dx < 0 else ' '}{dx}{'' if dy < 0 else ' '}{dy}" for dx, dy in d)
        parts.append(f"M{p[0, 0]} {p[0, 1]}l{rel.lstrip()}z")
    return "".join(parts)


def display_shapes(features, tol=600, coast_tol=1200, min_island=10e6):
    """Coarse paths for the status display, in units of 500 m with north up, and each seat's centre in the same units.
    Simplified with shared borders like every other map product, so neighbours still meet."""
    rings = build_paths(features, tol, coast_tol, min_island)
    top = int(round(max(r[:, 1].max() for rs in rings.values() for r in rs) / DISPLAY_UNIT))
    left = int(min(r[:, 0].min() for rs in rings.values() for r in rs) // DISPLAY_UNIT)
    paths, centres, right = {}, {}, 0
    for sid, rs in rings.items():
        q = []
        for r in rs:
            r2 = np.rint(r / DISPLAY_UNIT).astype(int) - [left, 0]
            r2 = r2[np.any(r2 != np.roll(r2, 1, 0), axis=1)]
            if len(r2) >= 3:
                q.append(r2)
        q = q or [np.rint(r / DISPLAY_UNIT).astype(int) - [left, 0] for r in rs]   # never lose a seat to rounding
        paths[sid] = svg_path(q, top)
        big = max(q, key=lambda r: _area(r.astype(float)))                        # the centre of the largest part
        x, y = big[:, 0].astype(float), (top - big[:, 1]).astype(float)
        cross = x * np.roll(y, -1) - np.roll(x, -1) * y
        a = cross.sum() / 2
        centres[sid] = ([round(float(((x + np.roll(x, -1)) * cross).sum() / (6 * a)), 1),
                         round(float(((y + np.roll(y, -1)) * cross).sum() / (6 * a)), 1)] if a else [float(x.mean()), float(y.mean())])
        right = max(right, int(max(r[:, 0].max() for r in q)))
    return dict(unit_m=UNIT * DISPLAY_UNIT, view=[0, 0, right, top], paths=paths, centres=centres)


def build(seats, path=None):
    """Write site/map.json. `seats` is the list of records written to site/seats.json."""
    gj = json.loads(MAP_SOURCE.read_text())
    rings = build_paths(gj["features"])
    allpts = np.concatenate([r for rs in rings.values() for r in rs])
    (x0, y0), (x1, y1) = allpts.min(0), allpts.max(0)
    top = int(y1)
    # London inset: the region's seats, magnified and placed in the North Sea.
    lon = [s["id"] for s in seats if s["r"] == "London"]
    lp = np.concatenate([r for sid in lon for r in rings[sid]])
    (lx0, ly0), (lx1, ly1) = lp.min(0), lp.max(0)
    k = INSET_SCALE
    ax, ay = INSET_AT[0] / UNIT, INSET_AT[1] / UNIT
    inset = dict(ids=lon, k=k, box=[float(lx0), float(top - ly1), float(lx1 - lx0), float(ly1 - ly0)],
                 tx=round(ax - k * lx0, 1), ty=round((top - ay - k * (ly1 - ly0)) - k * (top - ly1), 1))
    right = max(x1, ax + k * (lx1 - lx0))
    pad = 30
    order = {s["id"]: k for k, s in enumerate(seats)}
    out = dict(
        about="2024 constituency boundaries in British National Grid, units of 100 m, y = northing flipped. "
              "Generated by ukge.geo from data/processed/boundaries_2024.geojson.",
        unit=UNIT, view=[int(x0) - pad, 0 - pad, int(right - x0) + 2 * pad, int(top - y0) + 2 * pad], inset=inset,
        seats=[[sid, svg_path(rings[sid], top)] for sid in sorted(rings, key=lambda s: order.get(s, 1e9))])
    path = path or ROOT / "site" / "map.json"
    path.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    APP_SHAPES.write_text(json.dumps(to_geojson(gj["features"], tol=150, coast_tol=350, min_island=2e6, digits=3),
                                     separators=(",", ":"), ensure_ascii=False) + "\n")
    DISPLAY_SHAPES.write_text(json.dumps(display_shapes(gj["features"]), separators=(",", ":")) + "\n")
    return out
