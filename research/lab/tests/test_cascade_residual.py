"""After a crash hour, long the furthest beyond their beta (results/cascade_residual_prereg.md) on made-up coins: the 24 hours between
events, what makes a coin count, the picks and the control, the leak checks and planted leaks, a coin that ends, funding's sign and
hours, every bar at its edge, the stop at the count, nothing from the lockbox, and the whole run from files against the second program.

Run from research/lab:  python -m pytest tests/test_cascade_residual.py
"""

from __future__ import annotations

import csv
import json
import re
from datetime import date

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import cascade_residual as A
from lab.experiments import cascade_residual_check as Q
from lab.ops import trial_audit

HOUR = A.HOUR_US


def world(crashes=(720,), T: int = 960, n: int = 25, seed: int = 0, fall: float = -0.06) -> dict:
    """BTC and n coins with beta 1.5; in a crash hour BTC falls 2 %, coin k `fall` + 0.1 % x k and so on up."""
    g = np.random.default_rng(seed)
    b = g.normal(0, 0.003, T)
    r = np.column_stack([b, 1.5 * b[:, None] + g.normal(0, 0.001, (T, n))])
    for t in crashes:
        r[t] = [-0.02, *(fall + 0.001 * np.arange(n))]
    close = 10 * np.cumprod(1 + r, axis=0)
    qv = np.tile(1e6 * (1 + np.arange(n + 1.0)), (T, 1))
    perp = np.zeros((T, n + 1), dtype=bool)
    perp[23::24] = True
    n_f = np.zeros((T, n + 1), dtype=bool)
    n_f[7::8] = True
    return {"days": pit.us_of(A.START) + np.arange(T, dtype=np.int64) * HOUR, "names": ["BTC"] + [f"C{k:02d}" for k in range(n)],
            "close": close, "qv": qv, "perp": perp, "n_f": n_f, "fund": np.where(n_f, 1e-4, 0.0)}


def hours(P: dict) -> list[int]:
    return [e["t"] for e in A.events(P, P["names"])]


# ---------------------------------------------------------------- the event

def test_one_event_in_24_hours_from_the_first():
    assert hours(world((720, 730, 743, 744, 767, 768))) == [720, 744, 768]     # 743 is 23 hours on, 744 is 24
    assert hours(world((671, 700))) == [700]                                   # 671 has no 28 days before it


def test_median_at_the_limit():
    assert hours(world(fall=-0.0525)) == [720]                                 # coin 12 of 25 at -4.05 %
    assert hours(world(fall=-0.0515)) == []


def js(P: dict, t: int = 720) -> set[str]:
    return {P["names"][j] for j in A.at(P, P["names"], t)["js"]}


def test_what_makes_a_coin_count():
    P = world()
    assert js(P) == set(P["names"][1:])                                        # BTC is the hedge
    P["perp"][:720, 1] = False
    P["perp"][623, 1] = True                                                   # five days before: too old
    P["perp"][:720, 2] = False
    P["perp"][647, 2] = True                                                   # four days before: listed
    P["n_f"][696:720, 3] = False
    P["n_f"][:719, 4] = False                                                  # one settlement at the hour's open is enough
    P["close"][100:132, 5] = np.nan                                            # 32 bars gone: 33 returns, 639 left
    P["close"][100:131, 6] = np.nan                                            # 640 left
    P["close"][719, 7] = np.nan                                                # no return in the hour
    assert set(P["names"][1:]) - js(P) == {"C00", "C02", "C04", "C06"}
    P["perp"][:, 8:] = False
    assert A.at(P, P["names"], 720) is None and hours(P) == []                 # fewer than 20


def test_the_hundred_most_liquid_by_the_days_before():
    P = world(n=110)
    P["qv"][720] = P["qv"][720, ::-1]                                          # the crash hour's own volume counts nothing
    assert js(P) == set(P["names"][11:])
    P["qv"][:] = 1e6
    assert js(P) == set(sorted(P["names"][1:])[:100])                                   # ties by name


