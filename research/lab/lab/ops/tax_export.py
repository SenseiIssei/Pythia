"""A book's fills and funding payments as one CSV in EUR for a German tax adviser. Data only, no tax advice.

  python -m lab.ops.tax_export --book m4_hl_small --year 2026 [--out <path>] [--fx <csv>]... [--fills <jsonl>]

One row per fill and one per funding payment, then a yearly summary per instrument (Art "Summe <year>"):
  Datum (Berlin), Datum (UTC)   ISO; the tax year and the rate's day are the Berlin date (as crates/pythia-core
                                src/tax.rs does it)
  Richtung, Position            Kauf/Verkauf; on perps Long/Short eröffnen/schließen (an order that crosses zero
                                is two rows: the close, then the open)
  Menge, Preis (USD)            the fill
  Gebühr, Funding               USD and EUR; funding received is positive, paid negative
  realisierter Gewinn           FIFO per instrument over the whole record (lots opened before the year count), the
                                price difference only, without fees and funding (their own columns); in EUR each leg
                                at its own day's rate
  EUR/USD, Kursquelle, Kursdatum  the ECB reference rate (USD per EUR) of the Berlin date or the last fixing before
                                it (weekend, holiday; at most MAX_GAP_DAYS back). A date no file covers gets an empty
                                EUR cell and a Hinweis naming the files and where they end; never a guess. The
                                summary's EUR sum stays empty when one of its rows has none.

Rates: results/smallaccount_r10_eurusd.csv and results/etf_books_eq1_eurusd.csv (date,eurusd), plus every --fx file:
the same format or the ECB's own eurofxref-hist.csv (Date,USD,...; www.ecb.europa.eu, "euro foreign exchange
reference rates", full history), which covers every day up to its download.

Inputs, by what the book keeps:
  orders/<date>.json + journal  m4_hl_small: every paper fill (dry-run order). Price = the mid the book filled at
                                (notional_usd / size, the notional rounded to a cent); Gebühr = what the book
                                charged: Hyperliquid's taker 4.5 bps plus the order's slip_bps (without slip_bps,
                                the first two days, the journal's cost of the day split by notional). Funding: the
                                book books it per run over all positions, so one row a run, Instrument "Alle
                                Positionen". Time: the run's hour (entry_hour_utc).
  journal only                  perps_neutral, funding_carry, m4_perps, picks_ls_v2: index books on 10,000 with
                                weights, no single fills. One row a day for funding (funding_pct or funding_pnl) and
                                one for costs (paper_cost_bps), in the index's USD; no realised gain.
  --fills <fills.jsonl>         the engine's live record (tax.rs FillRecord: ts, venue, marketId, symbol, side, qty,
                                price, fee, strategyId, orderId, kind), the rows whose strategyId is --book (all
                                with --book all); a posted fee (kind "fee") is folded into its trade like tax.rs
                                fold_fees. Handelsplatz as tax.rs: Alpaca, Polymarket, else --exchange. Venue
                                "perps" counts Long/Short, the rest spot (a sell without a lot: no gain, a Hinweis).
                                The record holds no funding.

The file is ';'-separated with a decimal comma and a BOM (German Excel opens it as is). Paper rows say "Papier".
Default out: <data>/reports/tax_export/<book>_<year>.csv. Reads only; writes the one CSV.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ..data import ROOT, WRITE_ROOT

BERLIN = ZoneInfo("Europe/Berlin")
LAB = Path(__file__).resolve().parents[2]
FX_FILES = [LAB / "results" / "smallaccount_r10_eurusd.csv", LAB / "results" / "etf_books_eq1_eurusd.csv"]
MAX_GAP_DAYS = 4                # Good Friday to Easter Monday; a longer gap is a hole in the file, not a holiday
HL_TAKER = 4.5e-4               # lab.paper.m4_hl_small.TAKER
INDEX_START = 10_000.0
VENUES = {"m4_hl_small": "Hyperliquid", "m4_perps": "Kraken Futures", "funding_carry": "Kraken Futures",
          "perps_neutral": "Kraken Futures", "picks_ls_v2": "Binance Futures"}
ALL = "Alle Positionen"
EPS = 1e-12
COLUMNS = ["Art", "Datum (Berlin)", "Datum (UTC)", "Instrument", "Handelsplatz", "Richtung", "Position", "Menge",
           "Preis (USD)", "Gebühr (USD)", "Gebühr (EUR)", "Funding (USD)", "Funding (EUR)",
           "realisierter Gewinn (USD)", "realisierter Gewinn (EUR)", "EUR/USD", "Kursquelle", "Kursdatum", "Buch",
           "Papier/Live", "Hinweis"]


# ---------------------------------------------------------------- ECB rates

def read_fx(path: Path) -> dict[str, float]:
    """{YYYY-MM-DD: USD per EUR} of a date,eurusd file or the ECB's eurofxref-hist.csv; {} when it is missing."""
    try:
        rows = list(csv.reader(Path(path).read_text(encoding="utf-8-sig").splitlines()))
    except OSError:
        return {}
    if not rows:
        return {}
    head = [h.strip() for h in rows[0]]
    di = head.index("Date") if "Date" in head else head.index("date")
    vi = head.index("USD") if "USD" in head else head.index("eurusd")
    out = {}
    for r in rows[1:]:
        try:
            d, v = r[di].strip(), float(r[vi])
        except (IndexError, ValueError):
            continue                                # "N/A" on a day without a fixing
        if v > 0:
            out[d] = v
    return out


