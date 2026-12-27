"""stinkbid_cap (results/stinkbid_cap_prereg.md) on made-up minutes: the pull, the minute that overshoots, the return only at a
full hour, a slot left free that fills later, the cap off equal to S1's code, the leak check with a planted look ahead, the
cascades, each bar at its edge, the second program. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_cap.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkbid_cap as t
from lab.experiments import stinkbid_cap_check as second
from lab.experiments import stinkbid_capital as k
from lab.experiments import stinkbid_s1 as s1

LO, M = t.LO, s1.MIN_US


def flat(hours: int = 24, lows: dict | None = None, highs: dict | None = None, start: int = LO) -> dict:
    """A coin closing at 100 all the time, but for single minutes' lows and highs; the highs stay under every target unless given."""
    n = hours * 60
    m = {"t": start + np.arange(n, dtype=np.int64) * M, "h": np.full(n, 90.0), "l": np.full(n, 100.0), "c": np.full(n, 100.0)}
    for i, v in (lows or {}).items():
        m["l"][i] = v
    for i, v in (highs or {}).items():
        m["h"][i] = v
    return m


def at(fills, *f):
    return [tuple((x["fill_t"] - LO) // M if y == "min" else x[y] for y in f) for x in fills]


def wild(seed: int, n: int = 24 * 60 * 12) -> dict:
    """Minutes that fall and jump enough for many fills, with gaps."""
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, 0.004, n)))
    m = {"t": LO + np.arange(n, dtype=np.int64) * M, "h": c * (1 + r.random(n) * 0.004), "l": c * (1 - r.random(n) * 0.004), "c": c}
    keep = r.random(n) > 0.02
    return {x: v[keep] for x, v in m.items()}


def test_numbers_are_the_preregistered():
    assert (t.CAP, k.SLOTS, t.JUDGED) == (20, 60, "20") and k.COSTS["20"] == pytest.approx(0.002)
    assert (t.MAX_DD, t.MAX_LESS, t.MIN_PARTS, k.MAX_EUR, k.GOAL_EUR) == (0.45, 5.0, 3, 10_000.0, 180.0)
    assert [s1._day(a) for a, _ in t.PARTS] == ["2022-12-01", "2023-10-24", "2024-09-15", "2025-08-08"] and t.PARTS[-1][1] == t.END
    assert t.TRIAL["id"] == "hand:stinkbid_cap:20" and t.TRIAL["n"] == 1 and t.TRIAL["sharpe"] is None
    stored = json.loads((t.RESULTS / "stinkbid_exit_depth.json").read_text(encoding="utf-8"))
    assert t.LIMIT_NEW == stored["limits"]["new"]


def test_cap_off_is_s1s_code():
    ms = {c: wild(i) for i, c in enumerate(("BTC", "ETH", "SOL"))}
    key = lambda f: (f["fill_t"], f["coin"], f["level"])  # noqa: E731
    fills, pulls = t.simulate(ms, None)
    assert len(fills) > 50 and pulls == [] and sorted(fills, key=key) == sorted(s1.run_all(ms), key=key)
    capped, pulls = t.simulate(ms, 3)
    assert 0 < len(capped) < len(fills) and pulls


def test_the_pull_keeps_its_minute_and_stops_the_next():
    ms = {"A": flat(lows={70: 95.0}), "B": flat(lows={75: 92.0}), "C": flat(lows={75: 95.0}), "D": flat(lows={76: 95.0})}
    fills, pulls = t.simulate(ms, 2)                              # A, then in one minute B's two levels and C
    assert at(fills, "min", "coin", "level") == [(70, "A", 0.04), (75, "B", 0.04), (75, "B", 0.07), (75, "C", 0.04)]
    assert pulls == [{"t": LO + 75 * M, "open": 4, "fills": 3}]    # all three count: 4 open, 2 over the cap


