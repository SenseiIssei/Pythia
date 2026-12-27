"""Young against old perps (results/perp_age_prereg.md) on made-up perps: ages at their edges, the hole and a real break, the greedy
choice, fewer than 5 pairs, the leak check and a planted leak, a leg that ends, funding's sign and hours, the equity, every bar,
the stop at the count, and the whole run from files against the second program.

Run from research/lab:  python -m pytest tests/test_perp_age.py
"""

from __future__ import annotations

import json
import math
import re
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import perp_age as A
from lab.experiments import perp_age_check as Q
from lab.ops import trial_audit

DAY = pit.DAY_US


def row(d: date) -> int:
    return (d - A.START).days


def world(n_old: int = 7, n_young: int = 9, seed: int = 0, T: int = 0) -> dict:
    """Old perps from the archive's first day and young ones from 2022-06-01 on, all alike in volatility and turnover."""
    g = np.random.default_rng(seed)
    T = T or row(date(2023, 4, 10))
    names = [f"O{i}USDT" for i in range(n_old)] + [f"Y{i}USDT" for i in range(n_young)]
    N = len(names)
    close = 10 * np.exp(np.cumsum(g.normal(0, 0.04, (T, N)), 0))
    open_ = np.vstack([close[:1], close[:-1]])
    qv = 5e7 * np.exp(g.normal(0, 0.1, (T, N))) * np.linspace(1, 1.5, N)
    for j in range(n_old, N):
        for a in (open_, close, qv):
            a[: row(date(2022, 6, 1)), j] = np.nan
    on = np.isfinite(close)
    return {"days": pit.us_of(A.START) + np.arange(T, dtype=np.int64) * DAY, "names": names, "open": open_, "close": close, "qv": qv,
            "f_in": np.where(on, 2e-4, 0.0), "f_end": np.where(on, 1e-4, 0.0), "n_f": np.where(on, 3.0, 0.0)}


def drop(P: dict, j: int, a: int, b: int) -> None:
    for x in ("open", "close", "qv"):
        P[x][a:b, j] = np.nan


# ---------------------------------------------------------------- ages

def test_first_bars_gap_hole_jump():
    P = world(4, 0, T=row(date(2022, 6, 1)))
    drop(P, 0, row(date(2022, 2, 26)), row(date(2022, 3, 1)))      # the store's hole
    drop(P, 1, row(date(2022, 3, 26)), row(date(2022, 3, 29)))     # the same length on other days: a break
    drop(P, 2, row(date(2022, 3, 26)), row(date(2022, 3, 28)))     # two days: none
    k = row(date(2022, 4, 5))
    P["open"][k:, 3] *= 11                                         # tenfold from the close before
    P["close"][k:, 3] *= 11
    f = A.first_bars(P["days"], P["open"], P["close"])
    assert list(f[-1]) == [0, row(date(2022, 3, 29)), 0, k]
    assert f[row(date(2022, 3, 27)), 1] == -1 and f[row(date(2022, 3, 25)), 1] == 0
    P["open"][k, 3] = P["close"][k - 1, 3]                         # a crash or rise inside the day is no break
    assert A.first_bars(P["days"], P["open"], P["close"])[-1, 3] == 0


def one(perp: str, age: int, turn: float = 1e7, vol: float = 0.05) -> dict:
    return {"j": 0, "perp": perp, "turn": turn, "vol": vol, "age": age}


@pytest.mark.parametrize("young, old, n", [(90, 1081, 1), (540, 1081, 1), (89, 1081, 0), (541, 1081, 0), (90, 1080, 0)])
def test_age_edges(young, old, n):
    assert len(A.match([one("Y", young), one("O", old)])) == n


def test_the_archives_start_is_no_age():
    P = world()
    M = A.choose(P, P["names"])
    at = {pit.day_of(int(P["days"][t])): m for t, m in M.items()}
    assert (date(2022, 12, 1) - A.START).days <= A.OLD < (date(2023, 1, 1) - A.START).days
    assert at[date(2022, 12, 1)]["old"] == 0 and at[date(2023, 1, 1)]["old"] == 7


# ---------------------------------------------------------------- the choice

def test_distance_limits():
    y = one("Y", 100)
    assert A.distance(y, one("O", 2000, vol=0.05 * 1.35)) == pytest.approx(1)
    assert A.distance(y, one("O", 2000, turn=3e7)) == pytest.approx(1)
    assert A.match([y, one("O", 2000, vol=0.05 * 1.349)]) and not A.match([y, one("O", 2000, vol=0.05 * 1.351)])
    assert not A.match([y, one("O", 2000, vol=0.05 * 1.3, turn=2e7)])


