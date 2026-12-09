"""dividend_month (results/dividend_month_prereg.md) on a fake panel: which months a payer is predicted for, nothing
read after the decision, the book's fills and costs, the tax, the judging. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_dividend_month.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import dividend_month as d
from lab.experiments.equities_ranking import Panel


def panel(end="2000-01-01", N=6, seed=0, start="1998-01-01"):
    dates = np.arange(np.datetime64(start), np.datetime64(end))
    dates = dates[np.is_busday(dates)]
    T = len(dates)
    rng = np.random.default_rng(seed)
    close = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, (T, N)), axis=0)
    return Panel(dates=dates, names=[f"N{i}" for i in range(N)], close=close, dv=np.ones((T, N)),
                 member=np.ones((T, N), bool), alive=np.ones((T, N), bool), spy=close.mean(axis=1))


def ex_in(P, months: dict[int, set], day=10):
    """Name j has an ex-day on the day-th session of every calendar month in months[j]."""
    ex = np.zeros((P.T, P.N), bool)
    mon = P.dates.astype("datetime64[M]")
    for m in np.unique(mon):
        s = np.nonzero(mon == m)[0]
        for j, cal in months.items():
            if int(str(m)[5:7]) in cal and len(s) > day:
                ex[s[day], j] = True
    return ex


def end_of(P, month):
    return int(np.nonzero(P.dates.astype("datetime64[M]") == np.datetime64(month))[0][-1])


def test_predicted_months():
    P = panel()
    ex = ex_in(P, {0: {3, 6, 9, 12}, 1: {1, 4, 7, 10}, 2: {6, 12}, 3: {6}, 4: set(range(1, 13))})
    pay, pre = d.groups(P, ex, end_of(P, "1999-05"))                      # held: June 1999
    assert pay.tolist() == [True, True, True, True, False, False]          # monthly payers and non-payers are out
    assert pre.tolist() == [True, False, True, True, False, False]
    assert d.groups(P, ex, end_of(P, "1999-06"))[1].tolist() == [False, True, False, False, False, False]
    assert d.groups(P, ex, end_of(P, "1999-08"))[1].tolist() == [True, False, False, False, False, False]
    assert not d.groups(P, ex, 200)[0].any()                              # too little history


def test_nothing_after_the_decision_is_read():
    P = panel()
    ex = ex_in(P, {0: {3, 6, 9, 12}, 1: {1, 4, 7, 10}})
    t = end_of(P, "1999-05")
    want = [x.copy() for x in d.groups(P, ex, t)]
    ex[t:] = True
    P.member[t:] = False
    P.alive[t:] = False
    assert all((a == b).all() for a, b in zip(want, d.groups(P, ex, t)))


def test_book_fills_and_costs():
    P = panel(N=2)
    P.close[:] = np.array([[1.0, 1.0]]) * 1.0
    P.close[6:, 0] = 1.2                                                   # inside the first hold
    a, b = np.array([True, True]), np.array([False, True])
    f = np.array([5, 10, 15])
    r0 = d.run(P, [a, b], f, 0.0)
    assert r0["m"] == pytest.approx([0.1, 0.0]) and len(r0["r"]) == 10 and r0["r"][0] == pytest.approx(0.1)
    r = d.run(P, [a, b], f, 0.001)
    assert r["turn"][0] == pytest.approx(1.0)
    assert r["turn"][1] == pytest.approx(2 * 1.2 / 2.2)                    # all of the drifted first name moves over
    assert r["m"][0] == pytest.approx(1.1 * 0.999 - 1)
    assert np.prod(1 + r["r"]) == pytest.approx(np.prod(1 + r["m"]))
    assert (d.run(P, [~a], f[:2], 0.001)["r"] == 0).all()                  # nothing to hold: cash


def test_month_ends_leave_out_the_open_month():
    P = panel(end="1998-03-12")
    assert [str(P.dates[i]) for i in d.month_ends(P.dates)] == ["1998-01-30", "1998-02-27"]


def test_tax():
    assert d.taxed_yearly(np.array([0.1])) == pytest.approx(1 + 0.1 * (1 - d.TAX))
    v = d.taxed_yearly(np.array([-0.1, 0.2]))                              # 0.9 -> gain 0.18, 0.10 of it offset
    assert v == pytest.approx(1.08 - d.TAX * 0.08)


def planted(bump, seed=1):
    P = panel(start="2009-01-01", end="2024-01-10", N=60, seed=seed)
    ex = ex_in(P, {j: {1 + j % 3, 4 + j % 3, 7 + j % 3, 10 + j % 3} for j in range(60)})
    cal = np.array([int(str(x)[5:7]) for x in P.dates])
    due = (cal[:, None] - 1) % 3 == np.arange(60)[None, :] % 3
    P.close *= np.cumprod(1 + bump * due, axis=0)
    return P, ex


def test_study_finds_a_planted_premium_and_not_a_missing_one():
    j = d.study(*planted(0.0004))
    assert j["rules"][0]["pass"] and j["rules"][1]["pass"]
    assert j["judged"]["hit"] == pytest.approx(1.0) and j["judged"]["names"] == pytest.approx(20)
    assert j["judged"]["from"] == "2013-01" and j["judged"]["to"] == "2023-12"
    assert j["judged"]["gross"]["mean"] > j["judged"]["net"]["mean"] > j["judged"]["stress"]["mean"]
    assert "Verdict" in d.markdown(j)
    assert not d.study(*planted(0.0))["pass"]


def test_ex_days_and_trials():
    import polars as pl
    from datetime import datetime
    P = panel(N=2)
    f = pl.DataFrame({"date": [datetime(1998, 1, 5), datetime(1998, 1, 6)], "ticker": ["N1", "ZZ"], "dividends": [0.2, 1.0]})
    ex = d.ex_days(f, P.dates, P.names)
    assert ex.sum() == 1 and ex[np.searchsorted(P.dates, np.datetime64("1998-01-05")), 1]
    assert [t["id"] for t in d.TRIALS] == ["hand:dividend_month:D"]
