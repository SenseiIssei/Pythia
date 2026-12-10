"""Weekly overview for the owner: real money, the forward records and when each is judged (one card, Mondays).

    python -m lab.ops.overview            build, write reports/overview/latest.json and .md, send the card
    python -m lab.ops.overview --print    print the card's text, write and send nothing

Reads only what other jobs wrote, never a key, never a venue:
  real money   the Hyperliquid pilot's reconcile.json (paper/m4_hl_5x5/live) and its paper twin's journal; the
               capital allocator's reports/capital/latest.json
  records      H2 HLP (paper/hlp/latest.json and journal), F1 stink bids (paper/stinkbid/latest.json) and the younger
               books C1, F2 and R3 (BOOKS), idea 11's (exec/light_shorts_paper), the health of
               the recorders hlp, hl_candles, hip3, hl_leaders (free/<source>/health.json)
  dates        each record's pre-registered judging day and the days left
A recorder whose newest row is older than its feed allows, or with errors, is named under "Achtung".
"""

from __future__ import annotations

import csv
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import notify

NAME = "overview"
DAY_MS = 86_400_000
HOUR_US = 3_600_000_000
FEEDS = {"hlp": ("HLP-Aufzeichnung", 3), "hl_candles": ("HL-Kerzen", 3), "hip3": ("HIP-3", 3),
         "hl_leaders": ("Bestenliste", 30)}                       # source: (label, max age in hours)
DATES = [("2026-12-16", "H2 HLP", "Aufzeichnung lückenlos und Buch noch drin: Vorschlag für echtes Geld"),
         ("2026-12-31", "C3 HIP-3", "Haltekosten, Abweichung zu QQQ/GLD, Spread"),
         ("2026-12-31", "C4 Bestenliste", "Signal gegen die nächsten 24 h"),
         ("2027-12-01", "F1 Stink-Bids", "mindestens 20 Füllungen, netto über 40 bps"),
         ("2027-12-03", "C1 Stink-Bids Coinbase", "mindestens 20 Füllungen"),
         ("2027-12-07", "F2 Stink-Bids 17 Coins", "netto über 40 bps"),
         ("2027-12-11", "Coinbase-Runde", "erster Blick auf alle 20 Bücher zusammen, mit Korrektur für 20 Versuche")]
# The younger forward books: (folder under paper/, label, the equity column of latest.json's row).
BOOKS = [("stinkbid_cb", "C1 Stink-Bids Coinbase", "equity_usd_intro"), ("stinkbid_f2", "F2 Stink-Bids 17 Coins", "equity_usd"),
         ("weekend_fade", "R3 Rohstoff-Wochenende", "equity_usd")]


def L(lead: str, text: str) -> notify.Line:
    return notify.Line(text, lead or None)


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def journal(p: Path) -> list[dict]:
    try:
        with p.open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def week_change(rows: list[dict], col: str, key: str, today: str) -> tuple[float | None, float | None]:
    """The newest value and its change against the newest row at least 7 days older."""
    vals = [(r.get(key, ""), _num(r.get(col))) for r in rows if _num(r.get(col)) is not None]
    if not vals:
        return None, None
    last = vals[-1][1]
    cut = (date.fromisoformat(today) - date.resolution * 7).isoformat()
    old = [v for d, v in vals if d <= cut]
    return last, (last - old[-1]) if old else None


def pilot(root: Path, today: str) -> list[notify.Line]:
    d = root / "paper" / "m4_hl_5x5"
    rec = notify.read_json(d / "live" / "reconcile.json") or {}
    val = _num(rec.get("value"))
    pos = len([c for c, n in (rec.get("notional") or {}).items() if _num(n)])
    eq, ch = week_change(journal(d / "journal.csv"), "equity_usd", "date", today)
    out = [L("Pilot M4 5/5 auf Hyperliquid:",
                       f"Konto {val:.2f} USD, {pos} Positionen" if val else "noch kein Geld auf dem Konto")]
    if eq is not None:
        out.append(L("Papier-Zwilling:", f"{eq:.2f} USD" + (f", Woche {ch:+.2f} USD" if ch is not None
                                                                      else "")))
    cap = notify.read_json(notify.reports_root() / "capital" / "latest.json") or {}
    if cap:
        out.append(L("Allocator:", f"{'LIVE' if cap.get('mode') == 'live' else 'Papier'}, Budget "
                               f"{cap.get('budget_eur', 0):g} EUR, vergeben {cap.get('used_eur', 0):g} EUR"))
    return out


def light_shorts(root: Path) -> notify.Line:
    """Idea 11's book on Alpaca's paper account (lab.exec.light_shorts_paper), from its ledger."""
    s = notify.read_json(root / "exec" / "light_shorts_paper" / "state.json")
    marks = (s or {}).get("marks") or []
    if not marks:
        return L("Idee 11, Alpaca-Papierkonto:", "wartet auf den ersten Handel am Monatsende")
    last, val = marks[-1], next((m["value"] for m in reversed(marks) if _num(m.get("value")) is not None), None)
    return L("Idee 11, Alpaca-Papierkonto:", f"{len(marks)} Monatsumbauten, zuletzt {last['day']}, "
             f"{len(last.get('held') or {})} Aktien" + (f", {_num(val):.2f} von 500 USD" if val is not None else "")
             + (f"; gestoppt ({s['stopped']})" if s.get("stopped") else ""))


