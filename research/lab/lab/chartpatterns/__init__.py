"""Classic chart patterns (CP1): detection, the signal matrices the study reads, and the JSON for the chart.

  detect(o, h, l, c)        every pattern of one market, bar indices into the given arrays
  signals(o, h, l, c)       (T, N) arrays per signal: the trigger bars with target and invalidation; for the
                            leak check and the study
  scan(ts, o, h, l, c)      the JSON of docs/CHART-PATTERNS.md

Definitions and the timing in shapes.py, the plan in results/chart_patterns_plan.md.
"""

from __future__ import annotations

import math

import numpy as np

from .shapes import DIRECTED, EITHER, MIN_BARS, NAMES, SIGNALS, Pattern, run, valid

VERSION = 1
ENDED = 20                    # ended patterns a scan returns, the newest ones


def _clean(o, h, l, c):
    o, h, l, c = (np.asarray(x, dtype=float).tolist() for x in (o, h, l, c))
    idx = [t for t in range(len(c)) if valid(o[t], h[t], l[t], c[t])]
    return idx, [h[t] for t in idx], [l[t] for t in idx], [c[t] for t in idx]


def detect(o, h, l, c) -> tuple[list[Pattern], list[int]]:
    """The patterns with indices into the valid bars, and those bars' indices in the input."""
    idx, h, l, c = _clean(o, h, l, c)
    return (run(h, l, c) if len(idx) >= MIN_BARS else []), idx


def triggers(o, h, l, c) -> list[tuple]:
    """(name, dir, trigger bar, target, invalidation, bars it is followed, scale) of every triggered pattern, one
    per name, direction and bar (the larger scale when both fire)."""
    pats, idx = detect(o, h, l, c)
    best: dict = {}
    for p in pats:
        if p.t_trig < 0:
            continue
        k = (p.name, p.dir, idx[p.t_trig])
        if k not in best or p.scale > best[k][2]:
            best[k] = (p.target, p.inv, p.scale, p.life)
    return [(n, d, t, v[0], v[1], v[3], v[2]) for (n, d, t), v in sorted(best.items(), key=lambda kv: (kv[0][2], kv[0]))]


def signals(o, h, l, c) -> dict[str, np.ndarray]:
    """Per signal "name:dir" three (T, N) arrays: fired (1 or 0), target and invalidation (NaN without a signal)."""
    o, h, l, c = (np.asarray(x, dtype=float) for x in (o, h, l, c))
    if o.ndim == 1:
        o, h, l, c = (x[:, None] for x in (o, h, l, c))
    out = {}
    for n, d in SIGNALS:
        out[f"{n}:{d}"] = np.zeros(o.shape)
        out[f"{n}:{d}:target"] = np.full(o.shape, np.nan)
        out[f"{n}:{d}:invalid"] = np.full(o.shape, np.nan)
    for j in range(o.shape[1]):
        for n, d, t, target, inv, _, _ in triggers(o[:, j], h[:, j], l[:, j], c[:, j]):
            out[f"{n}:{d}"][t, j] = 1.0
            out[f"{n}:{d}:target"][t, j] = target
            out[f"{n}:{d}:invalid"][t, j] = inv
    return out


def _now(p: Pattern, last: int) -> tuple:
    """(trigger, invalidation, target) of a pattern as far as they are known on bar `last`."""
    if p.t_trig >= 0:
        return p.p_trig, p.inv, p.target
    d, x = p.dir0, float(last if p.t_end < 0 else p.t_end)
    if d == 0:
        return None, None, None
    if p.mode == "band":
        price = (p.up if d > 0 else p.lo).at(x)
        return price, p.other[0 if d > 0 else 1], price + d * p.size
    if p.mode == "zone":
        mid = 0.5 * (p.zone[0] + p.zone[1])
        return (p.zone[1] if d > 0 else p.zone[0]), p.inv, mid + 0.382 * (p.ref - mid)
    price = p.trig if p.line is None else p.line.at(x)
    return (price, p.inv if p.inv is not None else price - d * p.back,
            p.target if p.target is not None else price + d * p.size)


def as_json(p: Pattern, ts: list[int], step: float, stats: dict | None = None) -> dict:
    n = len(ts)

    def at(i: int) -> int:
        return ts[i] if i < n else int(ts[-1] + math.floor((i - n + 1) * step))
    last = n - 1
    upto = p.t_trig if p.t_trig >= 0 else p.t_end if p.t_end >= 0 else last
    price, inv, target = _now(p, last)
    lines = [{"role": r, "ts0": at(i), "p0": g.at(float(i)), "ts1": at(upto), "p1": g.at(float(upto))}
             for r, i, g in p.lines]
    i0 = p.points[0][0]
    if p.name == "pop_gun":
        lines = [{"role": r, "ts0": at(i0), "p0": v, "ts1": at(upto), "p1": v}
                 for r, v in (("upper", p.zone[1]), ("lower", p.zone[0]))]
    elif p.mode == "price":
        lines = [{"role": "trigger", "ts0": at(i0), "p0": p.trig, "ts1": at(upto), "p1": p.trig}]
    fired = p.t_trig >= 0
    return {"id": f"{p.name}:{p.dir0}:{p.scale}:{at(i0)}", "name": p.name, "dir": p.dir if fired else p.dir0,
            "scale": p.scale, "state": p.state, "points": [{"ts": at(i), "price": v, "label": x} for i, v, x in p.points],
            "lines": lines, "zone": None if p.zone is None or p.name == "pop_gun" else list(p.zone),
            "known_ts": at(p.known),
            "trigger": {"price": price, "ts": at(p.t_trig) if fired else None, "close": p.c_trig if fired else None},
            "invalid": inv, "target": target, "expires_ts": at(p.t_trig + p.life if fired else p.end),
            "end_ts": at(p.t_end) if p.t_end >= 0 else None, "stats": stats}


def scan(ts, o, h, l, c, ended: int = ENDED) -> dict:
    """The living patterns and the newest `ended` ones that are over, by the bar they became known."""
    ts = [int(x) for x in ts]
    pats, idx = detect(o, h, l, c)
    t2 = [ts[i] for i in idx]
    step = (t2[-1] - t2[0]) / (len(t2) - 1) if len(t2) > 1 else 0.0
    over = sorted((i for i, p in enumerate(pats) if p.t_end >= 0), key=lambda i: (pats[i].t_end, i))
    drop = set(over[: max(len(over) - ended, 0)])
    return {"v": VERSION, "bars": len(t2), "last_ts": t2[-1] if t2 else None,
            "patterns": [as_json(p, t2, step) for i, p in enumerate(pats) if i not in drop]}


__all__ = ["DIRECTED", "EITHER", "MIN_BARS", "NAMES", "SIGNALS", "Pattern", "as_json", "detect", "run", "scan",
           "signals", "triggers"]
