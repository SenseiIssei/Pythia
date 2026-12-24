"""The fill log of m4_hl_small (results/m4_hl_fill_log_prereg.md): the book itself unchanged, byte for byte, against
its code from before the log (fixtures/m4_hl_fill_log/m4_hl_small_before.py, a frozen copy; a later change of the book
on purpose replaces it), the log's fields for a floored, a capped, a shallow and a failed book, and the report with its
fixed reading. Offline, synthetic rows only.

Run from research/lab:  python -m pytest tests/test_m4_hl_fill_log.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.experiments import xs_daily as xs
from lab.paper import m4_hl_5x5 as five, m4_hl_fill_log as fl, m4_hl_small as hs, m4_ls as m4

BEFORE = Path(__file__).parent / "fixtures" / "m4_hl_fill_log" / "m4_hl_small_before.py"
DAY = xs.DAY_US
SYMS = [f"C{j:02d}USDT" for j in range(30)]
CONST = ("NAME", "CONFIG", "START_USD", "VARIANT")
BOOKS = {"m4_hl_small": {k: getattr(hs, k) for k in CONST}, "m4_hl_5x5": {k: getattr(five, k) for k in CONST}}


def old_module():
    spec = importlib.util.spec_from_file_location("lab.paper.m4_hl_small_before", BEFORE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class First:
    """A model that scores a coin by its first feature."""
    def predict(self, X):
        return np.asarray(X)[:, 0].astype(float)


def lv(*side):
    return [{"px": str(p), "sz": str(s), "n": 1} for p, s in side]


def book_of(coin: str, mid: float):
    """The l2Book answer by the coin's number: 0 fails, 1 lies below the mid (a buy is floored), 2 above it (a sell is
    floored), 3 is 2 % wide (capped), 4 too shallow, 5 around the mid."""
    kind = int(coin[1:]) % 6
    if kind == 0:
        raise OSError("down")
    m = mid * {1: 0.999, 2: 1.001}.get(kind, 1.0)
    half = mid * (0.01 if kind == 3 else 0.0002)
    top, deep = (1e-6, 1e-6) if kind == 4 else (0.05, 1e6)
    return {"coin": coin, "time": 1_234, "levels": [lv((m - half, top), (m - 2 * half, deep)),
                                                    lv((m + half, top), (m + 2 * half, deep))]}


@pytest.fixture
def run(monkeypatch, tmp_path):
    """run(mod, book, folder name, day): one run of the module's main; returns (folder, calls made)."""
    def go(mod, book: str, name: str, day: int):
        rng = np.random.default_rng(day)
        n = 5 * len(SYMS)
        E = pl.DataFrame({"day": np.repeat(np.arange(day - 5, day, dtype=np.int64) * DAY, len(SYMS)),
                          "symbol": SYMS * 5, "perp": SYMS * 5, "perp_adv28": np.tile(np.linspace(9e7, 1e7, 30), 5),
                          "fund7_raw": np.zeros(n), **{c: rng.uniform(size=n) for c in xs.FEATURES}})
        mids = {s[:-4]: 100.0 + j + (day - 100) * 0.5 * (-1) ** j for j, s in enumerate(SYMS)}
        calls: list[dict] = []

        def post(body):
            calls.append(body)
            if body["type"] == "metaAndAssetCtxs":
                return [{"universe": [{"name": c, "szDecimals": 3} for c in mids]},
                        [{"midPx": str(m), "funding": "0.00001", "impactPxs": [str(m * 0.9995), str(m * 1.0005)]}
                         for m in mids.values()]]
            if body["type"] == "l2Book":
                return book_of(body["coin"], mids[body["coin"]])
            return [{"fundingRate": "0.00001", "time": body["endTime"]}]

        clock = iter(range(10_000))                          # one second per look at the clock
        monkeypatch.setattr(m4.time, "time_ns", lambda: (day * 86_400 + 6 * 3_600 + next(clock)) * 1_000_000_000)
        monkeypatch.setattr(m4, "get", lambda url: {"symbols": [
            {"symbol": s, "contractType": "PERPETUAL", "status": "TRADING", "quoteAsset": "USDT"} for s in SYMS]})
        monkeypatch.setattr(m4, "live_panel", lambda d: (E, {"funding_fresh": True, "perp_day": None}))
        monkeypatch.setattr(m4, "model_for", lambda E, d, cfg=None, name="": (First(), {"decision_day": 98 * DAY}))
        folder = tmp_path / name
        for k, v in {**BOOKS[book], "DIR": folder}.items():
            monkeypatch.setattr(mod, k, v)
        if not folder.exists():                              # new_state stamps the real time
            folder.mkdir()
            (folder / "state.json").write_text(json.dumps({**mod.new_state(), "started": "x"}))
        # each function's default fetch is the module's own post, bound when it was defined
        monkeypatch.setattr(mod, "post", post)
        monkeypatch.setattr(mod.l2_book, "__defaults__", (post,))
        monkeypatch.setattr(mod.funding_since, "__defaults__", (post,))
        assert mod.main([]) == 0
        return folder, calls

    return go


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


