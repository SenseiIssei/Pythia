"""FCS2, step 2 for funding_carry: Kraken's funding over the holding day (complete days only, XBT for BTC, nothing
after the cut), the venue's funding replacing Binance's, the share of the held gross funded at Kraken's, the check
against funding_carry's own code, the 16 trials, the stored json in M4S2's shape with the band and the results table.
Synthetic data only.

Run from research/lab:  python -m pytest tests/test_funding_carry_step2.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.experiments import director_common as dc
from lab.experiments import funding_carry_step2 as S
from lab.experiments import m4_step2 as s2

DAY, HOUR = S.DAY_US, S.HOUR_US
D0 = dc.us("2025-10-14")


def kraken_file(kdir, coin: str, first_us: int, hours: int, rate: float = 1e-5) -> None:
    kdir.mkdir(parents=True, exist_ok=True)
    pl.DataFrame({"ts_us": first_us + np.arange(hours, dtype=np.int64) * HOUR,
                  "rate": np.full(hours, rate)}).write_parquet(kdir / f"PF_{coin}USD.parquet")


def carry_world(T: int = 12, N: int = 30, r: float = 0.0) -> dict:
    """N coins, column 0 the lowest funding (the first long) and the most liquid, funding 1 bp a day on every coin."""
    s = np.tile(-np.arange(N, dtype=float), (T, 1))
    R = np.full((T, N), r)
    return {"days": D0 + np.arange(T) * DAY, "syms": np.array([f"C{j}USDT" for j in range(N)]), "R": R,
            "fund": np.full((T, N), 1e-4), "perp_adv28": np.tile(1e9 - np.arange(N, dtype=float), (T, 1)),
            "s_F7": s, "s_F1": s.copy(), "s_F28": s.copy(), "fund7_raw": -s}


# ---------------------------------------------------------------- the venue's funding

def test_krakens_funding_sums_the_holding_day_and_only_complete_ones(tmp_path):
    days = D0 + np.arange(4) * DAY
    # From 01:00 of day 2 on, 48 hours: the holding days of decision days 0 (from 01:00 of day 1) and 1 are the
    # settlements after 01:00 of d + 1 up to 01:00 of d + 2.
    kraken_file(tmp_path, "XBT", D0 + DAY + 2 * HOUR, 48)
    kraken_file(tmp_path, "ETH", D0 + 2 * DAY + 2 * HOUR, 24, rate=-2e-5)
    K = S.kraken_fund(days, ["BTCUSDT", "ETHUSDT", "SOLUSDT", "LUNAUSDT~0"], tmp_path, last_us=D0 + 10 * DAY)
    assert K[0, 0] == pytest.approx(24e-5) and K[1, 0] == pytest.approx(24e-5)
    assert np.isnan(K[2, 0]) and np.isnan(K[3, 0])          # 1 hour of day 2's holding: incomplete
    assert np.isnan(K[0, 1]) and K[1, 1] == pytest.approx(-48e-5)
    assert np.isnan(K[:, 2]).all() and np.isnan(K[:, 3]).all()  # no file; an older asset of a reused ticker


def test_krakens_funding_after_the_cut_is_not_read(tmp_path):
    days = D0 + np.arange(3) * DAY
    kraken_file(tmp_path, "ETH", D0 + DAY + 2 * HOUR, 48)
    K = S.kraken_fund(days, ["ETHUSDT"], tmp_path, last_us=D0 + 2 * DAY + HOUR)
    assert K[0, 0] == pytest.approx(24e-5) and np.isnan(K[1, 0])


def test_the_venues_funding_replaces_binances_where_kraken_has_the_day():
    F = carry_world(T=2, N=3)
    K = np.array([[np.nan, -1e-4, np.nan], [2e-4, np.nan, np.nan]])
    V = S.venue(F, K)
    assert np.allclose(V["fund"], [[1e-4, -1e-4, 1e-4], [2e-4, 1e-4, 1e-4]])
    assert np.allclose(F["fund"], 1e-4)                      # the Binance matrices untouched


def test_the_share_funded_at_krakens_and_the_funding_under_each_venue():
    F = carry_world(T=6)
    s = F["s_F7"]
    K = np.full(F["R"].shape, np.nan)
    K[3:, 0] = -1e-4                                         # the first long, the last three days, at Kraken's
    fs = S.funding_shares(F, s, K, np.ones(6, dtype=bool))
    # The tranches fill over three days (gross 1/3, 2/3, then 1, 20 names of 0.05): coin 0 carries 0.05 on 3 days.
    assert fs["share"] == pytest.approx(0.05 * 3 / 5) and fs["covered_days"] == 3
    assert fs["covered_from"] == dc.day_str(int(F["days"][3]))
    assert fs["kraken_ann"] == pytest.approx(0.05 * 1e-4 * 365)     # a long receives negative funding
    assert fs["binance_ann"] == pytest.approx(-0.05 * 1e-4 * 365)
    assert set(fs["by_year"]) == {"2025"}


# ---------------------------------------------------------------- the check, the trials

def test_the_check_holds_the_rebuild_against_funding_carrys_own_code():
    F = carry_world(r=0.001)
    F["R"][:, ::3] = -0.002
    ok = S.check(F, F, np.ones(12, dtype=bool))
    assert ok["ok"] and ok["max_diff"] < 1e-12 and ok["days"] == 12
    G = {**F, "syms": F["syms"][::-1]}
    assert not S.check(F, G, np.ones(12, dtype=bool))["ok"]


def test_the_family_is_funding_carrys_12_books():
    b = S.family_books(carry_world())
    assert len(b) == 12 and {"F1:10:3", "F7:10:3", "F28:20:7"} <= set(b)


def test_the_16_trials_carry_their_preregistered_ids():
    ins = {"late": 1.0, "era": 1.1, "era_binance": 1.1, "band": 2.1,
           **{f"pbo:{k}": 1.5 for k in S.family_books(carry_world())}}
    T = S.trials_of(ins)
    ids = {t["id"] for t in T}
    assert len(T) == 16 and all(t["family"] == "hand" and t["source"] == S.PREREG for t in T)
    assert {"hand:fcs2:funding_carry:late", "hand:fcs2:funding_carry:era", "hand:fcs2:funding_carry:era_binance",
            "hand:fcs2:band", "hand:fcs2:pbo:F7:10:3", "hand:fcs2:pbo:F28:20:7"} <= ids
    text = open(dc.RESULTS / "funding_carry_step2_prereg.md", encoding="utf-8").read()
    assert "## Trials (16)" in text and "16 hand." in text


# ---------------------------------------------------------------- the stored json and the table

def result(pbo: float | None = 0.24) -> dict:
    x = list(np.random.default_rng(1).normal(0.0005, 0.02, 910))
    st = {"sharpe": 0.7, "cagr": 0.14, "max_dd": 0.36, "days": 910, "by_year": {"2024": -0.3, "2025": 1.9,
                                                                                "2026": 0.8}}
    sh = {"depth": 0.98, "beyond": 0.002, "by_year": {"2024": {"depth": 0.99, "beyond": 0.0}}}
    fs = {"share": 0.033, "by_year": {"2025": 0.03}, "covered_days": 251, "covered_from": "2025-10-15",
          "kraken_ann": 0.012, "binance_ann": 0.019}
    row = {"book": "funding_carry", "study": "FCS2", "family": "hand", "venue": "kraken_futures", "rule": S.RULE,
           "first": "2024-01-01", "last": "2026-06-28", "days": 910, "late": st,
           "era": {**st, "shares": sh, "funding": fs, "proxy": S.proxy_text(sh, fs)}, "era_binance": st,
           "dsr_all": 0.0, "dsr_hand": 0.0, "dsr_small": 0.01, "pool_all": 7431, "pool_family": 2322,
           "pbo": {"value": pbo, "families": {"fc": None if pbo is None else
                                              {"pbo": pbo, "n": 12, "combos": 12870, "days": 2158,
                                               "median_logit": 0.47, "label": "funding_carry's 12 books"}}},
           "oos_returns": x}
    row["conditions"] = s2.conditions(row)
    return {"generated": "2026-11-30T10:00:00+00:00", "panel": {"sha256": "36774aa37afa" + "0" * 52,
                                                               "built": "2026-11-02"},
            "check": {"days": 2158, "max_diff": 0.0, "ok": True}, "book": row, "trials": ["t"] * 16,
            "pool": {"all": {"n_trials": 7431, "sr0_annual": 3.19}, "hand": {"n_trials": 2322, "sr0_annual": 3.6},
                     "small": {"n_trials": 1930, "sr0_annual": 2.1}},
            "band": {"book": "funding_carry", "source": "FCS2: synthetic", "period_days": 1, "first": "2024-01-01",
                     "last": "2026-06-28", "max_dd_pct": 36.5, "stats": st, "returns": x}}


def test_the_json_holds_the_book_in_m4s2s_shape_and_the_band(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "RESULTS", tmp_path)
    S.write_json(result())
    d = json.loads((tmp_path / "funding_carry_step2.json").read_text(encoding="utf-8"))
    b = d["books"]["funding_carry"]
    assert b["study"] == "FCS2" and b["family"] == "hand" and len(b["oos_returns"]) == 910
    assert {c: v["ok"] for c, v in b["conditions"].items()} == {"late": True, "era": True, "dsr_all": False,
                                                                 "dsr_family": False, "pbo": False}
    assert b["pbo"]["families"]["fc"]["label"] == "funding_carry's 12 books"
    assert len(d["band"]["returns"]) == 910 and d["band"]["source"] == "FCS2: synthetic"


def test_the_table_shows_each_row_with_its_number_and_a_stop():
    md = S.markdown(result())
    assert "| PBO < 0.2 | fail | 0.24 over funding_carry's 12 books |" in md
    assert "| one close late still positive | pass | late CAGR 14.0 % a year" in md
    assert "Kraken's own funding on 3.3 % of the held gross (2025 3 %)" in md
    assert "910 days 2024-01-01 to 2026-06-28" in md and "matches over 2158 days" in md
    assert "| PBO < 0.2 | pass |" in S.markdown(result(0.1))
    o = {**result(), "check": {"days": 2158, "max_diff": 1e-3, "ok": False}, "stopped": "the rebuild differs"}
    md = S.markdown(o)
    assert "DIFFERS" in md and "**Stopped**" in md and "PBO" not in md
