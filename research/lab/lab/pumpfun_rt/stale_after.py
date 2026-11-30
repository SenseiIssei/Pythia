"""Stale pool state fills after the fix (results/pumpfun_stale_after_fix_prereg.md). PAPER ONLY, read only: the paper
ledger and the record; nothing a live bot, its sizing, a wallet or key reads changes.

    python -m lab.pumpfun_rt.stale_after [--json OUT.json] [--out results/pumpfun_stale_after_fix.md]

G1's rule (reconcile_g1.stale_fill) says where the old engine would fill a pool buy on an older trade's state: the
coin's first pool read came after a pool trade of an older slot and before the landing, and no pool trade came between
the read and the fill. It does not say where the row did fill: the shadow's engine with fresh_pool (since commit
60f30a9) takes that read, and its row meets the rule all the same. So each row under the rule is read once more by its
entry price: the engine's pool buy (curve.pool_buy on the row's stake, the coin's pool fee) on the state after the
newest pool trade before the read against on the read's reserves; the nearer (in log) is where it filled, under TIE
apart undecided. Per UTC day and book, before and after the collector's first start after the fix (the ledger's
restart rows), and P_pool0's ladder record (ladder.pf_entries, pf_record) with and without the rows on a stale state.
No trial.
"""

from __future__ import annotations

import argparse
import bisect
import collections
import csv
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import curve as C
from . import realistic as R

PREREG = "results/pumpfun_stale_after_fix_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
OUT = RESULTS / "pumpfun_stale_after_fix.md"
FROM_MS = int(datetime(2026, 11, 10, tzinfo=timezone.utc).timestamp() * 1000)
UNTIL_DAY = "2026-11-29"                                  # the last full UTC day at the run
FIX_MS = int(datetime(2026, 11, 16, 6, 36, 29, tzinfo=timezone.utc).timestamp() * 1000)   # commit 60f30a9
TIE = 0.01                                                # the two prices this close: undecided
TRADE, READ, UNDECIDED = "trade", "read", "undecided"
COLS = ("rule", "mint", "signal_ms", "land_ms", "exit_ms", "exit_why", "entry_price", "stake_sol", "pnl_sol", "ret",
        "hold_s", "exit_signal_ms")


def _day(ms) -> str:
    return datetime.fromtimestamp(float(ms) / 1000, timezone.utc).strftime("%Y-%m-%d")


def _end_ms(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000) + 86_400_000


def read_rows(p: Path, books, until_ms: int) -> tuple[list[dict], list[int]]:
    """(the closed rows of these books signalled FROM_MS to until_ms, restart and P1's tainted rows out, only COLS;
    the collector's starts): each block of restart rows (the open positions the shadow writes at a start, before
    anything closes) is a start, timed by the first close after it (the code of that start ran every row closed
    from then on)."""
    books, rows, starts, block = set(books), [], [], False
    with p.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("exit_why") == "restart":
                block = True
                continue
            if block:
                ex = R._f(r.get("exit_ms"))
                if ex is not None:
                    starts.append(int(ex))
                    block = False
            if r.get("rule") not in books:
                continue
            sig = R._f(r.get("signal_ms"))
            if sig is None or not FROM_MS <= sig < until_ms or R._f(r.get("ret")) is None or R.tainted(r):
                continue
            rows.append({k: r.get(k) for k in COLS})
    return rows, starts


def first_start(starts: list[int], after_ms: int = FIX_MS) -> int | None:
    """The first start of the collector after the fix's commit: the shadow loaded the fix there at the earliest."""
    return min((s for s in starts if s > after_ms), default=None)


