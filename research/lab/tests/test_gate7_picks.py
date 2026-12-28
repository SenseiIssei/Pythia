"""Gate 7 for picks_ls_v2 (results/gate7_picks_prereg.md) on a made-up journal and replay: the band's rule run from an
empty book with its weights kept, the check before it, the row (not yet until 30 rebalances, the modelled cost said, the
names shared), the second line's own registration day, whose fit chose a name, the venues' costs with the coins without
a book named, the listed legs alone."""

from __future__ import annotations

import csv
import json

import numpy as np
import polars as pl
import pytest

from lab import report
from lab.experiments import picks_ls_v2_step2 as S
from lab.paper import gate7_picks as gp, review_perps as rp
from test_picks_ls_v2_step2 import D0, DAY, world as raw_world

FIELDS = ["date", "equity", "price_pnl", "funding_pnl", "rebalanced", "turnover", "longs", "shorts"]
L = [f"L{i}USDT" for i in range(10)]
H = [f"S{i}USDT" for i in range(10)]


def world(days):
    """The other test's coins with no paying short, so that every week has its ten."""
    scores, perps = raw_world(days)
    return scores, perps.with_columns(fund_past=pl.lit(1e-4))


def _journal(root, n=40, first="2026-10-07", seed=1):
    """A weekly book: n daily rows, a rebalance every 7th, a short swapped each time; its daily returns."""
    rng = np.random.default_rng(seed)
    ret = np.r_[-0.001, rng.normal(0.002, 0.01, n - 1)]
    eq = 10_000 * np.cumprod(1 + ret)
    p = root / "paper" / gp.BOOK / "journal.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for i in range(n):
            reb = i % 7 == 0
            w.writerow({"date": rp.dstr(rp.dnum(first) + i), "equity": round(eq[i], 2), "price_pnl": 0,
                        "funding_pnl": 1.0, "rebalanced": reb, "turnover": (1.0 if i == 0 else 0.6) if reb else 0.0,
                        "longs": " ".join(L) if reb else "",
                        "shorts": " ".join(H[:9] + [f"X{i}USDT"]) if reb else ""})
    return ret


