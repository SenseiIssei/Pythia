"""P9 (lab.experiments.hl_basis_p9, lab.collect.hl_spot) on a synthetic lake: the candidate rule, closed candles only,
the mapping check that drops a namesake, eligibility by history and volume, the carry on the short, the margin guard,
carry_on's thresholds, the lockbox cut, the checks that stop the run, the spread snapshots, the reading rule and the
trials registered first.

Run from research/lab:  python -m pytest tests/test_hl_basis_p9.py
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import hl_spot as S
from lab.collect import pit
from lab.experiments import hl_basis_p9 as P

DAY = pit.DAY_US
H = pit.HOUR_US
D0 = date(2025, 1, 6)                     # a Monday


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


# ---------------------------------------------------------------- the collector

SPOT_META = {"tokens": [{"index": 0, "name": "USDC"}, {"index": 1, "name": "UBTC", "fullName": "Unit Bitcoin"},
                        {"index": 2, "name": "HYPE"}, {"index": 3, "name": "UFART", "fullName": "Unit Fartcoin"},
                        {"index": 4, "name": "USDT0"}, {"index": 5, "name": "UPEPE"}, {"index": 6, "name": "NEKO"}],
             "universe": [{"name": "@142", "index": 142, "tokens": [1, 0]}, {"name": "@107", "index": 107, "tokens": [2, 0]},
                          {"name": "@162", "index": 162, "tokens": [3, 0]}, {"name": "@207", "index": 207, "tokens": [2, 4]},
                          {"name": "@300", "index": 300, "tokens": [5, 0]}, {"name": "@144", "index": 144, "tokens": [6, 0]}]}
PERP_META = {"universe": [{"name": "BTC"}, {"name": "HYPE"}, {"name": "FARTCOIN", "isDelisted": True},
                          {"name": "kPEPE"}, {"name": "PEPE2"}]}


def test_candidates_follow_rule_1():
    c = {r["pair"]: r for r in S.candidates(SPOT_META, PERP_META)}
    assert set(c) == {"@142", "@107", "@162"}                     # USDT0 quote, kilo perp and no perp left out
    assert c["@142"]["perp"] == "BTC" and c["@107"]["perp"] == "HYPE"
    assert c["@162"]["perp"] == "FARTCOIN" and c["@162"]["perp_delisted"] is True


def test_only_closed_days_are_stored():
    now = pit.us_of(date(2026, 1, 3)) // 1000 + 3_600_000
    raw = [{"t": pit.us_of(date(2026, 1, d)) // 1000, "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 10} for d in (1, 2, 3)]
    rows = S.candle_rows("@142", "spot", raw, now)
    assert [r["ts_us"] for r in rows] == [pit.us_of(date(2026, 1, 1)), pit.us_of(date(2026, 1, 2))]


# ---------------------------------------------------------------- the lake

def lake(tmp_path, days=420, fund=1.5e-5, spike_day=None, btc_fund=True):
    """UBTC/BTC tracking (5M USD a day), a namesake TRUMP (spot 0.01, perp 10), a thin UTHIN/THIN (1k USD a day), from
    D0; BTC funding fund an hour; candles and funding after the cut that must not be read."""
    free = tmp_path / "free"
    (free / "hl_spot").mkdir(parents=True)
    pairs = [{"pair": "@142", "index": 142, "token": "UBTC", "full_name": "Unit Bitcoin", "perp": "BTC", "perp_delisted": False},
             {"pair": "@9", "index": 9, "token": "TRUMP", "full_name": None, "perp": "TRUMP", "perp_delisted": False},
             {"pair": "@500", "index": 500, "token": "UTHIN", "full_name": "Unit Thin", "perp": "THIN", "perp_delisted": False}]
    (free / "hl_spot" / "pairs.json").write_text(json.dumps({"at_us": 0, "pairs": pairs}), encoding="utf-8")
    rng = np.random.default_rng(3)
    px = 50_000 * np.cumprod(1 + 0.01 * rng.standard_normal(days))
    rows = []
    for j in range(days):
        t = pit.us_of(D0 + timedelta(days=j))
        hi = px[j] * (1.5 if spike_day == j else 1.001)
        rows += [("@142", "spot", t, px[j], px[j] * 1.001, px[j] * 0.999, px[j], 100.0),
                 ("BTC", "perp", t, px[j], hi, px[j] * 0.999, px[j], 1000.0),
                 ("@9", "spot", t, 0.01, 0.01, 0.01, 0.01, 1e12),
                 ("TRUMP", "perp", t, 10.0, 10.0, 10.0, 10.0, 1e6),
                 ("@500", "spot", t, 2.0, 2.0, 2.0, 2.0, 500.0),
                 ("THIN", "perp", t, 2.0, 2.0, 2.0, 2.0, 500.0)]
    for j in range(3):                                            # after the lockbox cut
        t = P.CUT_US + j * DAY
        rows.append(("@142", "spot", t, 1e9, 1e9, 1e9, 1e9, 1e9))
    df = pl.DataFrame(rows, schema=["market", "kind", "ts_us", "open", "high", "low", "close", "volume"], orient="row")
    df = pit.stamp(df, 0, known=pl.col("ts_us") + DAY, backfilled=True)
    df.write_parquet(free / "hl_spot" / "candles.parquet")
    fdir = free / "perps_all" / "hyperliquid" / "funding"
    fdir.mkdir(parents=True)
    a = pit.us_of(D0) - 10 * DAY
    for coin, f in (("BTC", fund), ("TRUMP", fund), ("THIN", fund)):
        if coin == "BTC" and not btc_fund:
            continue
        ts = list(range(a, a + (days + 10) * DAY, H)) + [P.CUT_US + k * H for k in range(48)]
        fr = [f if t < P.CUT_US else 0.5 for t in ts]
        pl.DataFrame({"ts_us": ts, "coin": [coin] * len(ts), "funding_rate": fr}).write_parquet(fdir / f"{coin}.parquet")
    return free


def hlp_raw(year=0.10):
    t0 = pit.us_of(date(2024, 6, 1)) // 1000
    ts = [t0 + k * 10 * 86_400_000 for k in range(100)]
    val, pnl, v, p = [], [], 1e8, 0.0
    for t in ts:
        val.append([t, v])
        pnl.append([t, p])
        step = v * ((1 + year) ** (10 / 365) - 1)
        p += step
        v += step
    return {"value": val, "pnl": pnl, "btc": [[t, 50_000.0] for t in ts]}


SPREADS = {"spot:@142": 1.0, "perp:BTC": 0.5}


def test_mapping_drops_the_namesake_and_keeps_ubtc(tmp_path):
    data = P.load(lake(tmp_path))
    kept, dropped = P.mapping(data["pairs"], data["spot"], data["perp"])
    assert {p["pair"] for p in kept} == {"@142", "@500"}
    assert [p["pair"] for p in dropped] == ["@9"] and dropped[0]["why"] == "spot does not track"


def test_lockbox_rows_are_not_read(tmp_path):
    data = P.load(lake(tmp_path))
    assert data["max_ts"] <= P.CUT_US
    assert data["spot"]["@142"]["close"].max() < 1e9
    assert data["funding"]["BTC"]["f"].max() < 0.5


def test_run_registers_first_and_carries_the_funding(tmp_path):
    o = P.run(free=lake(tmp_path), spreads=SPREADS, raw_hlp=hlp_raw())
    ids = {r["id"] for r in metrics.read_registry()}
    assert {t["id"] for t in P.TRIALS} <= ids
    assert [e["token"] for e in o["ever_eligible"]] == ["UBTC"]          # UTHIN is too thin, TRUMP was dropped
    assert all(c["ok"] for c in o["checks"])
    b = next(b for b in o["books"] if b["rule"] == "always" and b["capital"] == 150)
    # one pair, the short is N = E / 1.5: the carry is the funding a year over 1.5 while data last
    assert b["stats"]["parts_year"]["basis"] == pytest.approx(0.0, abs=1e-9)
    assert 0.0 < b["stats"]["parts_year"]["funding"] < 1.5e-5 * 8760 / 1.5 + 1e-9
    assert b["stats"]["parts_year"]["fees"] < 0 and b["stats"]["parts_year"]["spreads"] < 0
    assert b["guards"] == 0 and b["judged"]
    assert o["hlp_year"] == pytest.approx(0.10, abs=0.01)
    assert {r["rule"] for r in b["reading"]["rules"]} and b["reading"]["verdict"] in ("worth a forward paper book",
                                                                                       "not worth it")
    assert "## Reading (C = 150, taker)" in P.markdown(json.loads(json.dumps(o, default=str)))


def test_carry_on_stays_out_below_the_entry(tmp_path):
    o = P.run(free=lake(tmp_path, fund=0.8e-5), spreads=SPREADS, raw_hlp=hlp_raw(), register=False)   # 7 % a year
    b = next(b for b in o["books"] if b["rule"] == "carry_on" and b["capital"] == 150)
    assert b["stats"]["mean_pairs"] == 0 and b["stats"]["ret"] == 0
    a = next(b for b in o["books"] if b["rule"] == "always" and b["capital"] == 150)
    assert a["stats"]["mean_pairs"] > 0


def test_margin_guard_resizes_on_a_spike(tmp_path):
    o = P.run(free=lake(tmp_path, spike_day=80), spreads=SPREADS, raw_hlp=hlp_raw(), register=False)
    b = next(b for b in o["books"] if b["rule"] == "always" and b["capital"] == 150)
    assert b["guards"] >= 1


def test_ten_usd_minimum_caps_the_pairs():
    assert int(50 // P.PAIR_USD) == 3 and int(150 // P.PAIR_USD) == 10 and int(14.9 // P.PAIR_USD) == 0


def test_a_failed_check_stops_the_run(tmp_path):
    with pytest.raises(SystemExit):
        P.run(free=lake(tmp_path, btc_fund=False), spreads=SPREADS, raw_hlp=hlp_raw(), register=False)


def test_spread_snapshot_takes_the_median():
    books = iter([(100.0, 100.2), (100.0, 100.4), (100.0, 100.1)])

    def poster(body):
        bid, ask = next(books)
        return {"levels": [[{"px": bid}], [{"px": ask}]]}

    out = P.snapshot([("perp", "BTC")], poster=poster, sleep=lambda s: None)
    assert out["perp:BTC"] == pytest.approx(0.2 / 2 / 100.1 * 1e4, rel=1e-3)


def test_reading_rule():
    st = {"cagr": 0.08, "sharpe": 1.5, "worst7": -0.01, "halves": [{"ret": 0.02}, {"ret": 0.03}]}
    assert P.reading(st, 0.05)["verdict"] == "worth a forward paper book"
    r = P.reading(st, 0.10)
    assert r["verdict"] == "not worth it" and r["failed"] == ["above HLP over the same days"]
    assert P.reading({**st, "halves": [{"ret": -0.01}, {"ret": 0.03}]}, 0.05)["failed"] == ["positive in both halves"]
