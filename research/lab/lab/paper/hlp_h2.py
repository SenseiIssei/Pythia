"""H2's verdict on 2026-12-16 over the 14 full UTC days from 2026-12-02 (results/hlp_h2_prereg.md), word for word.

    python -m lab.paper.hlp_h2              judge (run by the job paper-hlp after the book, lab.paper.hlp.main)
    python -m lab.paper.hlp_h2 --dry-run    print the verdict, write nothing
    python -m lab.paper.hlp_h2 --md         print results/hlp_h2.md's text from the frozen verdict (or "not yet")

Ready for a real-money proposal when the book hlp is still in (no withdrawal rule held), the hourly record
(free/hlp/snap.parquet) has at most 6 missing hours over 2026-12-02 00:00 to 2026-12-16 00:00 UTC, and no day is
blind. A day is blind when a recorder gap of 6 hours or more in a row has a missing hour on it, or when the journal row
the book wrote at the end of that day (the next day's 00:40 row, which looks back over it) is marked blind. The
14-day return (the snaps' chained index, as the book's) is reported, never judged.

Before 2026-12-16 00:40 UTC: "not yet, judged on 2026-12-16" and nothing written. The first run at or after it
writes <data>/reports/hlp/h2.json once and never again (like a lockbox look); later runs read it. Reads only the
record and the book (paper/hlp/state.json, journal.csv); arms nothing, touches no wallet, key or allocator rule.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .hlp import BLIND_HOURS, DAY_US, HOUR_US, PREREG, book, chain, read_snaps

START_US = 1_796_169_600_000_000        # 2026-12-02 00:00 UTC
DAYS = 14
END_US = START_US + DAYS * DAY_US        # 2026-12-16 00:00 UTC
JUDGE_US = END_US + 40 * 60_000_000      # 2026-12-16 00:40 UTC, after the book's run of that day
MAX_MISSING = 6
OUT = "reports/hlp/h2.json"
NOT_YET = "not yet, judged on 2026-12-16"
RESULT = "research/lab/results/hlp_h2.md"
# the owner's two decisions the prereg names when ready, nothing else
DECISIONS = ["how the money gets in: his main wallet by hand, or the API wallet's `vaultTransfer` after a tested "
             "10 USD round trip;",
             "whether HLP joins the allocator: a change to the allocator rule of 2026-12-01 (HLP is not a ladder "
             "strategy)."]


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def _hm(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def record(snaps: list[dict]) -> tuple[dict[str, int], list[str]]:
    """Missing hours per window day and the days a gap of BLIND_HOURS or more in a row touches."""
    have = {s["ts_us"] - s["ts_us"] % HOUR_US for s in snaps
            if s.get("value") is not None and s.get("pnl_all") is not None}
    hours = range(START_US - DAY_US, END_US, HOUR_US)      # a day before, so a gap running into the window is whole
    per = {_day(START_US + i * DAY_US): 0 for i in range(DAYS)}
    blind, run = set(), []
    for h in list(hours) + [None]:
        if h is not None and h not in have:
            run.append(h)
            if h >= START_US:
                per[_day(h)] += 1
            continue
        if len(run) >= BLIND_HOURS:
            blind |= {_day(x) for x in run if x >= START_US}
        run = []
    return per, sorted(blind)


def journal_blind(rows: list[dict]) -> list[str]:
    """Window days whose end-of-day journal row (dated the day after) is marked blind."""
    days = {_day(START_US + i * DAY_US) for i in range(DAYS)}
    out = set()
    for r in rows:
        if str(r.get("blind", "")).strip().lower() in ("true", "1"):
            try:
                d = datetime.strptime(str(r.get("day")), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            prev = _day(int(d.timestamp() * 1e6) - DAY_US)
            if prev in days:
                out.add(prev)
    return sorted(out)


def window_return(snaps: list[dict]) -> float | None:
    """The chained index from the newest snap at or before the start to the newest at or before the end, less 1."""
    s = [x for x in snaps if x["ts_us"] <= END_US and x.get("value") is not None and x.get("pnl_all") is not None]
    first = [x for x in s if x["ts_us"] <= START_US]
    s = s[len(first) - 1:] if first else s
    if len(s) < 2:
        return None
    return chain(s)[-1][1] - 1


def verdict(snaps: list[dict], state: dict | None, journal: list[dict]) -> dict:
    """The prereg's three conditions and the verdict; a rule that held after the judgment hour does not count."""
    per, gap_blind = record(snaps)
    blind = sorted(set(gap_blind) | set(journal_blind(journal)))
    missing = sum(per.values())
    st = state or {}
    rule_us = st.get("rule_us")
    if not state:
        book_in, why = False, "no book (paper/hlp/state.json missing)"
    elif st.get("status") != "in" and (rule_us is None or rule_us <= JUDGE_US):
        book_in, why = False, str(st.get("why") or st.get("status"))
    else:
        book_in, why = True, ""
    ready = book_in and missing <= MAX_MISSING and not blind
    ret = window_return(snaps)
    return {"verdict": "ready" if ready else "not ready", "window": [_day(START_US), _day(END_US - 1)],
            "judged_at": _hm(JUDGE_US), "book": "in" if book_in else "out",
            "rule": why, "rule_hour": _hm(rule_us) if not book_in and rule_us is not None else None,
            "missing_hours": missing, "max_missing": MAX_MISSING, "missing_per_day": per, "blind_days": blind,
            "return_14d": None if ret is None else round(ret, 8), "prereg": PREREG}


