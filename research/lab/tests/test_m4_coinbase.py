"""m4_coinbase on synthetic data, no network: nothing after the decision day, the costs, the buffer, the switch."""

import copy
import urllib.parse
from datetime import date

import numpy as np
import polars as pl
import pytest

from lab.experiments import cb_listing_t7 as t7
from lab.experiments import director_common as dc
from lab.experiments import m4_coinbase as mc

DASHES = (chr(8212), chr(8211))
FROM = "2023-01-01"


def market(n: int = 40, seed: int = 1, btc: float = 0.002) -> tuple[dict, dict]:
    """(M, Coinbase's candles) of BTC, ETH and n coins C00.. from FROM to LAST_ROW, all listed all the time."""
    rng = np.random.default_rng(seed)
    days = np.arange(dc.us(FROM), dc.us(mc.LAST_ROW) + mc.DAY_US, mc.DAY_US)
    base = ["BTC", *(f"C{i:02d}" for i in range(n)), "ETH"]
    T, N = len(days), len(base)
    R = rng.normal(0.0005, 0.03, (T, N))
    R[:, 0] = btc + rng.normal(0, 0.001, T)
    close = 100 * np.cumprod(1 + R, axis=0)
    M = {"days": days, "syms": [f"{b}USDT" for b in base], "base": base, "R": R, "close": close,
         "score": rng.normal(size=(T, N)), "liq": np.tile(np.linspace(20, 10, N), (T, 1))}
    cb = {b: np.column_stack([days // mc.DAY_US, close[:, j]]).astype(float) for j, b in enumerate(base)}
    return M, cb


def decisions(M, cb, coins=None):
    dec = mc.decide(M, mc.month_ends(M["days"], *mc.WINDOWS["judged"]), cb, coins or set(cb))
    return dec, mc.rule(M, dec, mc.K)


def test_only_month_ends_decide_and_the_windows():
    M, _ = market()
    rows = mc.month_ends(M["days"], *mc.WINDOWS["judged"])
    got = [dc.day_str(int(M["days"][t])) for t in rows]
    assert len(rows) == 30 and got[0] == "2023-12-31" and got[2] == "2024-02-29" and got[-1] == "2026-05-31"
    assert len(mc.month_ends(np.arange(dc.us("2022-01-01"), dc.us("2024-01-31"), mc.DAY_US), *mc.WINDOWS["before"])) == 23


def test_nothing_after_the_decision_day_moves_a_decision():
    M, cb = market()
    dec, want = decisions(M, cb)
    for cut in (dec[3]["t"], dec[17]["t"]):
        X, cx, rng = copy.deepcopy(M), copy.deepcopy(cb), np.random.default_rng(9)
        for k in ("score", "liq", "close"):
            X[k][cut + 1:] = rng.normal(50, 20, X[k][cut + 1:].shape)
        X["R"][cut:] = 0.5                                  # the return of the decision's own row lies after its fill
        for c in cx:
            cx[c][cut + 1:, 1] = 1e-3
        d2, w2 = decisions(X, cx)
        assert all(w2[d["t"]] == want[d["t"]] for d in dec if d["t"] <= cut)
        assert all(x["on"] == y["on"] and np.array_equal(x["list"], y["list"]) for x, y in zip(dec, d2) if x["t"] <= cut)
        assert any(w2[d["t"]] != want[d["t"]] for d in dec if d["t"] > cut)


def test_the_fill_comes_after_the_decision():
    M, _ = market(3)
    M["R"][:] = 0.0
    t = 400
    M["R"][t - 1, 1], M["R"][t, 1], M["R"][t + 1, 1] = 9.0, 0.10, 0.20
    s = mc.simulate(M, {t: {1: 1.0}}, t - 5, t + 5, fee=0.0, slip=False)
    assert s["end"] == pytest.approx(100 * 1.1 * 1.2) and s["r"][5] == pytest.approx(0.10) and (s["r"][:5] == 0).all()
    assert mc.simulate(M, {t: {1: 1.0}}, t - 5, t + 5, fee=0.0, slip=False, late=1)["end"] == pytest.approx(120.0)


def test_costs_by_hand():
    M, _ = market(3)
    M["R"][:] = 0.0
    eth = M["syms"].index("ETHUSDT")
    s = mc.simulate(M, {10: {0: 1.0}}, 10, 20)              # BTC: 0.50 % and 5 bps on what is bought
    assert s["end"] == pytest.approx(100 - 100 / 1.0055 * 0.0055, abs=1e-6) and s["trades"] == 1
    s = mc.simulate(M, {10: {1: 1.0}, 15: {}}, 10, 20)      # another coin: 0.50 % and 20 bps in and out
    v = 100 / 1.007
    assert s["end"] == pytest.approx(v * 0.993, abs=1e-6) and s["trades"] == 2
    assert s["paid"] == pytest.approx(100 - s["end"]) and s["pnl"].sum() == pytest.approx(s["end"] - 100)
    assert s["turnover"] == pytest.approx(v / 100 + 1.0) and (s["in"][5:] == 0).all() and s["in"][0] == pytest.approx(1.0)
    s = mc.simulate(M, {10: {1: 1.0}}, 10, 20, fee=mc.MAKER, slip=False)
    assert s["end"] == pytest.approx(100 / 1.0025, abs=1e-6)
    s = mc.simulate(M, {10: {0: 0.5, eth: 0.5}}, 10, 20)
    assert s["end"] == pytest.approx(100 / 1.0055, abs=1e-4) and mc.SLIP == {"BTC": 5e-4, "ETH": 5e-4} and mc.SLIP_OTHER == 20e-4


def test_small_orders_are_left_out_and_cash_never_goes_below_zero():
    M, _ = market(12)
    M["R"][:] = 0.0
    M["R"][12, 1] = 0.05                                    # a tenth grown by 5 %: 0.45 USDC too much, under the minimum
    w = {j: 0.1 for j in range(1, 11)}
    assert mc.simulate(M, {10: w, 15: w}, 10, 20, min_order=1.0)["trades"] == 10
    assert mc.simulate(M, {10: w, 15: w}, 10, 20)["trades"] == 20
    rng = np.random.default_rng(3)
    M["R"][:] = rng.normal(0, 0.1, M["R"].shape)
    want = {t: {int(j): 0.1 for j in rng.choice(13, 10, replace=False)} for t in range(10, 400, 5)}
    s = mc.simulate(M, want, 10, 420, min_order=1.0)
    assert (s["in"] <= 1 + 1e-9).all() and s["end"] > 0


def test_the_buffer_keeps_the_better_half():
    score = -np.arange(40.0)                                # column 0 is the best
    lst = np.arange(40)
    assert mc.pick(score, lst, [], 10) == list(range(10))
    got = mc.pick(score, lst, [19, 20, 5], 10)              # the half is 20 names: 19 stays, 20 goes
    assert got[:2] == [5, 19] and 20 not in got and len(got) == 10 and set(got) == {5, 19, 0, 1, 2, 3, 4, 6, 7, 8}
    assert mc.pick(score, lst[lst != 5], [5, 19], 10)[0] == 19        # a coin that left the list goes
    assert len(mc.pick(score, lst, list(range(10, 20)), 10)) == 10 and mc.pick(score, lst, list(range(10, 20)), 10) == list(range(10, 20))


def test_the_switch_and_a_short_list_mean_usdc():
    M, cb = market(btc=0.002)
    dec, want = decisions(M, cb)
    assert all(d["on"] for d in dec) and all(len(w) == 10 and sum(w.values()) == pytest.approx(1) for w in want.values())
    t = dec[10]["t"]
    M["close"][t, 0] *= 0.2                                 # BTC under its average on that day alone
    cb["BTC"][t, 1] *= 0.2
    d2, w2 = decisions(M, cb)
    assert not d2[10]["on"] and w2[t] == {} and w2[dec[9]["t"]] and w2[dec[11]["t"]]
    assert mc.without_m4(d2)[t] == {} and sum(mc.without_m4(d2)[dec[9]["t"]].values()) == pytest.approx(1)
    c = M["close"][t - 199:t + 1, 0]
    assert mc.switch(M, t) == (c[-1] >= c.mean())
    few = {"BTC", "ETH", *(f"C{i:02d}" for i in range(17))}
    assert not any(d["on"] for d in decisions(M, cb, few)[0])


def test_the_list_is_m4s_hundred_and_then_coinbases():
    M, cb = market(120)
    t = mc.month_ends(M["days"], *mc.WINDOWS["judged"])[0]
    lst = mc.the_list(M, t, mc.buyable(M, t, cb, set(cb) - {"C05"}))
    assert len(lst) == 99 and M["base"].index("C05") not in lst and M["base"].index("ETH") not in lst       # the cut comes first


def test_buyable_needs_a_history_todays_candle_and_the_same_coin():
    M, cb = market()
    t = 500
    d = int(M["days"][t] // mc.DAY_US)
    cb["C01"] = cb["C01"][cb["C01"][:, 0] > d - 25]         # listed 25 days ago
    cb["C02"] = cb["C02"][cb["C02"][:, 0] != d]             # no trade on the day
    cb["C03"][:, 1] *= 1.5                                  # another coin under the same ticker
    cb["C04"] = cb["C04"][(cb["C04"][:, 0] < d - 3) | (cb["C04"][:, 0] > d - 2)]        # one quiet day is fine
    ok = mc.buyable(M, t, cb, set(cb))
    assert [bool(ok[M["base"].index(c)]) for c in ("C01", "C02", "C03", "C04", "C00", "BTC")] == [False, False, False, True, True, True]
    assert {"BNB", "LDO", "MORPHO", "USDT", "PAXG", "WBTC", "CBETH"} <= mc.EXCEPT
    M["base"][1], cb["CGLD"] = "CELO", cb.pop("C00")        # Coinbase's own name for it
    M.pop("cb_of")
    assert mc.buyable(M, t, cb, set(cb))[1]


def test_frame_reads_no_lockbox_row_and_refuses_early_scores(tmp_path):
    days = [dc.us(x) for x in ("2026-06-27", "2026-06-28", "2026-06-29", "2026-06-30", "2026-07-01")]
    p = pl.DataFrame({"day": days, "symbol": ["BTCUSDT"] * 5, "P": [1.0] * 5, "R1": [0.1] * 5, "close": [1.0] * 5,
                      "perp_adv28": [None, 5.0, 5.0, 5.0, 5.0], "eligible": [True, False, True, True, True]})
    p.write_parquet(tmp_path / "p.parquet")
    p.select("day", "symbol", reg7n=pl.lit(0.5)).write_parquet(tmp_path / "s.parquet")
    M = mc.matrices(tmp_path / "p.parquet", tmp_path / "s.parquet")
    assert dc.day_str(int(M["days"][-1])) == "2026-06-28" and M["score"][0, 0] == 0.5 and np.isnan(M["score"][1, 0])
    early = pl.DataFrame({"day": [dc.us("2021-12-31")], "symbol": ["BTCUSDT"], "P": [1.0], "R1": [0.1], "close": [1.0],
                          "perp_adv28": [5.0], "eligible": [True], "reg7n": [0.1]})
    with pytest.raises(ValueError):
        mc.frame(early)


def test_fetch_asks_for_nothing_in_the_lockbox(tmp_path):
    seen = []

    def get(url):
        if url == mc.API:
            return {"products": [{"base_currency_id": c, "quote_currency_id": q} for c, q in (("AAA", "USDC"), ("BBB", "USD"))]}
        if url == t7.API:
            return [{"base_currency": c, "quote_currency": "USD", "status": s} for c, s in
                    (("AAA", "online"), ("BBB", "delisted"), ("USDT", "online"), ("ZZZ", "online"))]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        a, b = (date.fromisoformat(q[k][0][:10]) for k in ("start", "end"))
        assert (b - a).days < t7.PAGE and b <= date(2026, 6, 30)
        seen.append(b)
        e = date(1970, 1, 1)
        return [[(a - e).days * 86_400, 1, 1, 1, 2.0, 5.0], [(b - e).days * 86_400, 1, 1, 1, 3.0, 0.0]]
    i = mc.fetch(tmp_path, {"AAA", "BBB", "USDT"}, get)
    assert i["usdc"] == ["AAA"] and i["names"] == ["AAA", "BBB"] and max(seen) == date(2026, 6, 30)
    cb, _ = mc.candles(tmp_path)
    assert len(cb["AAA"]) == len(seen) // 2 and (cb["AAA"][:, 1] == 2.0).all()            # a candle without volume is none


def test_a_ranking_that_knows_wins_and_the_result_is_written():
    M, cb = market(40, 5)
    T = len(M["days"])
    M["score"] = np.stack([np.prod(1 + M["R"][t:t + 30], axis=0) for t in range(T)])       # the future itself, on purpose
    from lab import metrics
    pool = metrics.trial_pool(None, extra=[], path=dc.RESULTS / "no_such_file")
    o = mc.study(M, cb, set(cb), None, "judged")
    b = o["judged"]["books"]
    assert b["rule"]["end"] > b["no_m4"]["end"] and o["judged"]["ic"]["mean"] > 0.5 and o["judged"]["chance"]["above"] == 0.0
    assert b["rule_gross"]["end"] > b["rule_maker"]["end"] > b["rule"]["end"] and b["no_m4_gross"]["end"] > b["no_m4"]["end"]
    assert list(b["rule"]["years"]) == ["2024", "2025", "2026"]
    assert np.prod([1 + x for x in b["rule"]["halves"]]) == pytest.approx(b["rule"]["end"] / 100)
    assert np.prod([1 + x for x in b["hold_btc"]["years"].values()]) == pytest.approx(b["hold_btc"]["end"] / 100)
    o["judged"]["dsr"] = {"rule": 0.1, "variant_k5": 0.1}
    doc = {"generated": "now", "coinbase": {"usdc": ["A"], "failed": [], "listed": 1}, "pool": pool, "peak_mb": 1, "seconds": 1,
           "builds": {k: {**o, "before": o["judged"]} for k in ("frozen", "now", "delisted")}, "panel_now": {"built": "x"},
           "builds_corr": 0.9, "builds_overlap": 0.5, "trials": [{"id": "x"}]}
    md = mc.markdown(doc)
    assert "Verdict" in md and not any(d in md + mc.HEAD for d in DASHES)


def test_the_verdict_needs_all_three_and_both_halves():
    def w(end, sharpe, halves, other=(90, 95, 99)):
        b = {n: {"end": e, "sharpe": 0.5} for n, e in zip(("hold_btc", "hold_5050", "no_m4"), other)}
        return {"books": {**b, "rule": {"end": end, "sharpe": sharpe, "halves": halves}}}

    def ok(x):
        return all(r["pass"] for r in mc.verdict(x))
    assert ok(w(120, 0.6, [0.1, 0.1])) and not ok(w(120, 0.6, [0.3, -0.01])) and not ok(w(120, 0.4, [0.1, 0.1]))
    assert not ok(w(98, 0.6, [0.1, 0.1]))
