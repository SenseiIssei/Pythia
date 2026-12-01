"""K1: the capital allocator (results/capital_allocator_prereg.md). Which book trades with how many EUR, and when it loses
them again, once a day after A4's promotions (job `capital`).

The owner agreed once to this rule (2026-12-01); after that Pythia funds and withdraws books on its own, within the
limits below, which live in code. Raising the budget needs his ack each time; the allocator only proposes it.

  reads    <data>/promotions/live_ready.json (A4, step 4 passes only), reports/ladder/latest.json (today's steps),
           <data>/capital/settings.json (budget_eur), each candidate's paper journal (minimum capital) and, for a
           funded book, its executor's live/ folder (reconcile.json, state.json)
  writes   <data>/capital/state.json (who is funded since when, peaks, withdrawals, proposals),
           <data>/capital/journal.jsonl (one line a day: every decision and why), reports/capital/latest.json and .md;
           in live mode only: <book>/live/allocation.json (the USD the executor may size on), <book>/live/GO_FLAT
           for a withdrawn book, and reports/execution/latest.json (the ladder's step 5 record)

Paper mode is the default: everything is decided and written as "would", nothing an executor reads. Live mode needs
/etc/pythia/capital.ack with ACK_LINE and a date line, written by the owner. Nothing here reads a key, signs or sends;
the executor (lab.paper.hl_live) keeps every gate of its own and refuses without an allocation.

  python -m lab.ops.capital            the daily run
  python -m lab.ops.capital --print    what it would decide today, write nothing
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import notify

NAME = "capital"
PREREG = "research/lab/results/capital_allocator_prereg.md"
DAY_MS = 86_400_000

# ---------------------------------------------------------------- the pre-registered numbers (K1)
BUDGET_EUR = 50.0               # the owner's rule of 2026-12-01: every real-money start at 50 EUR
CEILING_EUR = 1000.0            # never above without a code change
MIN_MARGIN = 1.25               # minimum capital headroom for drift between rebalances
ROUND_EUR = 5.0
STEP_MIN = 4                    # a funded book must stand on the ladder's step 4 or higher
STOP_FROM_PEAK = 0.20
GAP_MIN_DAYS = 14
GAP_PP = 5.0                    # live minus paper return, points
DRIFT_MAX = 0.10
DRIFT_DAYS = 3
GROW_DAYS = 60
SWEEP_SHARE = 0.25
SWEEP_MIN_EUR = 20.0
SWEEP_EVERY_DAYS = 7
ACK_FILE = Path("/etc/pythia/capital.ack")
RAISE_FILE = Path("/etc/pythia/capital-raise.ack")
ACK_LINE = "I accept that I can lose all of it"
EURUSD_FALLBACK = 1.08          # used only when neither the Kraken mid nor the ECB file can be read

# Books a venue executor can trade: name -> (venue, executor module, minimum order in USD).
EXECUTORS = {"m4_hl_small": ("Hyperliquid", "lab.paper.hl_live", 10.0)}


# ---------------------------------------------------------------- small helpers

def _num(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def _day_ms(day: str) -> int:
    return int(datetime.fromisoformat(day[:10]).replace(tzinfo=timezone.utc).timestamp() * 1000)


def home(root: Path) -> Path:
    return root / NAME


def out_dir() -> Path:
    return notify.reports_root() / NAME


def book_dir(root: Path, name: str) -> Path:
    return root / "paper" / name


def journal_rows(root: Path, name: str) -> list[dict]:
    p = book_dir(root, name) / "journal.csv"
    try:
        with p.open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def ack_problem(path: Path, now_ms: int, line: str = ACK_LINE) -> str | None:
    """None when the file holds the line and a date not in the future; else why not."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return f"{path} missing"
    if line and line not in text:
        return f"{path} lacks the line '{line}'"
    m = re.search(r"^date=(\d{4}-\d{2}-\d{2})\s*$", text, re.M)
    if not m:
        return f"{path} has no date=YYYY-MM-DD line"
    try:
        if _day_ms(m.group(1)) > now_ms:
            return f"{path}: date {m.group(1)} is in the future"
    except ValueError:
        return f"{path}: date {m.group(1)} is not a date"
    return None


def eurusd(root: Path) -> tuple[float, str]:
    try:
        from ..exec import alpaca_paper
        x, src = alpaca_paper.eurusd(root)
        if x and x > 0:
            return float(x), src
    except Exception:  # noqa: BLE001 - a missing file or module falls back, it does not stop the run
        pass
    return EURUSD_FALLBACK, f"fallback {EURUSD_FALLBACK}"


