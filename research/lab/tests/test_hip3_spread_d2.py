"""D2 (results/hip3_spread_d2_prereg.md) on fake markets: pairs by exact name, entry on the 168-hour gap, the short
on the higher funding, funding with its sign each hour, the mark drift as P&L, exits on the gap and on time, the costs,
at most 2 trades open. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_hip3_spread_d2.py
"""

from __future__ import annotations

import pytest

from lab.experiments import hip3_spread_d2 as d2

H = d2.H
T0 = d2.END_MS - 600 * H


def metas(names):
    out = {}
    for n in names:
        out.setdefault(n.split(":")[0], []).append({"name": n, "growthMode": "enabled", "deployerFeeScale": "1.0"})
    return out


def market(rate, close=100.0, hours=600, t0=T0, close_fn=None):
    f = [[t0 + k * H, rate(k) if callable(rate) else rate] for k in range(hours + 1)]
    c = [[t0 + k * H - H, close_fn(k) if close_fn else close] for k in range(hours + 1)]
    return {"funding": f, "closes": c, "fee_bps": d2.fee_bps({"growthMode": "enabled", "deployerFeeScale": "1.0"})}


def test_pairs_by_exact_name():
    m = metas(["xyz:NVDA", "io:NVDA", "xyz:GOLD", "flx:XAU", "para:AVGO", "xyz:AVGO"])
    m["io"].append({"name": "io:OLD", "isDelisted": True})
    m["xyz"].append({"name": "xyz:OLD"})
    assert [p[0] for p in d2.pairs_of(m)] == ["AVGO", "NVDA"]
    assert d2.fee_bps({"growthMode": "enabled", "deployerFeeScale": "1.0"}) == pytest.approx(0.9)


def test_entry_funding_sign_and_time_exit():
    hi, lo = 0.40 / 8760, 0.0                                  # a 40 % a year gap that stays
    raw = {"metas": metas(["xyz:NVDA", "io:NVDA"]), "markets": {"xyz:NVDA": market(lo), "io:NVDA": market(hi)}}
    tr = d2.replay(raw)["trades"]
    first = tr[0]
    assert first["short"] == "io:NVDA" and first["long"] == "xyz:NVDA"
    assert first["in"] == d2._day(T0 + 167 * H) and first["why"] == "time" and first["hours"] == 336
    assert first["funding_usd"] == pytest.approx(10 * hi * 336)
    assert first["price_usd"] == pytest.approx(0) and first["cost_usd"] == pytest.approx(4 * 10 * 3.9 / 1e4)
    assert first["ret"] == pytest.approx((10 * hi * 336 - 4 * 10 * 3.9 / 1e4) / 20)


def test_gap_exit_and_mark_drift():
    rate = lambda k: 0.5 / 8760 if k < 200 else 0.0            # noqa: E731 - the gap closes at hour 200
    drift = lambda k: 100.0 if k < 190 else 102.0              # noqa: E731 - the short's mark runs up 2 %
    raw = {"metas": metas(["xyz:NVDA", "io:NVDA"]),
           "markets": {"xyz:NVDA": market(0.0), "io:NVDA": market(rate, close_fn=drift)}}
    t = d2.replay(raw)["trades"][0]
    assert t["why"] == "gap" and t["out"] == d2._day(T0 + 221 * H)    # 2 of 24 hours at 50 %: 4.2 % < 5 %
    assert t["price_usd"] == pytest.approx(0.1 * (100 - 102))  # 0.1 units short, 2 USD against


def test_at_most_two_open_and_the_widest_first():
    names = ["xyz:A", "io:A", "xyz:B", "io:B", "xyz:C", "io:C"]
    gaps = {"A": 0.4, "B": 0.9, "C": 0.6}
    mk = {}
    for n in names:
        base = n.split(":")[1]
        mk[n] = market(gaps[base] / 8760 if n.startswith("io") else 0.0, hours=200)
    tr = d2.replay({"metas": metas(names), "markets": mk}, end_ms=T0 + 200 * H)["trades"]
    assert sorted(x["pair"] for x in tr) == ["B", "C"]


def test_stats_and_rules():
    trades = [{"ret": 0.005, "t_in": i, "funding_usd": 0.1, "price_usd": 0, "cost_usd": 0, "hours": 10,
               "why": "gap"} for i in range(25)]
    trades[3]["ret"] = 0.004
    s = d2.stats(trades)
    assert s["trades"] == 25 and s["net_bps"] == pytest.approx(49.6) and all(r["pass"] for r in d2.rules(s))
