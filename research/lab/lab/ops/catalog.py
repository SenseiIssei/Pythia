"""The research catalog: every study and paper book in plain words, joined with the books' live numbers.

The catalog is research/lab/catalog/<area>.json (coinbase, alpaca, hyperliquid, other), each a list of objects:

  id        a book: its name in reports/forward/latest.json; a study: its file name in results/ without the ending
  kind      "book" or "study"
  venue     coinbase, alpaca, hyperliquid, kraken or other
  title     at most 40 characters, English
  what      one sentence for a beginner, at most 160 characters, English
  status    paper, paused, failed, stopped, passed_unconfirmed or tool
  verdict   one sentence with the deciding number from the source, English
  source    the result file it comes from, from the repository's root: research/lab/results/<name>.md (the
            app opens a write-up of that form)

The app ships the catalog's text with its build; this job adds what changes: each book's return, days, the BTC
move over the same days (from the forward report's BTC closes) and whether its numbers are stale, into
reports/catalog/latest.json (the feed header of docs/LAB-FEEDS.md plus `live`, one row per book of the forward
report, and `gaps`). Reports only: no trial, no rule changed, nothing traded.

  python -m lab.ops.catalog             write reports/catalog/latest.json (job catalog, every 15 minutes)
  python -m lab.ops.catalog --check     check the catalog files and list the studies and books without an entry;
                                        exit 1 on a broken entry (a missing entry is a gap, not an error)
  python -m lab.ops.catalog --print     print the report, write nothing
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import notify

HOME = Path(__file__).resolve().parents[2]          # research/lab in the repo, /app in the container
CATALOG = HOME / "catalog"
RESULTS = HOME / "results"
FORWARD = "reports/forward/latest.json"
OUT = "catalog/latest.json"

FIELDS = ("id", "kind", "venue", "title", "what", "status", "verdict", "source")
KINDS = ("book", "study")
VENUES = ("coinbase", "alpaca", "hyperliquid", "kraken", "other")
STATUSES = ("paper", "paused", "failed", "stopped", "passed_unconfirmed", "tool")
MAX_TITLE, MAX_WHAT, MAX_VERDICT = 40, 160, 240
PART_SUFFIXES = ("_first_prereg", "_prereg", "_run")    # files that belong to their study
SOURCE_PREFIX = "research/lab/"      # sources are written from the repository root; HOME is research/lab
DASHES = ("\u2014", "\u2013")
DAY_MS = 86_400_000
STALE_DAYS = 2              # a book whose last mark is older than this behind the report is stale
FORWARD_STALE_H = 36        # the forward report runs daily; older than this, every number is stale


def load(folder: Path = CATALOG) -> list[dict]:
    """Every entry of every catalog file, each with `_file` (the file's name). A file that is not a JSON list
    gives one entry {"_file", "_error"}."""
    out: list[dict] = []
    for p in sorted(folder.glob("*.json")):
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            out.append({"_file": p.name, "_error": f"not JSON: {ex}"})
            continue
        if not isinstance(rows, list):
            out.append({"_file": p.name, "_error": "not a list"})
            continue
        out.extend({**r, "_file": p.name} if isinstance(r, dict) else {"_file": p.name, "_error": "not an object"}
                   for r in rows)
    return out


def check(entries: list[dict], home: Path = HOME) -> list[str]:
    """What is wrong with the entries, one line each; empty when all is fine."""
    bad: list[str] = []
    seen: dict[str, str] = {}
    for i, e in enumerate(entries):
        where = f"{e.get('_file', '?')}[{i}] {e.get('id', '?')}"
        if "_error" in e:
            bad.append(f"{where}: {e['_error']}")
            continue
        for k in FIELDS:
            if not isinstance(e.get(k), str) or not e[k].strip():
                bad.append(f"{where}: {k} missing or empty")
        extra = sorted(set(e) - set(FIELDS) - {"_file"})
        if extra:
            bad.append(f"{where}: unknown fields {', '.join(extra)}")
        if e.get("kind") not in KINDS:
            bad.append(f"{where}: kind {e.get('kind')!r} is not one of {', '.join(KINDS)}")
        if e.get("venue") not in VENUES:
            bad.append(f"{where}: venue {e.get('venue')!r} is not one of {', '.join(VENUES)}")
        if e.get("status") not in STATUSES:
            bad.append(f"{where}: status {e.get('status')!r} is not one of {', '.join(STATUSES)}")
        for k, n in (("title", MAX_TITLE), ("what", MAX_WHAT), ("verdict", MAX_VERDICT)):
            if isinstance(e.get(k), str) and len(e[k]) > n:
                bad.append(f"{where}: {k} has {len(e[k])} characters, at most {n}")
        for k in ("title", "what", "verdict"):
            if isinstance(e.get(k), str) and any(d in e[k] for d in DASHES):
                bad.append(f"{where}: {k} has a long dash")
        src = e.get("source")
        if isinstance(src, str) and src.strip():
            p = (home / src.removeprefix(SOURCE_PREFIX)).resolve()
            if not src.startswith(SOURCE_PREFIX):
                bad.append(f"{where}: source {src} does not start with {SOURCE_PREFIX}")
            elif not p.is_relative_to(home.resolve()) or not p.is_file():
                bad.append(f"{where}: source {src} does not exist")
        i_d = e.get("id")
        if isinstance(i_d, str):
            key = f"{e.get('kind')}:{i_d}"    # a book and its study may share a name (funding_carry)
            if key in seen:
                bad.append(f"{where}: {e.get('kind')} id {i_d} again (first in {seen[key]})")
            else:
                seen[key] = e.get("_file", "?")
    return bad


def studies(results: Path = RESULTS) -> list[str]:
    """The study write-ups: results/*.md by name."""
    return sorted(p.stem for p in results.glob("*.md"))


def gaps(entries: list[dict], study_names: list[str], book_names: list[str]) -> dict:
    """The studies and books without an entry. A pre-registration or a run log (<name>_prereg, <name>_run) counts as
    covered when its study has an entry or an entry names it as its source."""
    ids = {e.get("id") for e in entries if e.get("kind") == "study"}
    sources = {Path(str(e.get("source", ""))).stem for e in entries}
    covered = ids | sources

    def has(n: str) -> bool:
        return n in covered or any(n.endswith(s) and n[: -len(s)] in covered for s in PART_SUFFIXES)

    books = {e.get("id") for e in entries if e.get("kind") == "book"}
    return {"studies": [n for n in study_names if not has(n)], "books": [n for n in book_names if n not in books]}


def _day_ms(day: str | None) -> int | None:
    try:
        return int(datetime.strptime(str(day), "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except ValueError:
        return None


def btc_move(closes: list[tuple[int, float]], since: str | None, last: str | None) -> float | None:
    """BTC's move in percent from the close on or before `since` to the close on or before `last`; None when the
    closes do not reach back to `since`. `closes` sorted by day."""
    a, b = _day_ms(since), _day_ms(last)
    if a is None or b is None or not closes or closes[0][0] > a:
        return None
    start = end = None
    for day, close in closes:
        if day <= a:
            start = close
        if day <= b:
            end = close
    if not start or end is None:
        return None
    return round((end / start - 1) * 100, 2)


def _num(v) -> float | None:
    return round(float(v), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def live_rows(forward: dict | None, now_ms: int) -> list[dict]:
    """One row per book of the forward report: return, days, the BTC move over the same days and staleness."""
    if not isinstance(forward, dict):
        return []
    days = (forward.get("btc_gate") or {}).get("days") or []
    closes = sorted((int(d["day_ms"]), float(d["close"])) for d in days
                    if isinstance(d, dict) and isinstance(d.get("day_ms"), (int, float))
                    and isinstance(d.get("close"), (int, float)) and d["close"] > 0)
    gen = forward.get("generated_ms") if isinstance(forward.get("generated_ms"), (int, float)) else None
    ref = _day_ms(str(forward.get("generated", ""))[:10]) or (gen // DAY_MS * DAY_MS if gen else None)
    out = []
    for b in forward.get("books") or []:
        if not isinstance(b, dict) or not b.get("name"):
            continue
        last = _day_ms(b.get("last"))
        out.append({
            "id": b["name"],
            "label": b.get("label") or b["name"],
            "since": b.get("since"),
            "last": b.get("last"),
            "days": _num(b.get("days")),
            "return_pct": _num(b.get("return_pct")),
            "max_dd_pct": _num(b.get("max_dd_pct")),
            "btc_pct": btc_move(closes, b.get("since"), b.get("last")),
            "status": b.get("status"),
            "position": b.get("position"),
            "sentence": b.get("sentence"),
            "paused": b.get("paused"),
            "stale": bool(ref and last and ref - last > STALE_DAYS * DAY_MS) and not b.get("paused"),
        })
    return out


def build(entries: list[dict], forward: dict | None, study_names: list[str], now_ms: int) -> dict:
    """The report: the feed header, `live` (one row per forward book), `gaps` and the counts."""
    good = [e for e in entries if "_error" not in e]
    live = live_rows(forward, now_ms)
    by_id = {e.get("id"): e for e in good if e.get("kind") == "book"}
    gen = forward.get("generated_ms") if isinstance(forward, dict) else None
    fwd_age_h = round((now_ms - gen) / 3_600_000, 1) if isinstance(gen, (int, float)) and gen > 0 else None
    fwd_stale = fwd_age_h is None or fwd_age_h > FORWARD_STALE_H
    gap = gaps(good, study_names, [r["id"] for r in live])
    problems = check(entries)
    running = [r for r in live if not r["paused"]]
    counts = {s: sum(1 for e in good if e.get("status") == s) for s in STATUSES}

    items = []
    for r in sorted(running, key=lambda r: (r["return_pct"] is None, -(r["return_pct"] or 0))):
        e = by_id.get(r["id"]) or {}
        btc = f", BTC {r['btc_pct']:+.1f} %" if r["btc_pct"] is not None else ""
        items.append({
            "label": e.get("title") or r["label"],
            "value": f"{r['return_pct']:+.1f} %" if r["return_pct"] is not None else "n/a",
            "status": "watch" if r["stale"] or r["status"] == "watch" else "ok",
            "detail": f"{r['days']:g} days on paper{btc}" + (" (no new mark)" if r["stale"] else ""),
            **({"link": f"study:{Path(e['source']).stem}"} if e.get("source") else {}),
        })
    stale_n = sum(1 for r in running if r["stale"])
    status = "bad" if problems else "watch" if fwd_stale or stale_n else "ok"
    head = (f"{len(running)} strategies on paper now, {len(live) - len(running)} paused; "
            f"{sum(1 for e in good if e.get('kind') == 'study')} studies in the catalog, "
            f"{counts['failed']} failed, {counts['passed_unconfirmed']} passed but not confirmed.")
    if fwd_stale:
        head += " The forward numbers are old." if fwd_age_h is not None else " No forward report."
    elif stale_n:
        head += f" {stale_n} books have no new mark."
    return {
        "title": "Research catalog",
        "updated_ms": now_ms,
        "status": status,
        "headline": head,
        "items": items[:50],
        "forward_ms": gen,
        "forward_age_h": fwd_age_h,
        "forward_stale": fwd_stale,
        "live": live,
        "counts": {"entries": len(good), "books": sum(1 for e in good if e.get("kind") == "book"),
                   "studies": sum(1 for e in good if e.get("kind") == "study"), **counts},
        "gaps": gap,
        "problems": problems[:50],
    }


def _forward() -> dict | None:
    try:
        d = json.loads((notify.data_root() / FORWARD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    entries = load()
    if "--check" in argv:
        problems = check(entries)
        fwd = _forward()
        books = [b["name"] for b in (fwd or {}).get("books", []) if isinstance(b, dict) and b.get("name")]
        gap = gaps([e for e in entries if "_error" not in e], studies(), books)
        for p in problems:
            notify.say(f"catalog: {p}", err=True)
        notify.say(f"catalog: {len(entries)} entries, {len(problems)} problems, "
                   f"{len(gap['studies'])} studies and {len(gap['books'])} books without an entry"
                   + ("" if fwd else " (no forward report here, books not checked)"))
        for n in gap["studies"]:
            notify.say(f"  study without entry: {n}")
        for n in gap["books"]:
            notify.say(f"  book without entry: {n}")
        return 1 if problems else 0
    d = build(entries, _forward(), studies(), notify.clock_ms())
    if "--print" in argv:
        notify.say(json.dumps(d, indent=1, ensure_ascii=False)[:20000])
        return 0
    notify.write_json(notify.reports_root() / OUT, d)
    try:
        import resource
        peak = f", peak {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB"
    except ImportError:
        peak = ""
    notify.say(f"catalog: {d['counts']['entries']} entries, {len(d['live'])} books live, "
               f"{len(d['gaps']['studies'])} studies and {len(d['gaps']['books'])} books without an entry, "
               f"{len(d['problems'])} problems, status {d['status']}{peak}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
