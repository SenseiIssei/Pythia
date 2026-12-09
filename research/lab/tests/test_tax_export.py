"""lab.ops.tax_export: a book's fills and funding as a German CSV in EUR (FIFO, ECB rate, a missing rate empty)."""

import csv
import json
from datetime import datetime, timezone

import pytest

from lab.ops import tax_export as t

JOURNAL = ("date,equity,equity_usd,gross_ret_pct,funding_pct,paper_cost_bps,entry_hour_utc\n"
           "2026-11-02,10000,100.0,0,0,9.0,6\n"
           "2026-11-03,10000,101.0,1.0,-0.5,4.5,6\n"
           "2026-11-04,10000,100.5,-0.5,0.2,0,6\n")


def order(coin, side, size, notional, slip=None):
    o = {"coin": coin, "side": side, "size": str(size), "limit_px": "0", "tif": "Ioc", "reduce_only": False,
         "notional_usd": notional}
    return o if slip is None else o | {"slip_from": "book", "slip_bps": slip}


@pytest.fixture
def book(tmp_path):
    """A 100 USD Hyperliquid paper book: buys 10 BTC-units at 2, sells 4 at 3 (a partial close) and 10 more at 3
    (closes the rest and opens a short of 4); funding on both later runs."""
    f = tmp_path / "paper" / "hl_fix"
    (f / "orders").mkdir(parents=True)
    (f / "journal.csv").write_text(JOURNAL)
    (f / "state.json").write_text(json.dumps({"start_usd": 100.0}))
    (f / "orders" / "2026-11-02.json").write_text(json.dumps({"orders": [order("X", "buy", 10, 20.0)]}))
    (f / "orders" / "2026-11-03.json").write_text(json.dumps({"orders": [order("X", "sell", 4, 12.0, 10.0)]}))
    (f / "orders" / "2026-11-04.json").write_text(json.dumps({"orders": [order("X", "sell", 10, 30.0, 0.0)]}))
    fx = tmp_path / "fx.csv"
    fx.write_text("date,eurusd\n2026-11-02,1.25\n2026-11-03,1.5\n")       # no fixing covers 2026-11-04
    return f, fx


def read(path):
    return list(csv.DictReader(path.open(encoding="utf-8-sig"), delimiter=";"))


def ap(x):
    return pytest.approx(x, abs=1e-6)                                   # the CSV keeps 6 decimals


def d(x):
    return float(x.replace(",", ".")) if x else None


