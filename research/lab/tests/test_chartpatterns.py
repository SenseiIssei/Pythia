"""Chart patterns (lab.chartpatterns, CP1): every signal on hand-built bars, its mirror, near misses, and that
nothing comes from the future (the lab's leak check, a bar by bar prefix run, and a cheating copy that must fail).

Run from research/lab:  python -m pytest tests/test_chartpatterns.py
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from lab import chartpatterns as cp
from lab import leak
from lab.chartpatterns import shapes as D


def path(points, legs, wick=0.2):
    """Bars whose closes run straight from corner to corner; legs = bars per leg. The corners are the extremes."""
    c = [points[0]]
    for a, b, n in zip(points, points[1:], legs):
        c += [a + (b - a) * (i + 1) / n for i in range(n)]
    c = np.array(c, float)
    o = np.concatenate([[c[0]], c[:-1]])
    return o, np.maximum(o, c) + wick, np.minimum(o, c) - wick, c


# Corner prices of the up version of each pattern. The first legs are the way in, the last one the break.
UP = {
    "double_bottom": ([140, 100, 112, 100.5, 125], [40, 12, 12, 24]),
    "triple_bottom": ([140, 100, 112, 100.5, 111, 100.2, 125], [40, 12, 12, 12, 12, 24]),
    "inverse_head_shoulders": ([140, 106, 115, 98, 115, 105.5, 135], [40, 10, 14, 14, 10, 28]),
    "dragon": ([100, 130, 100, 113, 101, 125], [40, 30, 13, 12, 24]),
    "ascending_triangle": ([80, 120, 104, 120, 109, 120, 114, 132], [40, 16, 16, 11, 11, 8, 18]),
    "falling_wedge": ([100, 130, 110, 121, 105, 112, 102, 125], [40, 20, 11, 16, 8, 10, 23]),
    "symmetrical_triangle": ([70, 120, 100, 116, 104, 113, 107, 125], [50, 20, 16, 12, 9, 7, 18]),
    "rectangle": ([80, 120, 108, 120, 108, 120, 108, 130], [40, 12, 12, 12, 12, 12, 22]),
    "broadening": ([100, 110, 104, 112, 101, 115, 98, 125], [30, 8, 9, 11, 14, 17, 27]),
    "flag": ([100, 95, 130, 123, 127, 120, 145], [40, 20, 9, 6, 9, 25]),
    "pennant": ([100, 95, 130, 119, 126, 121.5, 145], [40, 20, 11, 7, 5, 24]),
    "volatility_contraction": ([80, 120, 100, 119, 108, 119, 113, 130], [40, 16, 16, 10, 10, 6, 17]),
    "level_break": ([80, 110, 100, 110, 101, 110, 102, 118], [40, 12, 12, 12, 12, 12, 18]),
    "level_bounce": ([125, 100, 110, 100, 112, 100, 108], [40, 12, 12, 12, 12, 8]),
    "trend_break": ([100, 130, 118, 125, 113, 120, 108, 125], [40, 12, 7, 12, 7, 12, 17]),
    "trend_bounce": ([125, 100, 110, 105, 115, 110, 116], [40, 10, 10, 10, 10, 6]),
    "abcd": ([90, 120, 100, 112, 90, 100], [40, 20, 12, 22, 10]),
    "gartley": ([130, 100, 120, 107.64, 114, 103.6, 112], [40, 20, 12, 7, 10, 8]),
    "bat": ([130, 100, 120, 111, 116, 101.6, 110], [40, 20, 9, 5, 14, 8]),
    "butterfly": ([150, 100, 120, 104.3, 112, 94.2, 105], [50, 20, 16, 8, 18, 11]),
    "crab": ([150, 100, 120, 110, 118.3, 87.3, 100], [50, 20, 10, 9, 31, 13]),
    "shark": ([130, 100, 120, 110, 123, 99, 110], [40, 20, 10, 13, 24, 11]),
    "cypher": ([130, 100, 120, 110, 126, 105.2, 115], [40, 20, 10, 16, 21, 10]),
}


def cup():
    """A round cup of 41 bars between two rims at 120, then a small handle and the break."""
    a = path([80, 120], [40])[3]
    x = np.linspace(-1, 1, 41)
    bowl = 104 + 16 * np.abs(x) ** 3
    c = np.concatenate([a, bowl[1:], path([120, 115], [5])[3][1:], path([115, 130], [15])[3][1:]])
    o = np.concatenate([[c[0]], c[:-1]])
    return o, np.maximum(o, c) + 0.2, np.minimum(o, c) - 0.2, c


def gun():
    o, h, l, c = path([100, 110], [70])
    t = 60
    h[t - 1], l[t - 1] = c[t - 1] + 0.05, o[t - 1] - 0.05       # inside the bar before
    h[t], l[t] = c[t] + 0.3, l[t - 1] - 0.3                      # outside it
    return o, h, l, c


def bars(name):
    if name == "cup_handle":
        return cup()
    if name == "pop_gun":
        return gun()
    return path(*UP[name])


def mirror(b):
    o, h, l, c = b
    return 250 - o, 250 - l, 250 - h, 250 - c


DOWN = {"double_bottom": "double_top", "triple_bottom": "triple_top", "inverse_head_shoulders": "head_shoulders",
        "ascending_triangle": "descending_triangle", "falling_wedge": "rising_wedge", "cup_handle": "inverse_cup_handle"}
FIXTURES = tuple(UP) + ("cup_handle", "pop_gun")


def fired(b, name, d):
    return [x for x in cp.triggers(*b) if x[0] == name and x[1] == d]


def test_the_signal_list():
    assert len(cp.SIGNALS) == 49 and len(set(cp.SIGNALS)) == 49
    covered = {(n, 1) for n in FIXTURES} | {(DOWN.get(n, n), -1) for n in FIXTURES if n != "volatility_contraction"}
    assert covered == set(cp.SIGNALS), "every signal has a hand-built case"


@pytest.mark.parametrize("name", FIXTURES)
def test_fires_up_and_mirrored_down(name):
    b = bars(name)
    hit = fired(b, name, 1)
    assert hit, name
    for _, _, t, target, inv, life, _ in hit:
        assert target > b[3][t] > inv, "the close lies between the invalidation and the target"
        assert 10 <= life <= 60
    if name == "volatility_contraction":
        return
    m = fired(mirror(b), DOWN.get(name, name), -1)
    assert [x[2] for x in m] == [x[2] for x in hit]
    for x, y in zip(hit, m):
        assert y[3] == pytest.approx(250 - x[3]) and y[4] == pytest.approx(250 - x[4])


def test_levels_of_a_double_bottom():
    pats, _ = cp.detect(*bars("double_bottom"))
    p = next(p for p in pats if p.name == "double_bottom" and p.t_trig >= 0)
    assert [round(x[1], 1) for x in p.points] == [128.2, 99.8, 112.2, 100.3], "swings start after the ATR's 14 bars"
    assert p.trig == pytest.approx(112.2) and p.inv == pytest.approx(99.8)
    assert p.target == pytest.approx(112.2 + 12.4)
    assert p.points[-1][0] == 64 and p.known > 64, "the second low is known only after the price has left it"
    assert p.t_trig >= p.known


@pytest.mark.parametrize("pts,legs,name", [
    ([140, 100, 112, 104, 125], [40, 12, 8, 21], "double_bottom"),                         # lows 4 apart on a height of 12
    ([105, 100, 112, 100.5, 125], [40, 12, 12, 24], "double_bottom"),                      # no fall before it
    ([140, 106, 115, 104, 115, 105.5, 135], [40, 10, 14, 14, 10, 28], "inverse_head_shoulders"),   # no head
    ([130, 100, 120, 113, 118, 103.6, 112], [40, 20, 9, 7, 14, 8], "gartley"),             # b at 0.35, not 0.618
    ([80, 120, 104, 126, 109, 120, 114, 132], [40, 16, 20, 15, 11, 8, 18], "ascending_triangle"),  # the top is not flat
])
def test_near_misses_do_not_fire(pts, legs, name):
    assert not fired(path(pts, legs), name, 1)


def test_a_break_the_wrong_way_fails_a_directed_pattern():
    pts, legs = UP["ascending_triangle"]
    b = path(pts[:-1] + [90], legs[:-1] + [24])
    assert not fired(b, "ascending_triangle", 1)
    assert any(p.name == "ascending_triangle" and p.state == "failed" for p in cp.detect(*b)[0])


def noise(T, N, seed, vol=0.003):
    r = np.random.default_rng(seed).standard_t(4, size=(T * 12, N)) * vol
    x = 100 * np.exp(np.cumsum(r, axis=0)).reshape(T, 12, N)
    return x[:, 0], x.max(1), x.min(1), x[:, -1]


def test_bad_bars_are_skipped_as_if_absent():
    o, h, l, c = (x[:, 0] for x in noise(900, 1, 5))
    keep = np.ones(900, bool)
    keep[[100, 101, 400, 777]] = False
    want = [(n, d, int(np.flatnonzero(keep)[t]), *r) for n, d, t, *r in cp.triggers(o[keep], h[keep], l[keep], c[keep])]
    h2, c2 = h.copy(), c.copy()
    h2[[100, 101]] = l[[100, 101]] - 1
    c2[[400, 777]] = np.nan
    assert cp.triggers(o, h2, l, c2) == want and len(want) > 50
    assert cp.triggers(o[:40], h[:40], l[:40], c[:40]) == []


def _panel(seed):
    return dict(zip("ohlc", noise(700, 2, seed)))


def test_no_leak_by_the_labs_check():
    r = leak.check(lambda x: cp.signals(x["o"], x["h"], x["l"], x["c"]), _panel(3), n_cuts=3, name="chart patterns")
    assert r["ok"], r["leaks"][:3]
    assert r["runs"] >= 9


def test_the_check_catches_swings_known_too_early(monkeypatch):
    """The usual mistake: a turning point used on its own bar. The same code with that mistake has to fail."""
    def cheat(x):
        out = cp.signals(x["o"], x["h"], x["l"], x["c"])
        early = {k: np.zeros_like(v) for k, v in out.items()}
        for j in range(x["c"].shape[1]):
            pats, idx = cp.detect(*(x[k][:, j] for k in "ohlc"))
            for p in pats:
                if p.t_trig >= 0:
                    early[f"{p.name}:{p.dir}"][idx[p.points[-1][0]], j] = 1.0
        return early
    r = leak.check(cheat, _panel(3), n_cuts=3, name="cheating copy")
    assert not r["ok"] and r["leaks"]


def test_prefix_run_bar_by_bar():
    """What a run over the first n bars says about a pattern is what the full run says about it up to then."""
    o, h, l, c = (x[:, 0] for x in noise(420, 1, 9))
    full = cp.triggers(o, h, l, c)
    assert len(full) > 20
    for n in range(60, 421, 9):
        assert cp.triggers(o[:n], h[:n], l[:n], c[:n]) == [x for x in full if x[2] < n]


def test_scan_follows_the_documented_format():
    o, h, l, c = (x[:, 0] for x in noise(600, 1, 11))
    ts = 1_700_000_000_000 + np.arange(600) * 3_600_000
    r = json.loads(json.dumps(cp.scan(ts, o, h, l, c), allow_nan=False))
    assert set(r) == {"v", "bars", "last_ts", "patterns"} and r["bars"] == 600 and r["last_ts"] == ts[-1]
    assert sum(p["end_ts"] is not None for p in r["patterns"]) == cp.ENDED
    ids = [p["id"] for p in r["patterns"] if p["end_ts"] is None]
    assert len(ids) == len(set(ids))
    for p in r["patterns"]:
        assert set(p) == {"id", "name", "dir", "scale", "state", "points", "lines", "zone", "known_ts", "trigger",
                          "invalid", "target", "expires_ts", "end_ts", "stats"}
        assert p["name"] in cp.NAMES and p["state"] in ("forming", "triggered", "target", "stopped", "failed", "expired")
        assert p["known_ts"] >= p["points"][-1]["ts"]
        assert p["trigger"]["ts"] is None or p["trigger"]["ts"] >= p["known_ts"]
        assert (p["dir"] == 0) == (p["target"] is None)
    assert cp.scan([], [], [], [], []) == {"v": 1, "bars": 0, "last_ts": None, "patterns": []}


def test_directions_match_the_registry():
    assert all(D.DIRECTED[n] == 1 and D.DIRECTED[DOWN[n]] == -1 for n in DOWN)
