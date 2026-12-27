"""What Hyperliquid's HLP vault and its child vaults hold per coin, every 15 minutes, public endpoint only
(results/hlp_inventory_prereg.md). Data only.

    python -m lab.collect.hlp_positions            one run (the job free-hlp-positions), health.json, the day's report
    python -m lab.collect.hlp_positions report     the report only (reports/hlp_positions/latest.md)
    python -m lab.collect.hlp_positions --dry-run  fetch and print counts, write nothing

A run: `vaultDetails` of HLP names the children, `allMids`, then `clearinghouseState` of HLP and each child, on the client
of lab.collect.hl_perps_1d (one request every 2.5 s; a 429 waits, the third one stops the run, and so does RUN_MAX_S):
weight 20 + 2 + 2 an account, 38 with 7 children of the 1,200 a minute an address has. What was read is stored.

Under $PYTHIA_FREE/hlp_positions/<table>/<UTC day>.parquet (lab.collect.pit; a stored row is never overwritten). Every row
has ts_us (the venue's time of the state; for children and mids the time it was read), collected_us, known_us, backfilled
and slot_us, the quarter hour the run started in:
  children   address: the child vaults HLP named in this slot
  accounts   address, account_value, notional, margin_used, coins (0: it holds nothing)
  positions  address, coin, size (signed, in coins), notional (USD at the mark, unsigned), entry, upnl, leverage,
             leverage_type. No row in a slot whose account is stored: not held
  mids       coin, mid: the main venue's perps
  health.json  the feeds row hlp-positions

The report, the health file and the log hold counts only, never a size, a price or a P&L. No book, bot or engine reads it.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import date
from typing import Callable

import polars as pl

from .. import report
from . import hl_perps_1d as D
from . import pit
from .hlp import HLP

SOURCE = "hlp_positions"
SLOT_US = 15 * 60 * 1_000_000
SLOTS_DAY = pit.DAY_US // SLOT_US
RUN_MAX_S = 8 * 60                           # a run ends before the next one starts
MIN_SHARE = 0.90
BUDGET_MB = 5.0                              # stored a day
BACKUP_LINE = "- free/hlp_positions"
KEYS = {"children": ["slot_us", "address"], "accounts": ["slot_us", "address"],
        "positions": ["slot_us", "address", "coin"], "mids": ["slot_us", "coin"]}
_KEY = {"ts_us": pl.Int64, "slot_us": pl.Int64}
SCHEMA = {
    "children": {**_KEY, "address": pl.Utf8},
    "accounts": {**_KEY, "address": pl.Utf8, "account_value": pl.Float64, "notional": pl.Float64,
                 "margin_used": pl.Float64, "coins": pl.Int64},
    "positions": {**_KEY, "address": pl.Utf8, "coin": pl.Utf8, "size": pl.Float64, "notional": pl.Float64,
                  "entry": pl.Float64, "upnl": pl.Float64, "leverage": pl.Float64, "leverage_type": pl.Utf8},
    "mids": {**_KEY, "coin": pl.Utf8, "mid": pl.Float64}}


class Api(D.Api):
    """hl_perps_1d's client with this run's shorter end."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        super().__init__(opener, sleep, clock)
        self.end = clock() + RUN_MAX_S

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise D.Stopped(f"the run's {RUN_MAX_S // 60} minutes are up")
        if s > 0:
            self.sleep(s)


# ---------------------------------------------------------------- the answers (an error's text never holds a value)

def _num(v) -> float:
    x = float(v)
    if not math.isfinite(x):
        raise ValueError
    return x


def children(doc) -> list[str]:
    """The child vaults in HLP's vaultDetails."""
    try:
        kids = doc["relationship"]["data"]["childAddresses"]
        out = sorted({str(a).lower() for a in kids} - {HLP})
    except (LookupError, TypeError):
        raise ValueError("vaultDetails without its child vaults") from None
    if not out or not all(a.startswith("0x") and len(a) == 42 for a in out):
        raise ValueError(f"a list of {len(out)} child vaults, refused")
    return out


