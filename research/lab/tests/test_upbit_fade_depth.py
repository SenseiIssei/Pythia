"""upbit_fade_depth (results/upbit_fade_depth_prereg.md) on hand built books: the walk on both sides, an order larger than the
book, the two sets, an unread listing's week kept out, the pair's costs, the limit per coin and over the events, the
reading, the accounts with the old and the new limit, the second program. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_upbit_fade_depth.py
"""

from __future__ import annotations

import json
import math
from datetime import date

import numpy as np
import pytest

from lab.experiments import event_books_capital as eb
from lab.experiments import three_books_capital as tb
from lab.experiments import upbit_fade_depth as x
from lab.experiments import upbit_fade_depth_check as second
from lab.ops import trial_audit

M, D = x.MIN_US, x.DAY_US
T0 = x.U.pit.us_of(x.FIRST)
DEEP = ([99.9], [1e9], [100.1], [1e9])                       # 10 bps a side at any size


def book(mid: float, usd: float = 1e9, half: float = 0.001) -> tuple:
    return [mid * (1 - half)], [usd / mid], [mid * (1 + half)], [usd / mid]


def test_numbers_are_the_preregistered():
    assert x.SIZES == (250, 500, 1000, 2000, 3500, 5000, 10_000) and (x.FIRST, x.LAST) == (date(2026, 11, 24), date(2026, 12, 29))
    assert (x.FEES, x.MAX_TRIP, x.RISE, x.MIN_STRESSED, x.MIN_DAYS, x.LET) == (18.0, 40.0, 0.10, 30, 7, 0.01)
    assert (x.HOURS, x.STAND_IN, x.REAL, x.WEEK) == ((30 * M, 210 * M), 2000.0, 1250.0, (1, 8))
    rows = [d for d in trial_audit.DECLARED if d[0] == x.NAME]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])


def test_walk_both_sides_over_several_levels():
    # mid 100, 250 USD is 2.5 coins: 1 at 99, 1 at 98, 0.5 at 96 = 245
    assert x.walk([99.0, 98.0, 96.0], [1.0, 1.0, 5.0], 250, 100.0) == pytest.approx((1 - 245 / 250) * 1e4)
    assert x.walk([101.0, 102.0, 104.0], [1.0, 1.0, 5.0], 250, 100.0) == pytest.approx((255 / 250 - 1) * 1e4)
    assert x.walk([101.0], [2.5], 250, 100.0) == pytest.approx(100)                   # exactly the level


def test_a_book_that_does_not_hold_the_size_is_not_filled_never_cheap():
    assert x.walk([99.0, 98.0], [1.0, 1.0], 201, 100.0) == math.inf
    sell, buy = x.sides(([99.0], [6.0], [101.0], [20.0]))
    assert sell == pytest.approx([100, 100] + [math.inf] * 5) and buy == pytest.approx([100] * 4 + [math.inf] * 3)
    v = np.array([[1.0, 2.0], [3.0, math.inf]])
    assert x.mean(v) == [2.0, math.inf] and x.mean(v, 0.5) == [2.0, 2.0] and x.mean(np.empty((0, 2))) == [math.inf] * 2


def test_broken_books_have_no_mid():
    assert x.middle([99.0], [101.0]) == 100
    assert all(x.middle(b, a) is None for b, a in (([], [1.0]), ([1.0], []), (None, None), ([1.0], [1.0]), ([2.0], [1.0])))


def test_the_sets():
    assert [x.in_hours(T0 + m * M) for m in (25, 30, 210, 215)] == [False, True, True, False]
    mids = {T0: 100.0, T0 + D: 110.0, T0 + 2 * D: 120.9, T0 + 5 * D: 500.0}
    assert x.stressed(mids, T0 + D) and not x.stressed(mids, T0 + 2 * D)              # exactly 10 %, and just under
    assert not x.stressed(mids, T0 + 5 * D)                                           # no book a day before


def test_a_pair_sells_the_coin_and_buys_btc_and_the_other_way_out():
    at = T0 + D + 60 * M
    btc = {at: ([1.0] * 7, [2.0] * 7)}                                                # sold at 1, bought at 2
    coin = {at - D: book(100.0), at: ([119.4], [1e9], [120.6], [1e9]), at + 5 * M: book(120.0), at + 10 * M: ([], [], [1.0], [1.0])}
    m = x.measured(coin, btc)
    assert m["hours"]["in"].tolist() == [pytest.approx([52.0] * 7)] and m["stressed"]["out"].tolist() == [pytest.approx([51.0] * 7)]
    assert (m["books"], m["broken"], m["no_btc"]) == (4, 1, 2)                        # the day before is in hours too, without BTC


