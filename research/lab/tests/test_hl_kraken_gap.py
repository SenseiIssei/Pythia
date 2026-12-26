"""hl_kraken_gap (results/hl_kraken_gap_prereg.md) on hand built books: the walk, kPEPE's thousand, which pairs are usable, the
signal's two slots, entry and exit a slot later, 72 hours, the end of a recording, one trade's money by hand, the reading,
the 1,000 USD account, and the leak check, red with a look ahead of one slot. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_hl_kraken_gap.py
"""

from __future__ import annotations

import math

import numpy as np
import polars as pl
import pytest

from lab.experiments import hl_kraken_gap as x
from lab.experiments import hl_kraken_gap_check as second
from lab.ops import trial_audit

S, H, T0 = x.SLOT_US, x.HOUR_US, x.LO


def book(mids, half=0.0001, late_s=0.0, slots=None, size=1e6):
    """One venue's stored rows: a mid a slot, one level a side at mid * (1 -+ half)."""
    slots = list(range(len(mids))) if slots is None else slots
    ts = [T0 + s * S + int((20 + late_s) * 1e6) for s in slots]
    return pl.DataFrame({"slot_us": [T0 + s * S for s in slots], "ts_us": ts, "known_us": [t + 500_000 for t in ts],
                         "bid_px": [[m * (1 - half)] for m in mids], "bid_sz": [[size]] * len(mids),
                         "ask_px": [[m * (1 + half)] for m in mids], "ask_sz": [[size]] * len(mids)})


def coin(h, k, **kw):
    """(pairs, what the rule reads) of a coin with these mids; Hyperliquid's book 32 s after Kraken's."""
    p, _ = x.pairs(book(h, late_s=32, **kw), book(k, **kw))
    return p, x.columns(x.flat("A", p))


def test_numbers_are_the_preregistered():
    assert (x.LEG, x.ENTER, x.LEAVE, x.HOLD_US, x.APART_US) == (100.0, 60.0, 10.0, 72 * H, 120_000_000)
    assert (x.FEE, x.STRESS, x.WIDER) == ({"h": 4.5e-4, "k": 5e-4}, 10.0, 500.0)
    assert (x.MIN_TRIPS, x.MIN_COINS, x.MIN_NET, x.MIN_T, x.MAX_SHARE, x.SLOTS_1000) == (40, 10, 20.0, 2.0, 0.30, 10)
    assert (x.HI - x.LO) // S == 9216 and x.HALF - x.LO == x.HI - x.HALF
    rows = [d for d in trial_audit.DECLARED if d[0] == x.NAME]
    assert len(rows) == 1 and rows[0][2] == 1 and trial_audit.quote_ok(rows[0][3], rows[0][4])
    assert [t["id"] for t in x.TRIALS] == ["hand:hl_kraken_gap:rule"]


def test_walk_over_levels_and_past_the_book():
    px, sz = np.array([[99.0, 98.0, 0.0]] * 3), np.array([[1.0, 2.0, 0.0]] * 3)
    got = x.walk(px, sz, np.array([1.0, 2.0, 3.5]))
    assert got[:2] == pytest.approx([99.0, 98.5]) and math.isnan(got[2])
    assert x.walk(px, sz, 3.0) == pytest.approx([(99 + 2 * 98) / 3] * 3)                 # exactly the whole book


def test_kpepe_is_a_thousand_pepe():
    h = book([0.004], size=5_000.0)                                                      # 5,000 kPEPE a side: 20 USD
    p, _ = x.pairs(h, book([0.000004], size=1e9), 1000.0)
    f = x.flat("PEPE", p)
    assert p["mid_h"] == pytest.approx(p["mid_k"]) and f["bids_h"][0] == pytest.approx(5e6)
    assert math.isnan(f["sell_h"][0]) and f["sell_k"][0] == pytest.approx(0.000004 * 0.9999)   # 100 USD need 25 M PEPE


def test_which_pairs_are_usable():
    h, k = book([100.0] * 5), book([100.0] * 5)
    h = h.with_columns(pl.Series("ts_us", [t + d * 1_000_000 for t, d in zip(h["ts_us"], (120, 121, 0, 0, 0))]),
                       pl.Series("bid_px", [[99.0], [99.0], [101.0], [], [99.0]]),
                       pl.Series("ask_px", [[101.0], [101.0], [101.0], [101.0], [101.0]]))
    p, n = x.pairs(h, k.head(4))
    assert list(p["slot"]) == [T0] and (n["slots"], n["late"], n["broken"], n["pairs"]) == (4, 1, 2, 1)
    p, n = x.pairs(h.slice(1, 1), k)
    assert p is None and n["late"] == 1