# ---------------------------------------------------------------- the book is unchanged

@pytest.mark.parametrize("book", BOOKS)
def test_the_book_is_byte_for_byte_what_it_was(run, capsys, book):
    old = old_module()
    for day in (100, 101, 102, 103):
        a, calls_a = run(old, book, "old", day)
        out_a = capsys.readouterr().out
        b, calls_b = run(hs, book, "new", day)
        assert capsys.readouterr().out == out_a
        assert calls_a == calls_b and any(c["type"] == "l2Book" for c in calls_a)   # the same calls in the same order
        fa, fb = files(a), files(b)
        logs = {k for k in fb if k.startswith("fills/")}
        assert len(logs) == day - 99 and fa == {k: v for k, v in fb.items() if k not in logs}
    assert {"state.json", "journal.csv", "orders/1970-04-14.json"} <= set(fa)
    booked = [o for k, v in fa.items() if k.startswith("orders/") for o in json.loads(v)["orders"]]
    assert {o["slip_from"] for o in booked} == {"book", "impact"}                    # the fixtures reach each case
    assert {0.0, 50.0} <= {o["slip_bps"] for o in booked}


def test_walk_is_the_old_walk():
    old, rng = old_module(), np.random.default_rng(1)
    for _ in range(500):
        m = float(rng.uniform(0.001, 5))
        px = np.sort(m * (1 + rng.normal(0, 0.003, 6)))
        levels = [lv(*((p, rng.uniform(0, 3)) for p in px[2::-1])), lv(*((p, rng.uniform(0, 3)) for p in px[3:]))]
        a = (levels, bool(rng.integers(2)), float(rng.uniform(0, 5)), m)
        assert repr(hs.walk(*a)) == repr(old.walk(*a))                                # -0.0 stays -0.0
    for a in ((None, True, 1.0, 1.0), ([], True, 1.0, 1.0), ([[], []], True, 1.0, 1.0), ([[], [{"px": "x"}]], True, 1, 1),
              (levels, True, 0.0, 1.0), (levels, True, 0.1, 0.0)):
        assert hs.walk(*a) is None and old.walk(*a) is None


@pytest.mark.parametrize("broken", ["build", "write"])
def test_a_log_that_fails_costs_one_line(run, monkeypatch, capsys, broken):
    a, _ = run(hs, "m4_hl_small", "whole", 100)
    capsys.readouterr()
    if broken == "build":
        monkeypatch.setattr(hs, "fill_log", lambda *a: 1 / 0)
    else:
        b = a.parent / "broken"
        b.mkdir()
        (b / "state.json").write_text(json.dumps({**hs.new_state(), "started": "x"}))
        (b / "fills").write_text("in the way")
    b, _ = run(hs, "m4_hl_small", "broken", 100)
    said = capsys.readouterr()
    assert [x for x in said.err.splitlines() if "fill log not written" in x] == [said.err.splitlines()[0]]
    assert json.loads(said.out)["orders"] == 20
    keep = ("state.json", "journal.csv", "orders/1970-04-11.json")
    assert all(files(a)[k] == files(b)[k] for k in keep)


def test_a_dry_run_writes_no_log(run, monkeypatch, tmp_path):
    main = hs.main
    monkeypatch.setattr(hs, "main", lambda argv: main(["--dry-run"]))
    folder, _ = run(hs, "m4_hl_small", "dry", 100)
    assert set(files(folder)) == {"state.json"}


# ---------------------------------------------------------------- the fields