def test_greedy_most_liquid_first_each_old_once():
    rows = [one("Y1", 100, 3e7), one("Y2", 100, 2e7), one("Y3", 100, 1.9e7), one("OA", 2000, 2.1e7), one("OB", 2000, 4e7)]
    got = [(p["young"]["perp"], p["old"]["perp"]) for p in A.match(rows)]
    assert got == [("Y1", "OB"), ("Y2", "OA")]                     # Y3 finds none left
    many = [one(f"Y{i:02d}", 100) for i in range(15)] + [one(f"O{i:02d}", 2000) for i in range(15)]
    got = A.match(many)
    assert len(got) == A.MOST and [p["old"]["perp"] for p in got] == [f"O{i:02d}" for i in range(10)]      # ties by name


def test_eligible_needs_every_bar_funding_turnover_and_no_never():
    P = world()
    t = row(date(2023, 2, 1))
    f = lambda: {r["perp"] for r in A.eligible(P, A.first_bars(P["days"], P["open"], P["close"]), t, P["names"])}      # noqa: E731
    assert f() == set(P["names"])
    drop(P, 0, t - 28, t - 27)
    P["n_f"][t, 1] = 0
    P["qv"][t - 27: t + 1, 2] = 4.9e6
    P["names"][3] = "XAUUSDT"
    assert f() == set(P["names"]) - {P["names"][0], P["names"][1], P["names"][2], "XAUUSDT"}
    assert "XAUUSDT" in A.NEVER and "BTCUSDT" in A.NEVER


def test_leak_clean_and_planted():
    P = world(T=row(date(2023, 3, 20)))
    traded = [t for t, m in A.choose(P, P["names"]).items() if len(m["pairs"]) >= A.LEAST]
    assert len(traded) >= 2
    ok = A.leak(P, traded)
    assert ok["ok"] and ok["runs"] >= 4 * 5

    def early(D, names):                                           # sorts by the next day's close
        W = A.book(D, names)
        for t in A.decisions(D["days"]):
            if t + 1 < len(D["close"]):
                W[t] *= np.nan_to_num(D["close"][t + 1])
        return W
    assert not A.leak(P, traded, early)["ok"]


# ---------------------------------------------------------------- the trade

def test_exit_row():
    days = pit.us_of(A.START) + np.arange(2400, dtype=np.int64) * DAY
    for d, x in ((date(2023, 1, 1), date(2023, 2, 2)), (date(2024, 2, 1), date(2024, 3, 2)), (date(2023, 12, 1), date(2024, 1, 2)),
                 (date(2026, 5, 1), date(2026, 6, 2))):
        assert A.exit_row(days, row(d)) == row(x)


def flat(T: int = 40) -> dict:
    c = np.full((T, 2), 100.0)
    return {"days": pit.us_of(A.START) + np.arange(T, dtype=np.int64) * DAY, "names": ["Y", "O"], "open": c.copy(), "close": c, "qv": c * 1e6,
            "f_in": np.zeros((T, 2)), "f_end": np.zeros((T, 2)), "n_f": np.ones((T, 2))}


PAIR = {"young": {"j": 0}, "old": {"j": 1}}


def go(P: dict, e: int = 2, x: int = 10) -> dict | None:
    return A.trade(P, A.first_bars(P["days"], P["open"], P["close"]), PAIR, e, x)


def test_trade_price_and_sides():
    P = flat()
    P["close"][5:, 0], P["close"][7:, 1] = 80.0, 110.0
    r = go(P)
    assert r["short_px"] == pytest.approx(0.2) and r["long_px"] == pytest.approx(0.1) and r["gross"] == pytest.approx(0.3)
    assert list(np.round(r["path"], 9)) == [0, 0, 0, 0.2, 0.2, 0.3, 0.3, 0.3, 0.3] and not r["early"]


def test_trade_funding_sign_hours_and_price():
    P = flat()
    P["f_in"][:, 0], P["f_end"][:, 0] = 0.001, 0.002
    P["f_end"][2, 0] = P["f_in"][11, 0] = 9.0                      # settled at the entry's 00:00 and after the exit's: not held
    P["f_in"][3, 1] = 0.01
    r = go(P)
    assert r["short_fund"] == pytest.approx(8 * 0.003) and r["long_fund"] == pytest.approx(-0.01)
    P["close"][3:, 0] = 200.0                                      # inside day 3 on the close before, at its end on its own
    assert go(P)["short_fund"] == pytest.approx(0.001 + 0.002 * 2 + 7 * 0.003 * 2)
    P["n_f"][4, 1] = 0
    assert go(P)["unpaid"] == 1


