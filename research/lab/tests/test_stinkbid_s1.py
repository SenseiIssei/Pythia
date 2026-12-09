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


def lake(root, coins, t0, n=9000, seed=7, month="2022-11"):
    """Made-up minutes with deep wicks, one parquet a coin, in the lake's layout."""
    import polars as pl
    rng = np.random.default_rng(seed)
    for k, c in enumerate(coins):
        t = t0 + np.arange(n, dtype=np.int64) * s.MIN_US
        px = 100 * (k + 1) * np.exp(np.cumsum(rng.normal(0, 0.002, n)))
        lo = px * (1 - np.abs(rng.normal(0, 0.003, n)))
        wick = rng.random(n) < 0.004
        lo[wick] *= 1 - rng.uniform(0.03, 0.13, wick.sum())
        hi = px * (1 + np.abs(rng.normal(0, 0.003, n)))
        d = root / f"symbol={c}USDT"
        d.mkdir(parents=True, exist_ok=True)
        pl.DataFrame({"open_time_us": t, "open": px, "high": hi, "low": lo, "close": px, "volume": np.ones(n)}
                     ).write_parquet(d / f"{month}.parquet")


def test_s1_output_byte_identical(tmp_path, monkeypatch):
    """S1's own run on made-up minutes writes the bytes it wrote before the coin, cut and cost arguments."""
    import hashlib
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "reg.jsonl"))
    monkeypatch.setattr(s, "RESULTS", tmp_path)
    lake(tmp_path / "hist", s.COINS, s.VALID[0] - 72 * s.HOUR_US)
    assert s.main(["--hist", str(tmp_path / "hist")]) == 0
    h = {f: hashlib.sha256((tmp_path / f).read_bytes()).hexdigest() for f in ("stinkbid_s1.json", "stinkbid_s1.md")}
    assert h == {"stinkbid_s1.json": "156ffbf43a0e13405d446582da1000a0ff7e1e8d321be4991f9c8b3d82247f79",
                 "stinkbid_s1.md": "3b5d3ab4b3e44b1944bdea46006cd16424b1eef0e88fca487112b3e96d6de39e"}


def test_coin_list_cut_and_cost(tmp_path):
    lake(tmp_path, ("BTC", "ETH", "SOL", "XRP"), s.VALID[0] - 72 * s.HOUR_US)
    assert list(s.load_all(tmp_path)) == ["BTC", "ETH", "SOL"]
    ms = s.load_all(tmp_path, ("XRP", "BTC"))
    assert list(ms) == ["XRP", "BTC"]
    cut = s.load_all(tmp_path, ("XRP",), s.VALID[0])["XRP"]
    assert cut["t"].max() < s.VALID[0] and len(cut["t"]) == 72 * 60
    a, b = s.run_all(ms), s.run_all(ms, 20 / 1e4)
    assert a and [x["fill_t"] for x in a] == [x["fill_t"] for x in b]
    assert all(y["net"] == pytest.approx(x["gross"] - 0.002) for x, y in zip(a, b))
    assert s.book(a, ms, s.VALID[0], s.VALID[0] + 48 * s.HOUR_US, 60.0)["end_equity"] != \
        s.book(a, ms, s.VALID[0], s.VALID[0] + 48 * s.HOUR_US)["end_equity"]