# ---------------------------------------------------------------- rule 3: minimum capital

def min_capital_usd(row: dict | None, min_order: float) -> tuple[float | None, str]:
    """MIN_ORDER * held / gross * MIN_MARGIN from the book's newest journal row; None (fail closed) without them."""
    if not row:
        return None, "no journal row"
    held = _num(row.get("held"))
    gross = (_num(row.get("long_exposure")) or 0.0) + (_num(row.get("short_exposure")) or 0.0)
    if held is None or held <= 0 or not gross > 0:
        return None, "journal has no held or exposure columns"
    need = min_order * held / gross * MIN_MARGIN
    return need, f"{held:.0f} positions, gross {gross:.2f}: {min_order:g} USD x {held:.0f} / {gross:.2f} x {MIN_MARGIN}"


def round_up(x: float, step: float = ROUND_EUR) -> float:
    return math.ceil(x / step - 1e-9) * step


# ---------------------------------------------------------------- inputs

def ladder_steps(root: Path) -> dict[str, int]:
    d = notify.read_json(notify.reports_root() / "ladder" / "latest.json") or {}
    out = {}
    for r in d.get("rows") or []:
        if isinstance(r, dict) and r.get("id"):
            out[r["id"]] = int(_num(r.get("step")) or 0)
            out[str(r.get("name") or "")] = max(out.get(str(r.get("name") or ""), 0), out[r["id"]])
    return out


def ladder_failed_exec(root: Path) -> set[str]:
    """Books whose step 5 condition 'failed' fails on today's ladder."""
    d = notify.read_json(notify.reports_root() / "ladder" / "latest.json") or {}
    bad = set()
    for r in d.get("rows") or []:
        for c in ((r or {}).get("steps") or {}).get("5") or []:
            if c.get("id") == "failed" and c.get("ok") is False:
                bad.add(str(r.get("name")))
    return bad


def live_ready(root: Path) -> list[dict]:
    d = notify.read_json(root / "promotions" / "live_ready.json") or {}
    return [c for c in d.get("candidates") or [] if isinstance(c, dict) and c.get("name")]


def read_state(root: Path) -> dict:
    s = notify.read_json(home(root) / "state.json")
    s = s if isinstance(s, dict) else {}
    s.setdefault("books", {})
    s.setdefault("proposals", {})
    return s


def budget(root: Path, st: dict, now: int, raise_file: Path = RAISE_FILE) -> tuple[float, str | None]:
    """The budget in EUR: settings.json, else 50; a valid raise ack (at most twice it, at most the ceiling) applies."""
    cfg = notify.read_json(home(root) / "settings.json") or {}
    b = _num(cfg.get("budget_eur")) or BUDGET_EUR
    b = min(b, CEILING_EUR)
    note = None
    try:
        text = raise_file.read_text(encoding="utf-8")
    except OSError:
        text = ""
    m = re.search(r"^budget=(\d+(?:\.\d+)?)\s*$", text, re.M)
    if m:
        why = ack_problem(raise_file, now, line="")
        want = float(m.group(1))
        if why:
            note = f"raise ack ignored: {why}"
        elif want <= b:
            note = None
        elif want > 2 * b + 1e-9 or want > CEILING_EUR:
            note = f"raise ack ignored: {want:g} EUR is above twice {b:g} or the ceiling {CEILING_EUR:g}"
        else:
            b = want
            notify.write_json(home(root) / "settings.json", {**cfg, "budget_eur": b, "raised": _day(now)})
            note = f"budget raised to {b:g} EUR by the owner's ack"
    return b, note


# ---------------------------------------------------------------- the decision

def live_view(root: Path, name: str) -> dict:
    lf = book_dir(root, name) / "live"
    rec = notify.read_json(lf / "reconcile.json") or {}
    st = notify.read_json(lf / "state.json") or {}
    return {"value": _num(rec.get("value")), "drift": _num(rec.get("drift")), "stopped": bool(st.get("stopped"))}


def paper_equity(root: Path, name: str) -> float | None:
    rows = journal_rows(root, name)
    return _num(rows[-1].get("equity_usd")) if rows else None


