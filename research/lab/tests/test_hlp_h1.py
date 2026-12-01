"""H1 (results/hlp_history_prereg.md) on fake series: flows do not count as returns, a value at or below 0 drops the
step, the worst 30 days only over 28 to 45 day pairs, the rules over the last 24 months, nothing fetched.

Run from research/lab:  python -m pytest tests/test_hlp_h1.py
"""

from __future__ import annotations

import math

import numpy as np

from lab.experiments import hlp_h1 as h

DAY = 86_400_000
T0 = 1_683_676_800_000          # 2023-05-10


def raw(pnl, value, every=12):
    t = [T0 + i * every * DAY for i in range(len(pnl))]
    btc = [[T0 + d * DAY - DAY, 30000.0 * (1 + 0.001 * d)] for d in range(len(pnl) * every + 2)]
    return {"fetched_ms": t[-1], "value": [[a, str(v)] for a, v in zip(t, value)],
            "pnl": [[a, str(p)] for a, p in zip(t, pnl)], "btc": btc}


def test_flows_do_not_count():
    s = h.steps(raw([0, 10, 20], [1000, 5000, 5010]))       # a 4,000 deposit between points 0 and 1
    assert np.allclose(s["r"], [0.01, 10 / 5000])


def test_value_at_zero_drops_the_step():
    s = h.steps(raw([0, 0, 5], [0, 100, 105]))
    assert s["dropped"] == 1 and np.allclose(s["r"], [0.05])


def test_worst_30_only_in_its_span():
    t = [T0 + d * DAY for d in (0, 10, 30, 100)]
    r = np.array([-0.5, 0.0, -0.2])                         # only the pair (0, 30) is 28 to 45 days apart
    assert math.isclose(h.worst_30(t, r), -0.5)
    assert math.isnan(h.worst_30(t[:2], r[:1]))             # 10 days: no pair


def test_steady_yield_passes_and_a_crash_fails():
    n = 70                                                   # about 28 months of 12-day steps
    pnl = [i * 4.0 for i in range(n)]                        # 4 on 1,000 per 12 days: about 13 % a year
    j = h.judge(raw(pnl, [1000.0] * n))
    assert j["last_24m"]["ann"] > 0.08 and j["rules"][2]["pass"]
    pnl2 = pnl[:60] + [pnl[59] - 150] + [pnl[59] - 150 + 4 * i for i in range(1, n - 60)]
    j2 = h.judge(raw(pnl2, [1000.0] * n))
    assert not j2["pass"] and not j2["rules"][2]["pass"]     # -15 % in one step
