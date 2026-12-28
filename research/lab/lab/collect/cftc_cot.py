"""The CFTC's trader positioning in US futures: crypto, stock indices, the dollar, metals, energy. Data only.

    python -m lab.collect.cftc_cot              one run: new reports, revisions, health.json, the report
    python -m lab.collect.cftc_cot --dry-run    read and compare, write nothing

results/cftc_cot_prereg.md: markets, fields, the publication rule and its sources. The CFTC's public reporting API, no
key, two datasets, futures only: traders in financial futures (tff) and the disaggregated report (disagg). No book, bot
or engine reads it, no return is computed.

A run (job free-cftc-cot, Monday to Friday 21:10 UTC, after the 15:30 New York release) asks once per dataset for the
whole history of the MARKETS codes, so a revision of any week is seen, and stores what is new.

Under $PYTHIA_FREE/cftc_cot/ (lab.collect.pit), tff.parquet and disagg.parquet, one row per code, report day, version:
  ts_us        the day the positions are of: a Tuesday, since 2026-12-14 a Monday or a Wednesday; read, never assumed
  code         the CFTC's contract code. Rows are taken by it alone; two codes are never joined
  version      1 the first numbers stored, 2 and on a revision, beside the first ones
  name, units  as the source writes them on that row
  open_interest, traders, <group>_long, _short, _spread, <group>_n_long, _n_short, _n_spread (traders; null where the
               source leaves a small count out)
  due_us       when it was published by the rule or by DELAYS
  loaded_us, updated_us   the source's own load and change time (bulk loads in 2022, publication since)
  usable, why  false when the week cannot be dated safely; known_us is then an upper bound
  known_us     history: due_us plus one trading day, later when the source changed the row later; else when first seen
A study reads as_of(report, t): the newest version known at t, unusable weeks left out.
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, time as clock, timedelta
from typing import Callable
from zoneinfo import ZoneInfo

import polars as pl

from .. import report as lab_report
from . import pit
from .xstocks import _nth, us_holidays

SOURCE = "cftc_cot"
BASE = "https://publicreporting.cftc.gov/resource"
UA = "Mozilla/5.0 (compatible; data-collector/1.0)"      # neutral, no contact data
DATASETS = {"tff": "gpe5-46if", "disagg": "72hh-3qpy"}
LIMIT = 50_000                # rows of one answer; the 14 codes have about 12,000 together
PAUSE_S = 2.0
OVERDUE_DAYS = 5
NY = ZoneInfo("America/New_York")
RELEASE = clock(15, 30)
SEMIWEEKLY = date(2026, 12, 14)            # first report day of the two a week (release 9336-26)

# code: (report, contract, first report, note)
MARKETS: dict[str, tuple[str, str, date, str]] = {
    "133741": ("tff", "Bitcoin", date(2018, 4, 10), ""),
    "133742": ("tff", "micro Bitcoin", date(2021, 5, 4), "a series of its own, never added to 133741"),
    "146021": ("tff", "Ether", date(2021, 4, 6), ""),
    "146022": ("tff", "micro Ether", date(2021, 12, 14), "a series of its own, never added to 146021"),
    "13874A": ("tff", "E-mini S&P 500", date(2006, 6, 13), ""),
    "13874+": ("tff", "S&P 500 consolidated", date(2010, 6, 15),
               "the CFTC's sum, contains 13874A; unit 250 USD before 2023-05-02, 50 USD from then on"),
    "209742": ("tff", "E-mini Nasdaq 100", date(2006, 6, 13), ""),
    "20974+": ("tff", "Nasdaq 100 consolidated", date(2010, 6, 15),
               "the CFTC's sum, contains 209742; unit 100 USD before 2023-05-02, 20 USD from then on"),
    "098662": ("tff", "US dollar index", date(2006, 6, 13), ""),
    "088691": ("disagg", "gold", date(2006, 6, 13), "not 088695, micro gold"),
    "084691": ("disagg", "silver", date(2006, 6, 13), "not 084694, micro silver"),
    "085692": ("disagg", "copper", date(2006, 6, 13), "not 085699, micro copper"),
    "067651": ("disagg", "WTI crude oil", date(2006, 6, 13), "not 067411 (ICE) or 06765A (financial)"),
    "023651": ("disagg", "natural gas", date(2006, 6, 13), "not 03565B, 03565C or 023391 (look-alikes)"),
}

# Column: the source's field. Its names follow no rule (swap__positions_short_all), so each is written out.
POSITIONS = {
    "tff": """open_interest open_interest_all
        dealer_long dealer_positions_long_all        dealer_short dealer_positions_short_all
        dealer_spread dealer_positions_spread_all    asset_mgr_long asset_mgr_positions_long
        asset_mgr_short asset_mgr_positions_short    asset_mgr_spread asset_mgr_positions_spread
        lev_money_long lev_money_positions_long      lev_money_short lev_money_positions_short
        lev_money_spread lev_money_positions_spread  other_long other_rept_positions_long
        other_short other_rept_positions_short       other_spread other_rept_positions_spread
        rest_long nonrept_positions_long_all         rest_short nonrept_positions_short_all""",
    "disagg": """open_interest open_interest_all
        producer_long prod_merc_positions_long       producer_short prod_merc_positions_short
        swap_long swap_positions_long_all            swap_short swap__positions_short_all
        swap_spread swap__positions_spread_all       managed_long m_money_positions_long_all
        managed_short m_money_positions_short_all    managed_spread m_money_positions_spread
        other_long other_rept_positions_long         other_short other_rept_positions_short
        other_spread other_rept_positions_spread     rest_long nonrept_positions_long_all
        rest_short nonrept_positions_short_all"""}
TRADERS = {
    "tff": """traders traders_tot_all
        dealer_n_long traders_dealer_long_all        dealer_n_short traders_dealer_short_all
        dealer_n_spread traders_dealer_spread_all    asset_mgr_n_long traders_asset_mgr_long_all
        asset_mgr_n_short traders_asset_mgr_short_all  asset_mgr_n_spread traders_asset_mgr_spread
        lev_money_n_long traders_lev_money_long_all  lev_money_n_short traders_lev_money_short_all
        lev_money_n_spread traders_lev_money_spread  other_n_long traders_other_rept_long_all
        other_n_short traders_other_rept_short       other_n_spread traders_other_rept_spread""",
    "disagg": """traders traders_tot_all
        producer_n_long traders_prod_merc_long_all   producer_n_short traders_prod_merc_short_all
        swap_n_long traders_swap_long_all            swap_n_short traders_swap_short_all
        swap_n_spread traders_swap_spread_all        managed_n_long traders_m_money_long_all
        managed_n_short traders_m_money_short_all    managed_n_spread traders_m_money_spread_all
        other_n_long traders_other_rept_long_all     other_n_short traders_other_rept_short
        other_n_spread traders_other_rept_spread"""}


def _pairs(text: str) -> dict[str, str]:
    w = text.split()
    return dict(zip(w[::2], w[1::2]))


POSITIONS = {k: _pairs(v) for k, v in POSITIONS.items()}
TRADERS = {k: _pairs(v) for k, v in TRADERS.items()}
VALUES = {k: [*POSITIONS[k], *TRADERS[k]] for k in DATASETS}       # what a revision is judged by
KEYS = ["code", "ts_us", "version"]


def schema(report: str) -> dict:
    return {"ts_us": pl.Int64, "code": pl.Utf8, "version": pl.Int64, "name": pl.Utf8, "units": pl.Utf8,
            **{c: pl.Int64 for c in VALUES[report]}, "due_us": pl.Int64, "loaded_us": pl.Int64, "updated_us": pl.Int64,
            "usable": pl.Boolean, "why": pl.Utf8, "collected_us": pl.Int64, "known_us": pl.Int64,
            "backfilled": pl.Boolean}


# ---------------------------------------------------------------- when a report came out

# Days the president closed the federal offices, beside the holidays: 24 and 26 December by executive order, the days
# of mourning for Ford, Bush and Carter. A new order has to be added; until then a report looks due a day early.
CLOSED = {date.fromisoformat(d) for d in """2007-01-02 2007-12-24 2008-12-26 2012-12-24 2014-12-26 2018-12-05 2018-12-24
    2019-12-24 2020-12-24 2024-12-24 2025-01-09 2025-12-24 2025-12-26 2026-12-24""".split()}


def fed_holidays(y: int) -> set[date]:
    """The federal holidays of a year as observed (xstocks.us_holidays has the NYSE's, which differ)."""
    def observed(d: date) -> date:
        return d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d
    fixed = [date(y, 1, 1), date(y, 7, 4), date(y, 11, 11), date(y, 12, 25), date(y + 1, 1, 1)]
    if y >= 2021:
        fixed.append(date(y, 6, 19))
    return {_nth(y, 1, 0, 3), _nth(y, 2, 0, 3), _nth(y, 5, 0, -1), _nth(y, 9, 0, 1), _nth(y, 10, 0, 2),
            _nth(y, 11, 3, 4), *map(observed, fixed)}


def workday(d: date) -> bool:
    """A day the federal offices are open."""
    return d.weekday() < 5 and d not in CLOSED and d not in fed_holidays(d.year)


def _step(d: date, n: int, ok: Callable[[date], bool]) -> date:
    while n:
        d += timedelta(days=1)
        n -= ok(d)
    return d


def release_day(day: date) -> date:
    """The rule: the third federal working day after the report's day, the second since the two reports a week."""
    return _step(day, 2 if day >= SEMIWEEKLY else 3, workday)


def ny_us(d: date) -> int:
    """15:30 in New York on that day."""
    return int(datetime.combine(d, RELEASE, NY).timestamp()) * 1_000_000


def safe_us(released: date) -> int:
    """The release plus the margin: 15:30 on the next day that is a trading day and an open day of the offices."""
    return ny_us(_step(released, 1, lambda d: workday(d) and d not in us_holidays(d.year)))


def _delays() -> dict[date, tuple[date, bool, str]]:
    """Report day: (released, dated safely, why and by which source). Two shutdowns have only the CFTC's plan: the
    later date it allows, not usable."""
    api = "the API's load times"
    table = [
        ("2010-02-09 2010-02-19", False, "offices closed for snow, no release day found"),
        ("2012-11-27 2012-12-05", True, "reissued corrected, CFTC announcement of 2012-12-05"),
        ("2013-10-01 2013-10-25", True, "shutdown, CFTC release 6745-13"),
        ("2013-10-08 2013-11-01 2013-10-15 2013-11-01 2013-10-22 2013-11-08 2013-10-29 2013-11-08", False,
         "shutdown, only the plan by week of CFTC release 6745-13"),
        ("2018-12-24 2019-02-01 2018-12-31 2019-02-05 2019-01-08 2019-02-08 2019-01-15 2019-02-12 2019-01-22 2019-02-15 "
         "2019-01-29 2019-02-19 2019-02-05 2019-02-22 2019-02-12 2019-02-26 2019-02-19 2019-03-01 2019-02-26 2019-03-05",
         False, "shutdown, only the CFTC's plan (release 7864-19, changed on 2019-01-29)"),
        ("2023-01-31 2023-02-24 2023-02-07 2023-03-03 2023-02-14 2023-03-08 2023-02-21 2023-03-10 2023-02-28 2023-03-14 "
         "2023-03-07 2023-03-16 2023-03-14 2023-03-21", True, f"ION outage, {api}"),
        ("2025-09-30 2025-11-19 2025-10-07 2025-11-21 2025-10-14 2025-11-25 2025-10-21 2025-12-02 2025-10-28 2025-12-05 "
         "2025-11-04 2025-12-09 2025-11-10 2025-12-10 2025-11-18 2025-12-12 2025-11-25 2025-12-15 2025-12-02 2025-12-17 "
         "2025-12-09 2025-12-19 2025-12-16 2025-12-23", True, f"shutdown, {api} and CFTC release 9147-25"),
    ]
    return {date.fromisoformat(a): (date.fromisoformat(b), ok, why)
            for days, ok, why in table for a, b in _pairs(days).items()}


DELAYS = _delays()

# The first report day published as it happened, and the day the CFTC put the history before it on its site.
LIVE_FROM = {"tff": (date(2010, 7, 27), date(2010, 12, 6), "CFTC releases 5857-10 and 5943-10"),
             "disagg": (date(2009, 9, 1), date(2009, 10, 20), "CFTC release 5710-09 and its explanatory notes"),
             "023651": (date(2009, 12, 1), date(2010, 5, 7), "CFTC release 5760-09 and announcement of 2010-05-07")}
# Every row was loaded into the API on these days: no sign of when it was published or changed.
BULK = {"tff": date(2022, 9, 13), "disagg": date(2022, 8, 1)}


def dated(report: str, code: str, day: date, updated_us: int) -> tuple[int, int, bool, str]:
    """(due_us, known_us, usable, why) of a row of the history."""
    first, history, src = LIVE_FROM.get(code) or LIVE_FROM[report]
    released, usable, why = DELAYS.get(day) or (release_day(day), True, "")
    if day < first:
        released, usable, why = history, False, f"before this report existed; its history came out later ({src})"
    known = safe_us(released)
    if updated_us > known and datetime.fromtimestamp(updated_us / 1e6, NY).date() != BULK[report]:
        known, why = updated_us, (why + "; " if why else "") + "loaded or changed later at the source, known from then"
    return ny_us(released), known, usable, why


def next_day(day: date) -> date:
    """The report day after `day` by the calendar: the next week's Tuesday, since SEMIWEEKLY the next Monday or
    Wednesday."""
    if day >= SEMIWEEKLY:
        return _step(day, 1, lambda d: d.weekday() in (0, 2))
    return min(day + timedelta(days=8 - day.weekday()), SEMIWEEKLY)


# ---------------------------------------------------------------- the API

def get(url: str, tries: int = 4) -> object:
    """GET of JSON; 429, 5xx and network errors tried again, anything else raised."""
    for k in range(tries):
        time.sleep(PAUSE_S if not k else 15.0 * 2 ** k)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if k == tries - 1 or (e.code != 429 and e.code < 500):
                raise
        except (OSError, http.client.HTTPException, json.JSONDecodeError):
            if k == tries - 1:
                raise


CODE, DAY, NAME, UNITS = ("cftc_contract_market_code", "report_date_as_yyyy_mm_dd", "market_and_exchange_names",
                          "contract_units")


def codes(report: str) -> list[str]:
    return [c for c, m in MARKETS.items() if m[0] == report]


def url(report: str) -> str:
    fields = [":created_at", ":updated_at", CODE, DAY, NAME, UNITS, *POSITIONS[report].values(),
              *TRADERS[report].values()]
    q = {"$select": ",".join(fields), "$where": f"{CODE} in({','.join(repr(c) for c in codes(report))})",
         "$order": f"{CODE},{DAY}", "$limit": LIMIT}
    return f"{BASE}/{DATASETS[report]}.json?{urllib.parse.urlencode(q)}"


def _us(text: str) -> int:
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1e6)


