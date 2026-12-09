"""cb_maker_exit on synthetic minutes: one fill at the 4 % level, then a resting exit or a fallback."""

import numpy as np
import pytest

from lab.experiments import cb_maker_exit as cx
from lab.experiments import stinkbid_s1 as s1

T0 = s1._us("2024-01-01")
N = 20 * 60


def minutes(rest: bool) -> dict:
    t = T0 + np.arange(N, dtype=np.int64) * s1.MIN_US
    c = np.full(N, 100.0)
    c[126:] = 97.0
    h, low = c + 0.01, c - 0.01
    h[126:] = 97.0
    low[125] = 95.0                    # hour 2's 4 % bid at 96 fills (95 <= 96 x 0.998); 7 % at 93 does not
    if rest:
        h[490] = 97.3                  # 0.2 % through P = 97 five minutes after x = 485
    else:
        c[545] = 96.5                  # no fill for an hour: market at the close of minute 545
    return {"t": t, "h": h, "l": low, "c": c}


def test_exit_rests_or_falls_back():
    for rest, how, px, k in ((True, "rest", 97.0, 490), (False, "fallback", 96.5, 545)):
        m = minutes(rest)
        x, p, h, rp = cx.resting_exit(m, 125, 96.0)
        assert (x, p, h, rp) == (k, px, how, 97.0)
        assert s1.exit_of(m, 125, 96.0) == (485, 97.0, "time")


def test_simulate_with_s1_exit_is_s1():
    m = minutes(True)
    hr = s1.hours(m)
    for d in s1.LEVELS:
        mine = cx.simulate(m, d, hr, cx._s1_exit)
        ref = s1.simulate(m, d, hr)
        assert [(f["fill_t"], f["exit_t"], f["exit"], f["how"]) for f in mine] == \
               [(f["fill_t"], f["exit_t"], f["exit"], f["how"]) for f in ref]
    assert len(cx.simulate(m, 0.04, hr, cx.resting_exit)) == 1


def test_fees():
    assert cx.fee("tp", "owner") == pytest.approx(0.0053)
    assert cx.fee("rest", "owner") == pytest.approx(0.0053)
    assert cx.fee("fallback", "owner") == pytest.approx(0.0078)
    assert cx.fee("time", "intro", 0.0) == pytest.approx(0.018)


def test_study_and_markdown():
    seen = []
    o = cx.study({"BTC": minutes(True), "ETH": minutes(False)}, register=seen.extend)
    assert seen == [cx.TRIAL]
    j = o["result"]
    assert j["pooled"]["fills"] == 2 and j["baseline"]["fills"] == 2
    rest = (97 / 96 - 1 - 0.0053) * 1e4
    fb = (96.5 / 96 - 1 - 0.0078) * 1e4
    assert j["pooled"]["net_bps"] == pytest.approx((rest + fb) / 2)
    assert j["baseline"]["net_bps"] == pytest.approx((97 / 96 - 1 - 0.0078) * 1e4)
    assert o["exits"]["rest"] == 1 and o["exits"]["fallback"] == 1
    assert o["exits"]["fallback_vs_p_bps"] == pytest.approx((96.5 / 97 - 1) * 1e4)
    assert not j["pass"]               # 2 fills
    md = cx.markdown(o)
    assert "**Verdict: FAIL**" in md and chr(8212) not in md and chr(8211) not in md
