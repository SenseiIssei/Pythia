"""H2: HLP paper book of 50 EUR with fixed withdrawal rules (results/hlp_h2_prereg.md). No real money.

    python -m lab.paper.hlp              one run (the job paper-hlp: daily 00:40 UTC)
    python -m lab.paper.hlp --dry-run    print today's row, write nothing

After the book, the same run judges H2 on and after 2026-12-16 00:40 UTC (lab.paper.hlp_h2, frozen once in
reports/hlp/h2.json; "not yet" before).

Reads the hourly record of lab.collect.hlp (free/hlp/snap.parquet). The index chains the snaps:
(pnl_all - pnl_all before) / value before, so deposits and withdrawals by others do not count. Equity = start x index,
the start 50 EUR in USD at the allocator's EUR/USD on the first run.

Out when the first of these holds (checked over every hour since the start):
  1. equity 10 % or more below its peak;
  2. a fall of 3 % or more over any 24 hours (from the start in the first day; a span with a recorder gap of 6 hours or more is not judged);
  3. the vault closed or deposits off (newest snap);
  4. lock-up: an exit inside the first 4 days is booked at the index of day 4 after the start.
Out means out: equity frozen at the exit, no re-entry without a new pre-registration and the owner's yes.

Book: <data>/paper/hlp/ (state.json, journal.csv with equity_usd, latest.json).
"""

from __future__ import annotations

import bisect
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

