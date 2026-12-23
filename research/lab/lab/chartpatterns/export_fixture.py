"""Write the parity fixture the engine's Rust port is tested against.

    cd research/lab && python -m lab.chartpatterns.export_fixture ../../crates/pythia-core/tests/fixtures/chart_patterns_parity.json

  random-<seed>  heavy-tailed random walks with flat stretches, missing and impossible bars
  <name>, <name>-down   the hand-built bars of tests/test_chartpatterns.py, up and mirrored

Per series the bars (o, h, l, c; null where missing) and every pattern as a row: name, dir0, dir, scale, state,
known, trigger bar, end bar, last bar for the trigger, life, trigger price, invalidation, target, corner bars and
corner prices; indices into the valid bars, -1 where there is none. `scan` holds the documented JSON of random-1 with
the default number of ended patterns. Both sides must agree to the last bit: prices are written with six decimals and
detection runs on exactly those, the results as Python's shortest exact form.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

from . import SIGNALS, detect, scan

SEEDS = (1, 2, 3)
BARS = 1300
T0, STEP = 1_700_000_000_000, 3_600_000


def _tests():
    path = Path(__file__).resolve().parents[2] / "tests" / "test_chartpatterns.py"
    spec = importlib.util.spec_from_file_location("_chart_fixtures", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _round(x) -> np.ndarray:
    return np.array([float(f"{v:.6f}") if np.isfinite(v) else np.nan for v in x])


def random_bars(seed: int, T: int = BARS):
    rng = np.random.default_rng(seed)
    r = rng.standard_t(4, size=(T, 12)) * 0.003 * np.repeat(np.exp(rng.normal(0, 0.5, T // 50 + 1)), 50)[:T, None]
    s = int(rng.integers(200, T - 200))
    r[s:s + 20] = 0.0                                              # flat bars
    x = 100 * np.exp(np.cumsum(r.ravel())).reshape(T, 12)
    o, h, l, c = x[:, 0].copy(), x.max(1), x.min(1), x[:, -1].copy()
    o, h, l, c = (_round(v) for v in (o, h, l, c))
    for t in rng.choice(np.arange(T), size=T // 100, replace=False):
        [o, h, l, c][int(rng.integers(0, 4))][t] = np.nan
    for t in rng.choice(np.arange(T), size=T // 100, replace=False):
        h[t] = l[t] - 1.0
    return o, h, l, c


def rows(o, h, l, c) -> list:
    return [[p.name, p.dir0, p.dir, p.scale, p.state, p.known, p.t_trig, p.t_end, p.end, p.life,
             p.p_trig if p.t_trig >= 0 else None, p.inv, p.target, [x[0] for x in p.points], [x[1] for x in p.points]]
            for p in detect(o, h, l, c)[0]]


def build() -> dict:
    tests = _tests()
    series = [(f"random-{s}", random_bars(s)) for s in SEEDS]
    for name in tests.FIXTURES:
        b = tests.bars(name)
        series.append((name, tuple(_round(x) for x in b)))
        series.append((f"{name}-down", tuple(_round(x) for x in tests.mirror(b))))
    out = []
    for name, b in series:
        out.append({"name": name, **{k: [float(v) if np.isfinite(v) else None for v in x] for k, x in zip("ohlc", b)},
                    "patterns": rows(*b)})
    b = series[0][1]
    return {"signals": [list(s) for s in SIGNALS], "t0": T0, "step": STEP, "series": out,
            "scan": scan(T0 + STEP * np.arange(BARS), *b)}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m lab.chartpatterns.export_fixture <out.json>", file=sys.stderr)
        return 2
    doc = build()
    dump = lambda v: json.dumps(v, separators=(",", ":"), allow_nan=False)     # noqa: E731
    lines = ["{", f' "signals": {dump(doc["signals"])},', f' "t0": {T0}, "step": {STEP},', ' "series": [']
    for i, s in enumerate(doc["series"]):
        body = ",\n   ".join(f'"{k}": {dump(v)}' for k, v in s.items())
        lines.append("  {" + body + "}" + ("," if i < len(doc["series"]) - 1 else ""))
    lines += [" ],", f' "scan": {dump(doc["scan"])}', "}", ""]
    Path(argv[0]).write_text("\n".join(lines), encoding="utf-8", newline="\n")
    fired = {(r[0], r[2]) for s in doc["series"] for r in s["patterns"] if r[6] >= 0}
    n = sum(len(s["patterns"]) for s in doc["series"])
    print(f"{len(doc['series'])} series, {sum(len(s['o']) for s in doc['series'])} bars, {n} patterns, "
          f"{len(fired)} of {len(SIGNALS)} signals fire")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
