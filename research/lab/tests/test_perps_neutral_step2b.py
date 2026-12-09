"""PNS2B, perps_neutral's step 2 refreshed: the point in time panel's check against xs_daily_pit's segments, the
stored-series checks, Kraken's funding in M4's fallback, the DSR bar's arithmetic against metrics.deflated_sharpe, the
26 trials, the stored json in M4S2's shape with the band and the results table. Synthetic data only.

Run from research/lab:  python -m pytest tests/test_perps_neutral_step2b.py
"""

from __future__ import annotations

import json
import math

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.experiments import director_common as dc
from lab.experiments import m4_step2 as s2
from lab.experiments import perps_neutral_step2b as S
from lab.experiments import xs_daily_pit as xp

DAY = S.DAY_US


# ---------------------------------------------------------------- the checks

def test_the_pit_check_wants_xs_daily_pits_five_segments_exactly():
    rest = [{"symbol": k, "days": v, "holdout": 0} for k, v in S.PIT_SEGMENTS.items()]
    c = S.pit_check(rest)
    assert c["ok"] and c["days"] == 1870
    assert not S.pit_check(rest[:4])["ok"]
    assert not S.pit_check(rest[:4] + [{"symbol": "STRAXUSDT~0", "days": 160}])["ok"]


def test_pit_of_restores_the_older_segments_perp(monkeypatch):
    # LUNA listed again on d1: its old segment LUNAUSDT~0 (from d0) joins no perp in the panel; the point in time panel
    # gives it back on its own days, the rest unchanged
    from lab.experiments import xs_daily as xs
    d0, d1 = dc.us("2022-05-01"), dc.us("2022-05-03")
    P = pl.DataFrame({"day": [d0, d0 + DAY, d0, d1], "symbol": ["LUNAUSDT~0", "LUNAUSDT~0", "BTCUSDT", "LUNAUSDT"],
                      "close": [10.0, 9.0, 3e4, 1.0], "qv": [1e6, 1e6, 1e9, 1e5], "eligible": [True] * 4,
                      **{c: [None, None, 1.0, 1.0] for c in xp.PERP_COLS}})
    P = P.with_columns(pl.Series("perp", [None, None, "BTCUSDT", "LUNAUSDT"]))
    pf = pl.DataFrame({"day": [d0, d0 + DAY, d0], "base": ["LUNA", "LUNA", "BTC"], "perp_close": [10.0, 9.0, 3e4],
                       "perp": ["LUNAUSDT", "LUNAUSDT", "BTCUSDT"],
                       **{c: [2.0, 2.0, 1.0] for c in xp.PERP_COLS if c not in ("basis", "perp_share", "perp")}})
    segs = {"LUNAUSDT": [pl.DataFrame({"open_time_us": [d0 + 3600_000_000]}), pl.DataFrame({"open_time_us": [d1]})]}
    monkeypatch.setattr(xs, "hourly_segments", lambda t: segs[t])
    monkeypatch.setattr(xs, "perp_daily", lambda: pf)
    Q, rest = S.pit_of(P)
    q = Q.filter(pl.col("symbol") == "LUNAUSDT~0").sort("day")
    assert q["perp"].to_list() == ["LUNAUSDT", "LUNAUSDT"] and q["fund1"].to_list() == [2.0, 2.0]
    assert [(r["symbol"], r["days"]) for r in rest] == [("LUNAUSDT~0", 2)]
    assert Q.filter(pl.col("symbol") == "BTCUSDT")["fund1"].to_list() == [1.0] and Q.height == P.height


def test_the_series_check_takes_the_stored_rounding_and_nothing_more():
    x = np.random.default_rng(1).normal(0, 0.01, 50)
    assert S.series_check(x, [round(float(v), 10) for v in x])["ok"]
    c = S.series_check(x, list(x + 1e-6))
    assert not c["ok"] and c["max_diff"] == pytest.approx(1e-6)
    assert not S.series_check(x, list(x[:-1]))["ok"] and not S.series_check(x, None)["ok"]


