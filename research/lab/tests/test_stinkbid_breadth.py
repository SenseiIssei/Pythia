"""stinkbid_breadth (results/stinkbid_breadth_prereg.md) on made-up bars: the 5 minute build, when a coin counts, the fill
bar that never takes profit, no look ahead, the account's paths and costs, each condition at its edge, the calibration's
stop, and the second program on the same bars. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_breadth.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkbid_breadth as b
from lab.experiments import stinkbid_breadth_check as chk
from lab.experiments import stinkbid_s1 as s1
from lab.ops import trial_audit

BAR, HOUR = b.BAR_US, b.HOUR_US
OPEN = {"first_day": "2023-01-01", "last_day": None, "delisted": False}


def bars(n, start=b.LO - HOUR, px=100.0, q=1e6, step=BAR):
    t = start + np.arange(n, dtype=np.int64) * step
    return {"t": t, "h": np.full(n, px), "l": np.full(n, px), "c": np.full(n, px), "q": np.full(n, q)}


def random_bars(seed=1, days=80, start=b.WARM):
    """A jumpy walk with deep wicks, 5 minute bars from the first warm up day."""
    rng, n = np.random.default_rng(seed), days * 288
    c = 100 * np.exp(np.cumsum(rng.standard_t(3, n) * 0.004))
    w = np.where(rng.random(n) < 0.01, rng.random(n) * 0.12, rng.random(n) * 0.003)
    return {"t": s1._us(start.isoformat()) + np.arange(n, dtype=np.int64) * BAR, "h": c * (1 + rng.random(n) * 0.01), "l": c * (1 - w), "c": c,
            "q": rng.lognormal(np.log(10e6 / 288), 0.3, n)}


def test_numbers_are_the_preregistered():
    assert len(b.KNOWN) == 20 and b.LEVERAGE == 2 and (b.AGE_D, b.VOL_D, b.MIN_VOL) == (30, 30, 10e6)
    assert (b.MIN_FILLS, b.MIN_COINS, b.MIN_NET, b.MIN_T, b.COIN_FILLS, b.COIN_SHARE) == (500, 40, 40.0, 3.0, 10, 0.6)
    assert (b.COST, b.COST_THIN, b.CALIB_BPS) == (pytest.approx(0.0009), pytest.approx(0.002), 10.0)
    assert b.PARTS[0][1] == b.LO and b.PARTS[-1][2] == b.HI and all(x[2] == y[1] for x, y in zip(b.PARTS, b.PARTS[1:]))
    assert [r[2] for r in trial_audit.DECLARED if r[0] == b.NAME] == [1] and b.TRIAL["n"] == 1
    assert (chk.START * 1_000_000, chk.STOP * 1_000_000) == (b.LO, b.HI) and chk.KNOWN == set(b.KNOWN + b.LEFT_OUT)


def test_five_minute_bars_from_minutes_with_a_gap():
    m = bars(12, start=b.LO, step=b.MIN_US)
    m |= {"h": np.arange(12.0), "l": -np.arange(12.0), "c": np.arange(12.0) * 10}
    m = {k: np.delete(v, [4, 7]) for k, v in m.items()}
    f = b.five(m)
    assert list(f["t"]) == [b.LO, b.LO + BAR, b.LO + 2 * BAR]
    assert list(f["h"]) == [3, 9, 11] and list(f["l"]) == [-3, -9, -11] and list(f["c"]) == [30, 90, 110]
    assert b.same_bars(f, f) == {"built": 3, "stored": 3, "both": 3, "equal": 3}


def test_a_coin_counts_from_30_days_and_10_million_known_the_day_before():
    vol = np.full((b.LAST - b.WARM).days + 1, 10e6)
    assert b.counts(OPEN, vol).all()
    assert not b.counts(OPEN, vol - 1).any()
    on = b.counts(OPEN | {"first_day": "2023-10-05"}, vol)
    assert np.argmax(on) == (date(2023, 11, 4) - b.FIRST).days
    on = b.counts(OPEN | {"last_day": "2023-10-20", "delisted": True}, vol)
    assert on.sum() == 19                                                    # to 2023-10-19
    hole = vol.copy()
    hole[30] = np.nan                                                        # 2023-10-01 without a bar
    on = b.counts(OPEN, hole)
    assert on[0] and not on[1:31].any() and on[31:].all()
    low = np.r_[np.zeros(15), np.full(len(vol) - 15, 20e6)]                  # half of the 30 days: the median is 10 M
    assert b.counts(OPEN, low)[0] and not b.counts(OPEN, np.r_[0.0, low[:-1]])[0]


def test_volumes_from_a_day_on_move_no_earlier_day_nor_itself():
    vol = np.random.default_rng(0).uniform(5e6, 15e6, (b.LAST - b.WARM).days + 1)
    d, off = 200, (b.FIRST - b.WARM).days
    later = vol.copy()
    later[d + off:] = 1e12
    x, y = b.counts(OPEN, vol), b.counts(OPEN, later)
    assert (x[:d + 1] == y[:d + 1]).all() and y[d + 17:].all() and not x[d + 17:].all()


def test_daily_volume_sums_a_day_and_leaves_a_missing_one_out():
    m = bars(288 * 2, start=s1._us("2023-09-01"), q=2.0)
    v = b.daily_volume(m)
    assert list(v[:2]) == [576, 576] and np.isnan(v[2:]).all()


def test_the_bar_that_fills_never_takes_profit():
    m = bars(12 * 9)
    for k in "hlc":
        m[k][14:] = 97.0
    m["l"][14], m["h"][14] = 95.0, 110.0                                     # through 96 x 0.998 and over the target at once
    f, = b.trades("X", m)
    assert (f["how"], f["entry"], f["fill_t"]) == ("time", pytest.approx(96.0), m["t"][14])
    assert f["exit_t"] == m["t"][14] + 6 * HOUR and f["gross"] == pytest.approx(97 / 96 - 1)
    m["h"][15] = 96 * 1.03 * 1.002 + 1e-9
    f, = b.trades("X", m)
    assert f["how"] == "tp" and f["exit_t"] == m["t"][15] and f["gross"] == pytest.approx(0.03)


def test_bids_only_in_the_window_and_on_days_that_count():
    m = bars(288 * 3, start=b.LO - 24 * HOUR)
    for d in range(3):
        m["l"][288 * d + 100] = 95.0
    assert [f["day"] for f in b.trades("MATIC", m)] == ["2023-10-01", "2023-10-02"]
    on = np.zeros(b.N_DAYS, dtype=bool)
    on[1] = True
    f, = b.trades("MATIC", m, on)
    assert (f["day"], f["coin"], f["name"]) == ("2023-10-02", "MATIC", "POL")


def test_later_prices_move_no_earlier_fill():
    m = random_bars()
    cut = int(m["t"][60 * 288])
    z = {k: v.copy() for k, v in m.items()}
    for k in "hlc":
        z[k][60 * 288:] *= 0.5
    old, new = ([f for f in b.trades("X", x) if f["exit_t"] < cut] for x in (m, z))
    assert len(old) > 5 and old == new


def test_paths_hold_the_low_for_five_minutes_and_carry_a_missing_bar():
    m = {k: np.delete(v, 2) for k, v in bars(4, start=b.LO).items()}
    m["l"][:], m["c"][:] = [90.0, 80.0, 70.0], [99.0, 98.0, 97.0]
    f = {"fill_t": b.LO, "exit_t": b.LO + 3 * BAR, "entry": 100.0}
    b.paths(m, [f])
    assert (f["a"], f["b"]) == (0, 19) and len(f["lows"]) == len(f["closes"]) == 20
    assert list(f["lows"][::5]) == pytest.approx([0.9, 0.8, 0.98, 0.7]) and set(f["lows"][:5]) == {0.9}
    assert list(f["closes"][4::5]) == pytest.approx([0.99, 0.98, 0.98, 0.97])


def held(coin, gross, minute=60, low=1.0):
    n = 30
    return {"coin": coin, "level": 0.04, "fill_t": b.LO + minute * b.MIN_US, "gross": gross, "a": minute, "b": minute + n - 1,
            "lows": np.full(n, low), "closes": np.ones(n)}


def test_account_takes_9_bps_for_a_known_and_20_for_a_new_coin():
    r = b.accounts([held("BTC", 0.03)], [held("ARB", 0.03)], 1, 4)
    k, a, e = r["judged"]["known"], r["judged"]["all"], r["a slot for every coin that ever counts"]["all"]
    y = b.N_DAYS / 365.25
    assert (k["slots"], a["slots"], e["slots"]) == (60, 63, 72)
    assert k["net_year"] * y == pytest.approx(2 / 60 * (0.03 - 0.0009))
    assert a["net_year"] * y == pytest.approx(2 / 63 * (0.03 - 0.0009 + 0.03 - 0.0020))
    c = r["all at 20 bps"]["known"]
    assert c["net_year"] * y == pytest.approx(2 / 60 * (0.03 - 0.0020)) and c["eur_mean"] == pytest.approx(2160 / c["net_year"])
    assert k["eur_lower"] is None                                            # one week in 144: the lower end is 0


def fills(coins=40, each=13, net=0.0041, days=400):
    out = []
    for i in range(coins * each):
        t = b.LO + (i * 997 % days) * b.DAY_US * 1003 // days
        out.append({"coin": f"C{i % coins}", "name": f"C{i % coins}", "day": s1._day(t), "fill_t": t, "gross": net + 0.002, "how": "tp",
                    "net": net + (0.0001 if i % 2 else -0.0001)})
    return out


GOOD = {"known": {"eur_lower": 30_000.0}, "all": {"eur_lower": 29_999.0, "liquidations": 0}}


def held_rules(fs, acc=GOOD):
    j = b.judge(fs, acc)
    assert j["pass"] == all(r["pass"] for r in j["rules"])
    return [r["pass"] for r in j["rules"]]


def test_each_condition_at_its_edge():
    assert held_rules(fills()) == [True] * 6
    assert held_rules(fills()[:499])[0] is False and held_rules(fills(39, 20))[0] is False
    assert held_rules(fills(net=0.0040))[1] is False
    noisy = fills()
    for f in noisy:
        f["net"] += 0.2 if int(f["day"][-2:]) % 2 else -0.2
    assert held_rules(noisy)[2] is False
    late = fills()
    for f in late:
        if f["fill_t"] >= b.PARTS[2][1]:
            f["net"] = 0.0
    assert held_rules(late)[3] is False
    for losers, ok in ((16, True), (17, False)):
        fs = fills()
        for f in fs:
            if int(f["coin"][1:]) < losers:
                f["net"] = -0.0001
        assert held_rules(fs)[4] is ok
    assert held_rules([], GOOD)[:5] == [False] * 5


def test_the_account_condition():
    def six(known, wide, liq=0):
        return held_rules(fills(), {"known": {"eur_lower": known}, "all": {"eur_lower": wide, "liquidations": liq}})[5]
    assert six(100.0, 99.0) and not six(100.0, 100.0) and not six(100.0, 99.0, 1)
    assert six(None, 99.0) and not six(None, None) and not six(100.0, None)


def test_renamed_coins_are_one_coin():
    fs = [f | {"name": b.ONE_COIN.get(f["coin"], f["coin"])} for f in fills() if f["coin"] in ("C0", "C1")]
    for f in fs:
        f["name"] = "POL"
    assert list(b.summary(fs)["coins"]) == ["POL"]


def test_calibration_stops_only_when_five_minutes_flatter():
    one = [{"gross": 0.01, "how": "tp"}] * 3
    assert b.calibration(one, [{"gross": 0.0109, "how": "tp"}] * 3)["ok"]
    assert not b.calibration(one, [{"gross": 0.0111, "how": "tp"}] * 3)["ok"]
    assert b.calibration(one, [{"gross": -0.05, "how": "tp"}] * 3)["ok"] and not b.calibration(one, [])["ok"]


def test_the_second_program_gives_the_same_fills():
    n = 0
    for seed in range(4):
        m = random_bars(seed)
        gap = np.r_[2000:2100, 12_000:12_020]
        m = {k: np.delete(v, gap) for k, v in m.items()}
        on = b.counts(OPEN, b.daily_volume(m))
        a = {(f["level"], f["fill_t"] // 1_000_000): (f["exit_t"] // 1_000_000, f["how"], pytest.approx(f["gross"])) for f in b.trades("X", m, on)}
        rows = zip((m["t"] // 1_000_000).tolist(), *(m[k].tolist() for k in "hlcq"))
        c = {(x[0], x[1]): x[2:] for x in chk.walk(rows, chk.ts("2023-01-31"), chk.STOP)}
        assert a.keys() == c.keys() and all(tuple(c[k]) == v for k, v in a.items())
        n += len(a)
    assert n > 40


@pytest.fixture
def lake(tmp_path, monkeypatch):
    """The known coins' minutes and two new coins' bars, in the archive's layout."""
    spot = tmp_path / "hist" / "binance_spot"

    def put(kind, coin, m):
        d = spot / kind / f"symbol={coin}USDT"
        d.mkdir(parents=True)
        for name, lo, hi in (("2023-09", 0, s1._us("2023-10-01")), ("2023-10", s1._us("2023-10-01"), s1._us("2026-07-01")),
                             ("2026-07", s1._us("2026-07-01"), 1 << 62)):
            k = (m["t"] >= lo) & (m["t"] < hi)
            pl.DataFrame({"open_time_us": m["t"][k], "high": m["h"][k], "low": m["l"][k], "close": m["c"][k],
                          "quote_volume": m["q"][k]}).write_parquet(d / f"{name}.parquet")
    for i, c in enumerate(b.KNOWN):
        m = random_bars(10 + i, 40)
        put("klines_5m", c, m)
        put("klines_1m", c, m)                                               # one minute in five: the same bars when built
    for i, c in enumerate(("ARB", "PAXG", "NOHL")):
        put("klines_5m", c, random_bars(40 + i, 80) | {"q": np.full(80 * 288, 1e6)})
    p = tmp_path / "free" / "perps_all" / "hyperliquid" / "listings.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({c: OPEN | {"base": c} for c in ("ARB", "PAXG", "BTC", "GONE")}))
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))
    monkeypatch.setattr(b, "top33_days", lambda: {"ARB": "2023-10-20"})
    return tmp_path


