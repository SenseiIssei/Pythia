"""cb_stinkbid_t6 on synthetic minutes, no network."""

import numpy as np
import pytest

from lab.experiments import cb_stinkbid_t6 as t6
from lab.experiments import stinkbid_s1 as s1

DASHES = (chr(8212), chr(8211))
M = t6.MIN_US


def minutes(lo: int, n: int, dips: dict[int, float]) -> dict:
    """Flat 100 minutes; dips: minute index -> low."""
    t = lo + np.arange(n, dtype=np.int64) * M
    c = np.full(n, 100.0)
    h, l = c.copy(), c.copy()
    for k, v in dips.items():
        l[k] = v
    return {"t": t, "h": h, "l": l, "c": c}


def test_fetch_fills_by_index_and_drops_missing():
    lo = t6.LO
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) == 1:                                  # newest first, as Coinbase answers; minute 1 missing
            return [[(lo + 2 * M) // 1_000_000, 9, 11, 10, 10.5, 1], [lo // 1_000_000, 8, 12, 10, 9.5, 1]]
        return []
    m = t6.fetch_coin("BTC", fetch, lo, lo + 400 * M)
    assert len(calls) == 2 and "BTC-USD" in calls[0] and "granularity=60" in calls[0]
    assert list(m["t"]) == [lo, lo + 2 * M] and list(m["l"]) == [8, 9] and list(m["h"]) == [12, 11]
    assert list(m["c"]) == [9.5, 10.5]


def test_fees():
    assert t6.fee("tp", "eu_entry") == pytest.approx(0.005)
    assert t6.fee("time", "eu_entry") == pytest.approx(0.0075)
    assert t6.fee("end", "intro") == pytest.approx(0.018)
    assert t6.fee("tp", "s1") == pytest.approx(s1.COST)


def test_match():
    h = t6.HOUR_US
    cb = [{"coin": "BTC", "level": 0.04, "fill_t": 5 * h + 3 * M, "gross": 0.03},
          {"coin": "ETH", "level": 0.04, "fill_t": 6 * h, "gross": 0.01}]
    bn = [{"coin": "BTC", "level": 0.04, "fill_t": 5 * h + 40 * M, "gross": 0.02}]
    m = t6.match(cb, bn)
    assert (m["both"], m["only_coinbase"], m["only_binance"]) == (1, 1, 0)
    assert m["both_gross_bps_coinbase"] == pytest.approx(300) and m["both_gross_bps_binance"] == pytest.approx(200)


def test_study_end_to_end():
    lo, n = t6.LO, 6 * 24 * 60
    # a 4 % dip (0.2 % through) at minute 90 of an hour, back to 100 next minute: the take profit at 96 x 1.03 is hit
    dips = {k: 95.5 for k in range(90, n, 24 * 60)}
    cb = {c: minutes(lo, n, dips) for c in t6.COINS}
    bn = {c: minutes(lo, n, {}) for c in t6.COINS}
    seen = []
    o = t6.study(register=seen.extend, cb=cb, bn=bn)
    assert seen == [t6.TRIAL]
    j = o["schedules"]["eu_entry"]["coinbase"]
    assert j["pooled"]["fills"] == 3 * 6 and j["pooled"]["tp_share"] == 1.0
    # the take profit at 96 x 1.03 = 98.88 is reached by the next minute's high of 100: +3 % gross
    assert j["pooled"]["gross_bps"] == pytest.approx(300, abs=1e-6)
    assert j["pooled"]["net_bps"] == pytest.approx(300 - 50, abs=1e-6)
    assert o["schedules"]["eu_entry"]["binance"]["pooled"]["fills"] == 0
    assert o["match"]["only_coinbase"] == 18 and o["pass"] is False      # 18 fills, fewer than 50
    md = t6.markdown(o)
    assert "**Verdict: FAIL**" in md and not any(c in md for c in DASHES)
