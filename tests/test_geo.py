"""Unit tests for the map geometry: shared borders, island dropping, winding and the map files."""
import json

import numpy as np
import pytest

import ukge.geo as geo


def square(x0, y0, size, n_per_side=1):
    """A clockwise square in lon/lat with optional extra points along each side."""
    corners = [(x0, y0), (x0, y0 + size), (x0 + size, y0 + size), (x0 + size, y0)]
    pts = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        for k in range(n_per_side):
            pts.append((round(ax + (bx - ax) * k / n_per_side, 6), round(ay + (by - ay) * k / n_per_side, 6)))
    return pts + pts[:1]


def feature(fid, *rings):
    return {"type": "Feature", "id": fid, "geometry": {"type": "MultiPolygon", "coordinates": [[list(map(list, r))] for r in rings]}}


def wiggly_pair():
    """Two seats, side by side, sharing a wiggly border. Every shared point appears in both rings, as in ONS data."""
    border = [(-2.0, 52.0 + k * .005) for k in range(21)]
    border = [(x + (.0004 if 0 < k < 20 and k % 2 else 0), y) for k, (x, y) in enumerate(border)]   # wiggles under 50 m
    left = [(-2.1, 52.0), (-2.1, 52.1)] + border[::-1] + [(-2.1, 52.0)]
    right = border + [(-1.9, 52.1), (-1.9, 52.0), border[0]]
    return [feature("A", left), feature("B", right)]


def test_projection_hits_known_grid_references():
    e, n = geo.to_bng(-0.124625, 51.500729)          # Big Ben, TQ 30268 79640
    assert abs(e - 530268) < 15 and abs(n - 179640) < 15
    e, n = geo.to_bng(-2.0, 49.0)                    # the National Grid's true origin
    assert abs(e - 400000) < 150 and abs(n - -100000) < 150


def test_douglas_peucker_keeps_endpoints_and_real_corners():
    line = np.c_[np.linspace(0, 1000, 50), np.r_[np.zeros(25), np.full(25, 300.0)]]
    keep = geo._douglas_peucker(line, 10)
    assert keep[0] == 0 and keep[-1] == 49 and 2 < len(keep) < 10
    flat = np.c_[np.linspace(0, 1000, 50), np.random.default_rng(0).normal(0, 1, 50)]
    assert list(geo._douglas_peucker(flat, 10)) == [0, 49]


def test_shared_borders_stay_identical_after_simplifying():
    polys = geo.simplify(wiggly_pair(), tol=100, coast_tol=100, min_island=0)
    a, b = (set(map(tuple, polys[k][0][0])) for k in "AB")
    shared = a & b
    assert len(shared) >= 2                            # the border's two ends at least
    border_a = {p for p in a if abs(p[0] + 2.0) < .001}
    border_b = {p for p in b if abs(p[0] + 2.0) < .001}
    assert border_a == border_b == shared              # both seats use exactly the same simplified border
    assert len(border_a) < 21                          # and the sub-50 m wiggles were simplified away


def test_small_unshared_islands_are_dropped_but_a_seat_keeps_its_main_shape():
    main, islet, island = square(-3.0, 55.0, .1), square(-3.5, 55.0, .002), square(-3.5, 55.5, .05)
    polys = geo.simplify([feature("X", main, islet, island)], tol=50, coast_tol=50, min_island=1e6)
    assert len(polys["X"]) == 2                        # the 0.04 km2 islet is gone, the 18 km2 island stays
    tiny_only = geo.simplify([feature("Y", islet)], tol=50, coast_tol=50, min_island=1e6)
    assert len(tiny_only["Y"]) == 1                    # a seat's biggest shape is never dropped


def test_geojson_output_is_wound_for_d3_and_drops_flattened_rings():
    feats = [feature("A", list(reversed(square(-2.0, 52.0, .1)))), feature("B", square(-1.0, 52.0, .1), square(-1.5, 52.0, .00001))]
    g = geo.to_geojson(feats, tol=1, coast_tol=1, min_island=0, digits=3)
    for f in g["features"]:
        for poly in f["geometry"]["coordinates"]:
            r = np.array(poly[0])
            assert np.sum(r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]) < 0       # outer ring clockwise
            assert poly[0][0] == poly[0][-1]                                     # closed
    assert len(g["features"][1]["geometry"]["coordinates"]) == 1                # the ring rounded flat is gone


def test_svg_path_is_compact_relative_and_closed():
    d = geo.svg_path([np.array([[10, 20], [13, 20], [13, 24]])], top=100)
    assert d == "M10 80l3 0 0-4z"


def test_build_writes_both_map_files(tmp_path, monkeypatch):
    monkeypatch.setattr(geo, "APP_SHAPES", tmp_path / "shapes.geojson")
    monkeypatch.setattr(geo, "DISPLAY_SHAPES", tmp_path / "display.json")
    seats = [json.loads(line.rstrip(",")) for line in (geo.ROOT / "site/seats.json").read_text().splitlines()[1:-1]]
    out = geo.build(seats, tmp_path / "map.json")
    m = json.loads((tmp_path / "map.json").read_text())
    assert m == json.loads(json.dumps(out)) and len(m["seats"]) == 650
    assert (tmp_path / "map.json").read_bytes() == (geo.ROOT / "site/map.json").read_bytes()   # reproducible
    assert len(json.loads((tmp_path / "shapes.geojson").read_text())["features"]) == 650
    d = json.loads((tmp_path / "display.json").read_text())
    assert d == json.loads((geo.OUT / "display_shapes.json").read_text())                    # reproducible
    assert len(d["paths"]) == len(d["centres"]) == 650 and all(p.startswith("M") for p in d["paths"].values())
    w, h = d["view"][2:]
    assert all(0 <= x <= w and 0 <= y <= h for x, y in d["centres"].values())               # every centre on the map
