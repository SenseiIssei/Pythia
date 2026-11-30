"""perps_forward_beta: the regression recovers a known beta, the verdicts, the forward rows and the regressors."""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import perps_forward_beta as pfb

DAY = pfb.DAY_US


def _market(n=60, seed=1):
    rng = np.random.default_rng(seed)
    btc = rng.normal(-0.008, 0.03, n)               # a falling market
    u = 1.2 * btc + rng.normal(0, 0.01, n)
    lv = rng.normal(0.002, 0.01, n)
    return btc, u, lv, rng


def test_the_fit_recovers_known_betas_and_the_residual():
    btc, u, lv, rng = _market(400)
    span = np.ones(400)
    y = 0.001 * span + 0.5 * btc - 0.3 * (u - btc) + 0.8 * lv + rng.normal(0, 1e-4, 400)
    r = pfb.study(y, span, {"btc": btc, "u": u, "lv": lv}, block=20, draws=300)
    c = r["c"]
    assert c["btc"] == pytest.approx(0.5, abs=0.01)
    assert c["u_less_btc"] == pytest.approx(-0.3, abs=0.01)
    assert c["lv"] == pytest.approx(0.8, abs=0.01)
    assert c["residual"] == pytest.approx(0.4, abs=0.01)                 # 0.001 a day over 400 days
    lo, hi = c["band"]["btc"]
    assert lo < 0.5 < hi
    assert c["r2"] > 0.99
    assert r["verdict"] == "not explained by exposure"


def test_a_short_beta_book_in_a_crash_is_explained_by_exposure():
    btc, u, lv, rng = _market(35)
    span = np.ones(35)
    y = -0.4 * btc + rng.normal(0, 0.003, 35)          # no alpha: all of the record is the short lean
    r = pfb.study(y, span, {"btc": btc, "u": u, "lv": lv}, block=5, draws=500)
    assert r["record"] > 0.05
    assert r["a"]["btc"] == pytest.approx(-0.4, abs=0.05)
    assert abs(r["a"]["zero_beta"]) < 0.5 * r["record"]
    assert r["verdict"] == "explained by exposure"
    assert r["lean"] == "leans short"


def test_the_intercept_is_per_day_so_a_gap_row_carries_its_days():
    btc, u, lv, rng = _market(40)
    span = np.ones(40)
    span[10] = 6                                        # one row over 6 days
    y = 0.002 * span + 0.3 * btc + rng.normal(0, 1e-5, 40)
    r = pfb.study(y, span, {"btc": btc, "u": u}, block=5, draws=200)
    assert r["a"]["alpha_day"] == pytest.approx(0.002, abs=1e-4)
    assert r["a"]["residual"] == pytest.approx(0.002 * 45, abs=2e-3)
    assert "lv" not in r["c"]                           # left out when the series has none


def test_zero_beta_takes_the_fitted_exposure_out_of_every_row():
    y = np.array([0.02, -0.01, 0.03])
    X = np.column_stack([np.ones(3), [0.04, -0.02, 0.06]])
    assert pfb.zero_beta(0.0, y, X, np.array([0.0, 0.5])) == pytest.approx(0.0)
    assert pfb.zero_beta(-0.01, y, X, np.array([0.0, 0.0])) == pytest.approx(0.99 * 1.02 * 0.99 * 1.03 - 1)


def test_verdicts_lean_and_matches():
    base = {"record": 0.1, "exposure_part": 0.02, "c": {"band": {"residual": [-0.01, 0.2]}}}
    assert pfb.verdict(base) == "too short to tell"
    assert pfb.verdict({**base, "exposure_part": 0.06}) == "explained by exposure"
    assert pfb.verdict({**base, "c": {"band": {"residual": [0.01, 0.2]}}}) == "not explained by exposure"
    assert pfb.verdict({**base, "c": {"band": {"residual": [-0.2, -0.01]}}}) == "worse than its exposure"
    assert pfb.lean([-0.5, -0.1]) == "leans short" and pfb.lean([0.1, 0.4]) == "leans long"
    assert pfb.lean([-0.1, 0.2]) == "no lean shown"
    fwd = {k: {"band": {"residual": [0, 1], n: [-0.2, 0.1]}} for k, n in (("a", "btc"), ("b", "u"), ("c", "lv"))}
    bt = {"a": {"btc": 0.0}, "b": {"u": 0.5}, "c": {"lv": -0.1}}
    assert pfb.matches(fwd, bt) == {"a:btc": "matches", "b:u": "differs", "c:lv": "matches"}


def test_block_bootstrap_indices_are_circular_blocks():
    idx = pfb.block_idx(7, 3, 4, seed=0)
    assert idx.shape == (4, 7)
    for row in idx:
        for k in range(0, 6, 3):
            assert (row[k + 1] - row[k]) % 7 == 1