def perp_mids(doc) -> dict[str, float]:
    """The mids of the main venue's perps: no spot pair (@, /), outcome (#) or other dex (:)."""
    try:
        out = {c: _num(v) for c, v in doc.items() if not any(x in c for x in "@#/:")}
    except (AttributeError, TypeError, ValueError):
        raise ValueError("mids in another form") from None
    if not out:
        raise ValueError("no mid of a perp")
    return out


def state(doc) -> tuple[int, dict, list[dict]]:
    """(the venue's time in us, the account's row, its positions) of one clearinghouseState answer."""
    try:
        m, pos = doc["marginSummary"], []
        for a in doc["assetPositions"]:
            p = a["position"]
            pos.append({"coin": str(p["coin"]), "size": _num(p["szi"]), "notional": _num(p["positionValue"]),
                        "entry": _num(p["entryPx"]), "upnl": _num(p["unrealizedPnl"]),
                        "leverage": _num(p["leverage"]["value"]), "leverage_type": str(p["leverage"]["type"])})
        acc = {"account_value": _num(m["accountValue"]), "notional": _num(m["totalNtlPos"]),
               "margin_used": _num(m["totalMarginUsed"]), "coins": len(pos)}
        return int(doc["time"]) * 1000, acc, pos
    except (LookupError, TypeError, ValueError):
        raise ValueError("an account without its fields") from None


# ---------------------------------------------------------------- storage: one file per table and UTC day

def days(table: str) -> list[str]:
    return sorted(p.stem for p in (pit.FREE / SOURCE / table).glob("????-??-??.parquet"))


def stored(table: str, day: str) -> pl.DataFrame:
    df = pit.read(SOURCE, f"{table}/{day}")
    return pl.DataFrame(schema=SCHEMA[table]) if df is None else df


def named(day: str) -> set[str]:
    """Every child HLP named on a day."""
    return set(stored("children", day)["address"])


def last_children() -> list[str]:
    """The children of the newest stored list."""
    d = days("children")
    if not d:
        return []
    df = stored("children", d[-1])
    return sorted(df.filter(pl.col("slot_us") == pl.col("slot_us").max())["address"])


def day_mb(day: str) -> float:
    return sum(p.stat().st_size for t in KEYS if (p := pit.path(SOURCE, f"{t}/{day}")).exists()) / 1e6


def short(address: str) -> str:
    return "HLP" if address == HLP else f"{address[:6]}..{address[-4:]}"


# ---------------------------------------------------------------- one run

def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or Api()
    clock = pit.now_us if now is None else lambda: now
    start = clock()
    slot = start - start % SLOT_US
    day, before = str(pit.day_of(slot)), str(pit.day_of(slot - pit.DAY_US))
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    kids: list[str] = []
    new: dict[str, list[pl.DataFrame]] = {t: [] for t in KEYS}

    def put(table: str, rows: list[dict], known: int) -> None:
        if rows:
            df = pl.DataFrame([{"slot_us": slot, **r} for r in rows], schema=SCHEMA[table])
            new[table].append(pit.stamp(df, known))

    def ask(name: str, fn: Callable[[], None]) -> None:
        """One part; a failure is the run's error and the others go on, only Stopped ends the run."""
        try:
            fn()
        except D.FAILURES as e:
            errors[name] = f"{type(e).__name__}: {e}"[:120]

    def do_children() -> None:
        kids.extend(children(fetch(D.API, {"type": "vaultDetails", "vaultAddress": HLP})))
        got = clock()
        put("children", [{"ts_us": got, "address": a} for a in kids], got)

    def do_mids() -> None:
        mids = perp_mids(fetch(D.API, {"type": "allMids"}))
        got = clock()
        put("mids", [{"ts_us": got, "coin": c, "mid": v} for c, v in mids.items()], got)

    def do_account(address: str) -> None:
        ts, acc, pos = state(fetch(D.API, {"type": "clearinghouseState", "user": address}))
        got = clock()
        put("positions", [{"ts_us": ts, "address": address, **p} for p in pos], got)
        put("accounts", [{"ts_us": ts, "address": address, **acc}], got)

    def plan(names: list[str]) -> list[str]:
        """HLP, its children and those named yesterday or today that left, without the accounts this slot already has."""
        return [a for a in [HLP, *names, *sorted(old - set(names))] if a not in have]

    have = set(stored("accounts", day).filter(pl.col("slot_us") == slot)["address"])
    old = named(before) | named(day)                         # before this run's list is stored
    last = last_children()
    todo = plan(last)
    try:
        ask("list", do_children)
        if kids:
            todo = plan(kids)
            if gone := sorted(old - set(kids)):
                notes["left"] = f"no longer on HLP's list, still asked: {', '.join(map(short, gone))}"
            if last and (fresh := sorted(set(kids) - set(last) - old)):
                notes["new"] = f"new on HLP's list: {', '.join(map(short, fresh))}"
        ask("mids", do_mids)
        while todo:
            ask(short(todo[0]), lambda: do_account(todo[0]))
            todo.pop(0)
    except D.Stopped as e:
        errors["stopped"] = f"{e}; {len(todo)} accounts not read"
    finally:
        # the accounts last: a run killed in between leaves no account row, so the slot does not count as there
        for t in ("children", "mids", "positions", "accounts"):
            if new[t]:
                pit.append(SOURCE, f"{t}/{day}", pl.concat(new[t]), KEYS[t], dry)
    doc = health(errors, notes, start, dry)
    if not dry:
        pit.step(errors, "report", lambda: daily_report(start))
        if "report" in errors:
            doc = health(errors, notes, start, dry)
    return {**doc, "read": len(new["accounts"]), "had": len(have)}


