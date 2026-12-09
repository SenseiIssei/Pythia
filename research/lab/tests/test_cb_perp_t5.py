"""cb_perp_t5 on synthetic minutes, no network."""

import numpy as np
import pytest

from lab.experiments import cb_perp_t5 as t5

DASHES = (chr(8212), chr(8211))
M = t5.MIN_US


def minutes(lo: int, n: int, dips: dict[int, float]) -> dict:
    t = lo + np.arange(n, dtype=np.int64) * M
    c = np.full(n, 100.0)
    h, l = c.copy(), c.copy()
    for k, v in dips.items():
        l[k] = v
    return {"t": t, "h": h, "l": l, "c": c}


def test_fetch_reads_the_advanced_layout():
    lo = t5.LO
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) == 1:
            return {"candles": [{"start": str((lo + 2 * M) // 1_000_000), "low": "9", "high": "11", "open": "10",
                                 "close": "10.5", "volume": "1"},
                                {"start": str(lo // 1_000_000), "low": "8", "high": "12", "open": "10",
                                 "close": "9.5", "volume": "1"}]}
        return {"candles": []}
    m = t5.fetch_product("BIP-20DEC30-CDE", fetch, lo, lo + 400 * M)
    assert len(calls) == 2 and "BIP-20DEC30-CDE/candles" in calls[0] and "ONE_MINUTE" in calls[0]
    assert list(m["t"]) == [lo, lo + 2 * M] and list(m["l"]) == [8, 9] and list(m["c"]) == [9.5, 10.5]
    with pytest.raises(ValueError):
        t5.fetch_product("X", lambda url: [], lo, lo + M)


def test_fees_and_capital():
    assert t5.fee("time", "judged") == pytest.approx(0.001)
    assert t5.fee("tp", "thin") == pytest.approx(0.002)
    assert t5.fee("time", "eu_entry") == pytest.approx(0.0075)
    cap = t5.capital()
    assert cap["per_coin"]["BTC"]["notional_usd"] == pytest.approx(488.1)
    assert cap["all_levels_notional_usd"] == pytest.approx(3 * (488.1 + 145.35 + 304.85))


def test_study_end_to_end():
    lo, n = t5.LO + 3 * 24 * 60 * M, 6 * 24 * 60             # starts later than LO: the window follows the minutes
    dips = {k: 95.5 for k in range(90, n, 24 * 60)}
    fx = {c: minutes(lo, n, dips) for c in t5.PRODUCTS}
    bn = {c: minutes(lo, n, {}) for c in t5.PRODUCTS}
    seen = []
    o = t5.study(register=seen.extend, fx=fx, bn=bn)
    assert seen == [t5.TRIAL] and o["window"]["first"] == t5.t6._iso(lo)
    j = o["costs"]["judged"]["perp"]
    assert j["pooled"]["fills"] == 18 and j["pooled"]["net_bps"] == pytest.approx(290, abs=1e-6)
    assert [h["fills"] for h in j["halves"]] == [9, 9]
    assert o["costs"]["eu_entry"]["perp"]["pooled"]["net_bps"] == pytest.approx(250, abs=1e-6)
    assert o["match"]["only_coinbase"] == 18 and o["pass"] is False          # 18 fills, fewer than 30
    md = t5.markdown(o)
    assert "**Verdict: FAIL**" in md and not any(c in md for c in DASHES)