def test_bids_return_only_at_a_full_hour_with_fewer_open():
    # A and B fill in hour 1 and pull at 2; both are out again at minute 80, C dips at 90 (no bid) and at 121 (bids again)
    up = {80: 105.0}
    ms = {"A": flat(lows={70: 95.0}, highs=up), "B": flat(lows={71: 95.0}, highs=up), "C": flat(lows={90: 95.0, 121: 95.0})}
    fills, _ = t.simulate(ms, 2)
    assert at(fills, "min", "coin") == [(70, "A"), (71, "B"), (121, "C")]
    # still open at 120: nothing the whole hour, though A and B leave in it
    up = {130: 105.0}
    ms = {"A": flat(lows={70: 95.0}, highs=up), "B": flat(lows={71: 95.0}, highs=up), "C": flat(lows={121: 95.0, 170: 95.0, 185: 95.0})}
    fills, _ = t.simulate(ms, 2)
    assert at(fills, "min", "coin") == [(70, "A"), (71, "B"), (185, "C")]
    assert t.shut(fills, 2, LO, LO + 5 * s1.HOUR_US) == [LO + 2 * s1.HOUR_US]


def test_an_exit_in_the_minute_before_the_hour_is_gone_one_in_its_first_is_not():
    for out, open_ in ((119, True), (120, False)):
        ms = {"A": flat(lows={70: 95.0}, highs={out: 105.0}), "B": flat(lows={125: 95.0})}
        fills, _ = t.simulate(ms, 1)
        assert ((125, "B") in at(fills, "min", "coin")) is open_


def test_a_skipped_fill_leaves_its_slot_free_for_a_later_one():
    up = {110: 105.0}
    ms = {"A": flat(lows={70: 95.0}, highs=up), "B": flat(lows={75: 95.0, 130: 95.0})}
    free, _ = t.simulate(ms, None)
    capped, _ = t.simulate(ms, 1)
    assert at(free, "min", "coin") == [(70, "A"), (75, "B")]         # B's slot is taken at 130
    assert at(capped, "min", "coin") == [(70, "A"), (130, "B")]


def test_leak_check_passes_and_a_look_ahead_is_red(monkeypatch):
    start = t.LEAK[0]
    names = k.COINS[:8]
    ms = {}
    for i, c in enumerate(names):                                  # 24 slots filled over minutes 600 to 607, again two days later
        lows = {600 + i: 85.0, 3480 + i: 85.0}
        ms[c] = flat(96, lows=lows, start=start)
    r = t.leak(ms)
    assert r["ok"] and r["decisions"]["pull"] == 2 and r["decisions"]["no bids"] > 0 and r["runs"] > 20

    def ahead(df):                                                 # says it pulled a minute before the minute was over
        out = t.decisions(df)
        return out.with_columns(pl.when(pl.col("leg") == "pull").then(pl.col("known_us") - M).otherwise(pl.col("known_us")).alias("known_us"))
    assert not t.leak(ms, ahead)["ok"]
    with pytest.raises(SystemExit, match="no pull"):
        t.leak({c: flat(48, start=start) for c in names})


def _fills(ms, cap):
    fs, ps = t.simulate(ms, cap)
    for c, m in ms.items():
        k.paths(m, [f for f in fs if f["coin"] == c], LO)
    return fs, ps


def test_cascades_are_concurrencys_and_the_capped_fills_fall_into_them():
    ms = {c: wild(i + 10) for i, c in enumerate(k.COINS[:5])}
    free, capped = _fills(ms, None)[0], _fills(ms, 4)[0]
    n = 24 * 60 * 12
    worst = k.concurrency(free, n, 0.002, LO)["worst"]
    rows = t.cascades(free, free, worst, 0.002)                    # the uncapped fills against themselves
    assert len(rows) == len(worst) > 1
    for r in rows:
        assert r["free"] == pytest.approx(r["capped"])
    every = t.cascades(free, capped, k.concurrency(free, n, 0.002, LO)["worst"], 0.002)
    if len(worst) < 20:                                            # all runs are listed, so all capped fills after the first are too
        assert sum(r["capped"]["fills"] for r in every) == len(capped)
    assert t.stretch([], 5, 0.002) == {"fills": 0, "coins": 0, "most": 0, "depth_usd": 0.0, "net_usd": 0.0}


def test_overshoot():
    o = t.overshoot([{"t": LO, "open": 20, "fills": 1}, {"t": LO + M, "open": 31, "fills": 12}, {"t": LO + 2 * M, "open": 20, "fills": 1}])
    assert (o["pulls"], o["median"], o["most"], o["counts"], o["most_at"]) == (3, 20.0, 31, {"20": 2, "31": 1}, "2022-12-01 00:01")


