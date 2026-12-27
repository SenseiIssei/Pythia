"""stinkask (results/stinkask_prereg.md) on hand-built bars: the fill 0.2 % through, the cover and its minute with the time exit
at the worse price, a coin that doubles inside the hold, one position a slot, S1's bids on the same bars upside down, funding's
sign, the account at the highs, the leak check with a planted look ahead, each bar at its edge, the second program. Nothing read
from the lake.

Run from research/lab:  python -m pytest tests/test_stinkask.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkask as t
from lab.experiments import stinkask_check as second
from lab.experiments import stinkbid_s1 as s1
from lab.ops import trial_audit

LO, M, H = t.LO, s1.MIN_US, s1.HOUR_US


def flat(hours: int = 24, highs: dict | None = None, lows: dict | None = None, closes: dict | None = None, start: int = LO) -> dict:
    """A coin closing at 100 all the time, its lows above every cover (110), but for single minutes."""
    n = hours * 60
    m = {"t": start + np.arange(n, dtype=np.int64) * M, "h": np.full(n, 100.0), "l": np.full(n, 110.0), "c": np.full(n, 100.0)}
    for x, d in (("h", highs), ("l", lows), ("c", closes)):
        for i, v in (d or {}).items():
            m[x][i] = v
    return m


def one(m: dict, d: float = 0.04) -> list[tuple]:
    return [((f["fill_t"] - LO) // M, (f["exit_t"] - LO) // M, f["how"], round(f["exit"], 9)) for f in t.simulate(m, d)]


def wild(seed: int, n: int = 24 * 60 * 12, start: int = LO) -> dict:
    """Minutes that fall and jump enough for many fills, with gaps."""
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, 0.004, n)))
    m = {"t": start + np.arange(n, dtype=np.int64) * M, "h": c * (1 + r.random(n) * 0.004), "l": c * (1 - r.random(n) * 0.004), "c": c}
    keep = r.random(n) > 0.02
    return {x: v[keep] for x, v in m.items()}


def full(ms: dict, rates: dict | None = None) -> list[dict]:
    fs = t.run_all(ms)
    for c, m in ms.items():
        own = [f for f in fs if f["coin"] == c]
        t.paths(m, own)
        t.fund(own, rates or {})
    return fs


def test_numbers_are_the_preregistered():
    assert (s1.LEVELS, s1.THROUGH, s1.TP, s1.HOLD_MIN, s1.ORDER_USD) == ((0.04, 0.07, 0.10), 0.002, 0.03, 360, 10.0)
    assert (len(t.COINS), t.CASH, t.JUDGED) == (20, 600.0, "20") and t.COSTS == {"9": pytest.approx(0.0009), "20": pytest.approx(0.002)}
    assert (t.MIN_FILLS, t.MIN_NET_BPS, t.MIN_T, t.MIN_PARTS) == (300, 40.0, 3.0, 3)
    assert (t.COIN_FILLS, t.COIN_SHARE, t.MAX_DD, t.BEST_DAYS) == (10, 0.60, 0.15, 3)
    assert [s1._day(a) for a, _ in t.PARTS] == ["2022-12-01", "2023-10-24", "2024-09-15", "2025-08-08"] and t.PARTS[-1][1] == t.END
    assert t.TRIAL["id"] == "hand:stinkask:rule" and t.TRIAL["sharpe"] is None
    assert [r[2] for r in trial_audit.DECLARED if r[0] == t.NAME] == [t.TRIAL["n"]] == [1]


def test_a_sell_fills_only_when_the_high_runs_through_it():
    assert one(flat(highs={70: 104.2})) == []                                       # the ask is 104, through is 104.208
    assert one(flat(highs={70: 104.21}))[0][0] == 70
    assert one(flat(highs={30: 120.0})) == []                                       # no close before the first hour, no ask
    f = t.simulate(flat(highs={70: 112.0}), 0.10)[0]
    assert f["entry"] == pytest.approx(110.0) and len(t.run_all({"A": flat(highs={70: 112.0})})) == 3


def test_the_cover_starts_a_minute_later_and_needs_0_2_percent():
    tp = 104 * 0.97                                                                  # 100.88, through at 100.678
    assert one(flat(highs={70: 105.0}, lows={70: 90.0, 90: 100.7, 95: 100.6})) == [(70, 95, "tp", pytest.approx(tp))]
    f = t.simulate(flat(highs={70: 105.0}, lows={95: 100.6}), 0.04)[0]
    assert f["gross"] == pytest.approx(0.03)


def test_the_time_exit_and_the_worse_price_in_its_minute():
    assert one(flat(highs={70: 105.0})) == [(70, 430, "time", 100.0)]
    # target and time in one minute: the short pays the higher of 100.88 and the close
    assert one(flat(highs={70: 105.0}, lows={430: 90.0})) == [(70, 430, "tp", pytest.approx(100.88))]
    assert one(flat(highs={70: 105.0}, lows={430: 90.0}, closes={430: 103.0})) == [(70, 430, "time", 103.0)]
    assert one(flat(6, highs={70: 105.0})) == [(70, 359, "end", 100.0)]              # the data ends first


def test_a_coin_that_doubles_inside_the_hold():
    n = 24 * 60
    c = np.where(np.arange(n) < 100, 100.0, 200.0)
    m = {"t": LO + np.arange(n, dtype=np.int64) * M, "h": np.where(np.arange(n) == 200, 260.0, c), "l": c, "c": c}
    fs = full({"BTC": m})
    assert [(f["level"], (f["fill_t"] - LO) // M) for f in fs] == [(0.04, 100), (0.07, 100), (0.10, 100)]
    assert [f["gross"] for f in fs] == [pytest.approx(1 - 200 / (100 * (1 + d))) for d in s1.LEVELS]
    assert fs[0]["gross"] < -0.92 and all(f["how"] == "time" for f in fs)            # no stop: near the whole notional is gone
    p = t.priced(fs, 0.002)
    assert s1.stats(p)["worst_bps"] == pytest.approx((1 - 200 / 104 - 0.002) * 1e4)
    a = t.account(fs, 0.002, n)
    loss = sum(10 * (260 / (100 * (1 + d)) - 1) for d in s1.LEVELS) + 0.06
    assert (a["most"], a["fall_at"], a["fall_open"]) == (3, "2022-12-01 03:20", 3)
    assert a["fall_usd"] == pytest.approx(loss) and a["fall"] == pytest.approx(loss / 600) and a["lowest"] == pytest.approx(600 - loss)
    assert a["ratio"] == pytest.approx((600 - loss) / sum(2600 / (100 * (1 + d)) for d in s1.LEVELS)) and a["breach"] == 0
    b = t.book(p, {"BTC": m}, LO + n * M)
    assert b["end_equity"] == pytest.approx(600 + 10 * sum(f["net"] for f in p)) and b["dd"] == pytest.approx(1 - b["end_equity"] / 600)


def test_one_position_a_slot_and_the_next_ask_at_a_full_hour():
    m = flat(highs={70: 105.0, 75: 105.0, 110: 105.0, 130: 105.0}, lows={90: 100.0})
    assert [x[:3] for x in one(m)] == [(70, 90, "tp"), (130, 490, "time")]            # 75 is taken, 110 has no ask yet
    m = flat(highs={70: 105.0, 125: 105.0, 185: 105.0}, lows={120: 100.0})             # covered in the hour's first minute
    assert [x[0] for x in one(m)] == [70, 185]


def test_the_same_bars_upside_down_are_s1s_bids():
    r = np.random.default_rng(3)
    n = 24 * 60 * 5
    c = np.full(n, 100.0)
    up = {"t": LO + np.arange(n, dtype=np.int64) * M, "h": c.copy(), "l": c + 9, "c": c}
    up["h"][r.integers(60, n, 60)] = 115.0
    up["l"][r.integers(60, n, 15)] = 85.0
    down = {"t": up["t"], "h": 200 - up["l"], "l": 200 - up["h"], "c": 200 - up["c"]}
    for d in s1.LEVELS:
        asks, bids = t.simulate(up, d), s1.simulate(down, d)
        assert len(asks) > 8 and {f["how"] for f in asks} >= {"tp", "time"}
        assert [(f["fill_t"], f["exit_t"], f["how"]) for f in asks] == [(f["fill_t"], f["exit_t"], f["how"]) for f in bids]


def test_funding_is_the_shorts_gain_when_the_rate_is_positive(monkeypatch):
    m = flat(highs={70: 105.0})                                                      # held over 02:00 to 07:00, six settlements
    rates = {LO + h * H: 0.001 for h in range(24)}
    f = full({"BTC": m}, rates)[0]
    assert f["known"] and f["fund"] == pytest.approx(6 * 0.001 * 100 / 104)
    assert full({"BTC": m}, {x: -v for x, v in rates.items()})[0]["fund"] == pytest.approx(-f["fund"])
    a, b = t.priced([f], 0.002)[0]["net"], t.priced([f], 0.002, False)[0]["net"]
    assert a - b == pytest.approx(f["fund"]) and b == pytest.approx(1 - 100 / 104 - 0.002)
    late = full({"BTC": m}, {LO + 10 * H: 0.001})[0]                                 # the coin's funding starts later
    assert (late["fund"], late["known"]) == (0.0, False)
    monkeypatch.setattr(t.hl, "HOURLY", LO)
    gap = full({"BTC": m}, {x: v for x, v in rates.items() if x != LO + 3 * H})[0]
    assert gap["miss"] == 1 and gap["fund"] == pytest.approx(f["fund"])


def test_leak_check_passes_and_a_look_ahead_is_red():
    start = t.LEAK[0]
    ms = {c: flat(96, highs={600 + i: 115.0, 3480 + i: 115.0}, lows={3600: 90.0}, start=start) for i, c in enumerate(t.COINS[:6])}
    r = t.leak(ms)
    assert r["ok"] and r["decisions"]["entry"] == 36 and r["decisions"]["exit tp"] == 18 and r["runs"] > 20

    def ahead(df):                                                                   # says it sold a minute before the minute was over
        out = t.decisions(df)
        return out.with_columns(pl.when(pl.col("leg") == "entry").then(pl.col("known_us") - M).otherwise(pl.col("known_us")).alias("known_us"))
    assert not t.leak(ms, ahead)["ok"]
    with pytest.raises(SystemExit, match="no entry"):
        t.leak({"BTC": flat(48, start=start)})


def _fills(net=0.0045, days=400, coins=20, swing=0.004, per=1) -> list[dict]:
    """per fills a day over the whole window on changing coins, the net going up and down by swing."""
    step = (t.END - LO) // t.DAY_US // days
    return [{"coin": t.COINS[(i + j) % coins], "level": 0.04, "fill_t": LO + i * step * t.DAY_US, "how": "tp", "gross": net + 0.002,
             "net": net + (swing if i // 20 % 2 else -swing)} for i in range(days) for j in range(per)]


def _bars(fills, dd=0.1):
    j = t.judge(fills, dd)
    assert j["pass"] == all(r["pass"] for r in j["rules"])
    return [r["pass"] for r in j["rules"]]


def test_each_bar_at_its_edge():
    assert _bars(_fills()) == [True] * 7
    assert _bars(_fills(days=300))[0] and not _bars(_fills(days=299))[0]
    assert _bars(_fills(0.00401))[1] and not _bars(_fills(0.00399))[1]
    assert not _bars(_fills(swing=0.04))[2]
    assert not _bars(_fills(), 0.15)[5]

    def parts(*sign):
        return _bars([f | {"net": 0.005 * sign[next(i for i, (a, b) in enumerate(t.PARTS) if a <= f["fill_t"] < b)]} for f in _fills()])[3]
    assert parts(-1, 1, 1, 1) and not parts(-1, -1, 1, 1) and not parts(1, 1, 1, -1)

    def coins(bad):
        return _bars([f | {"net": -0.001 if f["coin"] in t.COINS[:bad] else 0.02} for f in _fills()])[4]
    assert coins(8) and not coins(9)
    few = [f for f in _fills(coins=19)] + [{"coin": t.COINS[19], "level": 0.04, "fill_t": LO, "how": "tp", "gross": 0.0, "net": -0.01}] * 9
    assert "of 19" in t.judge(few, 0.1)["rules"][4]["value"]                          # a coin with 9 fills is not counted
    assert t.judge([], 0.0)["pass"] is False


def test_the_best_days_and_t_by_day():
    d = t.DAY_US
    fs = [{"fill_t": LO + i * d + j, "net": v} for i, day in enumerate(([0.01, 0.02], [0.05], [0.04], [0.03], [-0.01, -0.02])) for j, v in enumerate(day)]
    b = t.without_best(fs)
    assert [x[0] for x in b["days"]] == ["2022-12-02", "2022-12-03", "2022-12-01"]     # 0.05, 0.04, then 0.03 on two days, the earlier
    assert b["net_bps"] == pytest.approx(0.0, abs=1e-9)
    v = np.array([0.03, 0.05, 0.04, 0.03, -0.03])
    assert t.day_t(fs) == pytest.approx(v.mean() / (v.std(ddof=1) / 5 ** 0.5)) and t.day_t(fs[:2]) is None


def test_weekly_correlation():
    fs = [{"fill_t": LO + i * t.WEEK_US, "net": v} for i, v in enumerate((0.1, -0.2, 0.3))]
    r = t.correlations(fs, {"same": fs, "other": [f | {"net": -f["net"]} for f in fs], "none": []})
    assert r["same"]["corr"] == pytest.approx(1) and r["other"]["corr"] == pytest.approx(-1) and r["none"]["corr"] is None
    assert (r["same"]["weeks"], r["same"]["both_down"], r["other"]["both_down"], r["other"]["bids_down"]) == (187, 1, 0, 2)


def _store(tmp_path, ms, stem="2022-12"):
    for c, m in ms.items():
        d = tmp_path / f"symbol={c}USDT"
        d.mkdir(exist_ok=True)
        pl.DataFrame({"open_time_us": m["t"], "high": m["h"], "low": m["l"], "close": m["c"]}).write_parquet(d / f"{stem}.parquet")


def test_no_file_from_the_lockbox_is_opened(tmp_path):
    m = flat(24)
    _store(tmp_path, {"BTC": m})
    for stem in ("2026-07", "2026-07-01", "2026-12-26"):
        (tmp_path / "symbol=BTCUSDT" / f"{stem}.parquet").write_bytes(b"not a parquet file, reading it raises")
    got = t.load("BTC", tmp_path)
    assert all(np.array_equal(got[x], m[x]) for x in m)


def test_the_second_program_gives_the_same_fills(tmp_path, monkeypatch):
    ms = {c: wild(i + 30, 24 * 60 * 6) for i, c in enumerate(t.COINS[:6])}
    _store(tmp_path, ms)
    real = second.month
    monkeypatch.setattr(second, "month", lambda s, y, m, cs: real(s, y, m, cs) if y == 2022 else {})
    rates = {LO + h * H: 1e-5 * (h % 7 - 3) for h in range(24, 24 * 6 + 1) if h % 11}
    monkeypatch.setattr(t.hl, "HOURLY", LO)
    monkeypatch.setattr(second, "EVERY_HOUR", LO // M)
    monkeypatch.setattr(second, "STOP", LO // M + 24 * 60 * 6 + 1)                   # the made up minutes end here
    done = second.walk(tmp_path, {c: {x // M: v for x, v in rates.items()} for c in second.COINS})
    fs = full(ms, rates)
    assert len(fs) > 60 and any(not f["known"] for f in fs) and any(f["miss"] for f in fs) and {f["how"] for f in fs} == {"tp", "time", "end"}

    def key(rows):
        return sorted((*r[:5], round(r[5], 12), None if r[6] is None else round(r[6], 12) + 0.0) for r in rows)
    assert key(done) == key((f["coin"], f["level"], f["fill_t"] // M, f["exit_t"] // M, f["how"], f["gross"], f["fund"] if f["known"] else None) for f in fs)


def test_a_whole_small_run_and_its_page(tmp_path, monkeypatch):
    """run() on a made up store: the stored fills come back or it stops, the trial is registered, the page has no em dash."""
    start = t.LEAK[0]
    ms = {c: wild(i + 50, 24 * 60 * 8, start) for i, c in enumerate(t.COINS)}
    hist = tmp_path / "hist" / "binance_spot" / "klines_1m"
    hist.mkdir(parents=True)
    _store(hist, ms, "2024-11")
    (tmp_path / "r").mkdir()
    monkeypatch.setattr(t, "RESULTS", tmp_path / "r")
    monkeypatch.setattr(t.hl, "funding", lambda root, c: {} if c == "XLM" else {start + h * H: 1e-5 for h in range(24 * 8 + 1)})
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "reg.jsonl"))
    bids = s1.run_all(ms)

    def store():
        for name, cs in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", t.x17.COINS)):
            (tmp_path / "r" / f"{name}.json").write_text(json.dumps({"fills": [f for f in bids if f["coin"] in cs]}, default=float), encoding="utf-8")
    store()
    o = json.loads(t.dump(t.run(tmp_path)))
    assert o["leak"]["ok"] and o["funding"]["missing"] == sum(f[0] == "XLM" for f in o["fills"]) > 0
    assert o["account"]["most"] > 3 and len(o["worst"]) == 10 and o["correlation"]["both"]["fills"] == sum(o["again"].values())
    assert [r["id"] for r in map(json.loads, (tmp_path / "reg.jsonl").read_text().splitlines())].count("hand:stinkask:rule") == 1
    text = t.markdown(o)
    assert "**Verdict:" in text and "## The 10 worst fills" in text and "\u2014" not in text
    assert t.markdown(o | {"verdict": o["verdict"] | {"pass": True}}).count("proposed to the owner, no money") == 1
    bids[0]["exit"] += 1
    store()
    with pytest.raises(SystemExit, match="stored fills"):
        t.run(tmp_path)