def _clean(text: str) -> str:
    return " ".join(text.split()).strip("'\"")


def parse(report: str, answer: object) -> dict[tuple[str, date], dict]:
    """{(code, report day): row} of the MARKETS codes. A position the source lacks is an error (its fields changed), a
    count of traders it lacks is null; the same code and day twice is an error, never a choice."""
    if not isinstance(answer, list):
        raise ValueError(f"not a list of rows: {str(answer)[:80]}")
    if len(answer) >= LIMIT:
        raise ValueError(f"{len(answer)} rows, the answer may be cut off")
    want, out = set(codes(report)), {}
    for r in answer:
        code, day = r[CODE].strip(), date.fromisoformat(r[DAY][:10])
        if code not in want:
            continue
        if (code, day) in out:
            raise ValueError(f"{code} has two rows for {day}")
        out[code, day] = {"ts_us": pit.us_of(day), "code": code, "name": _clean(r[NAME]),
                          "units": _clean(r.get(UNITS) or ""), "loaded_us": _us(r[":created_at"]),
                          "updated_us": _us(r[":updated_at"]),
                          **{c: int(r[f]) for c, f in POSITIONS[report].items()},
                          **{c: None if r.get(f) is None else int(r[f]) for c, f in TRADERS[report].items()}}
    return out