def test_the_log_of_a_run(run):
    folder, _ = run(hs, "m4_hl_small", "x", 100)
    log = json.loads((folder / "fills" / "1970-04-11.json").read_text())
    orders = json.loads((folder / "orders" / "1970-04-11.json").read_text())["orders"]
    keys = ("coin", "side", "size", "slip_bps", "slip_from")
    assert [[o[k] for k in keys] for o in log["orders"]] == [[o[k] for k in keys] for o in orders]
    t0 = (100 * 86_400 + 6 * 3_600) * 1000
    for i, o in enumerate(log["orders"]):
        kind = int(o["coin"][1:]) % 6
        assert o["mid_sent_ms"] == t0 and o["mid_got_ms"] == t0 + 1000
        assert o["book_sent_ms"] == t0 + 2000 + 2000 * i and o["book_got_ms"] == o["book_sent_ms"] + 1000
        assert o["book_venue_ms"] == (None if kind == 0 else 1_234)
        assert (o["book_mid"] is None) is (kind == 0) and (o["vwap"] is None) is (kind in (0, 4))


CTX = {"A": {"mid": 100.0, "dec": 2, "half_spread": 7e-4}}


def logged(levels, side="buy", size="1", answer=None):
    """One order of coin A through l2_book, fill and fill_log, as main does it."""
    def fetch(body):
        if levels is None:
            raise OSError("down")
        return {"time": 5, "levels": levels}
    hs.SEEN.clear()
    o = [{"coin": "A", "side": side, "size": size}]
    _, cost, _ = hs.fill({}, o, CTX, {"A": hs.l2_book("A", fetch=fetch)})
    return hs.fill_log(o, CTX, hs.SEEN, 1, 2)[0], cost


def test_a_floored_fill_keeps_what_the_floor_cut():
    r, cost = logged([lv((99.80, 9)), lv((99.90, 0.5), (99.92, 9))])
    assert r["slip_bps"] == 0.0 and r["slip_from"] == "book" and cost == pytest.approx(100 * hs.TAKER)
    assert r["vwap"] == pytest.approx(99.91) and r["slip_old_bps"] == pytest.approx(-9.0)
    assert (r["bid"], r["bid_sz"], r["ask"], r["ask_sz"]) == (99.80, 9.0, 99.90, 0.5)
    assert r["book_mid"] == pytest.approx(99.85) and r["slip_own_bps"] == pytest.approx(0.06 / 99.85 * 1e4, abs=1e-3)
    assert r["tick"] == pytest.approx(0.001) and r["book_venue_ms"] == 5
    r, _ = logged([lv((100.2, 9)), lv((100.3, 9))], side="sell")
    assert r["slip_bps"] == 0.0 and r["slip_old_bps"] == pytest.approx(-20.0) and r["slip_own_bps"] > 0


def test_a_capped_fill_keeps_what_the_cap_cut():
    r, cost = logged([lv((99.0, 9)), lv((101.0, 9))])
    assert r["slip_bps"] == 50.0 and r["slip_old_bps"] == pytest.approx(100.0) and r["slip_own_bps"] == pytest.approx(100.0)
    assert cost == pytest.approx(100 * (hs.TAKER + hs.SLIP_CAP))


def test_a_failed_a_shallow_and_a_crossed_book():
    r, cost = logged(None)
    assert r["slip_from"] == "impact" and r["slip_bps"] == 7.0 and cost == pytest.approx(100 * (hs.TAKER + 7e-4))
    assert all(r[k] is None for k in ("book_venue_ms", "bid", "bid_sz", "ask", "ask_sz", "book_mid", "tick", "vwap",
                                      "slip_old_bps", "slip_own_bps"))
    assert r["book_got_ms"] >= r["book_sent_ms"] and r["mid"] == 100.0
    r, _ = logged([lv((99.9, 9)), lv((100.1, 0.2))])
    assert r["slip_from"] == "impact" and r["vwap"] is None and r["book_mid"] == 100.0 and r["ask_sz"] == 0.2
    r, _ = logged([lv((100.2, 9)), lv((100.1, 9))])
    assert r["book_mid"] is None and r["slip_own_bps"] is None and r["slip_old_bps"] == pytest.approx(10.0)
    r, _ = logged([[], lv((100.1, 9))])
    assert r["bid"] is None and r["book_mid"] is None and r["slip_from"] == "book"


