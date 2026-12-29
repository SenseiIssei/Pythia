"""month_end_rebalance (results/month_end_rebalance_prereg.md) on made-up closes: the calendar, the days, side, fill, costs and
placebo, each registered condition, a leaking version that turns the check red, nothing read from 2026-07 on, and the second
program on the same files. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_month_end_rebalance.py
"""

from __future__ import annotations

import copy
from datetime import date

import numpy as np
import pytest

from lab import leak
from lab.experiments import month_end_rebalance as x
from lab.experiments import month_end_rebalance_check as second
from lab.ops import trial_audit

SHUT = {date(2004, 6, 11), date(2007, 1, 2), date(2012, 10, 29), date(2012, 10, 30), date(2018, 12, 5), date(2025, 1, 9)}


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    """Both files as the exchange was open, random closes; from 2026-07 on the price is a word: reading one raises."""
    r = tmp_path_factory.mktemp("data")
    (r / "etf" / "daily").mkdir(parents=True)
    days = [d for d in x.sessions(date(2002, 7, 30), date(2026, 7, 20)) if d not in SHUT]
    rng = np.random.default_rng(3)
    for sym, sd, first in (("SPY", 0.012, "2000-01-03,90.0\n"), ("IEF", 0.004, "")):
        c = 50 * np.exp(np.cumsum(rng.normal(0.0002, sd, len(days))))
        (r / "etf" / "daily" / f"{sym}.csv").write_text("Date,Close\n" + first + "\n".join(
            f"{d},{float(v)!r}" if str(d) < x.END else f"{d},lockbox" for d, v in zip(days, c)), encoding="utf-8")
    return r


@pytest.fixture(scope="module")
def P(root):
    return x.panel(root)


def test_declared_with_its_one_trial():
    rows = [d for d in trial_audit.DECLARED if d[0] == x.NAME]
    assert len(rows) == 1 and rows[0][2] == 1 and trial_audit.quote_ok(rows[0][3], rows[0][4])
    assert [t["id"] for t in x.TRIALS] == ["hand:month_end_rebalance:rule"]


def test_months_and_calendar():
    m = x.months()
    assert len(m) == 286 and m[0] == (2002, 9) and m[-1] == (2026, 6) and m[142:144] == [(2014, 7), (2014, 8)]
    assert x.plan((2018, 3))["exit"] == date(2018, 3, 29)                          # Good Friday was the 30th
    assert x.planned(date(2021, 6, 18)) and not x.planned(date(2022, 6, 20))       # Juneteenth from 2022
    p = x.plan((2012, 10))                                                         # the storm was not in the calendar
    assert (p["base"], p["signal"], p["fill"], p["exit"]) == (date(2012, 9, 28), date(2012, 10, 24), date(2012, 10, 25), date(2012, 10, 31))
    p = x.plan((2023, 11))                                                         # Thanksgiving between signal and fill
    assert (p["signal"], p["fill"], p["exit"]) == (date(2023, 11, 22), date(2023, 11, 24), date(2023, 11, 30))
    p = x.plan((2026, 2), mid=True)                                                # the 15th was a Sunday
    assert (p["base"], p["signal"], p["fill"], p["exit"]) == (date(2026, 1, 15), date(2026, 2, 6), date(2026, 2, 9), date(2026, 2, 13))


def flat(first=date(2023, 9, 29), last=date(2023, 12, 8)):
    d = np.array(x.sessions(first, last), dtype="datetime64[D]")
    return {"days": d, "SPY": np.full(len(d), 100.0), "IEF": np.full(len(d), 50.0)}


def test_side_fill_and_costs_by_hand():
    P, i = flat(), lambda Q, d: int(np.flatnonzero(Q["days"] == np.datetime64(d))[0])
    P["SPY"][i(P, "2023-11-10"):] = 102.0                                          # stocks 200 bps ahead in November
    P["SPY"][i(P, "2023-11-24"):] = 104.0                                          # up at the fill's own close: not earned
    P["SPY"][i(P, "2023-11-28"):] = 102.96                                         # 1 % down while short
    P["IEF"][i(P, "2023-11-30"):] = 50.5                                           # 1 % up while long, at the exit's close
    P["SPY"][i(P, "2023-12-01"):] = 105.0192                                       # and 2 % up again after it
    r = x.trades(P, ms=[(2023, 11)])[0]
    assert (r["signal"], r["fill"], r["exit"], r["held"], r["side"]) == ("2023-11-22", "2023-11-24", "2023-11-30", 4, 1.0)
    assert r["gap"] == pytest.approx(200) and r["gross"] == pytest.approx(200) and r["borrow"] == pytest.approx(50 * 6 / 365)
    assert x.net([r])[0] == pytest.approx(200 - 20 - 50 * 6 / 365) and x.net([r], 10)[0] == pytest.approx(160 - 50 * 6 / 365)
    d = x.daily(P, [r])
    assert d.sum() * 1e4 == pytest.approx(x.net([r])[0]) and np.count_nonzero(d) == 4
    assert x.comes_back(P, [r]) == pytest.approx([-200])
    P["SPY"][i(P, "2023-11-10"):i(P, "2023-11-24")] = 98.0                         # bonds ahead: the other way round
    r = x.trades(P, ms=[(2023, 11)])[0]
    assert r["side"] == -1.0 and r["gross"] == pytest.approx(-200) and r["borrow"] > 0