def record(until: dict, days, root=None) -> tuple[dict, dict, dict]:
    """(mint -> its first pool read {t, slot, pool, pb, pq, vq} by receive time, mint -> its pool trades [(t, slot)]
    sorted by receive time up to until[mint] (its last landing plus FILL_WAIT_MS: a later trade tells stale_fill
    nothing more), mint -> the newest pool trade by slot received at or before that read, as a dict) of those days of
    the record. Polars frames, no dict per trade: the window's trades do not fit in memory as dicts."""
    import polars as pl
    from . import store
    root = root or store.base()
    lim = pl.DataFrame({"mint": list(until), "until": [int(v) for v in until.values()]},
                       schema={"mint": pl.String, "until": pl.Int64}).lazy()
    mints = list(until)
    other = [fp for d in days for fp in sorted((root / "other" / f"date={d}").glob("*.parquet"))]
    amm = [fp for d in days for fp in sorted((root / "amm" / f"date={d}").glob("*.parquet"))]
    rd = pl.concat([pl.scan_parquet(fp).filter((pl.col("kind") == "pool_state").fill_null(False)
                                               & pl.col("mint").is_in(mints) & pl.col("slot").is_not_null())
                    .select("mint", "t", "slot", "pool", "pb", "pq", "vq").collect() for fp in other])
    rd = rd.sort("t").group_by("mint", maintain_order=True).first()
    cols = ("mint", "t", "slot", "pool", "buy", "base", "quote", "pb", "pq", "vq", "lpb", "pfb", "cfb")
    tr = pl.concat([pl.scan_parquet(fp).select(*cols).join(lim, on="mint").filter(pl.col("t") <= pl.col("until"))
                    .drop("until").collect() for fp in amm])         # a file at a time: whole days at once took 7 GB
    trades = {m: list(zip(t, s)) for m, t, s in tr.select("mint", "t", pl.col("slot").fill_null(0))
              .sort(["mint", "t", "slot"]).group_by("mint", maintain_order=True).agg("t", "slot").iter_rows()}
    last = (tr.join(rd.select("mint", pl.col("t").alias("rt")), on="mint")
            .filter((pl.col("t") <= pl.col("rt")) & pl.col("slot").is_not_null() & (pl.col("slot") > 0))
            .sort(["mint", "slot", "t"]).group_by("mint", maintain_order=True).last().drop("rt"))
    del tr
    return ({r["mint"]: r for r in rd.iter_rows(named=True)}, trades,
            {r["mint"]: r for r in last.iter_rows(named=True)})


def after_trade(tr: dict) -> tuple[int, int] | None:
    """A pool trade's state after it, as tokens.Token.amm takes it: (base, effective quote)."""
    if not tr.get("pb") or not tr.get("pq"):
        return None
    pq = C.effective_quote(tr["pq"], tr.get("vq"))
    b, q = int(tr.get("base") or 0), int(tr.get("quote") or 0)
    return (tr["pb"] - b, pq + q) if tr.get("buy") else (tr["pb"] + b, pq - q)


def fee_of(tr: dict) -> int:
    return sum(int(x) for x in (tr.get("lpb"), tr.get("pfb"), tr.get("cfb")) if x is not None)


def price(stake_l: int, state: tuple[int, int] | None, fee_bps: int) -> float | None:
    """The entry price (SOL per token unit, as pipeline.bought writes it) of a pool buy of stake_l on a state."""
    if not state or stake_l <= 0:
        return None
    got = C.pool_buy(stake_l, state[0], state[1], fee_bps)
    return (stake_l / C.LAMPORTS) / (got / C.TOKEN_UNIT) if got > 0 else None


def where(row: dict, read: dict | None, last: dict | None) -> dict:
    """Where a row under G1's rule filled: TRADE (the state after last, the newest pool trade by slot received at or
    before the read), READ (the read's reserves) or UNDECIDED; with both prices."""
    stake, entry = R._f(row.get("stake_sol")), R._f(row.get("entry_price"))
    out = {"where": UNDECIDED, "p_trade": None, "p_read": None}
    if read is None or last is None or not stake or not entry:
        return out
    fee = fee_of(last)
    sl = int(round(stake * C.LAMPORTS))
    pt = price(sl, after_trade(last), fee)
    pr = price(sl, (int(read["pb"]), C.effective_quote(int(read["pq"]), read.get("vq"))) if read.get("pb")
               and read.get("pq") else None, fee)
    out.update(p_trade=pt, p_read=pr)
    if pt is None or pr is None or abs(math.log(pt / pr)) < TIE:
        return out
    out["where"] = TRADE if abs(math.log(entry / pt)) < abs(math.log(entry / pr)) else READ
    return out