def test_picks_and_control():
    P = world()
    e = A.events(P, P["names"])[0]
    assert [P["names"][j] for j in e["picks"]] == [f"C{k:02d}" for k in range(10)]
    assert e["res"][1] == pytest.approx(-0.03, abs=5e-4) and e["btc"] == pytest.approx(-0.02)
    rest = [j for j in e["res"] if j not in e["picks"]]
    assert len(e["control"]) == 10 and not set(e["control"]) & set(e["picks"])
    assert max(abs(e["res"][j]) for j in e["control"]) <= min(abs(e["res"][j]) for j in rest if j not in e["control"])
    P["close"][720:, 0] *= 0.94 / 0.98                                         # BTC fell more: every residual above zero
    e = A.events(P, P["names"])[0]
    assert min(e["res"].values()) > 0 and e["picks"] + e["control"] == sorted(e["res"], key=e["res"].get)[:20]


def test_taken_needs_btcs_entry_bar_and_the_exit_in_the_span():
    P = world((720, 934))
    assert [e["t"] for e in A.taken(P, A.events(P, P["names"]))] == [720, 934]     # 934 + 25 is the last row, 959
    P = world((720, 935))
    P["close"][721, 0] = np.nan
    assert hours(P) == [720, 935] and A.taken(P, A.events(P, P["names"])) == []


def test_another_coin_after_a_gap_or_a_jump():
    row, c = np.array([0, 1, 73, 146, 147]), np.array([1.0, 1.0, 1.0, 1.0, 11.0])
    assert list(A.lives(row, c)) == [0, 0, 0, 1, 2]                            # 72 hours apart is no gap, 73 is


def test_leak_clean_and_planted():
    P = world((720, 800, 900))
    ev = A.taken(P, A.events(P, P["names"]))
    ok = A.leak(P, P["names"], ev)
    assert ok["ok"] and ok["event_runs"] == 4 * len(ev) and len(ok["cuts"]) >= 6

    def ahead(D):                                                              # knows the next hour's price
        c = D["close"].copy()
        c[:-1] = np.where(np.isfinite(c[1:]), c[1:], c[:-1])
        return {**D, "close": c}
    assert not A.leak(P, P["names"], ev, fn=lambda D, n: A.book(ahead(D), n))["ok"]
    late = lambda D, n, t: A.choice(D, n, t) * (np.nan_to_num(D["close"][min(t + 1, len(D["close"]) - 1), 1]) > 0)      # noqa: E731
    assert not A.leak(P, P["names"], ev, one=late)["ok"]


# ---------------------------------------------------------------- the trade

def flat() -> dict:
    return {"close": np.full((60, 4), 100.0), "fund": np.zeros((60, 4)), "n_f": np.ones((60, 4), dtype=bool)}


def test_trade_sides_hours_and_costs():
    P = flat()
    P["close"][11:, 1], P["close"][11:, 0] = 50.0, 50.0                        # the hour before the entry is not the trade's
    P["close"][35:, 1], P["close"][35:, 2], P["close"][35:, 0] = 60.0, 110.0, 55.0
    P["close"][36:] = 1.0                                                      # nor is the hour after the exit
    r = A.trade(P, [1, 2], 10)
    assert r["coin_px"] == pytest.approx((0.2 + 0.1) / 2) and r["btc_px"] == pytest.approx(-0.1) and r["gross"] == pytest.approx(0.05)
    assert r["opened"] == 2 and r["early"] == 0 and r["unpaid"] == 0


def test_trade_funding():
    P = flat()
    P["fund"][11], P["fund"][36] = 9.0, 9.0                                    # settled at the entry and after the exit: not held
    P["fund"][12, 1], P["fund"][35, 1], P["fund"][20, 0] = 0.001, 0.002, 0.004
    P["close"][30:35, 1] = 200.0
    P["fund"][30, 1] = 0.001                                                   # on the close of its hour over the entry's
    r = A.trade(P, [1], 10)
    assert r["coin_fund"] == pytest.approx(-0.005) and r["btc_fund"] == pytest.approx(0.004) and r["gross"] == pytest.approx(-0.001)
    P["n_f"][12:36, 1] = False
    assert A.trade(P, [1], 10)["unpaid"] == 1


