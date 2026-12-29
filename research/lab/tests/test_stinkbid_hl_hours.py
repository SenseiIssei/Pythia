"""The stink bids on Hyperliquid's own hours (results/stinkbid_hl_hours_prereg.md), on made-up candles: both bounds of a fill,
the slot, the end of the data, hours from minutes, numbers clustered by day against hand sums, the groups and the income, each
reading at its edge, a whole run that stops before a price of Hyperliquid and one that goes on, neither registering a trial,
and the second program on the same files.

Run from research/lab:  python -m pytest tests/test_stinkbid_hl_hours.py
"""

from __future__ import annotations

import ast
import json
import math
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkbid_capital as k
from lab.experiments import stinkbid_hl_hours as H
from lab.experiments import stinkbid_hl_hours_check as K
from lab.experiments import stinkbid_s1 as s1
from lab.experiments import stinkbid_x17 as x17

MIN, HOUR, DAY = s1.MIN_US, H.HOUR_US, H.DAY_US
T0 = H.LO


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def hours(rows, t0=T0):
    """(high, low, close) per hour."""
    a = np.array(rows, dtype=float)
    return {"t": t0 + np.arange(len(a), dtype=np.int64) * HOUR, "h": a[:, 0], "l": a[:, 1], "c": a[:, 2]}


FLAT = (100.0, 100.0, 100.0)
DEEP = (100.0, 95.0, 96.0)                                                       # fills the 4 % bid at 96 only
QUIET = (97.0, 95.9, 96.5)
TP = 96 * 1.03


def one(rows, d=0.04):
    return H.simulate(hours(rows), d)


def test_numbers_are_the_preregistered():
    assert (H.STORED, H.HOLD, H.MAX_ERROR, H.SHARE, H.OLD, H.DRAWS, H.SEED, H.MONTH, H.DAYS) == (416, 6, 10, 0.10, -11.2, 10_000, 20261229, 30.4375, 182)
    assert (s1._day(H.LO), s1._day(H.HI)) == ("2026-06-02", "2026-12-01") and (K.FROM, K.END) == (H.LO, H.HI)
    assert set(K.COINS) == set(k.COINS) and s1.LEVELS == (0.04, 0.07, 0.10)
    text = (H.RESULTS / f"{H.NAME}_prereg.md").read_text(encoding="utf-8")
    for x in ("2026-06-02 to 2026-11-30", "416 stored", "Over 10 bps a fill", "**10 %** of Binance's hours' income", "10,000 draws", "seed 20261229", "30.4375 / 182"):
        assert x in text


def test_a_fill_needs_the_hour_to_run_through_the_bid():
    at = 100 * (1 - 0.04) * (1 - 0.002)
    assert len(one([FLAT, (100, at, 96), *[QUIET] * 8])) == 1
    assert one([FLAT, (100, np.nextafter(at, 999), 96), *[QUIET] * 8]) == []
    assert one([(100, 50, 100), *[FLAT] * 3]) == []                              # the first hour has no close before it


def test_both_bounds_of_a_time_exit():
    f, = one([FLAT, DEEP, *[QUIET] * 4, (97, 95.9, 96.2), (97, 95.9, 95.0), (97, 95.9, 90)])
    assert (f["how"], f["k"], f["t"]) == ("time", 6, T0 + HOUR) and f["entry"] == pytest.approx(96)
    assert (f["low"], f["high_after"]) == (pytest.approx(95.0 / 96 - 1), pytest.approx(96.2 / 96 - 1))
    assert f["high"] == pytest.approx(0.03)                                      # the hour opened over the target: always within reach


def test_a_target_inside_the_hold_is_certain_and_one_around_the_sixth_hour_is_not():
    top = (TP * 1.002 + 1e-9, 95.9, 96.5)
    f, = one([FLAT, DEEP, QUIET, QUIET, QUIET, QUIET, top, QUIET, QUIET])         # H + 5
    assert (f["how"], f["k"], f["low"], f["high_after"]) == ("tp", 5, pytest.approx(0.03), pytest.approx(0.03))
    f, = one([FLAT, DEEP, QUIET, QUIET, QUIET, QUIET, QUIET, top, QUIET])         # H + 6
    assert (f["how"], f["low"], f["high_after"]) == ("time", pytest.approx(96.5 / 96 - 1), pytest.approx(0.03))
    f, = one([FLAT, DEEP, *[QUIET] * 4, (98.9, 96, 98.9), (99, 96, 98.95), FLAT])  # closes over the target, never 0.2 % through
    assert (f["how"], f["low"], f["high_after"]) == ("time", pytest.approx(0.03), pytest.approx(0.03))


