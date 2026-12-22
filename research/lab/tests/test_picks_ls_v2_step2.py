"""PLS2, picks_ls_v2's step 2 registered after the fact: the coin-days (on time and one close late), the calendar grid
(closes carried, a delisted perp at its last close), the backtest replay equal to picks_ls.long_short week by week,
the paper replay (equal weights traded back, funding on the held notional, a flat week unwinds), the era's costs, the
development block and the 19 trials, the stored json in M4S2's shape with the band and the mark, the results table;
the paper book's fit (labels end before its decision) and T1's new row on raw rows. Synthetic data only.

Run from research/lab:  python -m pytest tests/test_picks_ls_v2_step2.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab import leak
from lab.experiments import director_common as dc
from lab.experiments import m4_step2 as s2
from lab.experiments import picks_ls
from lab.experiments import picks_ls_v2_step2 as S
from lab.leak import checks

DAY = S.DAY_US
D0 = dc.us("2023-01-01")


def world(days: int = 60, n: int = 24, seed: int = 0, delist: int | None = None) -> tuple[pl.DataFrame, pl.DataFrame]:
    """(scores, perps) for n coins C0..C{n-1}, scores and perps every day; coin `delist` stops trading half way."""
    rng = np.random.default_rng(seed)
    sc, pp = [], []
    for j in range(n):
        last = days // 2 if j == delist else days
        c = 10.0 * (j + 1) * np.exp(np.cumsum(rng.normal(0, 0.03, last)))
        d = D0 + np.arange(last, dtype=np.int64) * DAY
        pp.append(pl.DataFrame({"day": d, "close": c, "qv": rng.uniform(1e6, 1e8, last),
                                "funding": rng.normal(1e-4, 3e-4, last), "perp": f"C{j}USDT", "base": f"C{j}"}))
        sc.append(pl.DataFrame({"day": D0 + np.arange(days, dtype=np.int64) * DAY, "symbol": f"C{j}USDT",
                                "score": rng.normal(size=days)}))
    return pl.concat(sc), panel(pl.concat(pp), days)


def panel(pp: pl.DataFrame, days: int) -> pl.DataFrame:
    """picks_ls.perp_panel's columns on raw closes, funding and volume (exactly HORIZON calendar days ahead; a perp
    that stops before the end settles at its last close)."""
    end = D0 + (days - 1) * DAY
    out = []
    for (p,), k in pp.group_by("perp", maintain_order=True):
        k = k.sort("day").with_columns(
            fund_fwd=pl.col("funding").shift(-1).rolling_sum(S.HORIZON).shift(-(S.HORIZON - 1)),
            fund_past=pl.col("funding").rolling_sum(3, min_samples=1), adv28=pl.col("qv").rolling_mean(5, min_samples=1))
        ahead = k.select(day=pl.col("day") - S.HORIZON * DAY, close_ahead="close")
        k = k.join(ahead, on="day", how="left").with_columns(
            fwd=pl.col("close_ahead").log() - pl.col("close").log()).drop("close_ahead")
        if k["day"][-1] < end:
            last = float(np.log(k["close"][-1]))
            k = k.with_columns(fwd=pl.when(pl.col("fwd").is_null()).then(pl.lit(last) - pl.col("close").log())
                               .otherwise(pl.col("fwd")), fund_fwd=pl.col("fund_fwd").fill_null(0.0))
        out.append(k)
    return pl.concat(out)


def G_of(perps: pl.DataFrame, days: int = 60) -> dict:
    return S.grid(perps, dc.day_str(D0), dc.day_str(D0 + (days - 1) * DAY))


LAST = dc.day_str(D0 + 49 * DAY)


# ---------------------------------------------------------------- inputs

def test_the_late_frame_trades_day_ds_returns_on_the_day_befores_choice():
    scores, perps = world()
    on, late = S.frame(scores, perps, LAST), S.frame(scores, perps, LAST, late=True)
    d = D0 + 10 * DAY
    a = on.filter(pl.col("day") == d).sort("perp")
    b = late.filter(pl.col("day") == d).sort("perp")
    prev = on.filter(pl.col("day") == d - DAY).sort("perp")
    assert b["fwd"].to_list() == a["fwd"].to_list() and b["fund_fwd"].to_list() == a["fund_fwd"].to_list()
    assert b["score"].to_list() == prev["score"].to_list() and b["adv28"].to_list() == prev["adv28"].to_list()
    assert on["day"].max() == dc.us(LAST) and late["day"].min() == D0 + DAY


def test_the_grid_carries_closes_and_a_delisted_perp_stays_at_its_last():
    scores, perps = world(delist=3)
    G = G_of(perps)
    j = G["col"]["C3USDT"]
    assert np.all(G["C"][30:, j] == G["C"][29, j]) and np.all(G["F"][30:, j] == 0.0)
    assert np.isnan(G["A"][30:, j]).all() and len(G["days"]) == 60


# ---------------------------------------------------------------- the replay

@pytest.mark.parametrize("delist", [None, 3])
def test_the_backtest_replay_compounds_to_long_shorts_weeks_for_every_variant(delist):
    scores, perps = world(delist=delist)
    G = G_of(perps)
    df = S.frame(scores, perps, LAST)
    ck = S.check({"v1": df, "v2": df}, G)
    assert ck["ok"] and ck["weeks"] == 8 and ck["max_diff"] < 1e-12, ck


def test_a_flat_week_charges_the_unwind_and_counts_as_a_week():
    scores, perps = world(n=24)
    df = S.frame(scores, perps, LAST)
    gone = D0 + 21 * DAY        # the fourth week: too few names, no book
    df = df.filter(~((pl.col("day") == gone) & (pl.col("perp") != "C0USDT")))
    G = G_of(perps)
    days = S.weeks(df)
    own, _ = picks_ls.long_short(df, 10, 50, paying_shorts=True)
    mine = S.weekly(S.simulate(df, G, 10, 50, True, np.full(G["C"].shape, 0.001), "backtest", days)["ret"], G, days)
    assert np.max(np.abs(own - mine)) < 1e-12 and own[3] == pytest.approx(-20 * 0.05 * 0.001)
    paper = S.simulate(df, G, 10, 50, True, np.full(G["C"].shape, 0.001), "paper", days)
    t = int((gone - D0) // DAY)
    assert paper["ret"][t + 2:t + 8].tolist() == [0.0] * 6 and paper["tr"][0, t] == pytest.approx(1.0, rel=0.2)


def test_the_paper_replay_trades_the_drift_back_and_books_funding_on_the_held_notional():
    scores, perps = world()
    G = G_of(perps)
    df = S.frame(scores, perps, LAST)
    days = S.weeks(df)
    zero = np.zeros(G["C"].shape)
    r = S.simulate(df, G, 10, 50, False, zero, "paper", days)
    assert r["tr"][0, 0] == pytest.approx(1.0)               # the first week buys the whole book
    assert 0 < r["tr"][0, 7] < 2.0                           # later weeks: kept names resized, others swapped
    # Without funding and costs a week is the equal-weight book's price move.
    G0 = {**G, "F": np.zeros(G["F"].shape)}
    r0 = S.simulate(df, G0, 10, 50, False, zero, "paper", days)
    lo, sh = S.choose(df.filter(pl.col("day") == D0), 10, 50, False)
    x = lambda p: G["C"][7, G["col"][p]] / G["C"][0, G["col"][p]]          # noqa: E731
    want = 0.05 * sum(x(p) - 1 for p in lo["perp"]) - 0.05 * sum(x(p) - 1 for p in sh["perp"])
    assert np.prod(1 + r0["ret"][1:8]) - 1 == pytest.approx(want, abs=1e-12)
    # A day's funding is paid on the notional at that day's close: a long pays a positive rate.
    F1 = np.zeros(G["F"].shape)
    F1[1, G["col"][lo["perp"][0]]] = 0.01
    r1 = S.simulate(df, {**G0, "F": F1}, 10, 50, False, zero, "paper", days)
    assert r1["ret"][1] - r0["ret"][1] == pytest.approx(-0.05 * 0.01 * x1(G, lo["perp"][0]), rel=1e-9)


def x1(G: dict, p: str) -> float:
    return G["C"][1, G["col"][p]] / G["C"][0, G["col"][p]]


def test_the_eras_costs_are_the_taker_plus_depth_else_the_tier():
    from lab.experiments import pit_universe_t5 as t5
    from lab.experiments import two_leads_t6b as t6b
    scores, perps = world(days=10, n=3)
    G = G_of(perps, 10)
    fh = pl.DataFrame({"day_us": [D0 + 2 * DAY], "asset": ["C1"], "ts_us": [D0 + 2 * DAY + 23 * 3_600_000_000],
                       "bid02": [5e4], "ask02": [5e4], "bid1": [2e5], "ask1": [2e5], "cost10k": [3.0],
                       "cost100k": [9.0]}, schema_overrides={c: pl.Float64 for c in t6b.COLS})
    j = G["col"]["C1USDT"]
    G["A"][0, j] = np.nan
    C, has, bey = S.era_costs(G, fh)
    assert has[2, j] and has.sum() == 1 and not bey.any()
    assert C[2, j] == pytest.approx(t5.PERP_FEE + t6b.order_cost(fh, 1e3)[0])
    assert C[5, j] == pytest.approx(t5.PERP_FEE + t5.half_spread(G["A"][5:6, j])[0])
    assert C[0, j] == pytest.approx(t5.PERP_FEE + t5.SPREAD_BELOW)         # no adv28: the lowest tier


# ---------------------------------------------------------------- trials, json, table

def test_the_development_block_and_the_19_trials():
    ins = {"late": 1.0, "era": 0.9, "band": 0.8}
    for v in ("v1", "v2"):
        for k in S.KS:
            for n in S.NS:
                for p in (True, False):
                    ins[f"pbo:{S.variant(v, k, n, p)}"] = 0.5
    T = S.trials_of(ins)
    assert len(T) == 20 and sum(t["n"] for t in T) == 139 + 19
    assert T[0] == {"id": "hand:pls2:development", "family": "hand", "n": 139, "sharpe": None, "source": S.PREREG}
    ids = {t["id"] for t in T}
    assert {"hand:pls2:picks_ls_v2:late", "hand:pls2:picks_ls_v2:era", "hand:pls2:band",
            "hand:pls2:pbo:v2:10:50:nopay", "hand:pls2:pbo:v1:5:100:pay"} <= ids
    assert all(t["family"] == "hand" for t in T)


def report(x: np.ndarray, od: np.ndarray) -> dict:
    sh = s2.share_rows(np.ones(len(od)), np.ones(len(od)) * 0.4, np.zeros(len(od)), od)
    row = {"book": "picks_ls_v2", "study": "PLS2", "retro": S.RETRO, "family": "hand", "venue": "binance_um",
           "rule": S.RULE, "first": dc.day_str(int(od[0])), "last": dc.day_str(int(od[-1])), "days": len(od),
           "late": s2.stats(x, od), "era": {**s2.stats(x, od), "shares": sh, "proxy": S.proxy_text(sh)},
           "dsr_all": 0.01, "dsr_hand": 0.02, "dsr_small": 0.03, "pool_all": 7661, "pool_family": 2540,
           "pbo": {"value": 0.61, "families": {"pls": {"pbo": 0.61, "n": 16, "combos": 12870, "days": 1640,
                                                     "median_logit": -0.3, "label": "picks_ls's 16 variants"}}},
           "oos_returns": [float(v) for v in x]}
    row["conditions"] = s2.conditions(row)
    return {"generated": "2026-12-01T12:00:00+00:00", "prereg": S.PREREG, "registered": S.REGISTERED,
            "book_start": S.BOOK_START, "scores": {"v2": {"sha256": "7b5b39d8b3ca" + "0" * 52, "written": "2026-11-10"}},
            "check": {"weeks": 234, "max_diff": 6e-16, "ok": True, "variants": 16}, "book": row,
            "trials": ["hand:pls2:development"] + [f"t{i}" for i in range(19)], "trial_n": 158,
            "pool": {f: {"n_trials": 7661, "sr0_annual": 3.27} for f in ("all", "hand", "small")},
            "leak": {"ok": False, "why": "leak: (rows) at 2025-12-26 moves when the data after 2026-05-13 changes"},
            "band": {"book": "picks_ls_v2", "source": "PLS2 (nachträglich): synthetic", "period_days": 1,
                     "first": row["first"], "last": row["last"], "max_dd_pct": 10.0, "stats": s2.stats(x, od),
                     "returns": [float(v) for v in x]}}


def test_the_json_has_m4s2s_shape_the_mark_and_the_band(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "RESULTS", tmp_path)
    od = dc.us("2024-01-02") + np.arange(40, dtype=np.int64) * DAY
    x = np.random.default_rng(1).normal(0.001, 0.01, 40)
    S.write_json(report(x, od))
    d = json.loads((tmp_path / "picks_ls_v2_step2.json").read_text())
    b = d["books"]["picks_ls_v2"]
    assert d["retro"] == b["retro"] == "nachträglich" and d["registered"] == "2026-12-01"
    assert d["book_start"] == "2026-10-07" and d["prereg"] == "results/picks_ls_v2_retro_prereg.md"
    assert b["study"] == "PLS2" and b["family"] == "hand" and len(b["oos_returns"]) == 40
    assert set(s2.CONDS) == set(b["conditions"]) and not b["conditions"]["pbo"]["ok"]
    assert len(d["band"]["returns"]) == 40 and d["band"]["period_days"] == 1 and not d["leak"]["ok"]


def test_the_results_table_says_it_was_registered_after_the_fact():
    od = dc.us("2024-01-02") + np.arange(40, dtype=np.int64) * DAY
    md = S.markdown(report(np.random.default_rng(2).normal(0.001, 0.01, 40), od))
    assert "Registered nachträglich (2026-12-01; the book started 2026-10-07)" in md
    assert "matches over 234 weeks" in md and "20 lines in R5's registry, 158 trials" in md
    assert "| leak check passed (T1) | the ladder's |" in md and "RED: leak: (rows)" in md
    assert "| PBO < 0.2 | fail | 0.61 over picks_ls's 16 variants |" in md
    assert "Binance USD-M's 5 bps taker" in md and "\u2014" not in md
    st = S.markdown({"generated": "2026-12-01", "check": {"ok": False, "weeks": 3, "max_diff": 0.1, "variants": 16},
                     "stopped": "the replay differs"})
    assert "DIFFERS" in st and "No trial was registered" in st


# ---------------------------------------------------------------- the paper book's fit and T1's row

def test_the_paper_books_fit_ends_its_labels_before_the_decision(monkeypatch):
    from lab.paper import picks_ls as book
    days = D0 + np.arange(30, dtype=np.int64) * DAY
    feats = book.FEATURES + book.PERP_FEATURES
    n = 25
    P = pl.DataFrame({"day": np.repeat(days, n), "symbol": np.tile([f"C{j}USDT" for j in range(n)], len(days)),
                      "fwd": np.random.default_rng(3).normal(size=len(days) * n),
                      "label": np.tile(np.arange(n) % 5, len(days)).astype(np.int32),
                      "vol28": np.ones(len(days) * n),
                      **{f: np.random.default_rng(4).uniform(size=len(days) * n) for f in feats}})
    seen = {}

    class Fit:
        def __init__(self, **kw):
            pass

        def fit(self, X, y, group):
            seen["rows"] = len(y)
            return self

        def predict(self, X):
            return np.arange(len(X), dtype=float)
    monkeypatch.setattr(book, "build", lambda with_perp=False: P)
    monkeypatch.setattr(book.lgb, "LGBMRanker", Fit)
    monkeypatch.setattr(book.shadow, "enabled", lambda: False)
    perps = P.filter(pl.col("day") == days[-1]).select(
        "day", perp="symbol", base=pl.col("symbol").str.strip_suffix("USDT"), adv28=pl.lit(1e8), fund_past=pl.lit(0.0))
    monkeypatch.setattr(book, "perp_panel", lambda exact=False: perps)
    monkeypatch.setattr(book, "get", lambda url: {"symbols": [{"symbol": f"C{j}USDT", "contractType": "PERPETUAL",
                                                               "status": "TRADING"} for j in range(n)]})
    longs, shorts, last = book.pick_book()
    # Labels are 7 days ahead: only days more than 7 before the last are fit, the last label known a day before it.
    assert last == days[-1] and seen["rows"] == n * (30 - 8)
    assert len(longs) == 10 and len(shorts) == 10 and not set(longs) & set(shorts)


def pls_raw_fixture(days: int = 200, n: int = 22, seed: int = 0) -> dict[str, pl.DataFrame]:
    """picks_ls_v2's raw rows for n coins (BTC first), each with a USDT perp: hourly bars, perp daily bars and funding
    every 8 hours, each with its known_us; liquid and old enough to be ranked from day 70."""
    rng = np.random.default_rng(seed)
    t0 = 1_700_006_400_000_000 // checks.DAY * checks.DAY
    ht = t0 + np.arange(days * 24, dtype=np.int64) * checks.HOUR
    spot, perp, fund = [], [], []
    for j in range(n):
        s = "BTCUSDT" if j == 0 else f"A{chr(65 + j)}USDT"
        c = 100.0 * (j + 1) * np.exp(np.cumsum(rng.normal(0, 0.01, len(ht))))
        qv = rng.uniform(2e5, 6e5, len(ht))
        spot.append(pl.DataFrame({"symbol": s, "open_time_us": ht, "close_time_us": ht + checks.HOUR - 1,
                                  "open": c, "high": c * 1.004, "low": c * 0.996, "close": c, "volume": qv / c,
                                  "quote_volume": qv, "taker_buy_volume": qv / c / 2,
                                  "taker_buy_quote_volume": qv / 2, "trades": rng.integers(100, 1000, len(ht))}))
        perp.append(pl.DataFrame({"symbol": s, "open_time_us": ht[::24], "close": c[23::24] * 1.0005,
                                  "quote_volume": rng.uniform(5e6, 9e6, days)}))
        ft = t0 + np.arange(days * 3, dtype=np.int64) * 8 * checks.HOUR
        fund.append(pl.DataFrame({"symbol": s, "funding_time_us": ft, "funding_rate": rng.normal(1e-4, 2e-4, len(ft))}))
    return {"spot": pl.concat(spot).with_columns(known_us=pl.col("open_time_us") + checks.HOUR),
            "perp": pl.concat(perp).with_columns(known_us=pl.col("open_time_us") + checks.DAY),
            "funding": pl.concat(fund).with_columns(known_us=pl.col("funding_time_us"))}


def test_t1s_row_takes_the_books_choice_from_raw_rows_and_passes_the_cut():
    raw = pls_raw_fixture()
    E = checks.pls_decisions(raw)
    per = E.group_by("known_us").agg(longs=(pl.col("w") > 0).sum(), shorts=(pl.col("w") < 0).sum())
    assert per.height > 10 and (per["longs"] == 10).all() and (per["shorts"] <= 10).all()
    assert set(E["w"].unique().to_list()) <= {0.05, -0.05}
    res = checks.picks_ls_v2(raw, n_cuts=1, kinds=())
    assert res["ok"] and res["runs"] == 1 and res["name"] == "picks_ls_v2" and res["kind"] == "book", leak.reason(res)


def relisted(raw: dict[str, pl.DataFrame], sym: str, day: int = 150) -> dict[str, pl.DataFrame]:
    """raw with sym's bars stopped for five days after `day` and started again: a new segment, the old one X~0."""
    t0 = int(raw["spot"]["open_time_us"].min())
    gap = (pl.col("symbol") == sym) & pl.col("open_time_us").is_between(t0 + day * checks.DAY, t0 + (day + 5) * checks.DAY)
    return {**raw, "spot": raw["spot"].filter(~gap)}