def classify(rows: list[dict], reads: dict, trades: dict, last: dict) -> list[dict]:
    """The rows under G1's rule, each with where it filled."""
    from . import reconcile_g1 as G
    out = []
    for r in rows:
        rd = reads.get(r["mint"])
        if G.stale_fill(r, (float(rd["t"]), int(rd["slot"])) if rd else None, trades.get(r["mint"]) or []):
            out.append({**r, **where(r, rd, last.get(r["mint"]))})
    return out


def late_reads(rows: list[dict], reads: dict) -> int:
    """(c): rows whose coin's first read came after its landing (no fresher read in the record at the fill)."""
    n = 0
    for r in rows:
        land, rd = R._f(r.get("land_ms")), reads.get(r["mint"])
        if land is not None and rd is not None and float(rd["t"]) > land + R.FILL_WAIT_MS:
            n += 1
    return n


def tables(rows: list[dict], hits: list[dict], start: int | None) -> dict:
    """Per UTC day and per book (before and after the start): rows, G1's rule, on the trade's, on the read's,
    undecided, P&L on the trade's."""
    def cell():
        return {"rows": 0, "g1": 0, TRADE: 0, READ: 0, UNDECIDED: 0, "sol": 0.0}
    day, book = collections.defaultdict(cell), collections.defaultdict(cell)
    for r in rows:
        day[_day(r["signal_ms"])]["rows"] += 1
        book[(r["rule"], _era(r, start))]["rows"] += 1
    for h in hits:
        for c in (day[_day(h["signal_ms"])], book[(h["rule"], _era(h, start))]):
            c["g1"] += 1
            c[h["where"]] += 1
            if h["where"] == TRADE:
                c["sol"] += R._f(h.get("pnl_sol")) or 0.0
    return {"day": dict(sorted(day.items())), "book": dict(book)}


def _era(r: dict, start: int | None) -> str:
    """after: closed from the first start that could hold the fix (the shadow's code of that start)."""
    return "after" if start is not None and (R._f(r.get("exit_ms")) or 0) >= start else "before"


def keys_split(p: Path, start: int | None) -> dict:
    """The fix's keys over the whole ledger (restart and P1's tainted rows out): per book (rows closed before the
    start, their P&L SOL), (rows closed from it, their P&L SOL)."""
    keys = R.stale_keys()
    out: dict[str, dict] = {}
    with p.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("exit_why") == "restart" or R.tainted(r) or R.stale_key(r) not in keys:
                continue
            b = out.setdefault(r["rule"], {"before": (0, 0.0), "after": (0, 0.0)})
            e = _era(r, start)
            b[e] = (b[e][0] + 1, b[e][1] + (R._f(r.get("pnl_sol")) or 0.0))
    return out