def test_the_slot_is_free_after_the_low_bounds_exit():
    top, fall = (100.0, 95.9, 100.0), (100.0, 95.0, 100.0)
    a = one([FLAT, DEEP, QUIET, top, fall, *[QUIET] * 9])                         # target in H + 2, the next fill one hour later
    assert [(f["t"] - T0) // HOUR for f in a] == [1, 4]
    c = 100 * 0.95 ** np.arange(17)
    b = one([FLAT, *zip(c[:-1], c[1:], c[1:])])                                  # falling on: time exits, every seventh hour
    assert [(f["t"] - T0) // HOUR for f in b] == [1, 8, 15]


def test_the_data_end_inside_the_hold():
    f = one([FLAT, DEEP, QUIET, (97, 95.9, 94.0)])[0]
    assert (f["how"], f["low"], f["high_after"]) == ("end", pytest.approx(94 / 96 - 1), pytest.approx(94 / 96 - 1))
    assert one([FLAT, DEEP])[0]["low"] == pytest.approx(0)


def walk(seed, n, t0, vol=0.0035):
    """Minutes of a restless coin: open time, high, low, close."""
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.standard_t(3, n) * vol))
    o = np.r_[100, c[:-1]]
    w = np.abs(r.normal(0, vol / 2, (2, n)))
    return {"t": t0 + np.arange(n, dtype=np.int64) * MIN, "h": np.maximum(o, c) * (1 + w[0]), "l": np.minimum(o, c) * (1 - w[1]), "c": c}


def test_hours_from_minutes_and_a_missing_one():
    m = walk(1, 300, T0)
    x = H.to_hours(m, T0 + HOUR)
    assert list(x["t"]) == [T0 + i * HOUR for i in range(1, 5)]
    assert (x["h"][0], x["l"][0], x["c"][0]) == (m["h"][60:120].max(), m["l"][60:120].min(), m["c"][119])
    assert H.whole(x, T0 + HOUR, T0 + 5 * HOUR, "x") is x
    with pytest.raises(SystemExit, match="lacks an hour"):
        H.whole(x, T0 + HOUR, T0 + 6 * HOUR, "x")


@pytest.mark.parametrize("seed", range(4))
def test_the_second_program_walks_to_the_same_fills(seed):
    m = walk(seed, 20 * 1440, T0)
    m = {x: v[:-7 * 60 * (seed % 2) or None] for x, v in m.items()}
    end = int(m["t"][-1]) + MIN
    px = {int(t): v for t, *v in zip(m["t"], m["h"], m["l"], m["c"])}
    K_END, K.END = K.END, end
    try:
        for d in s1.LEVELS:
            real = s1.simulate(m, d)
            walked = K.by_minute(px, d)
            assert [(f["fill_t"], f["exit_t"]) for f in real] == [(f["t"], f["exit_t"]) for f in walked]
            assert [f["gross"] for f in real] == pytest.approx([f["gross"] for f in walked], abs=1e-12)
            a, b = H.simulate(H.to_hours(m, T0), d), K.by_hour(K.hourly(px, T0), d)
            assert len(a) > 5 and [f["t"] for f in a] == [f["t"] for f in b]
            assert [f["low"] for f in a] == pytest.approx([f["low"] for f in b]) and [f["high_after"] for f in a] == pytest.approx([f["after"] for f in b])
            mine = {f["t"]: f for f in a}
            for f in real:                                                        # a target surely inside the hold is one in the minutes too
                g = mine.get(f["fill_t"] - f["fill_t"] % HOUR)
                if g:
                    assert g["low"] <= g["high_after"] <= g["high"] and f["gross"] <= g["high"] + 1e-12
                    assert g["how"] != "tp" or f["how"] == "tp"
    finally:
        K.END = K_END