def test_two_slots_then_in_and_out_a_slot_after_the_gap_closed():
    #    one slot alone   the signal  in    open   closed  out
    h = [101, 100, 100, 101, 101, 101, 100.5, 100.05, 100, 100]
    p, c = coin(h, [100.0] * 10)
    got, missed = x.decide_coin(c)
    assert got == [{"dear": "h", "signal": 4, "entry": 5, "exit": 8, "how": "gap"}] and missed == 0
    p, c = coin([100.0] * 10, h)                                                          # the other venue dear
    assert x.decide_coin(c)[0][0]["dear"] == "k"


def test_in_at_the_next_slot_whatever_the_gap_and_not_without_a_pair():
    p, c = coin([101, 101, 100, 100, 100], [100.0] * 5)                                   # gone at the entry: out one later
    assert x.decide_coin(c)[0] == [{"dear": "h", "signal": 1, "entry": 2, "exit": 3, "how": "gap"}]
    p, c = coin([101, 101, 101, 100], [100.0] * 4, slots=[0, 1, 3, 4])                    # slot 2 has no pair
    assert x.decide_coin(c) == ([], 1)
    p, c = coin([101, 101, 101, 100], [100.0] * 4, slots=[0, 2, 3, 5])                    # the signal's slots in a row: 2, 3
    assert x.decide_coin(c) == ([], 1)


def test_the_signal_is_after_the_walk():
    p, c = coin([100.65] * 6, [100.0] * 6)                                                # 65 bps mid, 63 walked
    assert len(x.decide_coin(c)[0]) == 1
    p, c = coin([100.61] * 6, [100.0] * 6)                                                # 61 mid, 59 walked
    assert x.decide_coin(c) == ([], 0)


def test_out_after_72_hours_and_the_next_signal_after_the_exit():
    n = 72 * 12
    p, c = coin([101.0] * (2 * n + 20), [100.0] * (2 * n + 20))
    got = x.decide_coin(c)[0]
    assert got[0] == {"dear": "h", "signal": 1, "entry": 2, "exit": 2 + n, "how": "time"}
    assert got[1]["signal"] == 2 + n + 2 and got[1]["entry"] == 2 + n + 3                  # both slots after the exit's


def test_the_end_of_a_recording_closes_at_its_last_pair():
    p, c = coin([101] * 5, [100.0] * 5)
    assert x.decide_coin(c)[0] == [{"dear": "h", "signal": 1, "entry": 2, "exit": 4, "how": "end"}]
    slots = [0, 1, 2, 3, 15, 16, 30, 31]                                                  # an hour is no end, 70 minutes are
    p, c = coin([101, 101, 101, 101, 101, 101, 100, 100], [100.0] * 8, slots=slots)
    assert x.decide_coin(c)[0] == [{"dear": "h", "signal": 1, "entry": 2, "exit": 5, "how": "end"}]


def test_an_exit_the_book_does_not_hold_waits():
    h, k = book([101, 101, 101, 100, 100, 100.0]), book([100.0] * 6)
    h = h.with_columns(pl.Series("ask_sz", [[9.0], [9.0], [9.0], [9.0], [0.5], [9.0]]))    # about 1 coin is bought back
    p, _ = x.pairs(h, k)
    assert x.decide_coin(x.columns(x.flat("A", p)))[0][0] | {"signal": 0} == {
        "dear": "h", "signal": 0, "entry": 2, "exit": 5, "how": "gap"}


def two_hours():
    """In at slot 10 (00:50) at 101 and 100, 103 for an hour, out at slot 24 (02:00, the books 20 and 52 s into it)."""
    return coin([100.0] * 8 + [101.0] * 3 + [103.0] * 12 + [100.0] * 5, [100.0] * 28)