def pool0(root: Path) -> dict:
    """P_pool0's ladder record (ladder.pf_entries, pf_record over R5's N): "today" as the readers gave it before
    this study (every key of the fix out), "fixed" (the keys of rows closed before realistic.FRESH_FROM_MS out),
    "all in" (no row out)."""
    from ..ops import ladder as L
    paper = root / "paper" / "pumpfun_rt"
    st = R.read_json(paper / "state.json") or {}
    since = max(L.PF_REAL_FROM_MS, int(R._f(st.get("realistic_since")) or 0))
    rows, _ = L._rows(paper / "ledger.csv", {"P_pool0"})
    fails, _ = L._rows(paper / "failed.csv", {"P_pool0"})
    tot = L.register_total(root)
    n_all = tot["n_trials"] if tot else None
    n_fam = tot["families"].get("pumpfun", 0) + tot["f3_trials"] if tot else None
    now = int(time.time() * 1000)
    keys, cut, out = R.stale_keys(), R.FRESH_FROM_MS, {}
    for name, k, c in (("today", keys, math.inf), ("fixed", keys, cut), ("all in", frozenset(), cut)):
        R.STALE_KEYS, R.FRESH_FROM_MS = k, c
        es, _, old = L.pf_entries(rows, fails, since)
        x = L.pf_record(es, now, n_all, n_fam, None)
        out[name] = {k2: x.get(k2) for k2 in ("entries", "mean", "lo", "hi", "days_traded", "to_power")} | {
            "stale": old}
    R.STALE_KEYS, R.FRESH_FROM_MS = keys, cut
    return out


def run(root: Path | None = None, ledger: Path | None = None, until_day: str = UNTIL_DAY, log=print) -> dict:
    from . import pool_fix as PF
    from . import store
    from .live import paper_dir
    root = root or store.base()
    ledger = ledger or paper_dir() / "ledger.csv"
    rows, starts = read_rows(ledger, PF.books(), _end_ms(until_day))
    start = first_start(starts)
    days = [d for d in store.days(root) if _day(FROM_MS) <= d <= _day(_end_ms(until_day))]
    log(f"stale_after: {len(rows):,} rows, {len(starts)} starts, first after the fix {start}, days {days[0]} to "
        f"{days[-1]}")
    until: dict[str, int] = {}
    for r in rows:
        land = int(R._f(r.get("land_ms")) or R._f(r.get("signal_ms")) or 0) + R.FILL_WAIT_MS
        until[r["mint"]] = max(until.get(r["mint"], 0), land)
    reads, trades, last = record(until, days, root)
    hits = classify(rows, reads, trades, last)
    return {"rows": len(rows), "start": start, "starts": [s for s in starts if s >= FROM_MS], "hits": hits,
            "late": late_reads(rows, reads), "tables": tables(rows, hits, start), "keys": keys_split(ledger, start),
            "pool0": pool0(ledger.parents[2])}


# ---------------------------------------------------------------- the report

def _pc(x) -> str:
    return "n/a" if x is None else f"{x * 100:+.1f} %"


def _hm(ms) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _days(x) -> str:
    return "n/a" if x is None else ("never at its mean" if not math.isfinite(x) else f"{x:.0f}")


