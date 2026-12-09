"""FOMC meeting days 1994 to 2016 from federalreserve.gov's historical pages (results/fomc_drift_prereg.md).

Reads https://www.federalreserve.gov/monetarypolicy/fomchistorical<year>.htm for each year, takes every meeting
heading ("January 31-February 1 Meeting - 1995", "October 16 (unscheduled) - 2013", "March 24 Conference Call -
1994") and writes lab/collect/fomc_history.json: one row per heading with the date (the last day of a two-day
meeting, the day the decision is announced), the kind (scheduled, unscheduled, conference_call) and its source page.
macro_calendar.json carries the dates from 2017 on. Keyless, one request per year.

  python -m lab.collect.fomc_history            fetch and write the file
  python -m lab.collect.fomc_history <folder>   parse saved pages fomc<year>.htm from a folder instead
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

URL = "https://www.federalreserve.gov/monetarypolicy/fomchistorical{}.htm"
OUT = Path(__file__).resolve().parent / "fomc_history.json"
YEARS = range(1994, 2017)
MONTHS = {m: i for i, m in enumerate(("January", "February", "March", "April", "May", "June", "July", "August",
                                      "September", "October", "November", "December"), 1)}
HEAD = re.compile(r"<h5[^>]*>([^<]*)</h5>")
# Headings the page calls "Meeting" that were no scheduled policy meeting: 2003 lists "September 15 Meeting" beside the
# scheduled "September 16 Meeting" (the year's calendar has eight meetings; the 15th was a separate session).
NOT_SCHEDULED = {"2003-09-15": "unscheduled"}


def parse_heading(text: str) -> dict | None:
    """One heading to {date, kind}; None for a heading that names no meeting."""
    t = " ".join(text.split())
    m = re.match(r"^(.+?) (Meeting|Conference Call|\(unscheduled\)) - (\d{4})$", t)
    if not m:
        return None
    when, what, year = m.group(1), m.group(2), int(m.group(3))
    kind = {"Meeting": "scheduled", "Conference Call": "conference_call", "(unscheduled)": "unscheduled"}[what]
    months = [w for w in re.split(r"[ /-]", when) if w in MONTHS]
    days = [int(x) for x in re.findall(r"\d+", when)]
    if not months or not days:
        return None
    month = MONTHS[months[-1]]                      # "June 30-July 1" and "April/May 30-1" end in the last month
    d = date(year, month, days[-1]).isoformat()
    return {"date": d, "kind": NOT_SCHEDULED.get(d, kind)}


def parse_page(html: str, year: int) -> list[dict]:
    out = []
    for h in HEAD.findall(html):
        r = parse_heading(h)
        if r is not None:
            out.append({**r, "source": URL.format(year)})
    return out


def fetch(year: int) -> str:
    req = urllib.request.Request(URL.format(year), headers={"User-Agent": "pythia-lab"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    rows = []
    for y in YEARS:
        html = (Path(argv[0]) / f"fomc{y}.htm").read_text(encoding="utf-8") if argv else fetch(y)
        rows += parse_page(html, y)
    rows.sort(key=lambda r: r["date"])
    doc = {"about": "FOMC meetings 1994 to 2016 from federalreserve.gov's historical pages, one row per heading: "
                    "date is the last day of the meeting (the announcement day), kind scheduled, unscheduled or "
                    "conference_call. Written by lab.collect.fomc_history.", "fomc": rows}
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(rows)} rows, {sum(r['kind'] == 'scheduled' for r in rows)} scheduled -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