def test_an_unread_listings_week_is_in_no_set():
    rows = [{"market": "KRW-AAA", "day": "2026-12-07", "status": "event"}, {"market": "KRW-BBB", "day": "2026-11-10", "status": "event"},
            {"market": "KRW-CCC", "day": "2026-12-07", "status": "out"}, {"market": "KRW-PEP", "day": "2026-12-24", "status": "waits"}]
    w = x.listing_weeks(rows, {"AAA", "BBB", "CCC", "kPEP"})
    assert set(w) == {"AAA", "kPEP"} and w["AAA"]["days"] == (x.U.pit.us_of(date(2026, 12, 8)), x.U.pit.us_of(date(2026, 12, 16)))
    lo, hi = w["AAA"]["days"]
    slots = [lo - D + 60 * M, lo + 60 * M, hi - D + 60 * M, hi + 60 * M]
    coin = {t: book(100.0 * 1.2 ** i) for i, t in enumerate(slots)}
    m = x.measured(coin, {t: ([0.0] * 7, [0.0] * 7) for t in slots}, w["AAA"]["days"])
    assert m["hours"]["slot"].tolist() == [slots[0], slots[3]] and m["week"]["slot"].tolist() == slots[1:3]
    assert m["stressed"]["slot"].tolist() == [slots[3]]                               # the first day after it
    out = x.listing(m, w["AAA"])
    assert out["in"]["books"] == out["out"]["books"] == 1 and out["in"]["cost"] == pytest.approx([10.0] * 7)
    assert set(out) == {"market", "day", "in", "out"} and set(out["in"]) == {"books", "cost", "unfilled"}


def made(into, out, stressed=30, hours=7, calm=None):
    row = lambda v, n: np.array([v] * n, dtype=float)                                                        # noqa: E731
    at = np.array([T0 + i * D + 60 * M for i in range(hours)])
    return {"books": 1, "broken": 0, "no_btc": 0, "hours": {"slot": at, "in": row(into, hours), "out": row(calm or into, hours)},
            "stressed": {"slot": np.array([T0 + i * 5 * M for i in range(stressed)]), "in": row(out, stressed), "out": row(out, stressed)}}


def test_the_limit_of_a_coin():
    o = x.coin_of(made([1, 2, 4, 6, 9, 12, 15], [2, 4, 6, 16, 14, 30, 40], calm=[1] * 7))
    assert o["trip"][:5] == pytest.approx([21, 24, 28, 40, 41])
    assert o["limit"] == 2000 and o["ends_by"] == "cost" and o["limit_calm"] == 10_000          # exactly 40 passes
    m = made([1] * 7, [1] * 7, stressed=200)
    m["stressed"]["out"][0, 3:] = math.inf
    o = x.coin_of(m)
    assert o["limit"] == 1000 and o["ends_by"] == "book" and o["limit_let"] == 10_000 and o["unfilled"]["out"] == [0, 0, 0, 1, 1, 1, 1]
    assert x.coin_of(made([30] * 7, [1] * 7))["limit"] == 0 and x.coin_of(made([1] * 7, [1] * 7))["ends_by"] is None
    assert x.coin_of(made([1] * 7, [1] * 7, stressed=29))["limit"] is None and x.coin_of(made([1] * 7, [1] * 7, hours=6))["limit"] is None


def test_the_studys_limit_over_the_events():
    ev = [{"coins": ["A", "B"]}] * 9 + [{"coins": ["C", "D"]}]
    lim = {"A": 5000.0, "B": 10_000.0, "C": 500.0, "D": None}
    assert x.study_limit(ev, lim, 992.0) == 500                                       # D is left out, C carries the event
    assert x.study_limit(ev, lim | {"C": None}, 992.0) == 992                         # no coin with a limit: the old one
    assert x.study_limit(ev, lim, 992.0, fill=True) == 992                            # C half an event, D's 992 the other half
    assert x.by_event(ev, lim, 992.0) == pytest.approx(np.quantile([7500.0] * 9 + [500.0], 0.1))
    assert [x.reading(v) for v in (0, 1249, 1250, 1999, 2000)] == ["the limit is real"] * 2 + ["in between"] * 2 + ["the limit was the stand-in"]


