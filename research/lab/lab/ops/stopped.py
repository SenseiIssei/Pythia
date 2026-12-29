"""When a paper record has stopped, one rule for the ladder and the weekly page (results/stopped_records_prereg.md).

A record is stopped when its job is off in the job table (as the watch writes it, _health/jobs.json), when its source's
newest row is over STALE_DAYS days old, or when the owner paused it while its job stays on for others (`paused` in
reports/forward/latest.json). The row is the source's own, never the record's last trade: the newest close of any rule
in the pump.fun paper ledger, a book's journal, a factory shadow's csv; so a quiet week is not a stop. Books that write
a row only after an event (EVENT_JOBS) are judged by their job alone. Since when: the owner's pause day, else the day
of the newest row. Reads only.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone
from pathlib import Path

from . import notify

STALE_DAYS = 3
PF_JOB = "pumpfun-rt-realistic"                 # everything the pump.fun collector records
PF_STUDIES = ("R2", "F3", "P3")                 # paper_books' studies whose wallets come from the collector's ledger
PF_LEDGER = "paper/pumpfun_rt/ledger.csv"
JOBS = {"pumpfun_migration": "pumpfun", "pumpfun_filtered": "pumpfun", "pumpfun_filtered_quick": "pumpfun"}
EQ1_JOB = "paper-etf-books"                     # eq1_*
EVENT_JOBS = {"weekend_fade": "paper-weekend-fade", "upbit_fade": "paper-upbit-fade"}   # a row only after an event
TAIL = 262_144                                  # bytes read from the end of the collector's ledger (over 1,000 rows)


def day_of(v) -> str | None:
    """YYYY-MM-DD (UTC) of epoch ms or of a text that starts with a date."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        return datetime.fromtimestamp(v / 1000, timezone.utc).strftime("%Y-%m-%d")
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError:
        return None


def old(day: str | None, now: int) -> bool:
    """A day more than STALE_DAYS days before today (UTC)."""
    return bool(day) and (date.fromisoformat(day_of(now)) - date.fromisoformat(day)).days > STALE_DAYS


def last_day(p: Path, tail: bool = False) -> str | None:
    """The newest day in a CSV: its date column, else exit_ms (the collector's ledger), else the first column; with
    `tail` only the file's last TAIL bytes are read. None without a row."""
    try:
        with p.open("rb") as f:
            head = f.readline().decode("utf-8", "replace")
            if tail:
                f.seek(0, 2)
                at = max(f.tell() - TAIL, len(head.encode("utf-8")))
                f.seek(at)
                if at > len(head.encode("utf-8")):
                    f.readline()                            # the row the cut fell into
            body = f.read().decode("utf-8", "replace")
        cols = next(csv.reader([head]), [])
        i = next((cols.index(c) for c in ("date", "exit_ms") if c in cols), 0)
        ms = i < len(cols) and cols[i] == "exit_ms"
        days = [day_of(int(r[i]) if ms and r[i].isdigit() else r[i])
                for r in csv.reader(io.StringIO(body)) if len(r) > i]
    except (OSError, csv.Error):
        return None
    return max((d for d in days if d), default=None)


def read(root: Path, now: int) -> dict:
    """What the rule reads, once per page: the jobs that are off, forward's rows, the collector's newest row."""
    jobs = notify.read_json(root / "_health" / "jobs.json")
    fw = notify.read_json(root / "reports" / "forward" / "latest.json")
    return {"root": root, "now": now,
            "off": {j.get("name") for j in (jobs.get("jobs") or [] if isinstance(jobs, dict) else [])
                    if isinstance(j, dict) and j.get("enabled") is False},
            "fwd": {b.get("name"): b for b in (fw.get("books") or [] if isinstance(fw, dict) else [])
                    if isinstance(b, dict)},
            "pf": last_day(root / PF_LEDGER, tail=True)}


def since(s: dict, newest: str | None, off: bool = False, paused: str | None = None, by_row: bool = True) -> str | None:
    """The rule itself: the day a record stopped, None while it runs or when it never had a row."""
    if day_of(paused):
        return day_of(paused)
    return newest if newest and (off or (by_row and old(newest, s["now"]))) else None


def pumpfun(s: dict) -> str | None:
    """Everything the pump.fun collector records: the rules, and R2's, F3's and P3's books."""
    return since(s, s["pf"], PF_JOB in s["off"])


def book(s: dict, name: str, study: str = "") -> str | None:
    """A paper book of lab.ops.paper_books by its name and study."""
    if study in PF_STUDIES:
        return pumpfun(s)
    f = s["fwd"].get(name) or {}
    job = EVENT_JOBS.get(name) or JOBS.get(name) or (EQ1_JOB if name.startswith("eq1_") else None)
    newest = last_day(s["root"] / "paper" / name / "journal.csv") or day_of(f.get("last"))
    return since(s, newest, job in s["off"], f.get("paused"), name not in EVENT_JOBS)


def shadow(s: dict, key: str) -> str | None:
    """A factory shadow by its key (<data>/factory/shadow/<key>.csv)."""
    return since(s, last_day(s["root"] / "factory" / "shadow" / f"{key}.csv"))