def test_trade_a_coin_that_ends_or_does_not_open():
    P = flat()
    P["close"][20:, 1] = 70.0
    P["close"][25:, 1] = np.nan
    P["fund"][24, 1], P["fund"][26, 1] = 0.01, 9.0                             # nothing is paid after the last bar
    P["close"][11, 2] = np.nan
    P["close"][35, 3] = np.nan                                                 # no bar in the exit's hour: the one before
    P["close"][36, 3] = 1.0
    r = A.trade(P, [1, 2, 3], 10)
    assert r["opened"] == 2 and r["early"] == 2 and r["coin_px"] == pytest.approx(-0.15) and r["coin_fund"] == pytest.approx(-0.0035)
    assert A.trade(P, [2], 10) is None


# ---------------------------------------------------------------- the bars

def series(mean: float = 0.02, sd: float = 0.02, n: int = 121, seed: int = 1):
    x = np.random.default_rng(seed).normal(0, 1, n)
    net = mean + sd * (x - x.mean()) / x.std(ddof=1)
    return net, net * 0 + 0.001, [f"w{i:03d}" for i in range(n)], net[60:]


def failed(v: dict) -> set[str]:
    return {r["rule"][0] for r in v["rules"] if not r["pass"]}


def test_bars():
    net, con, w, hl = series()
    v = A.judge(net, con, w, hl)
    assert v["pass"] and v["mean"] == pytest.approx(0.02) and v["t"] == pytest.approx(0.02 / (0.02 / 11), rel=1e-9)
    assert v["halves"] == [pytest.approx(net[:60].mean()), pytest.approx(net[60:].mean())]
    assert failed(A.judge(*series(0.0061, 0.001))) == set()
    assert failed(A.judge(*series(0.0059, 0.001))) == {"1"}
    assert "2" in failed(A.judge(*series(0.02, 0.1)))
    assert failed(A.judge(np.where(np.arange(121) < 60, 0.05, -0.001) + net * 0.01, con - 0.01, w, hl)) == {"3"}
    assert failed(A.judge(net, net + 0.001, w, hl)) == {"4"}
    assert failed(A.judge(net, net - 0.01 + np.random.default_rng(2).normal(0, 0.1, 121), w, hl)) == {"4"}      # above 0, t under 2
    x = np.full(121, -0.0001)
    x[[3, 70, 90]] = 1.0
    assert {"2", "5"} <= failed(A.judge(x, con, w, hl)) and "1" not in failed(A.judge(x, con, w, hl))
    assert failed(A.judge(net, con, w, -hl)) == {"6"} and failed(A.judge(net, con, w, hl[:0])) == {"6"}


def test_t_counts_a_week_once():
    net, con, w, hl = series()
    twice = A.judge(np.repeat(net, 2), np.repeat(con, 2), [x for x in w for _ in (0, 1)], hl)
    assert twice["t"] == pytest.approx(A.judge(net, con, w, hl)["t"]) and twice["weeks"] == 121
    assert A.week(pit.us_of(date(2021, 5, 23)) + 23 * HOUR) == "2021-05-17" and A.week(pit.us_of(date(2021, 5, 24))) == "2021-05-24"


# ---------------------------------------------------------------- the whole run

def write(root, P: dict) -> None:
    """The arrays as the store's files; hours without a bar as one without volume; funding a few ms late, as the venue stamps it."""
    for j, c in enumerate(P["names"]):
        on = np.isfinite(P["close"][:, j])
        last = np.flatnonzero(on)[-1]
        t = P["days"][: last + 5]
        k = len(t)
        spot, perp = f"{c}USDT", f"{'1000' if j == 3 else ''}{c}USDT"
        px = np.nan_to_num(P["close"][:k, j], nan=1.0)
        frames = {("binance_spot/klines_1h", spot): pl.DataFrame({"open_time_us": t, "close": px, "volume": np.where(on[:k], 1.0, 0.0), "quote_volume": P["qv"][:k, j]}),
                  ("binance_um/klines_1d", perp): pl.DataFrame({"open_time_us": P["days"][P["perp"][:, j]] - 23 * HOUR}).with_columns(volume=pl.lit(1.0)),
                  ("binance_um/funding", perp): pl.DataFrame({"funding_time_us": P["days"][P["n_f"][:, j]] + HOUR + 7000, "funding_rate": P["fund"][P["n_f"][:, j], j]})}
        for (kind, s), df in frames.items():
            d = root / "hist" / kind / f"symbol={s}"
            d.mkdir(parents=True)
            df[:700].write_parquet(d / "2020-01.parquet")
            if df.height > 690:
                df[690:].write_parquet(d / "2020-02.parquet")                  # hours in two files count once


