"""Live less paper of the Hyperliquid pilot (results/hl_pilot_gap_prereg.md): on a made up account whose value comes from
its own cash ledger the seven parts leave no rest, every order finds its coin or its reason, the registered readings hold
at their edges, and nothing private reaches the written files. Synthetic rows only.
Run from research/lab: python -m pytest tests/test_hl_pilot_gap.py
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import polars as pl
import pytest

from lab.collect import perps_books as pb
from lab.experiments import hl_pilot_gap as g
from lab.paper import hl_dryrun as hx

RESULTS = Path(__file__).resolve().parents[1] / "results"
D1, D2, D3, D4, END = "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"
SEND, RUN, MIN = 6 * 60 + 40, 6 * 60 + 15, 60_000_000
# mids per coin at (day, minute): the paper's run, the send, the stop's book, the close
MIDS = {"AAA": {(D1, RUN): 100.0, (D2, RUN): 101.0, (D2, SEND): 102.0, (D3, RUN): 104.0, (D3, SEND): 103.0,
                (D4, RUN): 99.0, (D4, SEND): 98.0, (D4, 840): 97.0, (END, 135): 101.0},
        "BBB": {(D1, RUN): 50.0, (D2, RUN): 51.0, (D2, SEND): 50.5, (D3, RUN): 48.0, (D3, SEND): 48.5,
                (D4, RUN): 47.0, (D4, SEND): 47.0, (D4, 840): 47.0, (END, 135): 47.0},
        "CCC": {(D3, RUN): 10.0, (D3, SEND): 10.2, (D4, RUN): 11.0, (D4, SEND): 11.5, (D4, 835): 13.0,
                (D4, 840): 14.4, (END, 135): 12.0}}
HALF, RATE, BASE, VALUE = 0.0005, 1e-4, 500.0, 800.0


def iso(day: str, minute: int) -> str:
    return f"{day}T{minute // 60:02d}:{minute % 60:02d}:00+00:00"


def order(day: str, coin: str, q: float, slip_bps: float, reduce: bool = False) -> dict:
    mid, buy = MIDS[coin][(day, RUN)], q > 0
    return {"coin": coin, "side": "buy" if buy else "sell", "size": str(abs(q)), "reduce_only": reduce,
            "slip_bps": slip_bps, "limit_px": repr(mid * (1.01 if buy else 0.99))}


def filled(rows: list[tuple[str, float, float]]) -> dict:
    return {"status": "ok", "response": {"data": {"statuses": [
        {"filled": {"totalSz": str(abs(q)), "avgPx": repr(px), "oid": 77_000_001 + i}} for i, (_, q, px) in enumerate(rows)]}}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Paper opens AAA long and BBB short on 12-01, live on 12-02; 12-03 BBB out, CCC short in; 12-04 CCC's stop; the
    close on 12-05 02:15. A transfer out on 12-02. The base is 500 on an account of 800, the paper's equity 100."""
    monkeypatch.setattr(g, "LAST", D4)
    orders = {D1: [order(D1, "AAA", 0.5, 3.0), order(D1, "BBB", -1.0, 5.0)], D2: [],
              D3: [order(D3, "BBB", 1.0, 0.0, True), order(D3, "CCC", -5.0, 2.0)], D4: []}
    units = {D1: {"AAA": 0.5, "BBB": -1.0}, D2: {"AAA": 0.5, "BBB": -1.0}, D3: {"AAA": 0.5, "CCC": -5.0},
             D4: {"AAA": 0.5, "CCC": -5.0}}

    def funding(u: dict, hours: int) -> float:
        return sum(q * 20.0 * RATE * hours for q in u.values())           # every hourly open is 20

    eq, journal = 100.0, []
    for i, d in enumerate((D1, D2, D3, D4)):
        pnl = fund = 0.0
        if i:
            p = (D1, D2, D3)[i - 1]
            pnl = sum(q * (MIDS[c][(d, RUN)] - MIDS[c][(p, RUN)]) for c, q in units[p].items())
            fund = funding(units[p], 24)
        cost = sum(float(o["size"]) * MIDS[o["coin"]][(d, RUN)] * (g.FEE + o["slip_bps"] / 1e4) for o in orders[d])
        journal.append({"date": d, "equity_usd": eq + pnl - fund - cost, "gross_ret_pct": pnl / eq * 100,
                        "funding_pct": -fund / eq * 100, "paper_cost_bps": cost / eq * 1e4})
        eq += pnl - fund - cost
    E = {r["date"]: r["equity_usd"] for r in journal}

    # the account: cash moves with every fill, fee, funding and transfer, the value is cash plus the marks
    cash, pos, log, costs = VALUE, {}, [], []

    def value(day: str, minute: int) -> float:
        return cash + sum(q * MIDS[c][(day, minute)] for c, q in pos.items())

    def trade(day: str, minute: int, rows: list[tuple[str, float]], pay: float) -> list[tuple[str, float, float]]:
        nonlocal cash
        out = []
        for c, q in rows:
            px = MIDS[c][(day, minute)] * (1 + pay / 1e4 * (1 if q > 0 else -1))
            cash -= q * px + abs(q) * px * g.FEE
            pos[c] = pos.get(c, 0.0) + q
            if abs(pos[c]) < 1e-9:
                pos.pop(c)
            out.append((c, q, px))
        return out

    live = {c: q * BASE / E[D2] for c, q in units[D2].items()}
    v = value(D2, SEND)
    f = trade(D2, SEND, sorted(live.items()), 6.0)
    log.append({"ts": iso(D2, SEND), "event": "sent", "orders": 2, "value": v, "nonce": 1_700_000_000_000,
                "answer": filled(f)})
    cash -= funding(pos, 24) + 60.0                                       # the transfer
    v = value(D3, SEND)
    ccc = -5.0 * BASE / E[D3]
    f = trade(D3, SEND, [("BBB", -pos["BBB"]), ("CCC", ccc)], 4.0)
    log.append({"ts": iso(D3, SEND), "event": "sent", "orders": 2, "value": v, "answer": filled(f)})
    costs += [{"day": D3, "kind": "send", "coin": c, "side": "buy" if q > 0 else "sell", "mid": MIDS[c][(D3, SEND)],
               "filled": abs(q), "fee_usd": abs(q) * px * g.FEE if c == "BBB" else None} for c, q, px in f]
    cash -= funding(pos, 24)
    log.append({"ts": iso(D4, SEND), "event": "nothing to send", "value": value(D4, SEND)})
    trig = f[1][2] * 1.4                                                  # CCC's stop, 14:00's book is past it
    px = trig * (1 + HALF)
    cash -= funding(pos, 8) - pos["CCC"] * px + abs(pos["CCC"]) * px * g.FEE      # hours 07 to 14
    pos.pop("CCC")
    log.append({"ts": iso(D4, 857), "event": "stop_fired", "coins": ["CCC"]})
    cash -= funding(pos, 12)                                              # hours 15 to 02
    v = value(END, 135)
    f = trade(END, 135, [("AAA", -pos["AAA"])], 2.0)
    log.append({"ts": iso(END, 135), "event": "closed", "why": ["flat: GO_FLAT"], "value": v, "attempts": [
        {"orders": [{"coin": "AAA", "side": "sell", "size": str(-f[0][1])}], "answer": filled(f)}]})
    costs.append({"day": END, "kind": "close", "coin": "AAA", "side": "sell", "mid": MIDS["AAA"][(END, 135)],
                  "filled": abs(f[0][1]), "fee_usd": abs(f[0][1]) * f[0][2] * g.FEE})

    b = tmp_path / "paper" / g.BOOK
    for x in (b / "live", b / "orders", tmp_path / "live", tmp_path / "perps_books/hyperliquid",
              tmp_path / "free/hl_perps_1h", tmp_path / "free/perps_all/hyperliquid/funding"):
        x.mkdir(parents=True)
    (b / "live/log.jsonl").write_text("\n".join(map(json.dumps, log)))
    (b / "live/costs.jsonl").write_text("\n".join(map(json.dumps, costs)))
    (tmp_path / "live/flows.jsonl").write_text(json.dumps(
        {"ts_ms": g.day_at(D2, 20, 0) // 1000, "usd": -60.0, "by": "a private note"}))
    for d, o in orders.items():
        (b / "orders" / f"{d}.json").write_text(json.dumps({"orders": o}))
    with (b / "journal.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(journal[0]))
        w.writeheader()
        w.writerows(journal)
    books = [{"collected_us": g.day_at(d, 0, 0) + m * MIN, "coin": c, "symbol": c, "bid_px": [x * (1 - HALF)],
              "bid_sz": [1e6], "ask_px": [x * (1 + HALF)], "ask_sz": [1e6]}
             for c, at in MIDS.items() for (d, m), x in at.items()]
    for d in (D1, D2, D3, D4, END):
        rows = [{**dict.fromkeys(pb.PIT_COLS), "slot_us": r["collected_us"], **r} for r in books
                if g.day_at(d, 0, 0) <= r["collected_us"] < g.day_at(d, 0, 0) + 1440 * MIN]
        pl.DataFrame(rows, schema=pb.SCHEMA).write_parquet(tmp_path / f"perps_books/hyperliquid/{d}.parquet")
    hours = [g.day_at(D1, 0, 0) + i * g.HOUR_US for i in range(24 * 5)]
    for c in MIDS:
        pl.DataFrame({"ts_us": hours, "funding_rate": RATE}).write_parquet(
            tmp_path / f"free/perps_all/hyperliquid/funding/{c}.parquet")
    pl.concat([pl.DataFrame({"coin": c, "ts_us": hours, "open": 20.0}) for c in MIDS]).write_parquet(
        tmp_path / "free/hl_perps_1h/candles.parquet")
    return tmp_path


def edit(p: Path, change) -> None:
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    change(rows)
    p.write_text("\n".join(map(json.dumps, rows)))


def test_the_parts_leave_no_rest(world):
    o = g.run(world, draws=50)
    assert [d["day"] for d in o["days"]] == [D2, D3, D4]
    for d in o["days"]:
        assert sum(d[k] for k in g.PARTS) == pytest.approx(d["gap"], abs=1e-9)
        assert d["rest"] == pytest.approx(0, abs=1e-6), d
    a, b, c = o["days"]
    assert a["fees"] < 0 and a["slippage"] < 0 and a["stop"] == 0           # paper paid its entry a day earlier
    assert a["wait"] != 0 and b["wait"] != 0
    assert c["stop"] < 0 and "stop estimated" in c["marks"] and "paper end built" in c["marks"]
    assert (c["only_paper"], c["only_paper_end"], c["only_live_end"]) == ([], ["CCC"], [])


def test_the_transfer_is_taken_out_and_an_unrecorded_one_is_the_rest(world):
    (world / "live/flows.jsonl").write_text("")
    d = g.run(world, draws=50)["days"][0]
    assert d["rest"] == pytest.approx(-60 / BASE * 100, abs=1e-6)


def test_every_order_has_its_coin_and_its_slippage(world):
    o = g.run(world, draws=50)["orders"]
    assert [(x["kind"], x["coin"], x["buy"], x["why"]) for x in o] == [
        ("send", "AAA", True, None), ("send", "BBB", False, None), ("send", "BBB", True, None),
        ("send", "CCC", False, None), ("close", "AAA", False, None)]
    assert [x["slip"] for x in o] == pytest.approx([6, 6, 4, 4, 2])
    assert [x["walked"] for x in o] == pytest.approx([HALF * 1e4] * 5)
    assert [x["booked"] for x in o] == [3.0, 5.0, 0.0, 2.0, None]
    assert [x["from"] for x in o] == ["book", "book", "stored", "stored", "stored"]
    assert [x["twin"] for x in o[:4]] == [True, True, False, False] and o[0]["all_in"] is None
    assert o[3]["all_in"] == pytest.approx((1 - 10.2 * (1 - 4e-4) / (10.0 * (1 - 2e-4))) * 1e4)
    assert [x["fee"] for x in o] == [False, False, True, False, True]


def test_a_size_that_is_not_the_plans_is_named_and_not_judged(world):
    def change(rows):
        rows[1]["answer"]["response"]["data"]["statuses"][0]["filled"]["totalSz"] = "1.0"
    edit(world / "paper" / g.BOOK / "live/log.jsonl", change)
    edit(world / "paper" / g.BOOK / "live/costs.jsonl", lambda rows: rows[0].update(filled=1.0))
    o, _ = g.match(g.read(world))
    assert [x["why"] for x in o] == [None, None, "size is not the position's", None, None]


def test_an_order_without_a_fill_or_against_the_cost_file_is_named(world):
    def change(rows):
        rows[0]["answer"]["response"]["data"]["statuses"][1] = {"error": "no liquidity"}
    edit(world / "paper" / g.BOOK / "live/log.jsonl", change)
    edit(world / "paper" / g.BOOK / "live/costs.jsonl", lambda rows: rows[1].update(side="buy"))
    o, _ = g.match(g.read(world))
    assert o[1]["why"] == "no fill" and o[3]["why"] == "log and costs disagree"


def test_without_a_book_the_slippage_is_not_measured_and_the_wait_takes_it(world):
    p = world / f"perps_books/hyperliquid/{D2}.parquet"
    df = pl.read_parquet(p)
    df.filter((pl.col("coin") != "AAA") | (pl.col("collected_us") < g.day_at(D2, 6, 30))).write_parquet(p)
    o = g.run(world, draws=50)
    x, d = o["orders"][0], o["days"][0]
    assert (x["slip"], x["walked"], x["from"]) == (None, None, "none") and o["bands"]["orders"] == 3
    assert "no book" in d["marks"] and d["rest"] == pytest.approx(0, abs=1e-6)


def test_a_missing_funding_hour_is_not_a_zero(world):
    p = world / "free/perps_all/hyperliquid/funding/AAA.parquet"
    pl.read_parquet(p).filter(pl.col("ts_us") != g.day_at(D3, 12, 0)).write_parquet(p)
    with pytest.raises(KeyError):
        g.run(world, draws=10)


def test_the_paper_mid_comes_back_from_the_limit():
    for buy in (True, False):
        lim = hx.limit_price(123.45, buy, 2)
        assert g.paper_mid({"limit_px": lim, "side": "buy" if buy else "sell"}) == pytest.approx(123.45, rel=1e-4)


def B(value, lo, hi, orders=40, days=9, w=(5.0, 5.4, 5.9)):
    return {"orders": orders, "days": days, "median": {"value": value, "lo": lo, "hi": hi},
            "wmean": dict(zip(("value", "lo", "hi"), w))}


@pytest.mark.parametrize("b,want", [
    (B(2.0, -1, 4.99), "paper costs hold"), (B(2.0, -1, 5.0), "too few to tell"), (B(2.1, 0.1, 9), "paper is too cheap"),
    (B(2.1, 0.0, 9), "too few to tell"), (B(-3, -9, 0), "paper costs hold"), (B(1, 0, 2, orders=29), "too few to tell"),
    (B(9, 5, 12, days=5), "too few to tell")])
def test_the_registered_reading(b, want):
    assert g.reading(b) == want


@pytest.mark.parametrize("w,n,want", [
    ((5.5, 4.5, 7), 40, "supports"), ((5.5, 4.0, 7), 40, "too few orders to tell"), ((2, 1, 5.0), 40, "contradicts"),
    ((8, 6, 9), 40, "contradicts"), ((8, 6, 9), 29, "too few orders to tell")])
def test_the_line_on_the_c2_proposal(w, n, want):
    assert g.c2_line(B(1, 0, 2, orders=n, w=w)) == want


def test_the_band_draws_whole_days_and_is_repeatable():
    rows = [{"day": f"d{i}", "slip": float(i), "booked": 0.0, "share": 0.1} for i in range(8) for _ in range(5)]
    b = g.bands(rows, 500)
    assert b == g.bands(rows, 500) and (b["orders"], b["days"]) == (40, 8)
    assert b["median"]["lo"] < 3.5 < b["median"]["hi"] and b["median"]["value"] == 3.5
    one = g.bands([r for r in rows if r["day"] == "d3"], 50)["median"]
    assert (one["lo"], one["hi"]) == (3.0, 3.0)                             # a single day has no spread to show
    assert g.bands([]) == {"orders": 0, "days": 0} and g.reading(g.bands([])) == "too few to tell"


# ---------------------------------------------------------------- the files are public

PRIVATE = {
    "an amount of money": r"(?i)\d[\d.,]*\s*(usd|usdc|eur|dollars?|euros?)\b|[$€]\s*\d",
    "an address or hash": r"0x[0-9a-fA-F]{6,}",
    "an order id, nonce or time stamp": r"(?<![\d.])\d{7,}(?!\d)",
    "a field of the records": r"(?i)\b(oid|totalSz|avgPx|limit_px|account_?value|equity_usd|fee_usd|start_usd|ts_ms)\b",
    "an e-mail or internet address": r"[\w.+-]+@[\w-]+\.\w+|\b\d{1,3}(\.\d{1,3}){3}\b",
}


def leaks(text: str) -> list[str]:
    return [f"{k}: {m.group(0)}" for k, p in PRIVATE.items() for m in [re.search(p, text)] if m]


def test_the_written_files_hold_nothing_private():
    files = sorted(RESULTS.glob("hl_pilot_gap*"))
    assert {"hl_pilot_gap.md", "hl_pilot_gap_prereg.md"} <= {f.name for f in files}
    for f in files:
        text = f.read_text(encoding="utf-8")
        if f.name.endswith("_prereg.md"):
            text = text.replace("`fee_usd`", "")                            # it names the column it reads, no value
        assert leaks(text) == [], f.name


def test_the_check_finds_what_it_looks_for():
    for bad in ("the base is 512.30 USD", "0xabcdef0123", "order 77000001", "avgPx", "a@b.de", "10.1.2.3", "$ 40", "12 EUR"):
        assert leaks(bad), bad


def test_the_page_carries_nothing_of_the_account(world):
    """What run() hands out and markdown() writes: no note, no size, price, value or base of the made up account."""
    o = g.run(world, draws=50)
    page = g.markdown(o)
    assert leaks(page) == [] and "private note" not in page + json.dumps(o)
    R = g.read(world)
    _, base = g.match(R)
    secret = {base, 60.0, *(r["value"] for r in R["log"] if "value" in r)}
    for a in [r["answer"] for r in R["log"] if "answer" in r]:
        secret |= {x for f in g.fills_of(a) for x in (f["size"], f["px"])}

    def numbers(x):
        if isinstance(x, dict):
            return [n for v in x.values() for n in numbers(v)]
        if isinstance(x, list):
            return [n for v in x for n in numbers(v)]
        return [x] if isinstance(x, float) else []
    assert not [n for n in numbers(o) for s in secret if abs(n - s) < 1e-9 * s]