class Rates:
    """The ECB fixings of every file; on(day) -> (rate, source, fixing day) or None, with why()."""

    def __init__(self, paths: list[Path]):
        self.by_day: dict[str, tuple[float, str]] = {}
        self.ends: list[str] = []
        for p in paths:
            fx = read_fx(p)
            self.ends.append(f"{Path(p).name} bis {max(fx)}" if fx else f"{Path(p).name} fehlt oder ist leer")
            for d, v in fx.items():
                self.by_day.setdefault(d, (v, f"EZB-Referenzkurs ({Path(p).name})"))
        self.days = sorted(self.by_day)

    def on(self, day: str) -> tuple[float, str, str] | None:
        if not self.days or day > self.days[-1]:
            return None
        d0 = date.fromisoformat(day)
        for k in range(MAX_GAP_DAYS + 1):
            d = (d0 - timedelta(days=k)).isoformat()
            if d in self.by_day:
                v, src = self.by_day[d]
                return v, src, d
        return None

    def why(self, day: str) -> str:
        return (f"kein EZB-Kurs für {day}: {', '.join(self.ends) or 'keine Kursdatei'}; fehlt: eine Datei, die "
                f"{day} abdeckt (eurofxref-hist.csv der EZB mit --fx)")


# ---------------------------------------------------------------- events

def event(ts_ms: int, kind: str, instrument: str, venue: str, book: str, mode: str, perp: bool, side: str = "",
          qty: float = 0.0, price: float = 0.0, fee: float = 0.0, funding: float = 0.0, note: str = "") -> dict:
    return {"ts": int(ts_ms), "kind": kind, "instrument": instrument, "venue": venue, "book": book, "mode": mode,
            "perp": perp, "side": side, "qty": float(qty), "price": float(price), "fee": float(fee),
            "funding": float(funding), "note": note}


def _ms(day: str, hour: int = 0) -> int:
    return int(datetime.fromisoformat(day).replace(hour=hour, tzinfo=timezone.utc).timestamp() * 1000)