def records(root: Path, today: str) -> list[notify.Line]:
    out = []
    h = (notify.read_json(root / "paper" / "hlp" / "latest.json") or {}).get("row")
    if h:
        rows = journal(root / "paper" / "hlp" / "journal.csv")
        eq, ch = week_change(rows, "equity_usd", "day", today)
        blind = sum(1 for r in rows[-7:] if str(r.get("blind")) == "True")
        state = {"in": "drin", "exiting": "steigt aus", "out": "draußen"}.get(h["status"], h["status"])
        out.append(L("H2 HLP:", f"{state}, {h['equity_usd']:.2f} USD"
                               + (f" (Woche {ch:+.2f})" if ch is not None else "")
                               + f", Rückgang {h['dd']:.1%}, schlechteste 24 h {h['worst_24h']:.1%}"
                               + (f", {blind} blinde Tage" if blind else "") + (f"; {h['why']}" if h.get("why") else "")))
    s = (notify.read_json(root / "paper" / "stinkbid" / "latest.json") or {}).get("row")
    if s:
        out.append(L("F1 Stink-Bids:", f"{s['equity_usd']:.2f} USD, {s['closed']} geschlossen, {s['open']} "
                               f"offen; Binance-Zwilling {s['twin_closed']} geschlossen"))
    for book, label, key in BOOKS:
        s = (notify.read_json(root / "paper" / book / "latest.json") or {}).get("row") or {}
        if _num(s.get(key)) is not None:
            out.append(L(f"{label}:", f"{_num(s[key]):.2f} USD, {s.get('closed', 0)} geschlossen, "
                                      f"{s.get('open', 0)} offen"))
    out.append(light_shorts(root))
    rt = notify.round_text(notify.read_json(notify.reports_root() / "forward" / "latest.json"), "de")
    if rt is not None:
        out.append(L("Coinbase-Runde:", rt))
    return out


def feeds(root: Path, now: int) -> tuple[list[notify.Line], list[notify.Line]]:
    ok, bad = [], []
    free = root / "free"
    for src, (label, max_h) in FEEDS.items():
        hj = notify.read_json(free / src / "health.json")
        if not hj:
            bad.append(L(f"{label}:", "keine Aufzeichnung gefunden"))
            continue
        tabs = hj.get("tables") or {}
        last = min((t.get("last_ts_us") or 0 for t in tabs.values()), default=0)
        age_h = (now * 1000 - last) / HOUR_US if last else None
        gaps = sum(int(t.get("gaps") or 0) for t in tabs.values())
        rows = sum(int(t.get("rows") or 0) for t in tabs.values())
        text = f"{rows} Zeilen, {gaps} Lücken in 7 Tagen"
        if hj.get("errors") or age_h is None or age_h > max_h + 1:
            why = "; ".join(f"{k}: {v}" for k, v in (hj.get("errors") or {}).items())[:160]
            bad.append(L(f"{label}:", f"zuletzt vor {age_h:.0f} h" if age_h is not None else "leer")
                       if not why else L(f"{label}:", why))
        else:
            ok.append(L(f"{label}:", text))
    return ok, bad


def dates(today: str) -> list[notify.Line]:
    t = date.fromisoformat(today)
    return [L(f"{d} {name}:", f"in {(date.fromisoformat(d) - t).days} Tagen; {what}")
            for d, name, what in DATES if date.fromisoformat(d) >= t]


def build(root: Path, now: int) -> dict:
    today = datetime.fromtimestamp(now / 1000, timezone.utc).strftime("%Y-%m-%d")
    ok, bad = feeds(root, now)
    parts: list = [L("Echtes Geld", "")] + pilot(root, today)
    parts += [L("Vorwärtstests", "")] + records(root, today) + ok
    if bad:
        parts += [L("Achtung", "")] + bad
    parts += [L("Termine", "")] + dates(today)
    card = notify.Card("", f"Pythia Wochenübersicht {today}", None, parts, "lab.ops.overview")
    return {"day": today, "card": card, "bad": len(bad)}


def run(root: Path | None = None, now: int | None = None, write: bool = True, poster=None) -> dict:
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms()
    d = build(root, now)
    text = d["card"].render("markdown")
    if write:
        out = notify.reports_root() / NAME
        notify.write_json(out / "latest.json", {"day": d["day"], "bad": d["bad"], "text": text})
        (out / "latest.md").write_text(text + "\n", encoding="utf-8")
        d["sent"] = notify.send("studies", [d["card"]], now=now, poster=poster)
    return {**d, "text": text}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    r = run(write="--print" not in argv)
    notify.say(r["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