def test_a_coin_listed_again_later_keeps_its_perp_before_and_passes():
    # The segment rule (picks.hourly_segments): AB's bars stop for five days after day 150 and start again, so the
    # full build names its first segment ABUSDT~0. Red to 2026-12-22 (results/picks_ls_v2_leak_fix_prereg.md): the
    # perp features and the score's perp were joined on that name, so AB dropped out before day 150 in the full build
    # and traded cut at day 100. Both now take the ticker's base.
    raw = relisted(pls_raw_fixture(), "ABUSDT")
    res = checks.picks_ls_v2(raw, n_cuts=1, kinds=())
    assert res["ok"] and res["runs"] == 1, leak.reason(res)
    t0 = int(raw["spot"]["open_time_us"].min())
    before = pl.col("known_us") <= t0 + 150 * checks.DAY
    E, E0 = checks.pls_decisions(raw).filter(before), checks.pls_decisions(pls_raw_fixture()).filter(before)
    assert E.height and E.sort("known_us", "perp").equals(E0.sort("known_us", "perp"))


def test_btc_listed_again_later_keeps_every_coins_btc_terms_and_passes():
    # The same rule on BTC: picks.build_raw took BTC's closes from its last segment, so once BTC broke after t every
    # coin's btc_r28 and resid28 before the break were null and the rows dropped (red on the rows before the fix).
    raw = relisted(pls_raw_fixture(), "BTCUSDT")
    res = checks.picks_ls_v2(raw, n_cuts=1, kinds=())
    assert res["ok"], leak.reason(res)
    t0 = int(raw["spot"]["open_time_us"].min())
    before = pl.col("known_us") <= t0 + 150 * checks.DAY
    E, E0 = checks.pls_decisions(raw).filter(before), checks.pls_decisions(pls_raw_fixture()).filter(before)
    assert E.height and E.sort("known_us", "perp").equals(E0.sort("known_us", "perp"))