# ---------------------------------------------------------------- one run

def stored(report: str) -> pl.DataFrame:
    df = pit.read(SOURCE, report)
    return pl.DataFrame(schema=schema(report)) if df is None else df


def latest(df: pl.DataFrame) -> pl.DataFrame:
    """The newest version of each code and report day."""
    return df.sort(KEYS).unique(["code", "ts_us"], keep="last", maintain_order=True)


def as_of(report: str, t_us: int, usable: bool = True) -> pl.DataFrame:
    """What was known at t_us: the newest version of each code and report day by then, unusable weeks left out."""
    df = pit.as_of(stored(report), t_us)
    return latest(df.filter(pl.col("usable")) if usable else df)


def news(report: str, rows: dict[tuple[str, date], dict], old: pl.DataFrame, got: int) -> pl.DataFrame:
    """The rows to store: a code's whole history when it has none yet, then each report not stored and each one whose
    numbers differ from its newest stored version."""
    have = {(r["code"], r["ts_us"]): r for r in latest(old).iter_rows(named=True)}
    known_codes = {c for c, _ in have}
    out = []
    for (code, day), r in rows.items():
        was = have.get((code, r["ts_us"]))
        if was and all(was[c] == r[c] for c in VALUES[report]):
            continue
        due, known, usable, why = dated(report, code, day, r["updated_us"])
        old_news = code not in known_codes and known <= got
        if not old_news:                       # seen as it came out, or as it was changed: known now
            known, usable, why = got, True, "revision" if was else ""
        out.append({**r, "version": was["version"] + 1 if was else 1, "due_us": due, "usable": usable, "why": why,
                    "collected_us": got, "known_us": known, "backfilled": old_news})
    return pl.DataFrame(out, schema=schema(report))