def decide(root: Path, now: int, live: bool, st: dict, bud: float, fx: float) -> dict:
    """Every book's allocation today and why; changes st (the caller writes it)."""
    steps = ladder_steps(root)
    exec_bad = ladder_failed_exec(root)
    books = st["books"]
    today = _day(now)
    events: list[dict] = []
    rows: list[dict] = []

    # rule 5 first: withdraw funded books that broke a line
    for name, b in books.items():
        if b.get("status") != "funded":
            continue
        why = []
        if steps.get(name, 0) < STEP_MIN:
            why.append(f"ladder step {steps.get(name, 0)} below {STEP_MIN}")
        lv = live_view(root, name) if live else {"value": None, "drift": None, "stopped": False}
        val = lv["value"]
        if val is not None:
            b["peak_usd"] = max(_num(b.get("peak_usd")) or val, val)
            if val <= b["peak_usd"] * (1 - STOP_FROM_PEAK):
                why.append(f"live value {val:.2f} USD is {STOP_FROM_PEAK:.0%} or more below its peak {b['peak_usd']:.2f}")
        if lv["stopped"]:
            why.append("the executor's own stop fired")
        days = (now - int(b.get("start_ms") or now)) / DAY_MS
        pe, p0, v0 = paper_equity(root, name), _num(b.get("paper_eq0")), _num(b.get("live_v0"))
        gap = None
        if val is not None and pe and p0 and v0:
            gap = (val / v0 - pe / p0) * 100
            b["gap_pp"] = round(gap, 2)
            if days >= GAP_MIN_DAYS and gap < -GAP_PP:
                why.append(f"live minus paper {gap:+.1f} points after {days:.0f} days (limit -{GAP_PP:g})")
        if lv["drift"] is not None and b.get("drift_day") != today:
            b["drift_days"] = (int(b.get("drift_days") or 0) + 1) if lv["drift"] > DRIFT_MAX else 0
            b["drift_day"] = today
            if b["drift_days"] >= DRIFT_DAYS:
                why.append(f"drift above {DRIFT_MAX:.0%} on {b['drift_days']} days in a row")
        if name in exec_bad:
            why.append("step 5: two failed swaps in a row")
        if why:
            b.update(status="withdrawn", alloc_eur=0.0, withdrawn=today, why="; ".join(why))
            events.append({"event": "withdraw", "book": name, "why": b["why"]})

    # rule 2 and 3: who is eligible
    cands = []
    for c in live_ready(root):
        name = c["name"]
        if name in books and books[name].get("status") == "withdrawn":
            rows.append({"book": name, "eligible": False, "why": f"withdrawn on {books[name].get('withdrawn')}: "
                         f"{books[name].get('why')}"})
            continue
        why = []
        step = steps.get(name, 0)
        if step < STEP_MIN:
            why.append(f"ladder step {step} below {STEP_MIN}")
        ex = EXECUTORS.get(name)
        if not ex:
            why.append("no executor for this book")
        need_usd, how = (None, "")
        if ex:
            jr = journal_rows(root, name)
            need_usd, how = min_capital_usd(jr[-1] if jr else None, ex[2])
            if need_usd is None:
                why.append(f"minimum capital unknown ({how})")
        need_eur = round_up(need_usd / fx) if need_usd else None
        cands.append({"book": name, "step": step, "date": c.get("date") or "", "id": c.get("id"),
                      "venue": ex[0] if ex else c.get("venue"), "need_eur": need_eur, "need_how": how, "why": why})

    # rule 4: start at the minimum while the budget lasts; rule 6: growth from what is left
    used = sum(_num(b.get("alloc_eur")) or 0 for b in books.values() if b.get("status") == "funded")
    for c in sorted(cands, key=lambda c: (-c["step"], c["date"], c["book"])):
        b = books.get(c["book"])
        if b and b.get("status") == "funded":
            rows.append({**c, "eligible": True, "alloc_eur": b["alloc_eur"], "status": "funded"})
            continue
        if c["why"]:
            rows.append({**c, "eligible": False, "alloc_eur": 0.0, "why": "; ".join(c["why"])})
            continue
        if c["need_eur"] > bud - used + 1e-9:
            rows.append({**c, "eligible": False, "alloc_eur": 0.0,
                         "why": f"needs {c['need_eur']:g} EUR ({c['need_how']}), {bud - used:g} of {bud:g} EUR free"})
            continue
        used += c["need_eur"]
        lv = live_view(root, c["book"]) if live else {"value": None}
        books[c["book"]] = {"status": "funded", "alloc_eur": c["need_eur"], "start_day": today, "start_ms": now,
                            "venue": c["venue"], "paper_eq0": paper_equity(root, c["book"]),
                            "live_v0": lv["value"], "peak_usd": lv["value"]}
        events.append({"event": "fund", "book": c["book"], "eur": c["need_eur"]})
        rows.append({**c, "eligible": True, "alloc_eur": c["need_eur"], "status": "funded"})

    raise_wanted = None
    for name, b in books.items():
        if b.get("status") != "funded":
            continue
        days = (now - int(b.get("start_ms") or now)) / DAY_MS
        pe, p0 = paper_equity(root, name), _num(b.get("paper_eq0"))
        lv = live_view(root, name) if live else {"value": None}
        v0 = _num(b.get("live_v0"))
        pnl_pos = (lv["value"] > v0) if (live and lv["value"] and v0) else (bool(pe and p0 and pe > p0) and not live)
        if days < GROW_DAYS or not pnl_pos or b.get("grown"):
            continue
        add = float(b["alloc_eur"])
        if add <= bud - used + 1e-9:
            used += add
            b.update(alloc_eur=b["alloc_eur"] + add, grown=today)
            events.append({"event": "grow", "book": name, "eur": b["alloc_eur"]})
        else:
            raise_wanted = min(2 * bud, CEILING_EUR)
    if raise_wanted and raise_wanted > bud and st["proposals"].get("raise") != raise_wanted:
        st["proposals"]["raise"] = raise_wanted
        events.append({"event": "propose_raise", "eur": raise_wanted,
                       "how": f"{RAISE_FILE}: budget={raise_wanted:g} and date=YYYY-MM-DD"})

    # rule 7: sweep proposals (live only: the venue account's value against its allocation)
    if live:
        for name, b in books.items():
            if b.get("status") != "funded":
                continue
            val = live_view(root, name)["value"]
            if val is None:
                continue
            excess = val / fx - float(b["alloc_eur"])
            last = st["proposals"].get(f"sweep:{name}")
            if excess >= SWEEP_MIN_EUR and excess >= SWEEP_SHARE * float(b["alloc_eur"]) and \
                    (not last or now - _day_ms(last) >= SWEEP_EVERY_DAYS * DAY_MS):
                st["proposals"][f"sweep:{name}"] = today
                events.append({"event": "propose_sweep", "book": name, "eur": round(excess, 2)})

    return {"day": today, "mode": "live" if live else "paper", "budget_eur": bud, "used_eur": round(used, 2),
            "free_eur": round(bud - used, 2), "eurusd": fx, "rows": rows, "events": events,
            "funded": {n: b for n, b in books.items() if b.get("status") == "funded"}}