def test_t1s_row_passes_every_kind_of_change_after_the_cut():
    # T1's red line to 2026-12-22: a missing, shuffled or shifted bar after the cut splits a segment.
    for raw in (pls_raw_fixture(), relisted(pls_raw_fixture(), "ABUSDT")):
        res = checks.picks_ls_v2(raw, n_cuts=2)
        assert res["ok"] and res["runs"] == 8, leak.reason(res)


def test_build_raw_takes_the_perp_by_the_ticker_through_xs_dailys_join(tmp_path, monkeypatch):
    from lab.experiments import picks, picks_ls
    raw = relisted(pls_raw_fixture(), "ABUSDT")
    checks.xs_write(raw, tmp_path)
    monkeypatch.setattr(picks, "ROOT", tmp_path)
    monkeypatch.setattr(picks_ls, "ROOT", tmp_path)
    p = picks.build_raw(with_perp=True)
    old = p.filter(pl.col("symbol") == "ABUSDT~0")
    assert old.height and old["fund7"].is_not_null().all() and old["basis"].is_not_null().all()
    assert "base" not in p.columns and "perp_qv" not in p.columns
    assert p.columns[-3:] == ["fund7", "basis", "perp_share"]


def zero_funding(raw: dict[str, pl.DataFrame], first: int = 140, last: int = 147) -> dict[str, pl.DataFrame]:
    """raw with every rate a multiple of 1e-8 (as Binance's) and every coin's funding exactly 0 from day `first` to
    `last`: a three day sum of exactly 0 whose float residue's sign depends on the series' length."""
    t0 = int(raw["spot"]["open_time_us"].min())
    f = raw["funding"].with_columns(funding_rate=pl.when(pl.col("funding_time_us").is_between(
        t0 + first * checks.DAY, t0 + last * checks.DAY - 1)).then(0.0).otherwise((pl.col("funding_rate") * 1e8).round(0) / 1e8))
    return {**raw, "funding": f}