@pytest.mark.parametrize("high, gross", [(TP * 1.0019, 99.0 / 96 - 1), (TP * 1.0021, 0.03)])
def test_a_close_over_the_target_after_six_hours(high, gross):
    n = 60 + 361                                                                 # filled in the first minute of the second hour
    m = {"t": T0 + np.arange(n, dtype=np.int64) * MIN, "h": np.full(n, 97.0), "l": np.full(n, 96.5), "c": np.full(n, 97.0)}
    m["c"][59], m["l"][60], m["h"][-1], m["c"][-1] = 100, 95, high, 99.0
    f, g = s1.simulate(m, 0.04)[0], K.by_minute({int(t): v for t, *v in zip(m["t"], m["h"], m["l"], m["c"])}, 0.04)[0]
    assert f["exit_t"] == g["exit_t"] and f["gross"] == pytest.approx(gross) and g["gross"] == pytest.approx(gross)


# ---------------------------------------------------------------- numbers by day

def fill(day, low, coin="BTC", hour=0, level=0.04, **kw):
    return {"coin": coin, "level": level, "t": T0 + day * DAY + hour * HOUR, "entry": 96.0, "low": low, "high": 0.03, "high_after": max(low, 0.0),
            "how": "time", "k": 6, **kw}


def test_mean_and_t_are_clustered_by_day():
    f = [fill(0, 0.02), fill(0, 0.02, hour=1), fill(3, -0.01), fill(5, 0.01, coin="ETH")]
    m = H.mean(f, 0.0009)
    u = np.array([0.02, -0.02, 0.0])                                             # day sums of the residuals from 0.01
    assert (m["fills"], m["days"], m["coins"], m["net"]) == (4, 3, 2, pytest.approx(91))
    assert m["t"] == pytest.approx(0.0091 / (math.sqrt(3 / 2 * (u @ u)) / 4))
    assert H.mean([], 0.0) == {"fills": 0, "net": None, "t": None, "days": 0, "coins": 0} and H.mean(f[:2], 0.0)["t"] is None


def test_less_of_two_sets_and_its_band():
    idx = H.draws()
    assert idx.shape == (10_000, 182) and np.array_equal(idx, H.draws())
    b = [fill(d, 0.01) for d in range(0, 60, 2)]
    a = [fill(d, 0.013) for d in range(0, 60, 2)]
    x = H.less(a, b, idx)
    assert x["bps"] == pytest.approx(30) and x["band"] == pytest.approx([30, 30]) and x["t"] is None and x["days"] == 30
    c = [fill(d, 0.01 + (0.02 if d % 4 else -0.02)) for d in range(0, 60, 2)]
    lo, hi = H.less(c, b, idx)["band"]
    assert lo < H.less(c, b, idx)["bps"] < hi and hi - lo > 50


def test_income_and_its_change():
    b, a = [fill(0, 0.02), fill(9, -0.01)], [fill(0, 0.02), fill(9, 0.01), fill(9, 0.0, coin="ETH")]
    assert H.income(b, 0.0009) == pytest.approx(10 * 0.0082 * 30.4375 / 182)
    x = H.income_change(a, b, 0.0009, H.draws())
    assert x["usd"] == pytest.approx(H.income(a, 0.0009) - H.income(b, 0.0009)) and x["share"] == pytest.approx(0.0191 / 0.0082)
    assert x["band"][0] == 0 and x["t"] == pytest.approx(1.0, abs=0.01)           # one day carries it all


def test_the_methods_error_and_its_parts():
    real = [{**fill(0, 0.03), "how": "tp", "exit_t": T0 + 40 * MIN}, {**fill(1, 0.03), "how": "tp", "exit_t": T0 + DAY + 3 * HOUR},
            {**fill(2, 0.03), "how": "tp", "exit_t": T0 + 2 * DAY + 6 * HOUR}, {**fill(3, -0.01), "how": "time", "exit_t": T0 + 3 * DAY + 6 * HOUR},
            {**fill(4, 0.01), "how": "time", "exit_t": T0 + 4 * DAY + 6 * HOUR}]
    mine = [fill(0, 0.01), fill(1, 0.03), fill(2, 0.02), fill(3, -0.005), fill(5, 0.0)]
    e = H.method(mine, real, H.draws())
    assert e["bps"] == pytest.approx((0.055 / 5 - 0.09 / 5) * 1e4) and e["stop"] and e["shared"] == 4
    assert [(x["fills"], pytest.approx(x["adds"])) for x in e["rows"]] == [(1, -40), (1, 0), (1, -20), (1, 10)]
    assert (e["only_hours"]["fills"], e["only_minutes"]["fills"], e["inside"], e["under"], e["target_over_high"]) == (1, 1, 3, 1, 5)
    assert not H.method([{**f, "low": f["low"] - 0.00099} for f in real], real, H.draws())["stop"]
    assert H.method([{**f, "low": f["low"] - 0.00101} for f in real], real, H.draws())["stop"]