# ---------------------------------------------------------------- live hand-over and the step 5 record

def hand_over(root: Path, d: dict, books: dict) -> None:
    for name, b in books.items():
        lf = book_dir(root, name) / "live"
        if b.get("status") == "funded":
            lf.mkdir(parents=True, exist_ok=True)
            notify.write_json(lf / "allocation.json", {"usd": round(float(b["alloc_eur"]) * d["eurusd"], 2),
                                                       "eur": b["alloc_eur"], "day": d["day"], "by": PREREG})
        elif b.get("status") == "withdrawn" and lf.exists():
            notify.write_json(lf / "allocation.json", {"usd": 0.0, "eur": 0.0, "day": d["day"], "by": PREREG,
                                                       "why": b.get("why")})
            (lf / "GO_FLAT").write_text(f"withdrawn by the capital allocator on {b.get('withdrawn')}: {b.get('why')}\n",
                                        encoding="utf-8")


def execution_record(root: Path, books: dict) -> dict:
    out = {}
    for name, b in books.items():
        if b.get("status") not in ("funded", "withdrawn") or not b.get("start_day"):
            continue
        lf = book_dir(root, name) / "live"
        rec = notify.read_json(lf / "reconcile.json") or {}
        mism = len(rec.get("missing") or []) + len(rec.get("extra") or [])
        dr = _num(rec.get("drift"))
        swaps = []
        try:
            for line in (lf / "log.jsonl").read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                if r.get("event") == "sent":
                    ok = str((r.get("answer") or {}).get("status", "")).lower() == "ok"
                    swaps.append({"ok": ok, "cost_bps": None, "model_bps": None})
        except (OSError, ValueError):
            pass
        out[name] = {"start": b["start_day"], "cap_eur": b.get("alloc_eur"), "topups": [b["grown"]] if b.get("grown")
                     else [], "swaps": swaps, "reconcile_mismatches": mism,
                     "drift_pct": None if dr is None else dr * 100}
    return out