def _days(df: pl.DataFrame, code: str) -> list[date]:
    return sorted({pit.day_of(t) for t in df.filter(pl.col("code") == code)["ts_us"].to_list()})


def missing(days: list[date]) -> list[date]:
    """The calendar's report days between the first and the last stored one without a report: a week without any before
    SEMIWEEKLY, then a Monday or Wednesday without one before the next. The CFTC skips some around holidays."""
    out = []
    for a, b in zip(days, days[1:]):
        d = next_day(a)
        while (n := next_day(d)) <= b:
            out.append(d)
            d = n
    return out


def overdue(day: date, now: int) -> float:
    """Days since the report after `day` should have come out, by the rule."""
    return (now - ny_us(release_day(next_day(day)))) / pit.DAY_US


def changes(df: pl.DataFrame) -> list[str]:
    """Every change of a contract's name or unit from one report to the next, code by code."""
    out, last = [], {}
    for r in latest(df).iter_rows(named=True):
        was = last.get(r["code"])
        for c in ("name", "units"):
            if was and was[c] != r[c]:
                out.append(f"{r['code']} {pit.day_of(r['ts_us'])}: {c} {was[c]} -> {r[c]}")
        last[r["code"]] = r
    return out


def report_md(tables: dict[str, pl.DataFrame], errors: dict[str, str], now: int) -> str:
    """reports/cftc_cot/latest.md: counts and dates, no position and no return."""
    out = [f"# CFTC trader positioning: the record ({pit.day_of(now)})", "",
           "`results/cftc_cot_prereg.md`. Counts and dates only. Weekly to 2026-12-08, twice a week since 2026-12-14. "
           "Unusable: no safe date for when the numbers became known.", "",
           "| code | contract | first report | last report | reports | missing | revisions | unusable | seen live |",
           "|---|---|---|---|--:|--:|--:|--:|--:|"]
    lacks, revised, why = {}, [], {}
    for code, (rep, name, _, _) in MARKETS.items():
        df = tables[rep].filter(pl.col("code") == code)
        days = _days(df, code)
        first = df.filter(pl.col("version") == 1)
        gone, again = missing(days), df.filter(pl.col("version") > 1)
        out.append(f"| {code} | {name} | {days[0] if days else '-'} | {days[-1] if days else '-'} | {len(days)} | "
                   f"{len(gone)} | {again.height} | {first.filter(~pl.col('usable')).height} | "
                   f"{first.filter(~pl.col('backfilled')).height} |")
        for d in gone:
            lacks.setdefault(d, []).append(code)
        revised += [f"{code} {pit.day_of(t)} (version {v}, seen {pit.day_of(k)})"
                    for t, v, k in again.select("ts_us", "version", "known_us").iter_rows()]
        for w, a, b, n in (first.filter(~pl.col("usable")).group_by("why")
                           .agg(pl.col("ts_us").min(), pl.col("ts_us").max().alias("to"), pl.len()).iter_rows()):
            why.setdefault(w, []).append((a, b, n))
    out += ["", "## Unusable weeks, by reason", ""]
    out += [f"- {w}: {pit.day_of(min(a for a, _, _ in v))} to {pit.day_of(max(b for _, b, _ in v))}, "
            f"{sum(n for _, _, n in v)} rows, {len(v)} contract{'s' * (len(v) > 1)}"
            for w, v in sorted(why.items(), key=lambda x: x[1])] or ["- none"]
    for title, rows in (("Missing reports", [f"{d}: {', '.join(c)}" for d, c in sorted(lacks.items())]),
                        ("Revisions (the first numbers stay)", revised),
                        ("Names and units that changed inside a code", [c for d in tables.values() for c in changes(d)]),
                        ("Notes on the contracts", [f"{c} {m[1]}: {m[3]}" for c, m in MARKETS.items() if m[3]]),
                        ("Red", [f"{k}: {v}" for k, v in errors.items()])):
        out += ["", f"## {title}", ""] + ([f"- {r}" for r in rows[-60:]] or ["- none"])
        if len(rows) > 60:
            out.append(f"- and {len(rows) - 60} earlier ones")
    return "\n".join(out) + "\n"