def test_trade_leg_that_ends_closes_both():
    P = flat()
    P["close"][6:, 0], P["close"][7:, 1] = 50.0, 300.0
    drop(P, 0, 7, 40)                                              # the young perp's last bar is row 6
    r = go(P)
    assert r["early"] and r["exit"] == 6 and r["gross"] == pytest.approx(0.5) and r["long_px"] == 0
    assert len(r["path"]) == 9 and r["path"][-1] == pytest.approx(0.5)
    P = flat()
    P["close"][9:, 0] = 90.0
    drop(P, 0, 9, 11)                                              # no bar at the exit but one after: the price before holds
    r = go(P)
    assert not r["early"] and r["short_px"] == 0
    drop(P, 1, 2, 3)
    assert go(P) is None                                           # no bar on the entry day


# ---------------------------------------------------------------- the reading

def test_equity_and_fall():
    eq = A.equity([np.array([0.0, 0.1]), np.array([0.0, -0.2])], 0.01)
    assert eq == pytest.approx([1, 0.99, 1.09, 1.09 * 0.99, 1.09 * 0.79])
    assert A.fall(eq) == pytest.approx(0.21)


def series(mean: float = 0.03, n: int = 41, sd: float = 0.02, seed: int = 1):
    g = np.random.default_rng(seed)
    x = g.normal(0, 1, n)
    net = mean + sd * (x - x.mean()) / x.std(ddof=1)
    btc, lv = g.normal(0, 0.1, n), g.normal(0, 0.03, n)
    return net + A.COST, btc, lv, [np.array([0.0, r]) for r in net + A.COST]


def failed(v: dict) -> set[str]:
    return {r["rule"][1] for r in v["rules"] if not r["pass"]}


def test_bars():
    g, b, lv, p = series()
    v = A.judge(g, b, lv, p)
    assert v["pass"] and v["mean"] == pytest.approx(0.03) and v["t"] == pytest.approx(0.03 / (0.02 / math.sqrt(41)))
    assert v["stress"] == pytest.approx(0.026)
    assert failed(A.judge(*series(0.0099, sd=0.005))) == {"a"}
    assert "b" in failed(A.judge(*series(0.03, sd=0.08)))
    g2 = np.concatenate([np.full(20, 0.1), np.full(21, 0.003)]) + np.tile([1e-4, -1e-4], 21)[:41]
    assert failed(A.judge(g2, b, lv, p)) == {"c"}                  # the second half loses the costs
    assert A.judge(g2, b, lv, p)["halves"][0] == pytest.approx(0.096)
    assert "d" in failed(A.judge(np.full(41, 0.007) + b * 1e-3, b, lv, p))
    x = g
    lv2 = (x - A.COST) + 0.002 + lv * 0.01                                 # all of it is the low-volatility book
    assert failed(A.judge(x, b, lv2, p)) >= {"e"}
    assert failed(A.judge(g, b, lv, [np.array([0.0, -0.25, 0.0])])) == {"f"}
    g3 = np.full(41, 0.0035) + b * 1e-3
    g3[[1, 20, 40]] = 1.0
    assert "g" in failed(A.judge(g3, b, lv, p))


# ---------------------------------------------------------------- the whole run

def write(root, P: dict) -> None:
    """The arrays as the store's files, a dead day with a bar without volume."""
    for j, s in enumerate(P["names"]):
        k = root / "hist/binance_um/klines_1d" / f"symbol={s}"
        f = root / "hist/binance_um/funding" / f"symbol={s}"
        k.mkdir(parents=True), f.mkdir(parents=True)
        on = np.isfinite(P["close"][:, j])
        i = np.flatnonzero(on)
        dead = np.arange(i[-1] + 1, min(i[-1] + 5, len(on)))
        t = np.concatenate([i, dead])
        px = lambda a, t=t, j=j: np.nan_to_num(P[a][t, j], nan=1.0)      # noqa: E731
        df = pl.DataFrame({"open_time_us": P["days"][t], "open": px("open"), "high": px("close"), "close": px("close"),
                           "volume": np.where(on[t], 1.0, 0.0), "quote_volume": px("qv")})
        df[:700].write_parquet(k / "a.parquet")
        df[695:].write_parquet(k / "b.parquet") if df.height > 695 else None      # days in two files count once
        ts = np.concatenate([P["days"][i] + 8 * 3_600_000_000 + 7000, P["days"][i] + DAY])
        pl.DataFrame({"funding_time_us": ts, "funding_rate": np.concatenate([P["f_in"][i, j], P["f_end"][i, j]])}).write_parquet(f / "a.parquet")