def test_one_trade_by_hand():
    p, c = two_hours()
    t, = x.decide_coin(c)[0]
    assert (t["entry"], t["exit"]) == (10, 24)
    hour = [T0 + i * H for i in range(4)]
    r = x.price("A", p, t, {"h": dict(zip(hour, (9, 1e-4, 2e-4, 9))), "k": {hour[0]: 5e-4, hour[2]: 3e-4}})
    q = 100 / 100.5
    prc = q * ((101 * 0.9999 - 100 * 1.0001) + (100 * 0.9999 - 100 * 1.0001))
    fee = q * (4.5e-4 * (101 * 0.9999 + 100 * 1.0001) + 5e-4 * (100 * 1.0001 + 100 * 0.9999))
    fund = q * (1e-4 * 103 + 2e-4 * 100 - 5e-4 * 100 - 3e-4 * 100)       # the short is paid; Kraken's 01:00 is missing: the last one
    assert r["price"] == pytest.approx(prc * 100) and r["fees"] == pytest.approx(-fee * 100)
    assert r["funding"] == pytest.approx(fund * 100) and r["missing"] == 1 and r["settlements"] == {"h": 2, "k": 2}
    assert r["net"] == pytest.approx((prc - fee + fund) * 100) and r["hours"] == pytest.approx(14 / 12)
    # the worst while open: bought back at 103, before any funding
    bad = q * ((101 * 0.9999 - 103 * 1.0001) - 0.02 - 4.5e-4 * (101 * 0.9999 + 103 * 1.0001) - 5e-4 * 200)
    assert r["worst"] <= bad * 100 + 1e-6 and r["worst"] == pytest.approx(bad * 100 + q * (1e-4 * 103 - 5e-4 * 100) * 100)
    assert (r["gap_in"], r["gap_max"], r["gap_out"]) == pytest.approx((100, 300, 0))


def test_no_funding_before_the_first_hour_stops_the_run():
    with pytest.raises(SystemExit):
        x.funding({T0 + 5 * H: 1e-4}, np.array([T0 + H]), np.array([T0]), np.array([1.0]))


def made(seed=1, n=600):
    """Two coins whose gap jumps at random and decays, as the rule reads them."""
    out = []
    for c in ("A", "B"):
        rng = np.random.default_rng(seed + ord(c))
        g, m = 0.0, []
        for _ in range(n):
            g = g * 0.8 + (rng.choice([-0.03, 0.03]) if rng.random() < 0.04 else 0) + rng.normal(0, 0.0003)
            m.append(100 * (1 + g))
        p, _ = x.pairs(book(m, late_s=32), book([100.0] * n))
        out.append(x.flat(c, p))
    return pl.concat(out)


def ahead(df):
    """The rule reading every slot's numbers one slot too early."""
    num = [c for c in df.columns if c not in ("coin", "slot_us", "known_us")]
    return x.decisions(df.sort("coin", "slot_us").with_columns(pl.col(num).shift(-1).over("coin")))


def test_leak_check_is_green_and_red_with_a_look_ahead_of_one_slot():
    df = made()
    e = x.decisions(df).filter(pl.col("what") == "entry")["known_us"].to_list()
    assert len(e) > 10
    ok = x.leak_check(df, sorted(e))
    assert ok["ok"] and ok["runs"] == 24 and len(ok["cuts"]) == 6
    assert not x.leak_check(df, sorted(e), fn=ahead)["ok"]


def trade(net, day="2026-12-01", c="A", entry=None, exit_=None, edge=60.0):
    entry = x._us(day) if entry is None else entry
    return {"net": net, "day": day, "coin": c, "entry": entry, "exit": entry + S if exit_ is None else exit_, "edge": edge}


def test_reading():
    days = [f"2026-12-{d:02d}" for d in range(1, 21)]
    good = [trade(40 + i % 3, d, f"C{(i + j) % 10}") for i, d in enumerate(days) for j in range(2)]
    assert x.reading(good)["verdict"] == "pass"
    assert x.reading(good[:39])["verdict"] == "too few" and x.reading([])["verdict"] == "too few"
    assert x.reading([r | {"coin": r["coin"].replace("C9", "C8")} for r in good])["verdict"] == "too few"    # 9 coins
    thin = x.reading([r | {"net": r["net"] - 25} for r in good])                                     # 16 bps
    assert thin["verdict"] == "fail" and [r["pass"] for r in thin["rules"]] == [True, False, True, True, True, True]
    late = x.reading([r | {"net": 200.0 if r["entry"] < x.HALF else -1.0} for r in good])
    assert late["verdict"] == "fail" and not late["rules"][4]["pass"]
    one = x.reading([r | {"net": 400.0 if r["coin"] == "C1" else 30.0} for r in good])
    assert one["verdict"] == "fail" and not one["rules"][5]["pass"]
    assert not x.reading([r | {"net": -r["net"]} for r in good])["rules"][5]["pass"]                 # nothing to share