def test_journal_keeps_the_last_row_of_a_date_up_to_the_cut(tmp_path):
    p = tmp_path / "paper" / "bk"
    p.mkdir(parents=True)
    (p / "journal.csv").write_text("date,equity\n2026-10-21,10000\n2026-10-21,9990\n2026-10-22,10100\n"
                                   "2026-10-28,10200\n2026-12-01,99999\n", encoding="utf-8")
    rows = pfb.journal("bk", tmp_path, last="2026-11-30")
    assert rows == [("2026-10-21", 9990.0), ("2026-10-22", 10100.0), ("2026-10-28", 10200.0)]
    first, y, spans = pfb.forward_rows(rows)
    assert first == pytest.approx(-0.001)
    assert y == pytest.approx([10100 / 9990 - 1, 10200 / 10100 - 1])
    d21 = pfb.dnum("2026-10-21")
    assert spans == [[d21], list(range(d21 + 1, d21 + 7))]  # row 10-28 covers 10-22 to 10-27
    daily = {d: 0.01 for d in range(d21, d21 + 7)}
    assert pfb.compound(daily, spans) == pytest.approx([0.01, 1.01 ** 6 - 1])
    assert pfb.compound({d21: 0.01}, spans) is None


def _panel(T=8, N=25):
    rng = np.random.default_rng(3)
    days = (pfb.dnum("2026-11-01") + np.arange(T)) * DAY
    syms = np.array(["BTCUSDT"] + [f"C{i:02d}USDT" for i in range(N - 1)])
    return {"days": days, "syms": syms, "ret": rng.normal(0, 0.02, (T, N)),
            "R1": rng.normal(0, 0.02, (T, N)), "vol28": rng.uniform(0.01, 0.1, (T, N)),
            "perp_adv28": np.tile(np.arange(N, 0, -1, dtype=float), (T, 1)), "fund7": rng.normal(0, 1e-3, (T, N)),
            "fund_hold": np.zeros((T, N))}


def test_factors_use_the_close_before_and_the_next_days_returns():
    M = _panel()
    F = pfb.factors(M, None, 22)
    dn = M["days"] // DAY
    for t in range(len(dn) - 1):
        assert F["u"][int(dn[t]) + 1] == pytest.approx(M["ret"][t + 1, :22].mean())   # 22 most liquid
        assert F["btc"][int(dn[t])] == pytest.approx(M["ret"][t, 0])
    assert int(dn[0]) not in F["u"] and int(dn[-1]) + 1 not in F["u"]
    # LV's first day: 1/3 of the book (one tranche), long the 10 lowest vol, short the 10 highest of the 22.
    v = M["vol28"][0, :22]
    o = np.argsort(v)
    want = (0.5 / 10 * M["ret"][1, o[:10]].sum() - 0.5 / 10 * M["ret"][1, o[-10:]].sum()) / 3
    assert F["lv"][int(dn[0]) + 1] == pytest.approx(want)


def test_a_coin_the_venue_does_not_list_is_not_in_the_universe():
    M = _panel()
    first = int(M["days"][0])
    lst = {"BTC": (first - DAY, None), **{f"C{i:02d}": (first - DAY, None) for i in range(1, 24)}}  # C00 never
    F = pfb.factors(M, lst, 22)
    t = 2
    keep = [j for j in range(25) if M["syms"][j] != "C00USDT"][:22]
    assert F["u"][int(M["days"][t] // DAY) + 1] == pytest.approx(M["ret"][t + 1, keep].mean())


def test_carry_rebuild_books_the_decision_day_on_the_next(monkeypatch):
    M = _panel(T=12)
    monkeypatch.setattr(pfb, "BT_FROM", "2026-11-01")
    monkeypatch.setattr(pfb, "BT_TO", "2026-11-30")
    days, net = pfb.carry_rebuild(M, None)
    assert days[0] == pfb.dnum("2026-11-02") and len(days) == len(net) == 12
    assert np.isfinite(net).all()


def test_nine_trials_one_per_book_and_series():
    t = pfb.trials()
    assert len(t) == 9 and len({x["id"] for x in t}) == 9
    assert "hand:perps_forward_beta:picks_ls_v2:forward" in {x["id"] for x in t}
    assert "hand:perps_forward_beta:picks_ls_v2:backtest" not in {x["id"] for x in t}
    assert all(x["family"] == "hand" and x["sharpe"] is None and x["source"] == pfb.PREREG for x in t)


def test_a_day_without_perp_rows_takes_the_day_before():
    M = _panel()
    M["perp_adv28"][3] = np.nan
    M["vol28"][3] = np.nan
    F = pfb.factors(M, None, 22)
    d = int(M["days"][3] // DAY) + 1
    assert F["u"][d] == pytest.approx(M["ret"][4, :22].mean())
    assert d in F["lv"]
    x = np.full((5, 2), np.nan)
    x[0] = 1.0
    assert np.isfinite(pfb.fill_day(x, back=3)[:4]).all() and not np.isfinite(pfb.fill_day(x, back=3)[4]).any()