# ---------------------------------------------------------------- slots and health

def full_slots(day: str) -> set[int]:
    """The slots of a day that are there: the list, HLP and every child on the list stored."""
    acc, kids = stored("accounts", day), stored("children", day)
    lacking = kids.join(acc, on=["slot_us", "address"], how="anti")["slot_us"]
    return (set(acc.filter(pl.col("address") == HLP)["slot_us"]) & set(kids["slot_us"])) - set(lacking)


def first_slot() -> int | None:
    """The first slot anything was stored in."""
    firsts = [int(stored(t, d[0])["slot_us"].min()) for t in KEYS if (d := days(t))]
    return min(firsts, default=None)


def slots(day: str, first: int | None, until: int | None = None) -> tuple[int, int]:
    """(slots that are there, slots expected) of a day, from the first stored slot on, up to `until`."""
    lo = pit.us_of(date.fromisoformat(day))
    hi = lo + pit.DAY_US if until is None else min(lo + pit.DAY_US, until)
    want = 0 if first is None else max(0, (hi - max(lo, first)) // SLOT_US)
    return sum(s < hi for s in full_slots(day)), want


def health(errors: dict[str, str], notes: dict[str, str], now: int, dry: bool = False) -> dict:
    """health.json: the run's errors, the newest stored account, yesterday's slots."""
    yesterday = str(pit.day_of(now - pit.DAY_US))
    n, want = slots(yesterday, first_slot())
    errors.pop("slots", None)
    if n < MIN_SHARE * want:
        errors["slots"] = f"{yesterday} {n} of {want} slots (under {MIN_SHARE * 100:.0f} %)"
    if (mb := day_mb(yesterday)) > BUDGET_MB:
        notes["disk"] = f"{yesterday} took {mb:.1f} MB, over the {BUDGET_MB:.0f} MB a day allowed"
    d = days("accounts")
    df = stored("accounts", d[-1]) if d else None
    missing = [] if df is None else [c for c in [*SCHEMA["accounts"], *pit.PIT] if c not in df.columns]
    h = {"rows": 0 if df is None else df.height, "last_ts_us": None if df is None else int(df["ts_us"].max()),
         "missing": missing, "schema_ok": not missing, "slots_yesterday": n, "slots_expected": want}
    return pit.write_health(SOURCE, {"accounts": h}, errors, dry, notes)


# ---------------------------------------------------------------- the report

def daily_report(now: int) -> None:
    """The report once a UTC day, on its first run."""
    p = report.REPORTS / SOURCE / "latest.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8")).get("written") == str(pit.day_of(now)):
        return
    write_report(now)