def _side(net=50.0, liq=(0, 0, 0), dd=0.44, eur=(None, 9_999.0, None), parts=(1, 1, 1, -1)):
    acc = [{"cost": c, "leverage": v, "liquidations": liq[v - 1], "dd_low": dd, "lower": eur[v - 1] and {"eur": eur[v - 1]}}
           for c in ("9", "20") for v in (1, 2, 3)]
    return {"pooled": {"20": {"net_bps": net}}, "accounts": acc, "parts": [{"fills": 1, "pnl_usd": p} for p in parts]}


def test_each_bar_at_its_edge():
    free = _side()

    def bars(**kw):
        return [r["pass"] for r in t.judge(_side(**kw), free)["rules"]]
    assert bars() == [True] * 5 and t.judge(_side(), free)["pass"]
    assert bars(liq=(1, 0, 0))[0] and not bars(liq=(0, 0, 1))[0] and not bars(liq=(0, 1, 0))[0]
    assert not bars(dd=0.45)[1]
    assert bars(net=45.0)[2] and not bars(net=44.9)[2]
    assert not bars(eur=(9_000.0, 10_000.0, None))[3] and bars(eur=(None, None, 9_000.0))[3]
    assert not bars(parts=(1, 1, 0, -1))[4]
    assert not t.judge(_side(dd=0.45), free)["pass"]


def test_the_second_program_gives_the_same_fills(tmp_path, monkeypatch):
    ms = {c: wild(i + 30, 24 * 60 * 6) for i, c in enumerate(k.COINS[:6])}
    for c, m in ms.items():
        d = tmp_path / f"symbol={c}USDT"
        d.mkdir()
        pl.DataFrame({"open_time_us": m["t"], "high": m["h"], "low": m["l"], "close": m["c"]}).write_parquet(d / "2022-12.parquet")
    monkeypatch.setattr(second, "FULL", 5)
    real = second.month
    monkeypatch.setattr(second, "month", lambda s, y, m: real(s, y, m) if y == 2022 else {})
    free, capped = second.walk(tmp_path)
    for b, cap in ((free, None), (capped, 5)):
        fills, pulls = t.simulate(ms, cap)
        assert len(fills) > 30
        want = sorted((f["coin"], f["level"], f["fill_t"] // M, f["exit_t"] // M, f["how"], round(f["gross"], 12)) for f in fills)
        assert sorted((*x[:5], round(x[5], 12)) for x in b.done) == want
        assert b.pulls == [(p["t"] // M, p["open"], p["fills"]) for p in pulls]


def test_the_page_from_a_small_run():
    ms = {c: wild(i + 50) for i, c in enumerate(k.COINS[:8])}
    n, sides, fs = 24 * 60 * 12, {}, {}
    for x, cap in (("free", None), ("capped", 6)):
        fs[x], pulls = _fills(ms, cap)
        fs[x].sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
        sides[x] = t.side(fs[x], n, 1.07, 103.0)
    o = {"generated": "now", "trial": t.TRIAL["id"], "pool": 1, "eurusd": 1.07, "limits": {"new": 1943.0, "old": 103.0},
         "again": {"fills": {"stinkbid_s1": {"fills": 346, "stored": 346}}, "accounts": 6, "accounts_off": 0.0},
         "leak": {"ok": True, "runs": 4, "cuts": ["a"], "decisions": {"pull": 1, "entry": 2}}, "verdict": t.judge(sides["capped"], sides["free"]),
         "sides": sides, "overshoot": t.overshoot(pulls), "hours_off": 3, "hours": 288, "pulled_minutes": 10, "skipped": s1.stats([]),
         "new": s1.stats([]), "cascades": t.cascades(fs["free"], fs["capped"], sides["free"]["concurrency"]["worst"], 0.002), "pulls": [],
         "fills": [["free", "BTC", 0.04, 1, 2, "tp", 300.0]]}
    text = t.markdown(json.loads(t.dump(o)))
    assert "**Verdict:" in text and "## The 20 deepest cascades" in text and "\u2014" not in text
    assert t.markdown(json.loads(t.dump(o | {"verdict": {"pass": True, "rules": []}}))).count("proposed to the owner, nothing more") == 1