def test_partial_close_funding_and_a_missing_rate(book, tmp_path):
    f, fx = book
    rows = t.csv_rows(t.ledger(t.order_book_events(f, "hl_fix"), t.Rates([fx])), 2026)
    out = tmp_path / "x.csv"
    t.write(rows, out)
    got = read(out)
    trades = [r for r in got if r["Art"] == "Trade"]
    assert [(r["Richtung"], r["Position"], d(r["Menge"])) for r in trades] == [
        ("Kauf", "Long eröffnen", 10), ("Verkauf", "Long schließen", 4), ("Verkauf", "Long schließen", 6),
        ("Verkauf", "Short eröffnen", 4)]
    # the first day has no slip_bps: the journal's cost of the day (9 bps of 100 USD) on its one order
    assert d(trades[0]["Gebühr (USD)"]) == ap(0.09)
    assert d(trades[0]["Gebühr (EUR)"]) == ap(0.09 / 1.25)
    # partial close: 4 x (3 - 2) USD; in EUR each leg at its own day's rate
    assert d(trades[1]["realisierter Gewinn (USD)"]) == ap(4.0)
    assert d(trades[1]["realisierter Gewinn (EUR)"]) == ap(4 * (3 / 1.5 - 2 / 1.25))
    assert d(trades[1]["Gebühr (USD)"]) == ap(12.0 * (4.5e-4 + 10e-4))
    assert trades[1]["Kursdatum"] == "2026-11-03" and "EZB" in trades[1]["Kursquelle"]
    # 2026-11-04: no file covers it, the cells stay empty and the Hinweis names the file
    assert d(trades[2]["realisierter Gewinn (USD)"]) == ap(6.0)
    assert trades[2]["realisierter Gewinn (EUR)"] == "" and trades[2]["EUR/USD"] == ""
    assert "kein EZB-Kurs für 2026-11-04" in trades[2]["Hinweis"] and "fx.csv bis 2026-11-03" in trades[2]["Hinweis"]
    assert d(trades[2]["Gebühr (USD)"]) + d(trades[3]["Gebühr (USD)"]) == ap(30 * 4.5e-4)
    fund = [r for r in got if r["Art"] == "Funding"]
    assert [d(r["Funding (USD)"]) for r in fund] == ap([-0.5, 0.2 * 101.0 / 100])
    assert d(fund[0]["Funding (EUR)"]) == ap(-0.5 / 1.5) and fund[1]["Funding (EUR)"] == ""
    sums = {r["Instrument"]: r for r in got if r["Art"] == "Summe 2026"}
    assert d(sums["X"]["realisierter Gewinn (USD)"]) == ap(10.0)
    assert sums["X"]["realisierter Gewinn (EUR)"] == "" and "2 ohne EZB-Kurs" in sums["X"]["Hinweis"]
    assert d(sums["Alle Instrumente"]["Funding (USD)"]) == ap(-0.5 + 0.202)
    assert d(sums["Alle Instrumente"]["Gebühr (USD)"]) == ap(0.09 + 0.0174 + 0.0135)
    assert {r["Papier/Live"] for r in got} == {"Papier"} and {r["Buch"] for r in got} == {"hl_fix"}


def test_with_every_rate_the_sums_are_in_eur_and_match_the_journal(book, tmp_path):
    f, fx = book
    fx.write_text("date,eurusd\n2026-11-02,1.25\n2026-11-03,1.5\n2026-11-04,1.0\n")
    rows = t.csv_rows(t.ledger(t.order_book_events(f, "hl_fix"), t.Rates([fx])), 2026)
    s = rows[-1]
    assert s["Instrument"] == "Alle Instrumente" and s["Hinweis"] == "6 Zeilen"
    assert d(s["Funding (EUR)"]) == ap(-0.5 / 1.5 + 0.202)
    assert d(s["realisierter Gewinn (EUR)"]) == ap(4 * (2 - 1.6) + 6 * (3 - 1.6))
    # the journal's cost of every run, in USD
    assert d(s["Gebühr (EUR)"]) == ap(0.09 / 1.25 + 0.0174 / 1.5 + 0.0135 / 1.0)
    assert rows[0]["Datum (Berlin)"] == "2026-11-02T07:00:00+01:00" and rows[0]["Datum (UTC)"] == "2026-11-02T06:00:00Z"
    assert t.csv_rows(t.ledger(t.order_book_events(f, "hl_fix"), t.Rates([fx])), 2025) == []


def test_rates_take_the_last_fixing_before_a_weekend_and_read_the_ecb_file(tmp_path):
    ecb = tmp_path / "eurofxref-hist.csv"
    ecb.write_text("Date,USD,JPY,\n2026-11-30,1.0894,173.91,\n2026-11-27,1.0957,174.81,\n2026-11-26,N/A,1,\n")
    r = t.Rates([tmp_path / "gone.csv", ecb])
    assert r.on("2026-11-29") == (1.0957, "EZB-Referenzkurs (eurofxref-hist.csv)", "2026-11-27")
    assert r.on("2026-11-30")[0] == 1.0894
    assert r.on("2026-12-01") is None and r.on("2026-11-20") is None     # after the file; a hole of over 4 days
    assert "gone.csv fehlt" in r.why("2026-12-01")


def test_a_year_is_the_berlin_year():
    ts = int(datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc).timestamp() * 1000)
    ev = [t.event(ts, "fill", "BTC", "Hyperliquid", "b", "Live", True, "buy", 1, 10)]
    rows = t.ledger(ev, t.Rates([]))
    assert rows[0]["year"] == 2027
    assert t.csv_rows(rows, 2027)[0]["Datum (Berlin)"].startswith("2027-01-01T00:30")