def day_row(day: str, first: int | None, until: int | None = None) -> dict:
    n, want = slots(day, first, until)
    pos = stored("positions", day)
    return {"day": day, "accounts": stored("accounts", day)["address"].n_unique(),
            "coins": pos["coin"].n_unique(), "slots": n, "expected": want, "missed": max(0, want - n),
            "mb": round(day_mb(day), 2)}


def account_rows(day: str) -> list[dict]:
    """Per account of a day: its slots, coins held in the newest one and at any time of the day."""
    acc, pos, kids = stored("accounts", day), stored("positions", day), last_children()
    ever = dict(pos.group_by("address").agg(pl.col("coin").n_unique()).iter_rows())
    out = [{"account": short(a), "on the list": "yes" if a == HLP or a in kids else "no", "slots": n,
            "coins at the end": last, "coins that day": ever.get(a, 0)}
           for a, n, last in acc.sort("slot_us").group_by("address", maintain_order=True).agg(
               pl.len(), pl.col("coins").last()).iter_rows()]
    return sorted(out, key=lambda r: (r["account"] != "HLP", r["account"]))


def write_report(now: int) -> dict:
    """The last finished day (today's slots so far while there is none), and the 14 days up to it."""
    today, first, seen = str(pit.day_of(now)), first_slot(), days("accounts")
    done = [d for d in seen if d < today]
    until = now - now % SLOT_US + SLOT_US
    day = done[-1] if done else today
    span = [str(pit.day_of(now - k * pit.DAY_US)) for k in range(1, 15)] if done else [today]
    rows = [day_row(d, first, until) for d in span if first is not None and pit.day_of(first) <= date.fromisoformat(d)]
    lead = rows[0] if rows else day_row(day, first, until)   # yesterday, with or without a stored slot
    good = bool(lead["expected"]) and lead["slots"] >= MIN_SHARE * lead["expected"] and lead["mb"] <= BUDGET_MB
    head = (f"{lead['day']}: {lead['slots']} of {lead['expected']} slots, {lead['accounts']} accounts, "
            f"{lead['coins']} coins held, {lead['mb']:.2f} MB.")
    full = sum(d < today and slots(d, None)[0] >= MIN_SHARE * SLOTS_DAY for d in seen)
    over = [r["day"] for r in rows if r["mb"] > BUDGET_MB]
    text = "\n".join([
        "# HLP's positions per coin", "", f"{today}. {head}", "",
        "Counts only (results/hlp_inventory_prereg.md): no size, price or profit. A slot is a quarter hour (UTC); it is "
        "there when the list of child vaults, HLP and every child on the list were stored.", "",
        f"Days with at least {MIN_SHARE * 100:.0f} % of their {SLOTS_DAY} slots: {full}. A study needs 90 and at least "
        "10 separate cascades.", "",
        "## By day", "", report.table(rows, ["day", "accounts", "coins", "slots", "expected", "missed", "mb"]),
        f"## Accounts on {day}", "",
        report.table(account_rows(day), ["account", "on the list", "slots", "coins at the end", "coins that day"]),
        *([f"Over the {BUDGET_MB:.0f} MB a day allowed: {', '.join(over)}.", ""] if over else []),
        f"The venue keeps no history of this. The folder is not in the backup; the line for it in jobs.yaml is "
        f"`{BACKUP_LINE}`, the owner decides.", ""])
    items = [{"label": "Slots", "value": f"{lead['slots']} of {lead['expected']}", "status": "ok" if good else "bad"},
             {"label": "Accounts", "value": str(lead["accounts"])}, {"label": "Coins held", "value": str(lead["coins"])},
             {"label": "MB a day", "value": f"{lead['mb']:.2f}"}]
    data = {**report.feed_header("HLP's positions", "ok" if good else "watch", head, items, now // 1000),
            "written": today, "full_days": full, "days": rows, "accounts": account_rows(day)}
    report.write(SOURCE, text, data)
    return data


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", nargs="?", choices=["run", "report"], default="run")
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    if a.what == "report":
        write_report(pit.now_us())
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, api)
    for k, v in {**doc["errors"], **doc.get("notes", {})}.items():
        print(f"{k}: {v}", flush=True)
    return 0 if doc["read"] or doc["had"] else 1


if __name__ == "__main__":
    sys.exit(main())