def test_krakens_funding_replaces_m4s_binance_fallback_only_where_it_has_the_day():
    X = {"Fb": np.full((2, 3), 1e-4), "R": np.zeros((2, 3))}
    K = np.array([[np.nan, -1e-4, np.nan], [2e-4, np.nan, np.nan]])
    V = S.venue_x(X, K)
    assert np.allclose(V["Fb"], [[1e-4, -1e-4, 1e-4], [2e-4, 1e-4, 1e-4]]) and np.allclose(X["Fb"], 1e-4)


# ---------------------------------------------------------------- the DSR bar

def test_the_dsr_bar_matches_metrics_at_the_days_and_sharpe_it_names():
    x = np.random.default_rng(3).normal(0.0012, 0.015, 910)
    pool = {"n_trials": 7431, "var": 0.004}
    br = S.dsr_bar(x, {"all": pool, "small": {"n_trials": 1, "var": 0.0}})
    s = x.mean() / x.std()
    sk, ku = br["skew"], br["kurt"]
    sr0 = metrics.expected_max_sharpe(pool["var"], pool["n_trials"])
    assert s < sr0 and br["all"]["days_needed"] is None                 # below the bar: never
    v = br["all"]["sharpe_needed"] / math.sqrt(365)
    assert metrics.deflated_sharpe(v, 910, pool["n_trials"], pool["var"], sk, ku) == pytest.approx(0.95, abs=1e-6)
    n1 = br["days_n1"]
    assert metrics.deflated_sharpe(s, n1, 1, 0.0, sk, ku) >= 0.95 > metrics.deflated_sharpe(s, n1 - 1, 1, 0.0, sk, ku)
    assert br["small"]["days_needed"] == n1 and br["small"]["sr0_annual"] == 0.0


# ---------------------------------------------------------------- the trials

def test_the_26_trials_carry_their_preregistered_ids():
    fa = [f"fa:reg{h}n:{n}:{k}" for h in (3, 5, 7) for n in (50, 100) for k in ("hold", "buf30", "buf50")]
    ins = {"perps_neutral:late": 1.0, "perps_neutral:era": 1.1, "band": 1.2,
           **{f"pn:{k}": 0.9 for k in ("M4", "Carry", "LowVol", "EW", "IV")}, **{k: 0.5 for k in fa}}
    T = S.trials_of(ins)
    ids = {t["id"] for t in T}
    assert len(T) == len(ids) == 26 and all(t["family"] == "hand" and t["source"] == S.PREREG for t in T)
    assert {"hand:pns2b:perps_neutral:late", "hand:pns2b:perps_neutral:era", "hand:pns2b:band",
            "hand:pns2b:pbo:pn:M4", "hand:pns2b:pbo:pn:IV", "hand:pns2b:pbo:fa:reg7n:100:buf50"} <= ids
    text = open(dc.RESULTS / "perps_neutral_step2b_prereg.md", encoding="utf-8").read()
    assert "## Trials (26)" in text and "26 hand." in text


# ---------------------------------------------------------------- the stored json and the table