@pytest.fixture
def store(tmp_path, monkeypatch):
    P = world((720, 760, 800, 840, 880, 920), T=1000)
    g = np.random.default_rng(4)
    P["fund"] = np.where(P["n_f"], g.normal(1e-4, 3e-4, P["fund"].shape), 0.0)
    P["close"][730:, 4] = np.nan                                               # a pick of the first event ends in its trade
    P["close"][761, 5] = np.nan                                                # one of the second does not open
    P["close"][825, 2] = np.nan                                                # one has no bar in the exit's hour
    write(tmp_path, P)
    d = tmp_path / "free/perps_all"
    for v, x in (("hyperliquid", {"C01": {"base": "C01", "first_day": "2020-02-03"}}), ("kraken_futures", {})):
        (d / v).mkdir(parents=True)
        (d / v / "listings.json").write_text(json.dumps(x))
    res = tmp_path / "results"
    res.mkdir()
    monkeypatch.setenv("PYTHIA_DATA", str(tmp_path))
    monkeypatch.setattr(A, "RESULTS", res)
    monkeypatch.setattr(A, "EVENTS", res / A.EVENTS.name)
    monkeypatch.setattr(A, "HL_FROM", "2020")
    monkeypatch.setattr(A.dc, "RESULTS", res)
    monkeypatch.setattr(Q, "RESULTS", res)
    for f in (A.write_events, A.read_events):
        monkeypatch.setattr(f, "__defaults__", (res / A.EVENTS.name,))
    return P, res


def mine() -> list[str]:
    return [r["id"] for r in metrics.read_registry() if r["id"].startswith("hand:cascade_residual")]


def test_whole_run_and_second_program(store, monkeypatch, capsys):
    P, res = store
    monkeypatch.setattr(A, "MIN_EVENTS", 6)
    assert A.main(["--events"]) == 0 and not mine() and not (res / "cascade_residual.json").exists()
    assert A.main([]) == 0 and mine() == ["hand:cascade_residual:rule"]
    o = json.loads((res / "cascade_residual.json").read_text())
    ev = o["events"]
    assert [r["event"] for r in ev] == [A.stamp(int(P["days"][t])) for t in (720, 760, 800, 840, 880, 920)]
    assert [r["early"] for r in ev[:3]] == [1, 0, 1] and [r["opened"] for r in ev[:3]] == [10, 9, 10]
    assert [r["hl"] for r in ev] == [0, 0, 0, 1, 1, 1] and ev[0]["hl_net"] is None and o["verdict"]["hl_events"] == 3
    assert o["leak"]["ok"] and o["leak"]["events"] == 6
    text = (res / "cascade_residual.md").read_text()
    assert "Verdict" in text and not re.search(r"\bnan\b", text) and "\u2014" not in text
    capsys.readouterr()
    assert Q.main() == 0 and "0 differ" in capsys.readouterr().out
    ev[1]["net"] += 1e-6
    (res / "cascade_residual.json").write_text(json.dumps(o))
    assert Q.main() == 1


def test_other_events_than_the_table_stop_the_run(store, monkeypatch):
    _, res = store
    A.main(["--events"])
    rows = list(csv.DictReader((res / A.EVENTS.name).open()))
    A.write_events(rows[1:])
    monkeypatch.setattr(A, "trade", lambda *a: pytest.fail("a return was computed"))
    with pytest.raises(SystemExit, match="not those"):
        A.main([])
    assert not mine()


