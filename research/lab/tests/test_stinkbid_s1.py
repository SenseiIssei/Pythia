"""S1 (results/stinkbid_s1_prereg.md) on made-up minutes: the bid from the last close before the hour, a fill only
0.2 % through, the take profit from the next minute and 0.2 % through, the 6 hour exit, the 9 bps, one position per
coin and level, the book's drawdown and the judged years. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_s1.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import stinkbid_s1 as s

T0 = s.VALID[0] - s.HOUR_US                      # one hour before the validation starts


def minutes(n=600, px=100.0):
    t = T0 + np.arange(n, dtype=np.int64) * s.MIN_US
    c = np.full(n, px)
    return {"t": t, "h": c.copy(), "l": c.copy(), "c": c.copy()}


def level(m, i, px):
    """From minute i on, every price at px."""
    for k in "hlc":
        m[k][i:] = px


EPS = 1e-9


def test_fill_needs_point_two_through():
    m = minutes()
    m["l"][70] = 96 * 0.9985                     # 0.15 % through the 4 % bid: no fill
    assert s.simulate(m, 0.04) == []
    m["l"][70] = 96 * 0.998 - EPS                # 0.2 % through: filled at the bid
    f = s.simulate(m, 0.04)
    assert len(f) == 1 and f[0]["entry"] == pytest.approx(96) and f[0]["fill_t"] == m["t"][70]


def test_bid_from_the_last_close_before_the_hour():
    m = minutes(px=110.0)
    m["c"][58] = 200.0                           # not the last close before the hour
    m["l"][65] = 110 * 0.96 * 0.998 - EPS
    f = s.simulate(m, 0.04)
    assert f[0]["entry"] == pytest.approx(105.6) and f[0]["fill_t"] == m["t"][65]
    assert s.simulate(m, 0.07) == []


def test_take_profit_from_the_next_minute_and_costs():
    m = minutes()
    level(m, 70, 96.0)
    m["l"][70] = 95.0
    m["h"][70] = 200.0                           # same minute as the fill: not counted
    m["h"][80] = 96 * 1.03 * 1.002 + EPS
    f = s.simulate(m, 0.04)[0]
    assert f["how"] == "tp" and f["exit_t"] == m["t"][80]
    assert f["gross"] == pytest.approx(0.03) and f["net"] == pytest.approx(0.03 - 0.0009)
    m["h"][80] = 96 * 1.03                       # a touch is not enough: the time exit at the close
    f = s.simulate(m, 0.04)[0]
    assert f["how"] == "time" and f["exit_t"] == m["t"][70 + 360] and f["exit"] == 96.0
    assert f["net"] == pytest.approx(-0.0009)


def test_one_position_per_level():
    m = minutes(1200)
    level(m, 70, 96.0)
    m["l"][70] = 95.0                            # filled at 96, out at minute 430 by time
    m["l"][200] = 90.0                           # still open: no bid
    m["l"][500] = 90.0                           # the hour from minute 480 bids again (92.16)
    f = s.simulate(m, 0.04)
    assert [x["fill_t"] for x in f] == [m["t"][70], m["t"][500]]
    assert s.simulate(m, 0.07) == []             # 95 and 90 are not 0.2 % through 93 and 89.28


def test_book_drawdown_and_judge():
    m = minutes(1200)
    level(m, 70, 96.0)
    m["l"][70] = 95.0
    m["c"][100:430] = 80.0                       # marked 1/6 under while open
    fills = s.run_all({"BTC": m})
    assert len(fills) == 1 and fills[0]["coin"] == "BTC"
    bk = s.book(fills, {"BTC": m}, s.VALID[0], s.VALID[0] + 20 * s.HOUR_US)
    assert bk["dd"] == pytest.approx(10 * (96 - 80) / 96 / 90, rel=1e-6)
    j = s.judge(fills, {"BTC": m})
    assert not j["pass"] and j["pooled"]["fills"] == 1 and j["years"][0]["positive"] is False
    assert j["rules"][0]["pass"] is False
    assert "FAIL" in s.markdown(j)


def test_trial_is_declared():
    from lab.ops import trial_audit
    assert any(r[0] == "stinkbid_s1" and r[2] == 1 for r in trial_audit.DECLARED)
