"""treasury_month_end (results/treasury_month_end_prereg.md) on made-up closes: the calendar, fill, exit and costs by hand, the
storm, each registered condition, a leaking version that turns the check red, nothing read from 2026-07 on, and the second
program on the same files. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_treasury_month_end.py
"""

from __future__ import annotations

import copy
from datetime import date

import numpy as np
import pytest

from lab import leak
from lab.experiments import month_end_rebalance as mer
from lab.experiments import treasury_month_end as x
from lab.experiments import treasury_month_end_check as second
from lab.ops import trial_audit

SHUT = {date(2004, 6, 11), date(2007, 1, 2), date(2012, 10, 29), date(2012, 10, 30), date(2018, 12, 5), date(2025, 1, 9)}


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    """The three files as the exchange was open, random closes; from 2026-07 on the price is a word: reading one raises."""
    r = tmp_path_factory.mktemp("data")
    (r / "etf" / "daily").mkdir(parents=True)
    days = [d for d in mer.sessions(date(2002, 7, 30), date(2026, 7, 20)) if d not in SHUT]
    rng = np.random.default_rng(5)
    for sym, sd in (("SPY", 0.012), ("IEF", 0.004), ("TLT", 0.009)):
        c = 50 * np.exp(np.cumsum(rng.normal(0.0002, sd, len(days))))
        (r / "etf" / "daily" / f"{sym}.csv").write_text("Date,Close\n" + "\n".join(
            f"{d},{float(v)!r}" if str(d) < mer.END else f"{d},lockbox" for d, v in zip(days, c)), encoding="utf-8")
    return r


@pytest.fixture(scope="module")
def P(root):
    return x.panel(root)


def test_declared_with_its_one_trial():
    rows = [d for d in trial_audit.DECLARED if d[0] == x.NAME]
    assert len(rows) == 1 and rows[0][2] == 1 and trial_audit.quote_ok(rows[0][3], rows[0][4])
    assert [t["id"] for t in x.TRIALS] == ["hand:treasury_month_end:rule"]


def test_months_and_calendar():
    m = [f"{y}-{k:02d}" for y, k in x.months()]
    assert len(m) == 287 and m[0] == "2002-08" and m[-1] == "2026-06" and sum(k < x.LATER for k in m) == 203
    assert x.plan((2018, 3)) == {"fill": date(2018, 3, 26), "exit": date(2018, 3, 29)}       # Good Friday was the 30th
    assert x.plan((2023, 11)) == {"fill": date(2023, 11, 27), "exit": date(2023, 11, 30)}
    assert x.plan((2012, 10)) == {"fill": date(2012, 10, 26), "exit": date(2012, 10, 31)}    # the storm was not in the calendar
    a = x.around((2023, 11))
    assert list(a) == [*range(-8, 0), 1, 2, 3]
    assert (a[-8], a[-4], a[-1], a[1], a[3]) == (date(2023, 11, 20), date(2023, 11, 27), date(2023, 11, 30), date(2023, 12, 1), date(2023, 12, 5))


def flat(first=date(2023, 9, 29), last=date(2023, 12, 8)):
    d = np.array(mer.sessions(first, last), dtype="datetime64[D]")
    return {"days": d, "TLT": np.full(len(d), 100.0), "IEF": np.full(len(d), 50.0), "SPY": np.full(len(d), 400.0)}


def test_fill_exit_and_costs_by_hand():
    P, i = flat(), lambda Q, d: int(np.flatnonzero(Q["days"] == np.datetime64(d))[0])
    P["TLT"][i(P, "2023-11-27"):] = 110.0                                          # up at the fill's own close: not earned
    P["TLT"][i(P, "2023-11-28"):] = 111.1                                          # 1 % on the first held session
    P["TLT"][i(P, "2023-11-30"):] = 112.2                                          # and 1 % of the fill on the last
    P["TLT"][i(P, "2023-12-01"):] = 121.0                                          # after the sale: not earned
    P["IEF"][i(P, "2023-11-29"):] = 50.25
    r = x.trades(P, ms=[(2023, 11)])
    assert (r[0]["fill"], r[0]["exit"], r[0]["held"]) == ("2023-11-27", "2023-11-30", 3)
    assert r[0]["tlt"] == pytest.approx(200) and r[0]["ief"] == pytest.approx(50)
    assert x.net(r)[0] == pytest.approx(190) and x.net(r, 10)[0] == pytest.approx(180) and x.net(r, sym="ief")[0] == pytest.approx(40)
    d = x.daily(P, r)
    assert d * 1e4 == pytest.approx([0] * (i(P, "2023-11-28") - i(P, "2023-11-01")) + [95, 0, 95] + [0] * 6)
    assert [str(k) for k in P["days"][x.held(P, r)]] == ["2023-11-28", "2023-11-29", "2023-11-30"]


def test_the_storm_and_the_sessions_around(P):
    rows = x.trades(P)
    m = {r["month"]: r for r in rows}
    assert (m["2012-10"]["fill"], m["2012-10"]["exit"], m["2012-10"]["held"]) == ("2012-10-26", "2012-10-31", 1)
    assert {r["held"] for r in rows if r["month"] != "2012-10"} == {3} and x.held(P, rows).sum() == 286 * 3 + 1
    s = x.by_session(P)
    assert list(s) == ["-8", "-7", "-6", "-5", "-4", "-3", "-2", "-1", "+1", "+2", "+3"]
    # shut: the storm's two days, 2007-01-02 as a first session, 2018-12-05 as a third; July 2026 lies in the lockbox
    assert [v["n"] for v in s.values()] == [287, 287, 287, 287, 287, 286, 286, 287, 285, 286, 285]
    d = x.daily(P, rows)
    assert len(d) == (P["days"] >= np.datetime64("2002-08-01")).sum() and d.sum() * 1e4 == pytest.approx(x.net(rows).sum())