def test_live_record_in_the_engine_format(tmp_path):
    """tax.rs fills.jsonl: a posted fee folds into its trade, a damaged line is counted, a spot sell without a
    lot has no gain, perps count long and short."""
    def rec(ts, side, qty, price, fee, oid, venue="crypto", sym="ETH/USD", strat="s1", **kw):
        return json.dumps({"ts": ts, "venue": venue, "marketId": f"{venue}:{sym}", "symbol": sym, "side": side,
                           "qty": qty, "price": price, "fee": fee, "strategyId": strat, "orderId": oid, **kw})
    day = 1_793_000_000_000
    p = tmp_path / "fills.jsonl"
    p.write_text("\n".join([
        rec(day, "buy", 1.0, 2000.0, 0.0, "a"),
        rec(day + 1000, "buy", 0.0025, 2000.0, 5.0, "a", kind="fee"),
        rec(day + 86_400_000, "sell", 1.5, 2200.0, 1.0, "b"),
        rec(day, "sell", 2.0, 10.0, 0.1, "c", venue="perps", sym="SOL"),
        rec(day, "buy", 1.0, 10.0, 0.1, "x", strat="other"),
        '{"ts": 1, "qty": 0}', ""]) + "\n")
    ev, bad = t.live_events(p, "s1", "Hyperliquid")
    assert bad == 1 and len(ev) == 3
    buy = next(e for e in ev if e["side"] == "buy")
    assert buy["qty"] == ap(0.9975) and buy["fee"] == ap(5.0) and buy["mode"] == "Live"
    rows = t.ledger(ev, t.Rates([]))
    eth = [r for r in rows if r["e"]["instrument"] == "ETH"]
    assert eth[1]["gain"] == ap(0.9975 * 200) and eth[1]["pos"] == ""
    assert eth[2]["gain"] is None and "ohne Kauf im Record" in eth[2]["notes"][-1]
    assert eth[1]["fee"] + eth[2]["fee"] == ap(1.0)
    sol = [r for r in rows if r["e"]["instrument"] == "SOL"]
    assert sol[0]["pos"] == "Short eröffnen" and sol[0]["e"]["venue"] == "Hyperliquid"
    out = t.csv_rows(rows, 2026)
    assert {r["Papier/Live"] for r in out if r["Art"] == "Trade"} == {"Live"}


def test_index_books_give_funding_and_cost_rows_without_fills(tmp_path):
    f = tmp_path / "paper" / "carry"
    f.mkdir(parents=True)
    (f / "journal.csv").write_text("date,equity,gross_ret_pct,funding_pct,paper_cost_bps\n"
                                   "2026-11-02,9990.0,0,0,10.0\n2026-11-03,10089.9,0.5,0.5,0\n")
    ev, src = t.events_of("carry", root=tmp_path)
    assert "ohne Einzelfills" in src
    assert [(e["kind"], round(e["fee"], 4), round(e["funding"], 4)) for e in ev] == [
        ("cost", 10.0, 0.0), ("funding", 0.0, 49.95)]
    assert t.events_of("nope", root=tmp_path)[0] == []


def test_main_writes_the_csv(book, tmp_path, monkeypatch):
    f, fx = book
    monkeypatch.setattr(t, "ROOT", tmp_path)
    monkeypatch.setattr(t, "FX_FILES", [])
    monkeypatch.setattr(t, "events_of", lambda book, fills=None, exchange="": (t.order_book_events(f, book), "fix"))
    out = tmp_path / "o" / "hl_fix_2026.csv"
    assert t.main(["--book", "hl_fix", "--year", "2026", "--out", str(out), "--fx", str(fx)]) == 0
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and raw.decode("utf-8-sig").splitlines()[0] == ";".join(t.COLUMNS)
    assert "\u2014" not in raw.decode("utf-8-sig")