def test_a_thousand_usd_hold_ten_at_a_time_the_larger_signal_first():
    r = [trade(1.0, c=f"C{i}", entry=T0, exit_=T0 + 3 * S, edge=60.0 + i) for i in range(12)]
    r += [trade(5.0, c="L", entry=T0 + 3 * S, exit_=T0 + 4 * S), trade(5.0, c="M", entry=T0 + 4 * S, exit_=T0 + 5 * S)]
    a = x.account(r)
    assert a["trips"] == 11 and a["left_out"] == 3 and a["a_month"] == pytest.approx(11 / 32 * 30)   # L finds it full, M not
    assert a["mean"] == pytest.approx((10 + 5) / 11)


def lake(root):
    """Three coins on both venues over the first two days: A trades, PEPE is kPEPE, X is another coin under one name."""
    rng = np.random.default_rng(7)
    rows = {v: [] for v in x.VENUES}
    n = 576
    for c, hl, sym, m0, scale in (("A", "A", "PF_AUSD", 100.0, 1), ("PEPE", "kPEPE", "PF_PEPEUSD", 0.000004, 1000), ("X", "X", "PF_XUSD", 5.0, 1)):
        g, h, k = 0.0, [], []
        for _ in range(n):
            g = g * 0.9 + (0.02 if rng.random() < 0.03 else 0) + rng.normal(0, 0.0003)
            k.append(m0 * (1 + rng.normal(0, 0.001)))
            h.append(k[-1] * (1 + g) * scale * (3 if c == "X" else 1))
        for v, m, name, s in (("hyperliquid", h, hl, 1e6), ("kraken_futures", k, sym, 1e10)):
            rows[v].append(book(m, late_s=32 if v == "hyperliquid" else 0, size=s).with_columns(
                symbol=pl.lit(name), coin=pl.lit(hl if v == "hyperliquid" else c)))
            f = root / "free/perps_all" / v / "funding" / f"{name}.parquet"
            f.parent.mkdir(parents=True, exist_ok=True)
            hours = [i for i in range(-3, 49) if i % 7 or v == "hyperliquid"]
            pl.DataFrame({"ts_us": [T0 + i * H for i in hours], "funding_rate": [1e-5 * (i % 5 - 2) for i in hours]}).write_parquet(f)
    for v, fr in rows.items():
        d = root / "perps_books" / v
        d.mkdir(parents=True)
        df = pl.concat(fr)
        for i in range(2):
            lo = T0 + i * x.DAY_US
            df.filter((pl.col("slot_us") >= lo) & (pl.col("slot_us") < lo + x.DAY_US)).write_parquet(d / f"{x.stamp(lo)[:10]}.parquet")


def test_the_run_and_the_second_program_agree(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "trials/registry.jsonl"))
    lake(tmp_path)
    o = x.run(tmp_path)
    assert o["coins"]["X"]["other"] and not o["coins"]["PEPE"]["other"] and {r["coin"] for r in o["rows"]} == {"A", "PEPE"}
    assert o["leak"]["ok"] and o["missing"] > 0 and o["reading"]["verdict"] == "too few"
    assert "hand:hl_kraken_gap:rule" in (tmp_path / "trials/registry.jsonl").read_text(encoding="utf-8")
    assert {r["coin"] for r in o["beside"]} == {"X"} and "with these round trips" in x.markdown(o).lower()      # shown, not judged
    assert o["gone"]["trips"] + o["still"]["trips"] == o["summary"]["trips"] and 0.5 < o["carries"] < 1
    md = x.markdown(o)
    assert "## Verdict: too few" in md and "Left out as another coin or unit: X" in md
    c = second.check(tmp_path, o)
    assert c["same"] and c["trips"] == len(o["rows"]) and c["worst"] < 1e-6
    o["rows"][0]["net"] += 0.01
    assert not second.check(tmp_path, o)["same"]