def test_no_gap_no_trade():
    r = x.trades(flat(), ms=[(2023, 11)])
    assert r[0]["side"] == 0 and x.net(r)[0] == 0 and not x.daily(flat(), r).any()


def test_a_closed_day_takes_the_next_close(P):
    r = {k["month"]: k for k in x.trades(P, mid=True)}
    assert (r["2025-01"]["signal"], r["2025-01"]["fill"], r["2025-01"]["held"]) == ("2025-01-08", "2025-01-10", 3)
    assert r["2004-06"]["held"] == 3
    m = {k["month"]: k for k in x.trades(P)}
    assert m["2012-10"]["fill"] == "2012-10-25" and m["2012-10"]["held"] == 2
    assert {k["held"] for n, k in m.items() if n != "2012-10"} == {4}


def test_nothing_from_the_lockbox_is_read(root, P):
    assert str(P["days"][0]) == "2002-07-30" and str(P["days"][-1]) == "2026-06-30"
    assert "lockbox" in (root / "etf" / "daily" / "SPY.csv").read_text(encoding="utf-8")
    rows = x.trades(P)
    assert len(rows) == 286 and len(x.comes_back(P, rows)) == 285                  # June's first sessions of July are not there


def test_different_sessions_stop_the_run(root, tmp_path):
    (tmp_path / "etf" / "daily").mkdir(parents=True)
    for sym in ("SPY", "IEF"):
        t = (root / "etf" / "daily" / f"{sym}.csv").read_text(encoding="utf-8").split("\n")
        (tmp_path / "etf" / "daily" / f"{sym}.csv").write_text("\n".join(t if sym == "SPY" else t[:900] + t[901:]), encoding="utf-8")
    with pytest.raises(ValueError, match="same sessions"):
        x.panel(tmp_path)


def test_leak_check_green_and_red(P):
    r = x.leak_check(P)
    assert r["ok"] and r["cuts"] > 80 and r["runs"] == 4 * r["cuts"]

    def from_the_datas_end(Q):                                                     # the sixth last day of what the file has
        mon, out = Q["days"].astype("datetime64[M]"), np.zeros(len(Q["days"]))
        for m in np.unique(mon):
            out[np.flatnonzero(mon == m)[-x.SIGNAL:][0]] = 1
        return out

    def late(Q):                                                                   # decides with the fill's close
        s = x.signal(Q)["side"]
        i = np.flatnonzero(s)
        i = i[i + 1 < len(s)]
        s[i] = np.sign(Q["SPY"][i + 1] - Q["SPY"][i])
        return s
    t = np.flatnonzero(x.signal(P)["side"])[5::10].tolist()
    assert not leak.check(from_the_datas_end, P, cuts=[k + 1 for k in t])["ok"]
    assert not leak.check(late, P, cuts=t)["ok"]


def test_each_condition_fails_alone():
    mon = [f"{y}-{m:02d}" for y, m in x.months()]
    n = len(mon)
    wave, zero = np.where(np.arange(n) % 2, 20.0, -20.0), np.zeros(n)

    def held(v, p=zero):
        j = x.judge(mon, np.asarray(v, float), np.asarray(p, float))
        assert (j["verdict"] == "PASS") == all(r["pass"] for r in j["rules"])
        return [r["pass"] for r in j["rules"]]
    assert held(30 + wave) == [True] * 5
    assert held(14 + wave) == [False, True, True, True, True]
    assert held(30 + 10 * wave)[:4] == [True, False, True, True]
    assert held(np.where(np.arange(n) < n // 2, 90, -5) + wave) == [True, True, False, True, True]
    assert held(np.where(np.array(mon) >= "2016-01", -5, 90) + wave) == [True, True, False, True, True]
    one = np.full(n, -1.0)
    one[[5, 50, 280]] = 4000
    assert held(one)[0] and not held(one)[3]
    assert held(30 + wave, 29 + wave[::-1]) == [True, True, True, True, False]


def test_run_report_and_second_program(root, tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "trials.jsonl"))
    o = x.run(root)
    assert "hand:month_end_rebalance:rule" in (tmp_path / "trials.jsonl").read_text(encoding="utf-8")
    md = x.markdown(o)
    assert o["reading"]["verdict"] in md and "| 2026 | 6 |" in md and chr(8212) not in md
    b = o["beside"]
    assert b["short_spy"]["n"] + b["long_spy"]["n"] == 286 == b["quarter"]["n"] + b["other"]["n"] and b["quarter"]["n"] == 96
    assert b["legs"]["SPY"]["net"]["mean"] + b["legs"]["IEF"]["net"]["mean"] == pytest.approx(o["reading"]["all"]["mean"])
    c = second.check(root, o)
    assert c["same"] and c["months"] == 286, c["bad"]
    for key, field, off in (("rows", "net", 0.01), ("placebo", "gap", 0.01), ("rows", "side", 2)):
        w = copy.deepcopy(o)
        w[key][7][field] += off
        assert second.check(root, w)["bad"] == [f"{key} 2003-04"]


def test_a_leak_stops_the_run_before_the_trial(root, tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "trials.jsonl"))
    monkeypatch.setattr(x, "leak_check", lambda P: {"ok": False, "text": "leak"})
    with pytest.raises(SystemExit):
        x.run(root)
    assert not (tmp_path / "trials.jsonl").exists()