NAME = "hlp"
PREREG = "research/lab/results/hlp_h2_prereg.md"
HOUR_US = 3_600_000_000
DAY_US = 24 * HOUR_US
START_EUR = 50.0
STOP_FROM_PEAK = 0.10
FALL_24H = 0.03
LOCKUP_US = 4 * DAY_US
BLIND_HOURS = 6
COLS = ["day", "ts_us", "index", "equity_usd", "peak_usd", "dd", "worst_24h", "status", "why", "max_gap_h", "blind",
        "apr"]


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def chain(snaps: list[dict]) -> list[tuple[int, float, int]]:
    """(ts_us, index, hours missing before this snap) from the first snap on; index 1 at the first."""
    out: list[tuple[int, float, int]] = []
    idx = 1.0
    for i, s in enumerate(snaps):
        if i:
            a = snaps[i - 1]
            if a["value"] and a["value"] > 0:
                idx *= 1 + (s["pnl_all"] - a["pnl_all"]) / a["value"]
            out.append((s["ts_us"], idx, max(0, int((s["ts_us"] - a["ts_us"]) // HOUR_US) - 1)))
        else:
            out.append((s["ts_us"], idx, 0))
    return out


def at(series: list[tuple[int, float, int]], t: int) -> int | None:
    """Position of the newest point at or before t."""
    i = bisect.bisect_right([p[0] for p in series], t) - 1
    return i if i >= 0 else None


def judge(series: list[tuple[int, float, int]], newest: dict) -> tuple[int | None, str, float, float]:
    """The first hour a rule held (or None), why, the worst 24 h fall judged and the deepest drawdown."""
    peak, worst24, deepest = 1.0, 0.0, 0.0
    ts = [p[0] for p in series]
    for k, (t, idx, _) in enumerate(series):
        peak = max(peak, idx)
        dd = idx / peak - 1
        deepest = min(deepest, dd)
        if dd <= -STOP_FROM_PEAK:
            return t, f"equity {dd:.1%} below its peak (limit -{STOP_FROM_PEAK:.0%})", worst24, deepest
        j = max(0, bisect.bisect_right(ts, t - DAY_US) - 1)     # the start in the first day
        if j < k and all(series[m][2] < BLIND_HOURS for m in range(j + 1, k + 1)):
            r = idx / series[j][1] - 1
            worst24 = min(worst24, r)
            if r <= -FALL_24H:
                return t, f"{r:.1%} over 24 hours (limit -{FALL_24H:.0%})", worst24, deepest
    if newest.get("closed") or newest.get("allow_deposits") is False:
        return series[-1][0], "the vault is closed or takes no deposits", worst24, deepest
    return None, "", worst24, deepest


def read_snaps() -> list[dict]:
    from ..collect import pit
    df = pit.read("hlp", "snap")
    if df is None or df.is_empty():
        return []
    return df.sort("ts_us").select(["ts_us", "value", "pnl_all", "apr", "closed", "allow_deposits"]).to_dicts()


def book(root: Path) -> Path:
    return root / "paper" / NAME


def step(st: dict | None, snaps: list[dict], now: int, fx: float) -> tuple[dict, dict]:
    """Today's state and journal row from the state before and the record."""
    snaps = [s for s in snaps if s["ts_us"] <= now and s.get("value") is not None and s.get("pnl_all") is not None]
    if not snaps:
        raise RuntimeError("no HLP record yet (free/hlp/snap.parquet; job free-hlp)")
    if not st:
        st = {"start_us": snaps[-1]["ts_us"], "start_usd": round(START_EUR * fx, 2), "eurusd": fx, "status": "in",
              "prereg": PREREG}
    st = dict(st)
    series = chain([s for s in snaps if s["ts_us"] >= st["start_us"]])
    newest = snaps[-1]
    hit, why, worst24, _ = judge(series, newest)
    if st["status"] == "in" and hit is not None:
        eff = max(hit, st["start_us"] + LOCKUP_US)
        st.update(status="exiting", rule_us=hit, exit_us=eff, why=why)
    if st["status"] == "exiting" and now >= st["exit_us"]:
        i = at(series, st["exit_us"])
        st.update(status="out", exit_index=series[i][1], exit_day=_day(st["exit_us"]))
    idx = st["exit_index"] if st["status"] == "out" else series[-1][1]
    peak = max(p[1] for p in series if st["status"] != "out" or p[0] <= st["exit_us"])
    last_day = [p for p in series if p[0] > now - DAY_US]
    gap = max([p[2] for p in last_day] + [int((now - newest["ts_us"]) // HOUR_US)])
    row = {"day": _day(now), "ts_us": newest["ts_us"], "index": round(idx, 8),
           "equity_usd": round(st["start_usd"] * idx, 4), "peak_usd": round(st["start_usd"] * peak, 4),
           "dd": round(idx / peak - 1, 6), "worst_24h": round(worst24, 6), "status": st["status"],
           "why": st.get("why", ""), "max_gap_h": gap, "blind": gap >= BLIND_HOURS, "apr": newest.get("apr")}
    return st, row


def run(root: Path | None = None, now: int | None = None, snaps: list[dict] | None = None, fx: float | None = None,
        write: bool = True) -> dict:
    from ..ops import capital, notify
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms() * 1000
    d = book(root)
    try:
        st = json.loads((d / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = None
    if fx is None:
        fx = st["eurusd"] if st else capital.eurusd(root)[0]
    st, row = step(st, read_snaps() if snaps is None else snaps, now, fx)
    if write:
        d.mkdir(parents=True, exist_ok=True)
        (d / "state.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
        j = d / "journal.csv"
        rows = []
        if j.exists():
            with j.open(encoding="utf-8", newline="") as fh:
                rows = [r for r in csv.DictReader(fh) if r.get("day") != row["day"]]
        rows.append(row)
        with j.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            w.writerows(rows)
        (d / "latest.json").write_text(json.dumps({"state": st, "row": row}, indent=1), encoding="utf-8")
    return {"state": st, "row": row}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    res = run(write="--dry-run" not in argv)
    r = res["row"]
    print(f"{NAME}: {r['status']} equity {r['equity_usd']:.2f} USD (index {r['index']:.6f}, dd {r['dd']:.2%}, "
          f"worst 24 h {r['worst_24h']:.2%}, gap {r['max_gap_h']} h){' BLIND' if r['blind'] else ''}"
          f"{' · ' + r['why'] if r['why'] else ''}", flush=True)
    from . import hlp_h2
    v = hlp_h2.run(write="--dry-run" not in argv)
    print(v.get("text") or hlp_h2.sentence(v), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