def test_stop_at_the_count(store, monkeypatch):
    _, res = store
    A.main(["--events"])
    monkeypatch.setattr(A, "trade", lambda *a: pytest.fail("a return was computed"))
    A.main([])
    o = json.loads((res / "cascade_residual.json").read_text())
    assert o["stopped"].startswith("6 events") and "verdict" not in o and not mine()
    assert "Stopped at the count" in (res / "cascade_residual.md").read_text() and Q.main() == 0


def test_nothing_from_the_lockbox(tmp_path):
    edge = pit.us_of(A.CUT)
    for s in ("BTCUSDT", "ZZUSDT"):
        for kind, col, extra in (("binance_spot/klines_1h", "open_time_us", {"close": 1.0, "volume": 1.0, "quote_volume": 1.0}),
                                 ("binance_um/klines_1d", "open_time_us", {"volume": 1.0}), ("binance_um/funding", "funding_time_us", {"funding_rate": 1.0})):
            d = tmp_path / "hist" / kind / f"symbol={s}"
            d.mkdir(parents=True)
            pl.DataFrame({col: [edge - HOUR, edge]}).with_columns(**{k: pl.lit(v) for k, v in extra.items()}).write_parquet(d / "2026-06.parquet")
            (d / "2026-07.parquet").write_text("not to be opened")
    P = A.panel(tmp_path)
    assert P["days"][-1] == edge - HOUR and np.nansum(P["close"]) == 2 and P["fund"].sum() == 2
    assert not Q.columns(tmp_path / "hist/binance_um/funding/symbol=ZZUSDT", ["funding_rate"])[2:]


def test_a_dead_perps_funding_is_not_counted(tmp_path):
    D = 24 * HOUR
    t0 = pit.us_of(A.START)
    for s in ("BTCUSDT", "RAYUSDT"):
        d = tmp_path / "hist/binance_spot/klines_1h" / f"symbol={s}"
        d.mkdir(parents=True)
        pl.DataFrame({"open_time_us": [t0 + i * HOUR for i in range(480)]}).with_columns(close=pl.lit(1.0), volume=pl.lit(1.0), quote_volume=pl.lit(1.0)).write_parquet(d / "2020-01.parquet")
    for s, a, b in (("BTCUSDT", 0, 20), ("RAYUSDT", 0, 5), ("RAYSOLUSDT", 10, 20)):      # days with a bar; both settle daily to the end
        k, f = (tmp_path / "hist/binance_um" / x / f"symbol={s}" for x in ("klines_1d", "funding"))
        k.mkdir(parents=True), f.mkdir(parents=True)
        pl.DataFrame({"open_time_us": [t0 + i * D for i in range(a, b)]}).with_columns(volume=pl.lit(1.0)).write_parquet(k / "2020-01.parquet")
        pl.DataFrame({"funding_time_us": [t0 + i * D + 8 * HOUR for i in range(a, 20)]}).with_columns(funding_rate=pl.lit(0.001)).write_parquet(f / "2020-01.parquet")
    P = A.panel(tmp_path)
    at = [i for i in range(20) if P["fund"][i * 24 + 7, 1]]
    assert P["names"] == ["BTC", "RAY"] and at == [*range(9), *range(10, 20)] and P["fund"].max() == 0.001      # four days after its last bar
    ray = Q.load((tmp_path / "hist", "RAYUSDT", ["RAYUSDT", "RAYSOLUSDT"], "RAY"))[0]
    assert sorted((h - Q.FIRST) // 24 for h in ray.paid) == at


def test_the_committed_table():
    rows = A.read_events()
    assert len(rows) == 164 >= A.MIN_EVENTS and rows[-1]["event"] < "2026-06-29"
    assert all(float(r["median"]) <= A.FALL and len(set(r["picks"].split()) | set(r["control"].split())) == 20 for r in rows)
    assert "BTC" not in {c for r in rows for c in (r["picks"] + " " + r["control"]).split()}


def test_declared():
    line = [r for r in trial_audit.DECLARED if r[0] == A.NAME]
    assert line and line[0][2] == 1 and trial_audit.quote_ok(line[0][3], line[0][4])