def test_the_run_end_to_end(lake):
    o = json.loads(b.dump(b.run(lake)))
    assert o["calibration"]["diff_bps"] == 0 and o["coins"]["count"] == 1 and {f[0] for f in o["fills"]} == {"ARB"}
    assert o["coins"]["least"] == 0 and o["accounts"]["judged"]["all"]["slots"] == 63
    assert o["after_top33"]["fills"] + o["before_top33"]["fills"] == o["result"]["pooled"]["fills"] == len(o["fills"]) > 0
    assert "hand:stinkbid_breadth:rule" in (lake / "registry.jsonl").read_text()
    md = b.markdown(o)
    assert "Verdict: FAIL" in md and "stand in for" in md and "## In words" in md and "2025-10-10" in md and chr(0x2014) not in md


def test_no_number_for_new_coins_when_the_calibration_stops(lake, monkeypatch):
    monkeypatch.setattr(b, "CALIB_BPS", -1.0)
    monkeypatch.setattr(b, "new_coins", lambda *a: pytest.fail("read a new coin"))
    o = json.loads(b.dump(b.run(lake)))
    assert "result" not in o and "fills" not in o and "STOPPED" in b.markdown(o)


def test_new_coins_are_hyperliquids_outside_the_20(lake):
    listed = json.loads((lake / "free/perps_all/hyperliquid/listings.json").read_text())
    assert list(b.new_coins(listed, lake / "hist/binance_spot/klines_5m")) == ["ARB"]
    m = b.load("ARB", lake / "hist/binance_spot/klines_5m")
    assert m["t"][-1] < b.HI and len(m["t"]) == 80 * 288
