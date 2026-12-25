"""stinkbid_vol (results/stinkbid_vol_prereg.md) on made-up minutes: sigma by hand and against X17's volatility, no
minute from the hour on in it, the multiples, the floor, the scaled bid's fill and exit, equal distances giving S1's own
fills, the five conditions at their edges, T8's days and the cascade. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_vol.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkbid_s1 as s1
from lab.experiments import stinkbid_vol as v
from lab.experiments import stinkbid_x17 as x17

T0 = v.LO - 200 * s1.HOUR_US                     # 200 hours before the judged window
H = 60


def walk(hours=260, seed=0, step=0.001):
    """Minutes of a random walk from T0: h and l around the close."""
    rng = np.random.default_rng(seed)
    n = hours * H
    c = 100 * np.exp(np.cumsum(rng.normal(0, step, n)))
    w = np.abs(rng.normal(0, step, n))
    return {"t": T0 + np.arange(n, dtype=np.int64) * s1.MIN_US, "h": c * (1 + w), "l": c * (1 - w), "c": c}


def zigzag(hours=260, a=0.01):
    """Flat hours whose closes swing between 100 and 100 x (1 + a): every hourly log return is +-ln(1 + a)."""
    c = np.repeat(np.where(np.arange(hours) % 2, 100 * (1 + a), 100.0), H)
    return {"t": T0 + np.arange(len(c), dtype=np.int64) * s1.MIN_US, "h": c.copy(), "l": c.copy(), "c": c}


def test_numbers_are_the_preregistered():
    assert len(v.COINS) == 20 and v.LEVELS == (0.04, 0.07, 0.10) and (v.SIGMA_HOURS, v.FLOOR) == (168, 0.015)
    assert (v.LO, v.END) == (s1._us("2022-12-01"), s1._us("2026-07-01")) and v.CASH == 600
    assert (v.MIN_NET_BPS, v.MAX_DD, v.COIN_SHARE, v.DAYS_X) == (40.0, 0.15, 0.60, 1.5)
    assert [p[1:] for p in v.PARTS] == [(s1._us(a), s1._us(b)) for a, b in (
        ("2022-12-01", "2023-12-01"), ("2023-12-01", "2024-12-01"), ("2024-12-01", "2025-12-01"),
        ("2025-12-01", "2026-07-01"))]
    assert v.TRIAL["id"] == "hand:stinkbid_vol:rule" and v.TRIAL["n"] == 1
    assert s1.COST == pytest.approx(0.0009) and s1.TP == 0.03 and s1.HOLD_MIN == 360


def test_sigma_by_hand_and_no_sigma_without_seven_days():
    m = zigzag()
    hr = s1.hours(m)
    sig = v.sigma(m, hr["start"])
    r = np.log(1.01)                             # 168 returns, half up and half down: mean 0
    assert sig[169] == pytest.approx(r * np.sqrt(168 / 167)) and np.isnan(sig[:169]).all()
    assert np.isfinite(sig[169:]).all()          # the grid starts an hour after the first minute, then 168 returns


def test_sigma_is_x17s_volatility_with_seven_days(monkeypatch):
    m = walk()
    hr = s1.hours(m)
    monkeypatch.setattr(x17, "VOL_HOURS", v.SIGMA_HOURS)
    ref = x17.vol_at(m, [{"fill_t": int(t) + 5 * s1.MIN_US} for t in hr["start"]])
    np.testing.assert_allclose(v.sigma(m, hr["start"]) * np.sqrt(24 * 365), ref, rtol=1e-9)


def test_sigma_uses_only_minutes_before_the_hour():
    m = walk()
    hr = s1.hours(m)
    k = 210
    sig, i = v.sigma(m, hr["start"]), k * H
    late = {x: a.copy() for x, a in m.items()}
    for x in "hlc":
        late[x][i:] *= 3.0                       # every minute from the hour on
    new = v.sigma(late, hr["start"])
    assert (new[169:k + 1] == sig[169:k + 1]).all() and new[k + 1] != sig[k + 1]
    late["c"][i - 1] *= 1.01                     # the last minute before the hour
    new = v.sigma(late, hr["start"])
    assert new[k] != sig[k] and (new[169:k] == sig[169:k]).all()
    assert v.leak_free(m, hr, sig)
    peek = np.r_[sig[1:], np.nan]                # a sigma that knows the hour it is used in
    assert not v.leak_free(m, hr, peek)


def test_multiples_pool_the_early_hours_only():
    m = zigzag()
    hr = s1.hours(m)
    sig = v.sigma(m, hr["start"])
    e = v.early(hr, sig)
    assert len(e) == 200 - 169                   # hours with a sigma before the judged window
    hr["ref"][180] = np.nan
    assert len(v.early(hr, sig)) == len(e) - 1   # no reference close, no bid, not counted
    k = v.multiples([np.array([0.01, 0.02]), np.array([]), np.array([0.05])])
    assert k["median_sigma"] == 0.02 and k["k"] == pytest.approx([2, 3.5, 5])
    assert (k["coin_hours"], k["coins"]) == (3, 2)


def test_scaled_bid_fills_at_its_distance_and_exits_as_s1():
    m = zigzag()
    hr = s1.hours(m)
    sig = v.sigma(m, hr["start"])
    i = 205 * H                                  # hour 205: the last close before it is 100 (hour 204)
    s = sig[205]
    bid = 100 * (1 - 3 * s)
    m["l"][i + 7] = bid * 0.998 * (1 + 1e-9)     # not 0.2 % through
    assert v.scaled(m, hr | {"low": np.minimum.reduceat(m["l"], hr["first"])}, sig, [3, 5, 9]) == []
    m["l"][i + 9] = bid * 0.998 * (1 - 1e-9)
    f, = v.scaled(m, s1.hours(m), sig, [3, 5, 9])
    assert f["level"] == 0.04 and f["dist"] == pytest.approx(3 * s) and f["entry"] == pytest.approx(bid)
    assert f["fill_t"] == m["t"][i + 9] and f["how"] == "tp" and f["net"] == pytest.approx(0.03 - 0.0009)


def test_floor_holds_the_bid_and_no_history_no_bid():
    m = zigzag(a=0.001)                          # sigma about 0.1 %: 3 sigma is under the floor
    m["l"][205 * H + 3] = 100 * 0.985 * 0.998 - 1e-6
    m["l"][100 * H + 3] = 1.0                    # before the first sigma
    f = v.scaled(m, s1.hours(m), v.sigma(m, s1.hours(m)["start"]), [3, 5, 40])
    assert [(x["level"], x["dist"]) for x in f] == [(0.04, 0.015), (0.07, 0.015)]
    assert f[0]["entry"] == pytest.approx(98.5) and f[0]["fill_t"] == f[1]["fill_t"] == m["t"][205 * H + 3]


def test_equal_distances_are_s1s_fills():
    m = walk(seed=3, step=0.004)
    hr = s1.hours(m)
    want = [f for d in v.LEVELS for f in s1.simulate(m, d, hr)]
    got = v.scaled(m, hr, np.ones(len(hr["start"])), list(v.LEVELS))
    assert len(want) > 10 and [{k: x for k, x in f.items() if k != "dist"} for f in got] == want


def test_scaled_against_a_plain_loop():
    """The whole rule again minute by minute, without S1's code."""
    m = walk(hours=1200, seed=5, step=0.002)
    ks, c = [2.0, 3.0, 4.0], m["c"]
    want = []
    for lv, k in zip(v.LEVELS, ks):
        i = 0
        while i < len(c):
            h = i // H
            if i % H or h < 169:
                i += 1
                continue
            x = np.log(c[(h - 168) * H - 1:h * H:H])
            d = max(k * np.std(np.diff(x), ddof=1), 0.015)
            bid = c[i - 1] * (1 - d)
            f = next((j for j in range(i, min(i + H, len(c))) if m["l"][j] <= bid * 0.998), None)
            if f is None:
                i += H
                continue
            e, px = len(c) - 1, c[-1]
            for j in range(f + 1, len(c)):
                if j == f + 360:                 # S1's time exit: capped at the target only if that minute trades it
                    e, px = j, min(c[j], bid * 1.03) if m["h"][j] >= bid * 1.03 * 1.002 else c[j]
                    break
                if m["h"][j] >= bid * 1.03 * 1.002:
                    e, px = j, bid * 1.03
                    break
            want.append((lv, int(m["t"][f]), int(m["t"][e]), bid, px))
            i = -(-(e + 1) // H) * H
    hr = s1.hours(m)
    got = [(f["level"], f["fill_t"], f["exit_t"], f["entry"], f["exit"])
           for f in v.scaled(m, hr, v.sigma(m, hr["start"]), ks)]
    assert len(want) > 10 and [g[:3] for g in got] == [w[:3] for w in want]
    np.testing.assert_allclose([g[3:] for g in got], [w[3:] for w in want], rtol=1e-9)


def described(net=41.0, pnl=(1, 1, 1, 1), dd=0.149, positive=12, days=150):
    return {"pooled": {"net_bps": net}, "parts": [{"fills": 5, "pnl_usd": p} for p in pnl], "book": {"dd": dd},
            "positive": positive, "days": days}


@pytest.mark.parametrize("change, failing", [
    ({}, None), ({"net": 40.0}, 0), ({"net": None}, 0), ({"pnl": (1, 1, 1, -0.1)}, 1), ({"pnl": (1, 0, 1, 1)}, 1),
    ({"dd": 0.15}, 2), ({"positive": 11}, 3), ({"days": 149}, 4)])
def test_each_condition_at_its_edge(change, failing):
    j = v.judge(described(**change), 100)
    assert [i for i, r in enumerate(j["rules"]) if not r["pass"]] == ([] if failing is None else [failing])
    assert j["pass"] is (failing is None)


def test_t8_days_count_the_empty_days():
    f = [{"fill_t": v.LO + d * v.DAY_US, "net": 0.01 if d % 3 else -0.005} for d in range(0, 1300, 2)]
    x = np.zeros((v.END - v.LO) // v.DAY_US)
    for a in f:
        x[(a["fill_t"] - v.LO) // v.DAY_US] = a["net"]
    z = 1.6448536 + 0.8416212
    assert len(x) == 1308 and v.t8_days(f)["days"] == pytest.approx((z * x.std() / x.mean()) ** 2, rel=1e-6)
    assert v.t8_days([{**a, "net": -a["net"]} for a in f])["days"] is None


def test_cascade_is_the_deepest_run_touching_the_day():
    def fill(at, low, n=30):
        a = (s1._us(at) - v.LO) // s1.MIN_US
        return {"coin": "BTC", "level": 0.04, "gross": 0.0, "a": a, "b": a + n - 1, "lows": np.full(n, low),
                "closes": np.ones(n)}
    r = v.cascade([fill("2025-10-09 23:50", 0.7), fill("2025-10-10 21:00", 0.5), fill("2025-10-11 00:00", 0.1)])
    assert r["start"] == "2025-10-10 21:00" and r["depth_usd"] == pytest.approx(-5 - 10 * s1.COST)
    r = v.cascade([fill("2025-10-09 23:50", 0.7), fill("2025-10-11 00:00", 0.1)])
    assert r["start"] == "2025-10-09 23:50"      # it runs into the day
    assert v.cascade([fill("2025-10-11 00:00", 0.1)]) is None


def test_the_run_end_to_end_on_a_small_archive(tmp_path, monkeypatch):
    """Two coins, their fills stored first: the run registers its trial after the checks, reads the committed
    multiples, never fills from 2026-07-01 on, and stops on a changed fill or multiple."""
    hist, res, reg = tmp_path / "h", tmp_path / "r", tmp_path / "registry.jsonl"
    res.mkdir()
    raw = {}
    for n, c in enumerate(("BTC", "AAVE")):
        early_ = walk(hours=400, seed=n, step=0.004)
        late = walk(hours=400, seed=n + 9, step=0.004)
        late["t"] = late["t"] - T0 + v.END - 200 * s1.HOUR_US      # around the cut
        m = {k: np.r_[early_[k], late[k]] for k in "thlc"}
        d = hist / f"symbol={c}USDT"
        d.mkdir(parents=True)
        rows = pl.DataFrame({"open_time_us": m["t"], "high": m["h"], "low": m["l"], "close": m["c"]})
        rows.write_parquet(d / "a.parquet")
        raw[c] = [f for f in s1.run_all({c: m}) if f["fill_t"] >= v.LO]
    for name, c in (("stinkbid_s1", "BTC"), ("stinkbid_x17", "AAVE")):
        (res / f"{name}.json").write_text(json.dumps({"fills": raw[c]}))
        monkeypatch.setitem(v.cap.EXPECT, name, len(raw[c]))
    monkeypatch.setattr(v, "COINS", ("BTC", "AAVE"))
    monkeypatch.setattr(v, "RESULTS", res)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    k = v.find_k(hist)
    kf = res / "k.json"
    kf.write_text(json.dumps({**k, "median_sigma": 1.0}))
    with pytest.raises(SystemExit, match="multiples"):
        v.run(hist, kf)
    kf.write_text(json.dumps(k))
    o = v.run(hist, kf)
    assert json.loads(reg.read_text().splitlines()[-1])["id"] == v.TRIAL["id"]
    assert o["fills"] and all(v.LO <= f[2] and f[4] < v.END for f in o["fills"])
    assert o["rules"]["fixed"]["9"]["pooled"]["fills"] < sum(len(x) for x in raw.values())
    text = v.markdown(json.loads(json.dumps(o, default=float)))
    assert "**Verdict: " in text and "\u2014" not in text
    raw["BTC"][0]["entry"] += 1e-9
    (res / "stinkbid_s1.json").write_text(json.dumps({"fills": raw["BTC"]}))
    reg.unlink()
    with pytest.raises(SystemExit, match="stored"):
        v.run(hist, kf)
    assert not reg.exists()                      # stopped before the trial and any number