def test_the_price_step_is_the_venues():
    for px, dec, want in ((60_000.0, 5, 1.0), (123_456.0, 5, 1.0), (100.0, 2, 0.01), (0.00037, 0, 1e-6),
                          (0.0121, 0, 1e-6), (1.2346, 1, 1e-4), (1.2, 5, 0.1)):
        assert hs.tick(px, dec) == pytest.approx(want)


# ---------------------------------------------------------------- the report

def order(own=5.0, booked=0.0, ticks=5.0, frm="book", gap=30_000):
    """1 unit at 100 with a book around 100 and a step of 0.01; `own` bps against its mid, `ticks` steps above it."""
    return {"coin": "A", "side": "buy", "size": "1", "mid": 100.0, "mid_got_ms": 0, "book_got_ms": gap, "book_mid": 100.0,
            "tick": 0.01, "vwap": 100.0 + ticks * 0.01, "slip_own_bps": own, "slip_bps": booked, "slip_from": frm}


def test_the_reading():
    far, near = order(), order(own=0.5, ticks=0.5)
    assert fl.reading([far] * 3 + [near])[0] == "stale mid"
    assert fl.reading([near] * 3 + [far])[0] == "real"
    assert fl.reading([near, far])[0] == "mixed"
    # above zero alone does not decide: every uncrossed book has it, a one-tick book too
    v, d = fl.reading([near] * 4)
    assert v == "real" and d["above_zero"] == 1.0 and d["above"] == 0.0
    assert fl.reading([])[0] == fl.reading([order(own=None)])[0] == "no zero booking to read"
    assert fl.reading([far] * 3 + [near, order(own=None)])[1]["n"] == 4


def put(folder: Path, days: dict[str, list], rows: list[tuple[str, float]]):
    (folder / "fills").mkdir(parents=True)
    for d, o in days.items():
        (folder / "fills" / f"{d}.json").write_text(json.dumps({"date": d, "orders": o}))
    (folder / "journal.csv").write_text("date,equity_usd\n" + "".join(f"{d},{e}\n" for d, e in rows))


def test_under_60_orders_only_the_count(tmp_path):
    put(tmp_path, {"2026-12-25": [order()] * 59, "2026-12-26": []}, [])
    assert fl.report(tmp_path) == "m4_hl_small fill log: 59 orders logged on 2 days; the reading needs 60"
    (tmp_path / "fills" / "2026-12-27.json").write_text("{")
    assert "1 files unreadable (2026-12-27.json)" in fl.report(tmp_path)
    assert fl.report(tmp_path / "none").startswith("m4_hl_small fill log: 0 orders")


def test_the_report_from_60_orders_on(tmp_path):
    a = [order()] * 30 + [order(booked=8.0, own=6.0, gap=50_000)] * 20
    b = [order(frm="impact", own=None, booked=7.0)] * 10
    put(tmp_path, {"2026-12-25": a, "2026-12-27": b},
        [("2026-12-24", 200.0), ("2026-12-25", 202.0), ("2026-12-26", 202.0), ("2026-12-27", 199.98)])
    r = fl.report(tmp_path)
    assert "60 orders logged on 2 days (2026-12-25 to 2026-12-27), 50 walked a book" in r
    assert "booked at 0: 30 of 50 (60%)" in r
    assert "median 30.0, 90th percentile 50.0" in r
    assert "all orders (50): median 5.00 bps, weighted 5.40; booked 0.00 and 3.20" in r
    assert "the zeros (30): median 5.00 bps, weighted 5.00; booked 0.00 and 0.00" in r
    # 30 x 100 USD x 5 bps - 20 x 100 USD x 2 bps = 1.10 USD on 200: 1.00 % becomes 0.45 %; then -1 % on both
    assert "return over 3 journal rows: -0.01% as booked, -0.55% with that cost (10 orders without it and 1 days" in r
    assert r.endswith("reading: stale mid (30 zeros: 100% cost more than half a tick, 0% at most half a tick, 100% above zero)")


def test_a_second_run_on_a_day_is_charged_once():
    rows = [{"date": "d1", "equity_usd": "100"}, {"date": "d1", "equity_usd": "100"}]
    r = fl.returns(rows, {"d1": [order(own=100.0)]}, 100.0)
    assert r["rows"] == 2 and r["booked"] == 0.0 and r["own"] == pytest.approx(-0.01) and r["days_unlogged"] == 0