def result(pbo: float | None = 0.6) -> dict:
    x = list(np.random.default_rng(1).normal(0.001, 0.012, 910))
    st = {"sharpe": 1.3, "cagr": 0.25, "max_dd": 0.18, "days": 910, "by_year": {"2024": 1.1, "2025": 1.8, "2026": 0.7}}
    sh = {"depth": 0.987, "beyond": 0.002, "by_year": {"2024": {"depth": 0.99, "beyond": 0.0}}}
    fs = {"share": 0.03, "by_year": {"2025": 0.02, "2026": 0.1}, "covered_days": 251, "covered_from": "2025-10-15",
          "kraken_ann": 0.012, "binance_ann": 0.019}
    fam = {"pbo": pbo, "n": 6, "combos": 12870, "days": 1580, "median_logit": -0.3}
    row = {"book": "perps_neutral", "study": "PNS2B", "family": "hand", "venue": "kraken_futures", "rule": S.RULE,
           "first": "2024-01-02", "last": "2026-06-29", "days": 910, "late": st,
           "era": {**st, "shares": sh, "funding": fs, "proxy": S.proxy_text(sh, fs)},
           "dsr_all": 0.001, "dsr_hand": 0.0, "dsr_small": 0.05, "pool_all": 7457, "pool_family": 2348,
           "pbo": {"value": pbo, "families": {"fa": {**fam, "pbo": 0.5, "n": 18}, "pn": None if pbo is None else fam}},
           "oos_returns": x}
    row["conditions"] = s2.conditions(row)
    pools = {"all": {"n_trials": 7457, "var": 0.004}, "hand": {"n_trials": 2348, "var": 0.005}}
    return {"generated": "2026-12-01T10:00:00+00:00", "panel": {"sha256": "36774aa37afa" + "0" * 52,
                                                               "built": "2026-11-02"},
            "pit": {"ok": True, "segments": dict(S.PIT_SEGMENTS), "days": 1870, "sha256": "abcdef123456" + "0" * 52},
            "check": {"m4_perps": {"days": 910, "max_diff": 0.0, "ok": True},
                      "funding_carry": {"days": 910, "max_diff": 4e-11, "ok": True}},
            "frozen_pn": {"days": 910, "max_diff": 2e-4, "ok": False},
            "book": row, "trials": ["t"] * 26, "families": row["pbo"]["families"],
            "pool": {"all": {"n_trials": 7457, "sr0_annual": 3.1}, "hand": {"n_trials": 2348, "sr0_annual": 3.5},
                     "small": {"n_trials": 1930, "sr0_annual": 2.1}},
            "bar": S.dsr_bar(np.array(x), pools),
            "m4s2": S.m4s2_of({"late": {**st, "sharpe": 1.23}, "era": {**st, "sharpe": 1.04, "shares": sh},
                               "dsr_all": 0.002, "dsr_hand": 0.0, "pbo": {"value": 0.67}}),
            "band": {"book": "perps_neutral", "source": "PNS2B: synthetic", "period_days": 1, "first": "2024-01-02",
                     "last": "2026-06-29", "max_dd_pct": 18.0, "stats": st, "returns": x}}


def test_the_json_holds_the_book_in_m4s2s_shape_the_band_and_the_bar(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "RESULTS", tmp_path)
    S.write_json(result())
    d = json.loads((tmp_path / "perps_neutral_step2b.json").read_text(encoding="utf-8"))
    b = d["books"]["perps_neutral"]
    assert b["study"] == "PNS2B" and b["family"] == "hand" and len(b["oos_returns"]) == 910
    assert {c: v["ok"] for c, v in b["conditions"].items()} == {"late": True, "era": True, "dsr_all": False,
                                                                 "dsr_family": False, "pbo": False}
    assert b["pbo"]["families"]["pn"]["label"] == "perps_neutral's pick"
    assert b["pbo"]["families"]["fa"]["label"] == "reg7n's family"
    assert len(d["band"]["returns"]) == 910 and d["band"]["source"] == "PNS2B: synthetic"
    assert d["bar"]["all"]["days_needed"] is None and d["panel"].startswith("abcdef123456")


def test_the_table_shows_each_row_m4s2_beside_it_the_bar_and_a_stop():
    md = S.markdown(result())
    assert "| PBO < 0.2 | fail | 0.60 (the highest of: reg7n's family 0.50 over 18; perps_neutral's pick 0.60 over 6) |" in md
    assert "| one close late still positive | pass | late CAGR 25.0 % a year" in md
    assert "| M4S2: one close late, era costs, frozen panel, Binance's funding | 1.23 |" in md
    assert "Kraken's own funding on 3.0 % of carry's held gross (2025 2 %, 2026 10 %)" in md
    assert "CVCUSDT~0 729" in md and "funding_carry late matches over 910 days" in md and "DIFFERS" in md
    assert "never (its Sharpe is below the bar)" in md and "Against N = 1" in md
    assert "910 days 2024-01-02 to 2026-06-29" in md
    assert "| PBO < 0.2 | pass |" in S.markdown(result(0.1))
    o = {k: v for k, v in result().items() if k not in ("check", "frozen_pn")}
    o = {**o, "pit": {**o["pit"], "ok": False}, "stopped": "the point in time panel does not restore them"}
    md = S.markdown(o)
    assert "Check 1 (the point in time panel restores xs_daily_pit's segments): NO" in md and "**Stopped**" in md
    assert "PBO" not in md