def test_three_days_of_zero_funding_count_as_not_negative_on_the_full_and_the_cut_series():
    # results/picks_ls_v2_leak_fix_rounding_prereg.md: fund_past is rounded right after its rolling sum, so a zero is
    # 0.0 whatever the series' length; every coin is then a short candidate ("not negative") on those days.
    raw = zero_funding(pls_raw_fixture())
    t0 = int(raw["spot"]["open_time_us"].min())
    E = checks.pls_decisions(raw)
    days = pl.col("known_us").is_between(t0 + 143 * checks.DAY, t0 + 147 * checks.DAY)
    per = E.filter(days).group_by("known_us").agg(shorts=(pl.col("w") < 0).sum())
    assert per.height == 5 and (per["shorts"] == 10).all()
    cut = t0 + 150 * checks.DAY
    Ec = checks.pls_decisions({k: f.filter(pl.col("known_us") <= cut) for k, f in raw.items()})
    a, b = (x.filter(pl.col("known_us") <= cut).sort("known_us", "perp") for x in (E, Ec))
    assert a.equals(b)
    res = checks.picks_ls_v2(raw, n_cuts=2)
    assert res["ok"], leak.reason(res)


def test_fund_past_is_exactly_zero_only_when_asked_and_moves_nothing_else(tmp_path, monkeypatch):
    from lab.experiments import picks_ls
    raw = zero_funding(pls_raw_fixture())
    checks.xs_write(raw, tmp_path)
    monkeypatch.setattr(picks_ls, "ROOT", tmp_path)
    a, b = picks_ls.perp_panel(), picks_ls.perp_panel(exact=True)
    t0 = int(raw["spot"]["open_time_us"].min())
    z = pl.col("day").is_between(t0 + 142 * checks.DAY, t0 + 146 * checks.DAY)
    assert (b.filter(z)["fund_past"] == 0.0).all()
    assert (a["fund_past"] - b["fund_past"]).abs().max() <= 5e-13
    from polars.testing import assert_frame_equal
    assert_frame_equal(a.drop("fund_past"), b.drop("fund_past"))       # NaN equals NaN here