# ---------------------------------------------------------------- report and card

STATUS_DE = {"fund": "bekommt Geld", "withdraw": "Geld entzogen", "grow": "verdoppelt", "propose_raise":
             "Vorschlag Budget erhöhen", "propose_sweep": "Vorschlag Gewinn abschöpfen"}


def card(d: dict) -> notify.Card:
    lines = []
    for e in d["events"]:
        if e["event"] in ("fund", "grow"):
            lines.append(notify.Line(f"{e['book']}: {e['eur']:g} EUR", STATUS_DE[e["event"]]))
        elif e["event"] == "withdraw":
            lines.append(notify.Line(f"{e['book']}: {e['why']}", STATUS_DE["withdraw"]))
        elif e["event"] == "propose_raise":
            lines.append(notify.Line(f"auf {e['eur']:g} EUR; gilt erst mit {e['how']}", STATUS_DE["propose_raise"]))
        elif e["event"] == "propose_sweep":
            lines.append(notify.Line(f"{e['book']}: {e['eur']:g} EUR zurück in deine eigene Wallet",
                                     STATUS_DE["propose_sweep"]))
    mode = "Papier (nur was es getan hätte)" if d["mode"] == "paper" else "LIVE"
    return notify.Card("💶", f"Kapital-Allocator, {mode}",
                       f"Budget {d['budget_eur']:g} EUR, vergeben {d['used_eur']:g}, frei {d['free_eur']:g}", lines,
                       f"lab.ops.capital, {PREREG}")


def markdown(d: dict) -> str:
    out = [f"# Capital allocator (K1), {d['day']}", "",
           f"Mode **{d['mode']}**. Budget {d['budget_eur']:g} EUR, used {d['used_eur']:g}, free {d['free_eur']:g}. "
           f"EUR/USD {d['eurusd']:.4f}. Rule: `{PREREG}`.", ""]
    if d.get("note"):
        out += [d["note"], ""]
    out += ["| book | venue | step | needs | allocation | why |", "|---|---|---|---|---|---|"]
    for r in d["rows"]:
        need = "" if r.get("need_eur") is None else f"{r['need_eur']:g} EUR"
        out.append(f"| {r['book']} | {r.get('venue') or ''} | {r.get('step', '')} | {need} | "
                   f"{r.get('alloc_eur', 0):g} EUR | {r.get('why') or r.get('status') or ''} |")
    if not d["rows"]:
        out.append("| (none) | | | | | no book has passed the lockbox (promotions/live_ready.json is empty) |")
    if d["events"]:
        out += ["", "## Today", ""] + [f"- {json.dumps(e, ensure_ascii=False)}" for e in d["events"]]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the daily run

def run(root: Path | None = None, now: int | None = None, ack_file: Path = ACK_FILE, raise_file: Path = RAISE_FILE,
        poster=None, write: bool = True, log=notify.say) -> dict:
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms()
    why_paper = ack_problem(ack_file, now)
    live = why_paper is None
    st = read_state(root)
    bud, note = budget(root, st, now, raise_file) if write else (BUDGET_EUR, None)
    fx, fx_src = eurusd(root)
    d = decide(root, now, live, st, bud, fx)
    d.update(note=note, eurusd_source=fx_src, paper_because=why_paper, prereg=PREREG, updated_ms=now,
             title="Capital allocator", status="live" if live else "paper")
    if not write:
        return d
    notify.write_json(home(root) / "state.json", st)
    with (home(root) / "journal.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: d[k] for k in ("day", "mode", "budget_eur", "used_eur", "rows", "events")},
                            ensure_ascii=False) + "\n")
    notify.write_json(out_dir() / "latest.json", d)
    (out_dir() / "latest.md").write_text(markdown(d), encoding="utf-8")
    if live:
        hand_over(root, d, st["books"])
        ex = execution_record(root, st["books"])
        if ex:
            p = notify.reports_root() / "execution" / "latest.json"
            old = notify.read_json(p) or {}
            notify.write_json(p, {**(old if isinstance(old, dict) else {}), **ex})
    if d["events"] or note:
        d["sent"] = notify.send("trades" if live else "studies", [card(d)], now=now, poster=poster)
    log(f"capital: {d['mode']}, budget {bud:g} EUR, used {d['used_eur']:g}, {len(d['rows'])} candidate(s), "
        f"events {[e['event'] for e in d['events']] or 'none'}")
    return d


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--print" in argv:
        notify.say(markdown(run(write=False)))
        return 0
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