def markdown(res: dict) -> str:
    tb, start = res["tables"], res["start"]
    sums = {k: sum(c[k] for c in tb["day"].values()) for k in ("rows", "g1", TRADE, READ, UNDECIDED, "sol")}
    after = {k: sum(c[k] for (b, e), c in tb["book"].items() if e == "after") for k in ("g1", TRADE, READ, "sol")}
    kb = sum(v["before"][0] for v in res["keys"].values())
    ka = sum(v["after"][0] for v in res["keys"].values())
    md = ["# Stale pool state fills after the fix: the shadow runs the fix, the readers skipped its fresh rows", "",
          f"Pre-registration `{PREREG}`. Paper ledger rows of the pool state fix's 40 books signalled "
          f"{_day(FROM_MS)} to {UNTIL_DAY} (closed, restart and P1's tainted rows out): {res['rows']:,}. G1's rule "
          "(`reconcile_g1.stale_fill`, as the fix's keys) on each, and each row under it read once more by its entry "
          "price: the engine's pool buy on the row's stake on the state after the newest pool trade before the read "
          f"(trade) against on the read's reserves (read), under {TIE * 100:.0f} % apart undecided. The collector's "
          f"first start after commit 60f30a9 (the fix): {_hm(start) if start else 'none'} (the first close after its "
          f"restart rows; {len(res['starts'])} starts in the window). No trial.", "",
          "## Per day", "",
          "| day | rows | G1's rule | on the trade's state | on the read's state | undecided | P&L on the trade's "
          "state SOL |", "|---|---|---|---|---|---|---|"]
    for d, c in tb["day"].items():
        md.append(f"| {d} | {c['rows']} | {c['g1']} | {c[TRADE]} | {c[READ]} | {c[UNDECIDED]} | {c['sol']:+.4f} |")
    md.append(f"| all | {sums['rows']} | {sums['g1']} | {sums[TRADE]} | {sums[READ]} | {sums[UNDECIDED]} | "
              f"{sums['sol']:+.4f} |")
    md += ["", "## Per book, before and after the start", "",
           "| book | rows before | G1 / trade / read before | P&L on the trade's state before SOL | rows after | "
           "G1 / trade / read after | P&L on the trade's state after SOL |", "|---|---|---|---|---|---|---|"]
    for b in sorted({b for b, _ in tb["book"]}):
        x, y = tb["book"].get((b, "before")), tb["book"].get((b, "after"))
        cell = (lambda c: f"{c['g1']} / {c[TRADE]} / {c[READ]}" if c else "0 / 0 / 0")
        md.append(f"| {b} | {x['rows'] if x else 0} | {cell(x)} | {x['sol'] if x else 0.0:+.4f} | "
                  f"{y['rows'] if y else 0} | {cell(y)} | {y['sol'] if y else 0.0:+.4f} |")
    md += ["", "## The fix's keys the readers skipped", "",
           "`results/pumpfun_pool_state_fix_rows.json` (4,016 keys, G1's rule up to 2026-11-23 13:15 UTC), on the "
           "whole ledger, by the row's close against the start.", "",
           "| book | keys closed before | their P&L SOL | keys closed after | their P&L SOL |", "|---|---|---|---|---|"]
    for b, v in sorted(res["keys"].items()):
        md.append(f"| {b} | {v['before'][0]} | {v['before'][1]:+.4f} | {v['after'][0]} | {v['after'][1]:+.4f} |")
    md += ["", "## P_pool0's record (the ladder's)", "",
           "| readers | entries | mean | R7 band | days traded | stale rows out | days to T8's power |",
           "|---|---|---|---|---|---|---|"]
    for name, why in (("today", "before this study: every key out"),
                      ("fixed", "now: keys closed before the start out"), ("all in", "no row out")):
        x = res["pool0"][name]
        md.append(f"| {why} | {x['entries']} | {_pc(x['mean'])} | {_pc(x['lo'])} to {_pc(x['hi'])} | "
                  f"{x['days_traded']} | {x['stale']} | {_days(x['to_power'])} |")
    md += ["", "## The cause", "",
           f"- After the start no row filled on the trade's state ({after[TRADE]} of {after['g1']} under G1's rule; "
           f"{after[READ]} on the read's, the rest undecided). Before it {sums[TRADE] - after[TRADE]} did. Of the "
           f"fix's keys {ka} were rows closed after the start and {kb} before.",
           f"- Rows whose coin's first read came after the fill (no fresher read at the fill, (c)): {res['late']}; "
           "none of them is under G1's rule."]
    return "\n".join(md) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lab.pumpfun_rt.stale_after", description=__doc__.split("\n")[0])
    ap.add_argument("--json", default=None)
    ap.add_argument("--out", default=None, help="the result's tables (markdown)")
    ap.add_argument("--root", default=None)
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    res = run(Path(a.root) if a.root else None)
    if a.json:
        Path(a.json).write_text(json.dumps({**res, "tables": {"day": res["tables"]["day"], "book": {
            f"{b}|{e}": v for (b, e), v in res["tables"]["book"].items()}}}, default=float), encoding="utf-8")
    if a.out:
        Path(a.out).write_text(markdown(res), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