# ---------------------------------------------------------------- the two venues and the reading

def test_groups_names_and_parts():
    n = 183 * 24
    base = {"t": T0 - HOUR + np.arange(n, dtype=np.int64) * HOUR, "h": np.full(n, 100.0), "l": np.full(n, 99.0), "c": np.full(n, 100.0)}
    xa, xb = ({"BTC": {x: v.copy() for x, v in base.items()}} for _ in range(2))
    xa["BTC"]["l"][[1, 49, 73]] = 95.0                                           # hour 0 of the days 0, 2, 3
    xb["BTC"]["l"][[1, 25, 73]] = 95.0
    a = [fill(0, 0.02), fill(2, -0.02, high_after=-0.01), fill(3, 0.01)]
    b = [fill(0, 0.03), fill(1, 0.03)]
    v = H.venues(a, b, b, xa, xb, H.draws())
    assert [(g["group"], g["9 low"]["fills"], g["why"]) for g in v["table"]] == [
        ("shared, at Hyperliquid", 1, None), ("shared, at Binance", 1, None), ("only Binance", 1, 1), ("only Hyperliquid", 2, 1)]
    x, = v["named"]                                                              # day 3 fell on both, Binance's slot was not free
    assert (x["t"], x["then"], x["hl_fell"], x["bn_fell"]) == (T0 + 2 * DAY, "the loss", pytest.approx(-0.05), pytest.approx(-0.01))
    p = v["per_fill"]
    assert p["bps"] == pytest.approx(sum(p["parts"].values())) == pytest.approx((0.0073 - 0.0582) / 2 * 1e4)
    assert v["income"]["20"]["hl low"] == pytest.approx(10 * (0.01 - 0.006) * 30.4375 / 182)
    assert [H.followed(fill(0, lo, high_after=hi)) for lo, hi in ((0.001, 0.02), (-0.01, 0.0009), (0.0009, 0.001))] == ["the bounce", "the loss", "not told by hours"]


@pytest.mark.parametrize("stop, share, band, fill_band, want", [
    (True, -0.5, (-3, -1), (-20, -5), ("cannot be told", "stands unchecked")),
    (False, -0.11, (-3, -0.01), (-20, -5), ("the venue costs", "stands")),
    (False, -0.10, (-3, -0.01), (-11.2, -5), ("no difference shown", "stands")),
    (False, -0.5, (-3, 0.0), (-11, -5), ("no difference shown", "replaced")),
    (False, 0.11, (0.01, 3), (1, 5), ("the venue pays", "replaced")),
    (False, 0.5, (0.0, 3), (-30, -12), ("no difference shown", "replaced")),
])
def test_the_reading_at_its_edges(stop, share, band, fill_band, want):
    v = {"income": {"9": {"change": {"share": share, "band": band}}}, "per_fill": {"band": fill_band}}
    r = H.reading({"stop": stop}, None if stop else v)
    assert (r["label"], r["old"]) == want


# ---------------------------------------------------------------- whole runs