def _journal(root: Path) -> list[dict]:
    j = book(root) / "journal.csv"
    if not j.exists():
        return []
    with j.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def read(root: Path) -> dict | None:
    try:
        doc = json.loads((root / OUT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def run(root: Path | None = None, now: int | None = None, snaps: list[dict] | None = None,
        write: bool = True) -> dict:
    """The frozen verdict if there is one, "not yet" before the judgment hour, else judge and freeze it."""
    from ..ops import notify
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms() * 1000
    old = read(root)
    if old is not None:
        return {**old, "frozen": True}
    if now < JUDGE_US:
        return {"verdict": "not yet", "text": NOT_YET}
    try:
        st = json.loads((book(root) / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = None
    doc = verdict(read_snaps() if snaps is None else snaps, st, _journal(root))
    doc.update(run_at=_hm(now), text=sentence(doc))
    if write:
        p = root / OUT
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            with p.open("x", encoding="utf-8") as fh:            # once: never overwritten
                fh.write(json.dumps(doc, indent=1))
        except FileExistsError:
            return {**(read(root) or doc), "frozen": True}
    return doc


def _ret(doc: dict, de: bool = False) -> str:
    r = doc.get("return_14d")
    if r is None:
        return "n/a" if not de else "k. A."
    s = f"{r:+.2%}"
    return s.replace(".", ",") if de else s


def sentence(doc: dict | None, lang: str = "en") -> str:
    """The verdict in one sentence (the forward report in English, the weekly page in German)."""
    de = lang == "de"
    if not doc or doc.get("verdict") not in ("ready", "not ready"):
        return "H2: noch nicht, geurteilt am 2026-12-16." if de else f"H2: {NOT_YET}."
    n, b = doc.get("missing_hours"), doc.get("blind_days") or []
    if de:
        out = (f"aus ({doc.get('rule')}, {doc.get('rule_hour') or 'Stunde k. A.'})" if doc.get("book") == "out"
               else "drin")
        return (f"H2 vom 2026-12-16: {'bereit für einen Echtgeld-Vorschlag' if doc['verdict'] == 'ready' else 'nicht bereit'}"
                f" (Buch {out}, {n} fehlende Stunden von höchstens {MAX_MISSING}, blinde Tage: "
                f"{', '.join(b) if b else 'keine'}; 14 Tage {_ret(doc, True)}, nur berichtet).")
    out = (f"out ({doc.get('rule')}, {doc.get('rule_hour') or 'hour n/a'})" if doc.get("book") == "out" else "in")
    return (f"H2 of 2026-12-16: {'ready for a real-money proposal' if doc['verdict'] == 'ready' else 'not ready'}"
            f" (book {out}, {n} missing hours of at most {MAX_MISSING}, blind days: {', '.join(b) if b else 'none'}; "
            f"14 days {_ret(doc)}, reported, never judged).")


def markdown(doc: dict) -> str:
    """results/hlp_h2.md from the code's output."""
    head = ["# H2: HLP's verdict on 2026-12-16 (result)", "",
            f"Pre-registration: `results/hlp_h2_prereg.md`. Computed by `lab.paper.hlp_h2` (job paper-hlp, after the "
            f"book), frozen in `<data>/{OUT}` by the first run at or after 2026-12-16 00:40 UTC.", ""]
    tail = ["", "## Trials", "",
            "None: no variant is chosen and no number picks anything. One record, `hand:hlp_h2:forward`, is not a "
            "trial.", ""]
    if doc.get("verdict") not in ("ready", "not ready"):
        return "\n".join(head + [f"**{NOT_YET}.**", "",
                                 "Written before the date from the code's output. The verdict fills in from "
                                 f"`<data>/{OUT}` after the job paper-hlp's run of 2026-12-16 00:40 UTC "
                                 "(`python -m lab.paper.hlp_h2 --md`)."] + tail)
    per = doc.get("missing_per_day") or {}
    body = [f"**{sentence(doc)}**", "",
            f"- Window: {doc['window'][0]} to {doc['window'][1]} (14 full UTC days), judged {doc.get('run_at')}.",
            f"- Book hlp: {doc['book']}" + (f", rule: {doc['rule']} at {doc.get('rule_hour')}" if doc["book"] == "out"
                                           else ", no withdrawal rule held") + ".",
            f"- Missing hours: {doc['missing_hours']} of at most {MAX_MISSING}; per day: "
            + ", ".join(f"{d[5:]} {v}" for d, v in per.items()) + ".",
            "- Blind days: " + (", ".join(doc.get("blind_days") or []) or "none") + ".",
            f"- Return over the 14 days: {_ret(doc)} (reported, never judged: H1 judged the yield)."]
    if doc["verdict"] == "ready":
        body += ["", "Ready means a proposal to the owner only. His decisions:", ""] + [f"- {d}" for d in DECISIONS] \
            + ["", "Nothing is armed: no wallet, key, account or `vaultTransfer` is touched."]
    return "\n".join(head + body + tail)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    doc = run(write="--dry-run" not in argv and "--md" not in argv)
    print(markdown(doc) if "--md" in argv else doc.get("text") or sentence(doc), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