def test_nothing_from_the_lockbox_is_read(root, P):
    assert str(P["days"][0]) == "2002-07-30" and str(P["days"][-1]) == "2026-06-30"
    assert "lockbox" in (root / "etf" / "daily" / "TLT.csv").read_text(encoding="utf-8")
    rows = x.trades(P)
    assert len(rows) == 287 and len(x.comes_back(P, rows)) == 286


def test_different_sessions_stop_the_run(root, tmp_path):
    (tmp_path / "etf" / "daily").mkdir(parents=True)
    for sym in ("SPY", "IEF", "TLT"):
        t = (root / "etf" / "daily" / f"{sym}.csv").read_text(encoding="utf-8").split("\n")
        (tmp_path / "etf" / "daily" / f"{sym}.csv").write_text("\n".join(t if sym != "TLT" else t[:900] + t[901:]), encoding="utf-8")
    with pytest.raises(ValueError, match="same sessions"):
        x.panel(tmp_path)


def test_leak_check_green_and_red(P):
    r = x.leak_check(P)
    assert r["ok"] and r["cuts"] > 80 and r["runs"] == 4 * r["cuts"]

    def from_the_datas_end(Q):                                                     # the fourth last day of what the file has
        mon, out = Q["days"].astype("datetime64[M]"), np.zeros(len(Q["days"]))
        for m in np.unique(mon):
            out[np.flatnonzero(mon == m)[-x.FILL:][0]] = 1
        return out
    assert not leak.check(from_the_datas_end, P, cuts=[k + 1 for k in np.flatnonzero(x.orders(P)["buy"])[5::10].tolist()])["ok"]


def test_welch_against_scipy_by_hand(P):
    rows = x.trades(P)
    w = x.welch(P, rows)
    assert w["held"]["n"] == 859 and w["held"]["n"] + w["other"]["n"] == len(x.daily(P, rows))
    se = (w["held"]["sd"] ** 2 / w["held"]["n"] + w["other"]["sd"] ** 2 / w["other"]["n"]) ** 0.5
    assert w["t"] == pytest.approx((w["held"]["mean"] - w["other"]["mean"]) / se)


def test_each_condition_fails_alone():
    mon = [f"{y}-{m:02d}" for y, m in x.months()]
    n, late = len(mon), np.array(mon) >= x.LATER
    wave = np.where(np.arange(n) % 2, 20.0, -20.0)

    def held(v, ief=1.0, w=3.0):
        j = x.judge(mon, np.asarray(v, float), np.full(n, ief), w)
        assert (j["verdict"] == "PASS") == all(r["pass"] for r in j["rules"])
        return [r["pass"] for r in j["rules"]]
    assert held(30 + wave) == [True] * 5
    assert held(14 + wave) == [False, True, True, True, True]
    assert held(30 + wave, w=2.5) == [True, False, True, True, True]
    assert held(np.where(late, 14, 30)) == [True, True, False, True, True]         # less than half of the block before
    assert held(np.where(late, 15, 30))[2]
    assert held(np.where(late, -1, 60)) == [True, True, False, True, True]
    assert not held(np.where(late, -1, -60))[2]                                    # better than a loss is not enough
    one = np.full(n, -1.0)
    one[[5, 280, 285]] = 4000
    assert held(one) == [True, True, True, False, True]
    assert held(30 + wave, ief=-1) == [True, True, True, True, False]


def test_run_report_and_second_program(root, tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "trials.jsonl"))
    o = x.run(root)
    assert "hand:treasury_month_end:rule" in (tmp_path / "trials.jsonl").read_text(encoding="utf-8")
    md, b = x.markdown(o), o["beside"]
    assert o["reading"]["verdict"] in md and "| 2026 | 6 |" in md and "| -8 | 287 |" in md and "EUR a year" in md and chr(8212) not in md
    assert o["eur_a_year"] == pytest.approx(o["reading"]["all"]["mean"] * 1.2)
    assert b["quarter"]["n"] == 96 and b["quarter"]["n"] + b["other"]["n"] == 287 == b["funds_buy"]["n"] + b["funds_sell"]["n"]
    assert b["down"]["n"] + b["up"]["n"] == sum(r["fill"] >= "2003-07-30" for r in o["rows"])
    c = second.check(root, o)
    assert c["same"] and c["months"] == 287 and c["held"] == 859, c["bad"]
    for field, off in (("net", 0.01), ("ief", 0.01)):
        w = copy.deepcopy(o)
        w["rows"][7][field] += off
        assert second.check(root, w)["bad"] == ["2003-03"]
    w = copy.deepcopy(o)
    w["welch"]["t"] += 0.01
    assert second.check(root, w)["bad"] == ["the Welch t"]


def test_a_leak_stops_the_run_before_the_trial(root, tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "trials.jsonl"))
    monkeypatch.setattr(x, "leak_check", lambda P: {"ok": False, "text": "leak"})
    with pytest.raises(SystemExit):
        x.run(root)
    assert not (tmp_path / "trials.jsonl").exists()