@pytest.fixture()
def lake(tmp_path, monkeypatch):
    """Two coins, 12 days before the end; Hyperliquid's hours are Binance's with noise, PEPE a thousandfold."""
    lo, t0 = H.HI - 11 * DAY, H.HI - 12 * DAY
    res = tmp_path / "results"
    res.mkdir()
    fills, rows = {"BTC": [], "PEPE": []}, []
    for i, c in enumerate(fills):
        m = walk(20 + i, 13 * 1440, t0)                                          # a day past the end that must not be read
        d = tmp_path / "hist" / "binance_spot" / "klines_1m" / f"symbol={c}USDT"
        d.mkdir(parents=True)
        pl.DataFrame({"open_time_us": m["t"], "high": m["h"], "low": m["l"], "close": m["c"]}).write_parquet(d / "a.parquet")
        cut = {x: v[:12 * 1440] for x, v in m.items()}
        fills[c] = [f for f in s1.run_all({c: cut}) if f["fill_t"] >= lo]
        x, r = H.to_hours(m, t0 + 3 * HOUR), np.random.default_rng(i)
        u = H.x17.HL_NAME.get(c, c)
        rows.append(pl.DataFrame({"coin": [u] * len(x["t"]), "ts_us": x["t"], **{n: x[n[0]] * (1000 if c == "PEPE" else 1) * (1 + r.normal(0, 0.004, len(x["t"])))
                                                                                for n in ("high", "low", "close")}}))
    (tmp_path / "free" / "hl_perps_1h").mkdir(parents=True)
    pl.concat(rows).write_parquet(tmp_path / "free" / "hl_perps_1h" / "candles.parquet")
    for n, c in (("stinkbid_s1", "BTC"), ("stinkbid_x17", "PEPE")):
        (res / f"{n}.json").write_text(json.dumps({"fills": [{**f, "vol": 1.0} for f in fills[c]]}, default=float))
    for mod, name, v in ((H, "LO", lo), (H, "DAYS", 11), (H, "STORED", len(fills["BTC"] + fills["PEPE"])), (H, "RESULTS", res), (H, "MONTH", 30.4375 * 11 / 182),
                         (H.dc, "RESULTS", res), (K, "RESULTS", res), (K, "FROM", lo), (K, "COINS", ["BTC", "PEPE"]), (K, "EARLY", t0), (k, "COINS", ("BTC", "PEPE")),
                         (s1, "COINS", ("BTC",)), (x17, "COINS", ("PEPE",))):
        monkeypatch.setattr(mod, name, v)
    monkeypatch.setenv("PYTHIA_DATA", str(tmp_path))
    import lab.data
    monkeypatch.setattr(lab.data, "ROOT", tmp_path)
    return tmp_path


def test_a_run_over_the_limit_never_reads_a_venue_price(lake, monkeypatch, reg, capsys):
    monkeypatch.setattr(H, "MAX_ERROR", 0.0)
    monkeypatch.setattr(H, "venue_hours", lambda *a: pytest.fail("a price of Hyperliquid was read"))
    assert H.main([]) == 0 and K.main() == 0 and "the same" in capsys.readouterr().out
    o = json.loads((lake / "results" / f"{H.NAME}.json").read_text())
    assert (o["reading"]["label"], o["venues"], o["trials"], list(o["fills"])) == ("cannot be told", None, 0, ["binance"])
    text = (lake / "results" / f"{H.NAME}.md").read_text(encoding="utf-8")
    assert "no price of Hyperliquid was read" in text and "Income, USD a month" not in text and not reg.exists()


def test_a_run_that_goes_on_agrees_with_the_second_program(lake, monkeypatch, reg, capsys):
    monkeypatch.setattr(H, "MAX_ERROR", 1e9)
    assert H.main([]) == 0 and K.main() == 0 and "the same" in capsys.readouterr().out
    o = json.loads((lake / "results" / f"{H.NAME}.json").read_text())
    g = {x["group"]: x["9 low"]["fills"] for x in o["venues"]["table"]}
    assert g["only Hyperliquid"] and g["only Binance"] and g["shared, at Binance"] == g["shared, at Hyperliquid"] and not reg.exists()
    assert "The hours in which only Hyperliquid fell" in (lake / "results" / f"{H.NAME}.md").read_text(encoding="utf-8")
    o["fills"]["hl"][3][4] += 1e-6                                               # the second program sees a changed fill
    (lake / "results" / f"{H.NAME}.json").write_text(json.dumps(o))
    assert K.main() == 1 and "DIFFERENT" in capsys.readouterr().out


def test_other_stored_fills_stop_the_run(lake):
    p = lake / "results" / "stinkbid_s1.json"
    j = json.loads(p.read_text())
    j["fills"][0]["net"] += 1e-9
    p.write_text(json.dumps(j))
    with pytest.raises(SystemExit, match="not the .* stored ones"):
        H.run(lake, lake / "hist" / "binance_spot" / "klines_1m")


def test_the_second_program_shares_no_code():
    tree = ast.parse(Path(K.__file__).read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names <= {"json", "math", "os", "datetime", "pathlib", "__future__", "pyarrow.compute", "pyarrow.parquet"}