def _f(x, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def journal(folder: Path) -> list[dict]:
    p = folder / "journal.csv"
    return list(csv.DictReader(p.open(newline="", encoding="utf-8"))) if p.exists() else []


def order_book_events(folder: Path, book: str) -> list[dict]:
    """m4_hl_small: one event per dry-run order (orders/<date>.json) and one funding event per journal run."""
    venue = VENUES.get(book, "Hyperliquid")
    st = json.loads((folder / "state.json").read_text()) if (folder / "state.json").exists() else {}
    prev = _f(st.get("start_usd"), 0.0)
    out = []
    for r in journal(folder):
        day, hour = r["date"], int(_f(r.get("entry_hour_utc"), 0))
        ts = _ms(day, hour)
        cost = _f(r.get("paper_cost_bps")) * prev / 1e4                 # the book's cost / start_eq of the run
        funding = _f(r.get("funding_pct")) * prev / 100                  # received positive
        if abs(funding) > EPS:
            out.append(event(ts, "funding", ALL, venue, book, "Papier", True, funding=funding,
                             note="Funding des Laufs über alle Positionen (je Coin nicht im Journal)"))
        f = folder / "orders" / f"{day}.json"
        orders = (json.loads(f.read_text()).get("orders") or []) if f.exists() else []
        n = [_f(o.get("notional_usd")) for o in orders]
        known = all("slip_bps" in o for o in orders)
        for o, notional in zip(orders, n):
            q = _f(o.get("size"))
            if not q > 0:
                continue
            if known:
                fee = notional * (HL_TAKER + _f(o.get("slip_bps")) / 1e4)
                note = "Papier: Gebühr = Taker 4,5 bps + Slippage"
            else:
                fee = cost * notional / sum(n) if sum(n) > 0 else 0.0
                note = "Papier: Gebühr = Kosten des Tages laut Journal, nach Notional verteilt"
            out.append(event(ts, "fill", o["coin"], venue, book, "Papier", True, o["side"], q, notional / q, fee,
                             note=note + "; Preis = Mitte (Notional/Menge)"))
        prev = _f(r.get("equity_usd"), prev)
    return out


def index_book_events(folder: Path, book: str) -> list[dict]:
    """A weight book on 10,000 without single fills: a funding and a cost event per journal day."""
    venue = VENUES.get(book, "Papier")
    note = f"Indexbuch auf {INDEX_START:,.0f} (Index-USD), keine Einzelfills im Journal".replace(",", ".")
    out, prev = [], INDEX_START
    for r in journal(folder):
        ts = _ms(r["date"], int(_f(r.get("entry_hour_utc"), 0)))
        eq = _f(r.get("equity"), prev)
        if "funding_pct" in r:
            funding = _f(r["funding_pct"]) * prev / 100
        else:
            funding = _f(r.get("funding_pnl"))
        if abs(funding) > EPS:
            out.append(event(ts, "funding", ALL, venue, book, "Papier", True, funding=funding, note=note))
        pc = _f(r.get("paper_cost_bps")) / 1e4
        if pc > 0 and pc < 1:
            out.append(event(ts, "cost", ALL, venue, book, "Papier", True, fee=eq * pc / (1 - pc), note=note))
        prev = eq
    return out


def fold_fees(recs: list[dict]) -> list[dict]:
    """tax.rs fold_fees: a posted fee (kind "fee") merges into the latest trade of its order id and market."""
    out: list[dict] = []
    for r in recs:
        if r.get("kind") == "fee":
            t = next((t for t in reversed(out) if t.get("kind", "fill") == "fill"
                      and t.get("orderId") == r.get("orderId") and t.get("marketId") == r.get("marketId")), None)
            if t is not None:
                qty = t["qty"] - r["qty"] if t["side"] == "buy" else t["qty"] + r["qty"]
                if qty > EPS:
                    t["qty"], t["fee"] = qty, t["fee"] + r["fee"]
                    continue
        out.append(dict(r))
    return out


def live_events(path: Path, book: str, exchange: str) -> tuple[list[dict], int]:
    """The engine's live record (tax.rs fills.jsonl) of one strategy (or all): (events, damaged lines)."""
    recs, bad = [], 0
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            r["qty"], r["price"], r["fee"] = float(r["qty"]), float(r["price"]), float(r["fee"])
            ok = (r["qty"] >= 0 and r["fee"] > 0) if r.get("kind") == "fee" else r["qty"] > 0
            if not (ok and r["price"] >= 0 and r["side"] in ("buy", "sell")):
                raise ValueError(line)
        except (ValueError, KeyError, TypeError):
            bad += 1
            continue
        if book in ("all", r.get("strategyId")):
            recs.append(r)
    out = []
    for r in fold_fees(sorted(recs, key=lambda r: int(r["ts"]))):
        venue = {"alpaca": "Alpaca", "polymarket": "Polymarket"}.get(r.get("venue"), exchange)
        sym = str(r.get("symbol", ""))
        inst = sym.split("/")[0] if "/" in sym else sym
        if r.get("kind") == "fee":
            out.append(event(r["ts"], "cost", inst, venue, r.get("strategyId", book), "Live", r.get("venue") == "perps",
                             fee=r["fee"],
                             note=f"nachträgliche Gebühr ohne Trade im Record ({r.get('orderId', '')})"))
            continue
        out.append(event(r["ts"], "fill", inst, venue, r.get("strategyId", book), "Live", r.get("venue") == "perps",
                         r["side"], r["qty"], r["price"], r["fee"], note=f"Order {r.get('orderId', '')}"))
    return out, bad


# ---------------------------------------------------------------- FIFO and rows

def berlin_day(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000, BERLIN).date().isoformat()


def _iso(ts_ms: int) -> tuple[str, str]:
    t = datetime.fromtimestamp(ts_ms / 1000, timezone.utc)
    return t.astimezone(BERLIN).isoformat(timespec="seconds"), t.strftime("%Y-%m-%dT%H:%M:%SZ")


def ledger(events: list[dict], rates: Rates) -> list[dict]:
    """Every event as rows (an order crossing zero is two), FIFO per instrument, EUR at each day's rate."""
    lots: dict[str, deque] = {}
    rows = []
    for e in sorted(events, key=lambda e: e["ts"]):
        day = berlin_day(e["ts"])
        fx = rates.on(day)
        base = {"ts": e["ts"], "year": int(day[:4]), "e": e, "fx": fx, "notes": [e["note"]] if e["note"] else []}
        if fx is None:
            base["notes"].append(rates.why(day))
        if e["kind"] != "fill":
            rows.append(base | {"qty": 0.0, "fee": e["fee"], "funding": e["funding"], "pos": "", "gain": None,
                                "gain_eur": None})
            continue
        q = lots.setdefault(e["instrument"], deque())
        sign = 1 if e["side"] == "buy" else -1
        left, parts = e["qty"], []
        gain = gain_eur = 0.0
        closed = 0.0
        while left > EPS and q and q[0][0] * sign < 0:                    # closes lots of the other side
            lot = q[0]
            take = min(left, abs(lot[0]))
            held = 1 if lot[0] > 0 else -1
            gain += take * (e["price"] - lot[1]) * held
            if gain_eur is not None:
                gain_eur = None if (fx is None or lot[2] is None) else \
                    gain_eur + take * (e["price"] / fx[0] - lot[1] / lot[2]) * held
            lot[0] -= take * held
            left -= take
            closed += take
            if abs(lot[0]) <= EPS:
                q.popleft()
        if closed > EPS:
            parts.append((closed, ("Long schließen" if sign < 0 else "Short schließen") if e["perp"] else "", gain,
                          gain_eur))
        if left > EPS:
            if e["perp"] or sign > 0:
                q.append([left * sign, e["price"], fx[0] if fx else None])
                parts.append((left, ("Long eröffnen" if sign > 0 else "Short eröffnen") if e["perp"] else "", None,
                              None))
            else:
                parts.append((left, "", None, None))
                base["notes"].append(f"Verkauf von {left:g} ohne Kauf im Record: Anschaffung unbekannt, kein Gewinn")
        for qty, pos, g, ge in parts:
            share = qty / e["qty"]
            rows.append(base | {"qty": qty, "fee": e["fee"] * share, "funding": 0.0, "pos": pos, "gain": g,
                                "gain_eur": ge, "notes": list(base["notes"])})
    return rows


def num(x: float | None, nd: int = 6) -> str:
    """Decimal comma, nd decimals, trailing zeros dropped; None is an empty cell."""
    if x is None:
        return ""
    s = f"{x:.{nd}f}".rstrip("0").rstrip(".")
    return ("0" if s in ("", "-", "-0") else s).replace(".", ",")


def eur(usd: float, fx) -> float | None:
    return None if fx is None else usd / fx[0]


def csv_rows(rows: list[dict], year: int) -> list[dict]:
    """The year's rows as the CSV's columns, then the summary per instrument and over all."""
    out, sums = [], {}
    for r in rows:
        if r["year"] != year:
            continue
        e, fx = r["e"], r["fx"]
        berlin, utc = _iso(r["ts"])
        art = {"fill": "Trade", "funding": "Funding", "cost": "Gebühr"}[e["kind"]]
        fill = e["kind"] == "fill"
        out.append({"Art": art, "Datum (Berlin)": berlin, "Datum (UTC)": utc, "Instrument": e["instrument"],
                    "Handelsplatz": e["venue"], "Richtung": {"buy": "Kauf", "sell": "Verkauf"}.get(e["side"], ""),
                    "Position": r["pos"], "Menge": num(r["qty"], 10) if fill else "",
                    "Preis (USD)": num(e["price"], 10) if fill else "",
                    "Gebühr (USD)": num(r["fee"]) if r["fee"] else "",
                    "Gebühr (EUR)": num(eur(r["fee"], fx)) if r["fee"] else "",
                    "Funding (USD)": num(r["funding"]) if r["funding"] else "",
                    "Funding (EUR)": num(eur(r["funding"], fx)) if r["funding"] else "",
                    "realisierter Gewinn (USD)": num(r["gain"]), "realisierter Gewinn (EUR)": num(r["gain_eur"]),
                    "EUR/USD": num(fx[0], 6) if fx else "", "Kursquelle": fx[1] if fx else "",
                    "Kursdatum": fx[2] if fx else "", "Buch": e["book"], "Papier/Live": e["mode"],
                    "Hinweis": "; ".join(r["notes"])})
        for k in (e["instrument"], None):
            s = sums.setdefault(k, {"fee": 0.0, "funding": 0.0, "gain": 0.0, "fee_eur": 0.0, "funding_eur": 0.0,
                                    "gain_eur": 0.0, "no_rate": 0, "open_gain": 0, "rows": 0, "e": e})
            s["rows"] += 1
            s["fee"] += r["fee"]
            s["funding"] += r["funding"]
            s["gain"] += r["gain"] or 0.0
            if fx is None or (r["gain"] is not None and r["gain_eur"] is None):
                s["no_rate"] += 1
            else:
                s["fee_eur"] += r["fee"] / fx[0]
                s["funding_eur"] += r["funding"] / fx[0]
                s["gain_eur"] += r["gain_eur"] or 0.0
    for k in sorted((k for k in sums if k is not None), key=str.lower) + ([None] if sums else []):
        s = sums[k]
        ok = s["no_rate"] == 0
        out.append({"Art": f"Summe {year}", "Instrument": k if k is not None else "Alle Instrumente",
                    "Handelsplatz": s["e"]["venue"], "Gebühr (USD)": num(s["fee"]),
                    "Gebühr (EUR)": num(s["fee_eur"]) if ok else "", "Funding (USD)": num(s["funding"]),
                    "Funding (EUR)": num(s["funding_eur"]) if ok else "", "realisierter Gewinn (USD)": num(s["gain"]),
                    "realisierter Gewinn (EUR)": num(s["gain_eur"]) if ok else "", "Buch": s["e"]["book"],
                    "Papier/Live": s["e"]["mode"],
                    "Hinweis": f"{s['rows']} Zeilen"
                               + ("" if ok else f", {s['no_rate']} ohne EZB-Kurs: EUR-Summe leer")})
    return out


def write(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        wr = csv.DictWriter(fh, fieldnames=COLUMNS, delimiter=";", lineterminator="\n")
        wr.writeheader()
        for r in rows:
            wr.writerow({c: r.get(c, "") for c in COLUMNS})


def events_of(book: str, root: Path = ROOT, fills: Path | None = None, exchange: str = "Hyperliquid"
              ) -> tuple[list[dict], str]:
    """(events, what was read) of a book: the live record when --fills is given, else the paper folder."""
    if fills is not None:
        ev, bad = live_events(fills, book, exchange)
        return ev, f"{fills} ({bad} beschädigte Zeilen)" if bad else str(fills)
    folder = root / "paper" / book
    if (folder / "orders").is_dir():
        return order_book_events(folder, book), f"{folder}/orders und journal.csv"
    if (folder / "journal.csv").exists():
        return index_book_events(folder, book), f"{folder}/journal.csv (ohne Einzelfills)"
    return [], f"{folder}: kein Journal"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m lab.ops.tax_export")
    ap.add_argument("--book", required=True)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--fx", type=Path, action="append", default=[],
                    help="more ECB rate files (date,eurusd or Date,USD)")
    ap.add_argument("--fills", type=Path, help="the engine's live record (tax.rs fills.jsonl)")
    ap.add_argument("--exchange", default="Hyperliquid", help="Handelsplatz of live crypto and perps fills")
    a = ap.parse_args(argv)
    ev, src = events_of(a.book, fills=a.fills, exchange=a.exchange)
    if not ev:
        print(f"nothing to export: {src}", file=sys.stderr)
        return 1
    rates = Rates(FX_FILES + a.fx)
    rows = csv_rows(ledger(ev, rates), a.year)
    out = a.out or WRITE_ROOT / "reports" / "tax_export" / f"{a.book}_{a.year}.csv"
    write(rows, out)
    total = rows[-1] if rows and rows[-1]["Art"].startswith("Summe") else {}
    print(json.dumps({"book": a.book, "year": a.year, "read": src, "rows": len(rows), "out": str(out),
                      "fees_usd": total.get("Gebühr (USD)"), "funding_usd": total.get("Funding (USD)"),
                      "realised_usd": total.get("realisierter Gewinn (USD)"),
                      "realised_eur": total.get("realisierter Gewinn (EUR)"), "note": total.get("Hinweis")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