def test_where_the_percentile_falls():
    ev = [{"market": "K1", "coins": ["A", "B"]}, {"market": "K2", "coins": ["B", "C", "D"]}]
    got = x.shares(ev, {"A": 0.0, "B": 2000.0, "C": 0.0, "D": None})
    assert got == [[0.0, pytest.approx(0.5), ["A", "C"], ["K1", "K2"]], [2000.0, pytest.approx(0.5), ["B"], ["K1", "K2"]]]


def stored(name: str) -> dict:
    return json.loads((x.RESULTS / f"{name}.json").read_text(encoding="utf-8"))


def test_the_accounts_change_in_the_fades_limit_only():
    one, three = stored(eb.NAME), stored(tb.NAME)
    rows = x.accounts(one, three, 2 * one["limit"]["fade"])
    assert len(rows) == 4 + 2 * (2 + 2 * 2)
    for r in rows:
        assert r["new"]["fade_eur"] == pytest.approx(2 * r["old"]["fade_eur"]) and r["new"]["first_eur"] >= r["old"]["first_eur"]
        assert r["new"]["mean"] == pytest.approx(r["new"]["first_eur"] * r["net_year"] / 12)
    pair = x._row({"accounts": rows}, eb.NAME, "bids+fade", 2, None)
    assert pair["old"]["fade_eur"] == one["cells"][1]["pair"]["needs"]["room_eur"]["fade"] and pair["old"]["first"] == pair["new"]["first"] == "bids"
    all3 = x._row({"accounts": rows}, tb.NAME, "bids+fade+m4", 2, "halved")
    assert all3["old"]["first_eur"] == pytest.approx(3143, abs=1)


def test_the_needs_of_the_three_books_come_back_from_the_stored_weeks():
    three = stored(tb.NAME)
    for c in three["cells"]:
        split = next(s for s in three["split"] if s["leverage"] == c["leverage"])
        for s, v in c["cells"].items():
            got = x.needs_three(v, s.split("+"), split, three["limit"], three["eurusd"])
            assert x.xd.apart(x.xd.plain(got), v["needs"]) <= x.xd.SAME


def test_the_second_program_walks_to_the_same_cost():
    rng = np.random.default_rng(1)
    for _ in range(200):
        mid = float(10 ** rng.uniform(-3, 4))
        gap = np.cumsum(rng.uniform(1e-5, 1e-3, 20))
        sz = [rng.uniform(1, 1500, 20) / mid for _ in range(2)]
        b = ((mid * (1 - gap)).tolist(), sz[0].tolist(), (mid * (1 + gap)).tolist(), sz[1].tolist())
        for mine, other in zip(x.sides(b), second.costs(*b)):
            assert [math.isinf(v) for v in mine] == [math.isinf(v) for v in other]
            assert [v for v in mine if v < math.inf] == pytest.approx([v for v in other if v < math.inf], abs=1e-9)


def test_the_result_opens_with_what_it_is_not():
    o = x._back(stored(x.NAME))
    text = x.markdown(o)
    first = text.split("\n")[2]
    assert "No listing week is recorded yet" in first and "`upbit_quotes`" in first and "no real money and no larger order" in first
    assert text == (x.RESULTS / f"{x.NAME}.md").read_text(encoding="utf-8")
    lims = {c: v["limit"] for c, v in o["coins"].items()}
    assert x.study_limit(stored(eb.NAME)["depth"]["events"], lims, o["old"]) == o["new"] and x.reading(o["new"]) == o["reading"]
    assert sum(w for _, w, *_ in o["shares"]) == pytest.approx(1)


def test_an_order_not_filled_is_null_in_the_file_and_infinite_after():
    o = {"coins": {"A": {"in": [1.0, math.inf], "out": [1.0, 2.0], "calm_out": [1.0, 2.0], "trip": [1.0, math.inf]}}, "past": {},
         "listings": [{"in": {"cost": [math.inf]}, "out": {"cost": [3.0]}}]}
    text = json.dumps(x._plain(o), allow_nan=False)
    assert "null" in text and x._back(json.loads(text)) == o