@pytest.fixture
def store(tmp_path, monkeypatch):
    P = world(8, 9, T=row(date(2023, 6, 20)))
    P["names"][0] = "BTCUSDT"
    P["f_in"] *= np.random.default_rng(3).normal(1, 1, P["f_in"].shape)
    drop(P, 16, row(date(2023, 3, 15)), len(P["days"]))             # a young perp dies in the month
    for j in range(1, 17):                                         # June cannot be chosen: a day without a bar, the exit after it
        drop(P, j, row(date(2023, 6, 1)), row(date(2023, 6, 2)))
    write(tmp_path, P)
    d = tmp_path / "free/perps_all"
    for v, x in (("hyperliquid", {"Y1": {"base": "Y1", "first_day": "2022-01-01"}}), ("kraken_futures", {})):
        (d / v).mkdir(parents=True)
        (d / v / "listings.json").write_text(json.dumps(x))
    res = tmp_path / "results"
    res.mkdir()
    monkeypatch.setenv("PYTHIA_DATA", str(tmp_path))
    monkeypatch.setattr(A, "RESULTS", res)
    monkeypatch.setattr(A.dc, "RESULTS", res)
    monkeypatch.setattr(Q, "RESULTS", res)
    days = P["days"]
    r = np.random.default_rng(5).normal(0, 0.01, len(days))
    monkeypatch.setattr(A, "lowvol", lambda: (days, {"gross": r, "turnover": np.zeros(len(r)), "funding": np.zeros(len(r))}))
    return P, res


def test_whole_run_and_second_program(store, monkeypatch, capsys):
    P, res = store
    monkeypatch.setattr(A, "MONTHS", 5)
    assert A.main([]) == 0
    o = json.loads((res / "perp_age.json").read_text())
    assert [m["month"] for m in o["months"]] == ["2023-01", "2023-02", "2023-03", "2023-04", "2023-05"]
    assert o["verdict"]["months"] == 5 and o["leak"]["ok"] and len(o["counts"]) == 53
    assert not {p["old"] for p in o["pairs"]} & {"BTCUSDT"}
    died = [p for p in o["pairs"] if p["early"]]
    assert died and all(p["month"] == "2023-03" and p["exit"] == "2023-03-14" and P["names"][16] == p["young"] for p in died)
    assert [r["id"] for r in metrics.read_registry() if r["id"].startswith("hand:perp_age")] == ["hand:perp_age:rule"]
    text = (res / "perp_age.md").read_text()
    assert "Verdict" in text and not re.search(r"\bnan\b", text) and "\u2014" not in text
    assert Q.main() == 0
    assert "0 differ" in capsys.readouterr().out
    o["pairs"][0]["net"] += 1e-6
    (res / "perp_age.json").write_text(json.dumps(o))
    assert Q.main() == 1


def test_stop_at_the_count(store, monkeypatch):
    _, res = store
    monkeypatch.setattr(A, "lowvol", lambda: pytest.fail("a return was read"))
    monkeypatch.setattr(A, "trade", lambda *a: pytest.fail("a return was computed"))
    A.main([])
    o = json.loads((res / "perp_age.json").read_text())
    assert o["stopped"].startswith("5 months") and "verdict" not in o and "Stopped at the count" in (res / "perp_age.md").read_text()
    assert not [r for r in metrics.read_registry() if r["id"].startswith("hand:perp_age")]
    assert Q.main() == 0


def test_nothing_from_the_lockbox(tmp_path):
    d = tmp_path / "hist/binance_um/klines_1d/symbol=ZZUSDT"
    d.mkdir(parents=True)
    t = [pit.us_of(date(2026, 6, 30) + timedelta(days=i)) for i in range(3)]
    pl.DataFrame({"open_time_us": t, "open": [1.0] * 3, "close": [1.0, 2.0, 3.0], "volume": [1.0] * 3, "quote_volume": [1.0] * 3}).write_parquet(d / "a.parquet")
    P = A.panel(tmp_path)
    assert pit.day_of(int(P["days"][-1])) == date(2026, 6, 30) and np.nansum(P["close"]) == 1.0
    assert max(A.exit_row(P["days"], t) for t in A.decisions(P["days"])) == row(A.LV_LAST)


def test_declared():
    line = [r for r in trial_audit.DECLARED if r[0] == "perp_age"]
    assert line and line[0][2] == 1 and trial_audit.quote_ok(line[0][3], line[0][4])