def run(dry: bool = False, fetch: Callable[[str], object] | None = None, now: int | None = None) -> dict:
    fetch = fetch or get
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    tables: dict[str, pl.DataFrame] = {}
    at = now or pit.now_us()

    def one(rep: str) -> None:
        old = tables[rep] = stored(rep)
        rows = parse(rep, fetch(url(rep)))
        new = news(rep, rows, old, now or pit.now_us())
        pit.append(SOURCE, rep, new, KEYS, dry)
        tables[rep] = pl.concat([old.select(list(schema(rep))), new]).sort(KEYS)
        if again := new.filter(pl.col("version") > 1).height:
            notes[f"{rep} revised"] = f"{again} rows changed at the source, stored beside the first ones"
        lost = set(old.select("code", "ts_us").iter_rows()) - {(r["code"], r["ts_us"]) for r in rows.values()}
        if lost:
            notes[f"{rep} withdrawn"] = f"{len(lost)} stored reports are no longer in the answer; they stay"
        if none := set(codes(rep)) - {c for c, _ in rows}:
            errors[f"{rep} codes"] = f"no row for {', '.join(sorted(none))}"

    for rep in DATASETS:
        pit.step(errors, rep, lambda r=rep: one(r))
    health = {}
    for rep, df in tables.items():
        late = {c: overdue(d[-1], at) for c in codes(rep) if (d := _days(df, c))}
        if red := sorted(c for c, n in late.items() if n > OVERDUE_DAYS):
            errors[f"{rep} overdue"] = (f"next report over {OVERDUE_DAYS} days late, by {max(late.values()):.0f}: "
                                        f"{', '.join(red)}")
        h = pit.table_health(SOURCE, rep, KEYS + VALUES[rep], pit.DAY_US, at, by="code")
        health[rep] = {**h, "gaps": 0}         # not daily: a late report is an error above, a skipped one is in the report
    doc = pit.write_health(SOURCE, health, errors, dry, notes)
    if len(tables) == len(DATASETS) and not dry:
        out = lab_report.REPORTS / SOURCE
        out.mkdir(parents=True, exist_ok=True)
        (out / "latest.tmp").write_text(report_md(tables, errors, at), encoding="utf-8")
        os.replace(out / "latest.tmp", out / "latest.md")
    for k, v in {**errors, **notes}.items():
        print(f"{k}: {v}")
    return doc


def main(argv: list[str]) -> int:
    doc = run("--dry-run" in argv)
    return pit.exit_code({k: v for k, v in doc["errors"].items() if k in DATASETS}, len(DATASETS))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