def _rep(ret, first="2026-10-07"):
    """A replay whose day d is the paper's row d+1, holding the ten longs and nine of the ten shorts."""
    n = len(ret) - 1
    names = {rp.dstr(rp.dnum(first) - 1 + 7 * k): {"longs": L, "shorts": H} for k in range(n // 7 + 1)}
    return {"books": {gp.BOOK: {"source": "test", "first_decision": rp.dstr(rp.dnum(first) - 1),
                                "days": [rp.dstr(rp.dnum(first) + i) for i in range(n)], "ret": list(ret[1:]),
                                "fund": [0.0] * n, "cost": [0.0] * n, "names": names}}}


# ---------------------------------------------------------------- the row

def test_the_row_is_not_yet_until_30_rebalances_however_well_it_correlates(tmp_path):
    ret = _journal(tmp_path)
    rows = rp.journal(gp.BOOK, tmp_path)
    r = rp.book_review(gp.BOOK, rows, _rep(ret))
    assert r["daily_corr"] > 0.99 and r["rebalances"] == 6
    assert r["gate7"] == "not yet: 40/30 days, 6/30 rebalances" and r["gate7_c2"].startswith("not yet")
    assert r["cost_ratio"] == pytest.approx(1.0) and r["paper_cost_pct"] == pytest.approx(0.4)      # 4.0 x 10 bps
    assert [x["shared"] for x in r["names"]] == [19] * 6 and {x["of"] for x in r["names"]} == {20}
    text = rp.sentence(r)
    assert "their ratio says nothing" in text and "(fine). Gate" not in text and "19.0 of 20 legs" in text


def test_without_a_replay_the_row_stands_and_the_weekly_page_has_a_row(tmp_path):
    from lab.ops import weekly
    _journal(tmp_path)
    rows, lines = rp.review(tmp_path, tmp_path / "nowhere")
    assert [r["book"] for r in rows] == [gp.BOOK] and "no replay yet" in lines[0]
    assert rows[0]["gate7"].startswith("not yet") and rows[0]["names"] == []
    t = weekly.flags(gp.BOOK, {gp.BOOK: 1}, {"books": rows}, set())["text"]
    assert "ohne Zeile" not in t and "Tor 7 noch nicht" in t
    assert "Tor 7 ohne Zeile" in weekly.flags(gp.BOOK, {gp.BOOK: 1}, {"books": []}, set())["text"]


def test_the_journals_missing_columns_are_the_models_own(tmp_path):
    _journal(tmp_path, n=9)
    j = rp.journal(gp.BOOK, tmp_path)
    assert j[7]["paper_cost_bps"] == j[7]["model_cost_bps"] == pytest.approx(6.0) and j[8]["paper_cost_bps"] == 0
    assert j[0]["funding_pct"] == pytest.approx(0.01)
    assert j[8]["funding_pct"] == pytest.approx(100 / float(j[7]["equity"]))


def test_the_second_line_counts_from_the_books_own_registration_day(tmp_path):
    ret = _journal(tmp_path, n=90)
    rep = _rep(ret)
    j = rp.journal(gp.BOOK, tmp_path)
    rep["book_hour"] = {"books": {gp.BOOK: {"rows": [{"prev": a["date"], "date": b["date"], "filled": "05:33",
                                                      "ret": float(x)} for a, b, x in zip(j, j[1:], ret[1:])]}}}
    h = rp.book_review(gp.BOOK, j, rep)["book_hour"]
    assert h["registered"] == "2026-12-28" and h["days"] == sum(r["date"] > "2026-12-28" for r in j)
    assert h["known"]["rows"] == sum(r["date"] <= "2026-12-28" for r in j) - 1
    assert h["daily_corr"] is None and h["gate7"].startswith("not yet, ")
    assert rp.HOUR_REGISTERED == "2026-12-26" and "registered" not in rp.BOOKS["m4_perps"]      # the others keep theirs


# ---------------------------------------------------------------- the band over the paper days

def _band(days=60, hole=None, last=44):
    scores, perps = world(days)
    if hole is not None:
        perps = perps.filter(pl.col("day") != D0 + hole * DAY)
    return scores, perps, gp.run_band(scores, perps, D0 + 10 * DAY, D0 + last * DAY)


def test_the_replay_is_pls2s_paper_booking_from_an_empty_book_cut_at_the_last_day():
    scores, perps, o = _band()
    G = S.grid(perps, S.dc.day_str(D0), S.dc.day_str(D0 + 59 * DAY))
    df = S.frame(scores, perps, S.dc.day_str(D0 + 45 * DAY))
    ds = [D0 + (10 + 7 * k) * DAY for k in range(5)]
    own = S.simulate(df, G, 10, 50, False, np.full(G["C"].shape, 0.001), "paper", ds)["ret"]
    assert len(o["days"]) == 34 and o["ret"] == pytest.approx(own[11:45], abs=1e-12)        # the last week unfinished
    assert list(o["names"]) == [S.dc.day_str(d) for d in ds] and o["holes"] == []
    price = (o["still"]["W"] * np.nan_to_num(o["R"])).sum(1)
    assert price + o["still"]["fund"] - o["still"]["cost"] == pytest.approx(o["ret"], abs=1e-12)
    assert o["cost"][0] == pytest.approx(0.001) and np.count_nonzero(o["cost"]) == 5


def test_a_decision_day_without_perps_is_flat_on_the_first_line_and_keeps_the_book_on_the_second():
    _, _, o = _band(hole=17)
    assert o["holes"] == [S.dc.day_str(D0 + 17 * DAY)] and len(o["names"]) == 4
    assert o["ret"][8:14] == pytest.approx(np.zeros(6)) and o["cost"][7] > 0                # sold, a flat week
    W = o["still"]["W"]
    assert (np.count_nonzero(W[7:14], axis=1) == 20).all() and (o["still"]["cost"][7:14] == 0).all()
    assert (np.flatnonzero(W[13]) == np.flatnonzero(W[6])).all()


def test_the_last_day_needs_bars_and_funding_of_half_the_perps():
    _, perps = world(30)
    assert gp.last_return_day(perps) == D0 + 29 * DAY
    few = perps.filter((pl.col("day") < D0 + 29 * DAY) | pl.col("perp").is_in(["C1USDT", "C2USDT"]))
    assert gp.last_return_day(few) == D0 + 28 * DAY
    unpaid = perps.with_columns(funding=pl.when(pl.col("day") == D0 + 29 * DAY).then(0.0).otherwise(pl.col("funding")))
    assert gp.last_return_day(unpaid) == D0 + 28 * DAY


def test_the_stored_band_comes_back_first_or_there_is_no_replay(tmp_path, monkeypatch):
    from lab.experiments import picks, picks_ls
    from lab.paper import forward_report
    monkeypatch.setattr(report, "REPORTS", tmp_path)
    scores, perps = world(60)
    monkeypatch.setattr(S, "OOS_FROM", "2023-01-10")
    monkeypatch.setattr(S, "OOS_TO", "2023-02-10")
    monkeypatch.setattr(S, "CUT", "2023-03-01")
    real = S.grid
    monkeypatch.setattr(S, "grid", lambda p, first="2023-01-01", last="2023-03-01": real(p, first, last))
    G, on = S.grid(perps), S.frame(scores, perps)
    _, jm = S.window(G, on, S.OOS_FROM, S.OOS_TO)
    net = S.simulate(on, G, 10, 50, False, np.full(G["C"].shape, 0.001), "paper", S.weeks(on))["ret"][jm]
    band = {"returns": list(net)}
    fits = []
    monkeypatch.setattr(forward_report, "stored_series", lambda b: band)
    monkeypatch.setattr(picks_ls, "perp_panel", lambda exact=False: perps)
    monkeypatch.setattr(picks, "build_raw", lambda with_perp=False: pl.DataFrame({"day": [D0]}))
    monkeypatch.setattr(gp, "ranked", lambda raw: raw)
    monkeypatch.setattr(gp, "fold_scores", lambda P, first, log=print: fits.append(first) or scores)
    c, o = gp.replay("2023-01-11", lambda s: None)
    assert c["ok"] and len(o["names"]) == 7 and len(fits) == 2                      # the band's fit and the quarter's
    gp.replay("2023-01-11", lambda s: None)
    assert len(fits) == 3                                                           # the band's scores are kept
    band["returns"][5] += 1e-6
    c, o = gp.replay("2023-01-11", lambda s: None)
    assert o is None and not c["ok"] and c["max_diff"] == pytest.approx(1e-6)


def test_the_studies_of_the_four_other_books_do_not_run_the_fifth(tmp_path, monkeypatch):
    from test_review_perps import _replay_setup
    _replay_setup(tmp_path, monkeypatch)
    full = rp.replay(lambda s: None, tmp_path)
    monkeypatch.setattr(gp, "replay", lambda *a: pytest.fail("not asked for"))
    four = rp.replay(lambda s: None, tmp_path, picks=False)
    assert set(full["books"]) - set(four["books"]) == {gp.BOOK} and gp.BOOK not in four["errors"]
    assert all(full["books"][b] == four["books"][b] for b in four["books"])


# ---------------------------------------------------------------- names, costs, reach

def test_a_missing_leg_gets_its_first_reason_in_the_registered_order():
    p = {"A": 0.05, "B": 0.05, "C": -0.05, "D": -0.05, "E": -0.05}
    n = {"B": 0.05}
    assert gp.why(p, {"A": 0.05, "B": -0.05}, n, {**n, "C": -0.05}, {"B": 0.05, "D": -0.05}) == {
        "B": "the fit", "C": "the leak fix", "D": "the spot panel", "E": "the perp side"}
    assert gp.why({"E": -0.05}, {}, {}, None, None) == {"E": "cannot be told"}


def test_the_papers_choice_on_a_day_is_the_bands():
    scores, perps = world(30)
    d = D0 + 20 * DAY
    day = scores.filter(pl.col("day") == d)
    got = gp.paper_choice(dict(zip(day["symbol"].to_list(), day["score"].to_list())), perps, d)
    lo, sh = S.choose(S.frame(scores, perps.with_columns(fwd=pl.lit(0.0))).filter(pl.col("day") == d), 10, 50, False)
    old = perps.with_columns(adv28=pl.when(pl.col("day") == d).then(0.0).otherwise(pl.col("adv28")))
    s = dict(zip(day["symbol"].to_list(), day["score"].to_list()))
    gone = perps.filter(pl.col("day") != d - DAY)                                   # a hole: the last day with bars
    assert gp.paper_choice(s, old, d, older=True) == gp.paper_choice(s, perps.filter(pl.col("day") < d), d, older=True)
    assert gp.paper_choice(s, gone, d, older=True) == gp.paper_choice(s, perps, d - DAY, older=True)
    assert {s for s, w in got.items() if w > 0} == set(lo["perp"])
    assert {s for s, w in got.items() if w < 0} == set(sh["perp"])


class Bars:
    """A long gains 10 % a step, a short stands still, X0 has no bar; 1 % funding on S1."""

    def ret(self, coin, t0, t1):
        return None if coin == "X0" else 0.1 if coin.startswith("L") else 0.0

    def funding(self, coin, t0, t1):
        return 0.01 if coin == "S1" else 0.0


def _hold(tmp_path):
    _journal(tmp_path, n=10)
    rows = rp.journal(gp.BOOK, tmp_path)
    return rows, gp.holdings(rows, gp.times(rows, tmp_path), Bars())


def test_the_traded_weight_is_rebuilt_from_the_names_and_the_drift(tmp_path):
    rows, h = _hold(tmp_path)
    assert [x["date"] for x in h] == ["2026-10-07", "2026-10-14"] and h[1]["to"] == "2026-10-16"
    e0, e1 = rp._f(rows[0], "equity") * 1.001, rp._f(rows[7], "equity")
    b1 = e1 * (1 + 0.6 * 0.001)
    assert sum(h[0]["traded"].values()) == pytest.approx(1.001)
    assert h[1]["traded"]["L0USDT"] == pytest.approx(abs(0.05 * b1 - 0.055 * e0) / e1)
    assert h[1]["traded"]["X0USDT"] == pytest.approx(0.05 * e0 / e1) and h[0]["none"] == ["X0USDT"]
    assert h[1]["traded"]["X7USDT"] == pytest.approx(0.05 * b1 / e1)


def test_the_unfinished_week_ends_at_the_last_run_with_bars(tmp_path):
    rows, h = _hold(tmp_path)

    class Late(Bars):
        def ret(self, coin, t0, t1):
            return None if t1 > gp.times(rows, tmp_path)["2026-10-15"][0] else super().ret(coin, t0, t1)
    late = gp.holdings(rows, gp.times(rows, tmp_path), Late())
    assert late[1]["to"] == "2026-10-15" and late[1]["none"] == [] and late[0] == h[0]
    assert late[1]["paper"] == pytest.approx(rp._f(rows[8], "equity") / (rp._f(rows[7], "equity") * 1.0006) - 1)


def test_a_coin_without_a_book_is_named_and_stays_at_the_booked_cost():
    hold = [{"traded": {"BTCUSDT": 0.3, "1000PEPEUSDT": 0.1, "MOVRUSDT": 0.1}}]
    k = gp.cost_at(hold, "kraken_futures", {"BTC": {"bps": 1.0, "n": 5}, "PEPE": {"bps": 5.0, "n": 5}})
    assert k["without"] == {"MOVRUSDT": pytest.approx(0.2)} and k["priced_share"] == pytest.approx(0.8)
    assert k["half_spread"] == pytest.approx(2.0) and k["recorded_bps"] == pytest.approx(7.0)
    assert k["mean_bps"] == pytest.approx(0.8 * 7.0 + 0.2 * 10.0)
    h = gp.cost_at(hold, "hyperliquid", {"BTC": {"bps": 1.0, "n": 5}, "kPEPE": {"bps": 5.0, "n": 5}})
    assert h["taker"] == 4.5 and list(h["without"]) == ["MOVRUSDT"]


def test_the_half_spread_is_the_median_of_the_books_own_slot(tmp_path):
    d = tmp_path / "perps_books" / "kraken_futures"
    d.mkdir(parents=True)
    t = rp.dnum("2026-12-01") * rp.DAY_US
    rows = [(t + gp.SLOT_US, 99.0, 101.0), (t + rp.DAY_US + gp.SLOT_US, 99.9, 100.1),
            (t + 2 * rp.DAY_US + gp.SLOT_US, 99.99, 100.01), (t, 50.0, 150.0)]
    books = [{"slot_us": s, "coin": "A", "bid_px": [b, 1.0], "ask_px": [a, 200.0]} for s, b, a in rows]
    pl.DataFrame(books).write_parquet(d / "2026-12-01.parquet")
    assert gp.half_spreads("kraken_futures", tmp_path) == {"A": {"bps": pytest.approx(10.0), "n": 3}}


def test_a_listing_counts_from_the_day_after_its_opening_to_a_delisted_ones_last_day():
    us = rp.dnum("2026-10-10") * rp.DAY_US + 5
    v = {"opening_us": us, "first_day": "2026-10-15", "delisted": True, "last_day": "2026-11-01"}
    days = ("2026-10-10", "2026-10-11", "2026-11-01", "2026-11-02")
    assert [gp.listed_on(v, d) for d in days] == [False, True, True, False]
    assert gp.listed_on({"first_day": "2026-10-15", "delisted": False, "last_day": None}, "2026-10-16")
    assert not gp.listed_on(None, "2026-10-16") and not gp.listed_on({"first_day": "2026-10-15"}, "2026-10-15")


def test_the_reachable_legs_keep_their_weight_and_the_rest_is_cash(tmp_path):
    _, h = _hold(tmp_path)
    kf = {f"PF_{s[:-4]}USD": {"base": s[:-4], "first_day": "2026-01-01"} for s in L[:5] + ["S1USDT"]}
    o = gp.reach(h, {"kraken_futures": kf, "hyperliquid": {}})
    a = o["kraken_futures"]["rows"][0]
    assert (a["legs"], a["longs"], a["shorts"]) == (6, 5, 1) and a["net"] == pytest.approx(0.2)
    # five longs at +10 %, a short that receives 1 % funding, 10 bps on 0.3 traded
    assert a["ret_pct"] == pytest.approx((5 * 0.05 * 0.1 + 0.05 * 0.01 - 0.3 * 0.001) * 100)
    assert o["hyperliquid"]["ret_pct"] == 0.0 and len(o["hyperliquid"]["missing"]["2026-10-07"]) == 20
    assert o["all"]["rows"][0]["legs"] == 20 and "S1USDT" not in o["kraken_futures"]["missing"]["2026-10-07"]


def test_the_write_up_names_every_part_and_keeps_the_hand_written_one(tmp_path):
    _, h = _hold(tmp_path)
    c = {v: gp.cost_at(h, v, {"L0": {"bps": 1.0, "n": 1}}) for v in gp.VENUES}
    o = {"generated": "now", "journal_to": "2026-10-16", "check": {"ok": True}, "costs": c,
         "names": [{"date": "2026-10-07", "R": 19, "N": 20, "O": None, "S": None, "S_older": None, "ranked": None,
                    "panel_coins": 9,
                    "why": {"X0USDT": "the fit"}}],
         "reach": gp.reach(h, {"kraken_futures": {}, "hyperliquid": {}}),
         "rebalances": [{"date": x["date"], "to": x["to"], "time": "run log", "turnover": x["turnover"],
                         "rebuilt": sum(x["traded"].values()), "paper_pct": 1.0, "no_bar": x["none"]} for x in h]}
    p = gp.write(json.loads(json.dumps(o)), tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace(gp.MARKER, "By hand.\n\n" + gp.MARKER), encoding="utf-8")
    text = gp.write(o, tmp_path).read_text(encoding="utf-8")
    assert "By hand." in text and "the fit: X0USDT" in text and "Without a book on Kraken Futures: " in text
    assert "Legs without a bar, held at 0 %: X0USDT." in text and text.count(gp.MARKER) == 1


def test_the_study_is_declared_without_a_trial():
    from lab.ops import trial_audit
    rows = [d for d in trial_audit.DECLARED if d[0] == "gate7_picks"]
    assert len(rows) == 1 and rows[0][2] == 0 and rows[0][3] == "gate7_picks_prereg.md"
    assert trial_audit.quote_ok(rows[0][3], rows[0][4])
