"""C3 and C4: the verdict over the 30 full UTC days from 2026-12-02, computed once (results/hip3_leaders_prereg.md for
the rules and bars, results/hip3_leaders_verdict_prereg.md for the days, the holidays, the missing hours and the fee).

    python -m lab.experiments.hip3_leaders_verdict        judge once it is due (job hip3-leaders-verdict, daily)
    python -m lab.experiments.hip3_leaders_verdict --md   print the result's text from the frozen verdict (or "not yet")

C3, per HIP-3 index and gold market not delisted: holding cost of a long under 4 % a year (mean hourly funding times
8,760 plus 12 round trips at the taker fee), 95th percentile of the daily tracking difference to SPY, QQQ or GLD under
0.5 %, median impact spread under 5 bps. C4: Spearman of the top 50 traders' net position with the coin's next 24 hours
above 0.10 with t above 2, over the coin days of BTC, ETH and SOL.

Before 2027-01-02 00:00 UTC: "not yet" and the date, no recording read. The first run after it (with the ETF closes up
to 2026-12-31, or from 2027-01-09 without) counts what is there, registers its trials, judges and freezes
<data>/reports/hip3_leaders/verdict.json; results/hip3_leaders_verdict.md is written from that file alone. Later runs
only read it. Paper only: a C3 pass names a venue, a C4 fail proposes stopping a job; nothing here does either.
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl
from scipy import stats

from .. import metrics
from .hip3_spread_d2 import YEAR_H, fee_bps

HOUR_US = 3_600_000_000
DAY_US = 24 * HOUR_US
START = date(2026, 12, 2)
DAYS = 30
START_US = 1_796_169_600_000_000          # 2026-12-02 00:00 UTC
END_US = START_US + DAYS * DAY_US          # 2027-01-01 00:00 UTC
JUDGE_US = END_US + DAY_US                 # 2027-01-02 00:00 UTC, after etf-daily's run of 2027-01-01 22:30
WAIT_US = JUDGE_US + 7 * DAY_US            # 2027-01-09 00:00 UTC: no longer waiting for an ETF close
NOT_YET = "not yet, judged on 2027-01-02"
OUT = "reports/hip3_leaders/verdict.json"
RESULTS = Path(__file__).resolve().parents[2] / "results"
RESULT = "hip3_leaders_verdict.md"
PREREG = "results/hip3_leaders_prereg.md"
ADDENDUM = "results/hip3_leaders_verdict_prereg.md"

# the registered bars (2026-12-01): every one strict
MAX_COST, MAX_TRACK, MAX_SPREAD_BPS = 0.04, 0.005, 5.0
MIN_IC, MIN_T = 0.10, 2.0
ROUND_TRIPS = 12
ETF = {"SP500": "SPY", "US500": "SPY", "SPX": "SPY", "XYZ100": "QQQ", "NDX": "QQQ", "GOLD": "GLD", "XAU": "GLD"}
COINS = ("BTC", "ETH", "SOL")
# the addendum's floors and calendar (2026-12-23)
MIN_HOURS, MIN_RETURNS, MIN_COIN_DAYS = 648, 15, 72
HOLIDAYS = {date(2026, 12, 25)}
CLOSE_HOUR, EARLY_CLOSE = 21, {date(2026, 12, 24): 18}      # UTC, winter; 13:00 New York on Christmas Eve
THIN = "record too thin"


def _hm(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def sessions() -> list[tuple[date, int]]:
    """The window's US sessions and the hour (us) nearest each close."""
    out = []
    for i in range(DAYS):
        d = START + timedelta(days=i)
        if d.weekday() < 5 and d not in HOLIDAYS:
            out.append((d, START_US + i * DAY_US + EARLY_CLOSE.get(d, CLOSE_HOUR) * HOUR_US))
    return out


def _ok(v) -> bool:
    return v is not None and math.isfinite(v)


def _pos(v) -> bool:
    return _ok(v) and v > 0


# ---- C3

def markets(ctx: pl.DataFrame) -> dict[str, dict[int, dict]]:
    """The candidates by name, each its rows of the window by hour."""
    w = ctx.filter((pl.col("ts_us") >= START_US) & (pl.col("ts_us") < END_US))
    out: dict[str, dict[int, dict]] = {}
    for r in w.sort("coin", "ts_us").iter_rows(named=True):
        if ":" in (r["coin"] or "") and r["coin"].split(":", 1)[1] in ETF:
            out.setdefault(r["coin"], {})[r["ts_us"] - r["ts_us"] % HOUR_US] = r
    return out


def _spread_ok(r: dict) -> bool:
    return _pos(r["impact_bid"]) and _pos(r["impact_ask"]) and _pos(r["mid"])


def pairs(rows: dict[int, dict], closes: dict[date, float]) -> list[tuple]:
    """(session, next session, mark, next mark, close, next close); a session without a mark or close drops both
    returns that touch it."""
    pts = [(d, (rows.get(h) or {}).get("mark"), closes.get(d)) for d, h in sessions()]
    return [(a[0], b[0], a[1], b[1], a[2], b[2]) for a, b in zip(pts, pts[1:])
            if all(_pos(x) for x in (a[1], b[1], a[2], b[2]))]


def screen(coin: str, rows: dict[int, dict], closes: dict[str, dict[date, float]]) -> dict:
    """What can be said before any number: the market's counts, and why it is not judged ("" when it is)."""
    etf = ETF[coin.split(":", 1)[1]]
    fund = [h for h, r in rows.items() if _ok(r["funding"])]
    per = {(START + timedelta(days=i)).isoformat(): 24 for i in range(DAYS)}
    for h in fund:
        per[(START + timedelta(days=(h - START_US) // DAY_US)).isoformat()] -= 1
    out = {"market": coin, "etf": etf, "hours_funding": len(fund), "hours_spread": sum(map(_spread_ok, rows.values())),
           "returns": len(pairs(rows, closes[etf])), "missing_per_day": {d: n for d, n in per.items() if n}}
    thin = (out["hours_funding"] < MIN_HOURS or out["hours_spread"] < MIN_HOURS or out["returns"] < MIN_RETURNS)
    return {**out, "why": "delisted" if any(r["delisted"] for r in rows.values()) else THIN if thin else ""}


def judge_market(s: dict, rows: dict[int, dict], closes: dict[date, float]) -> dict:
    """The three numbers of one screened market against the registered bars."""
    rs = list(rows.values())
    funding = float(np.mean([r["funding"] for r in rs if _ok(r["funding"])])) * YEAR_H
    fee = float(np.mean([fee_bps({"deployerFeeScale": r["fee_scale"], "growthMode": r["growth_mode"]}) for r in rs]))
    cost = funding + ROUND_TRIPS * 2 * fee / 1e4
    ps = pairs(rows, closes)
    diff = [abs((m1 / m0 - 1) - (c1 / c0 - 1)) for _, _, m0, m1, c0, c1 in ps]
    track = float(np.percentile(diff, 95))
    spread = float(np.median([(r["impact_ask"] - r["impact_bid"]) / r["mid"] for r in rs if _spread_ok(r)])) * 1e4
    ok = {"cost": cost < MAX_COST, "tracking": track < MAX_TRACK, "spread": spread < MAX_SPREAD_BPS}
    used = sorted({d for p in ps for d in p[:2]})
    hours = dict(sessions())
    return {**s, "funding_year": funding, "fee_bps": fee, "cost_year": cost, "track_p95": track, "track_max": max(diff),
            "spread_bps": spread, "ok": ok, "verdict": "pass" if all(ok.values()) else "fail",
            "closes": [[d.isoformat(), rows[hours[d]]["mark"], closes[d]] for d in used]}


# ---- C4

def coin_days(sig: pl.DataFrame) -> list[tuple[str, str, float, float, int]]:
    """(day, coin, signal, return to the next day's mid, accounts read) of the 30 days, none bridged."""
    by = {(r["coin"], (r["ts_us"] - START_US) // DAY_US): r for r in sig.iter_rows(named=True)}
    out = []
    for i in range(DAYS):
        for c in COINS:
            a, b = by.get((c, i)), by.get((c, i + 1))
            if a and b and _ok(a["signal"]) and _pos(a["mid"]) and _pos(b["mid"]):
                out.append(((START + timedelta(days=i)).isoformat(), c, a["signal"], b["mid"] / a["mid"] - 1,
                            a["accounts"]))
    return out


def judge_ic(cd: list[tuple]) -> dict:
    x, y = [r[2] for r in cd], [r[3] for r in cd]
    n = len(cd)
    r = float(stats.spearmanr(x, y).statistic) if len(set(x)) > 1 and len(set(y)) > 1 else 0.0
    t = r * math.sqrt(n - 2) / math.sqrt(1 - r * r) if abs(r) < 1 else math.copysign(1e9, r)
    ok = {"ic": r > MIN_IC, "t": t > MIN_T}
    return {"coin_days": n, "min_accounts": min(k[4] for k in cd), "ic": r, "t": t, "ok": ok,
            "verdict": "pass" if all(ok.values()) else "fail"}


# ---- the one run

def read_closes(root: Path) -> dict[str, dict[date, float]]:
    """The ETFs' closes of the window's sessions from etf/daily; a missing file has none."""
    days = {d for d, _ in sessions()}
    out: dict[str, dict[date, float]] = {}
    for s in sorted(set(ETF.values())):
        out[s] = {}
        p = root / "etf" / "daily" / f"{s}.csv"
        if not p.exists():
            continue
        with p.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                d = date.fromisoformat(r["Date"])
                if d in days:
                    out[s][d] = float(r["Close"])
    return out


def read(root: Path) -> dict | None:
    """The frozen verdict; a file that is there but broken raises, it is never judged over."""
    p = root / OUT
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _freeze(p: Path, doc: dict) -> None:
    """Whole or not at all, and never over an existing file (FileExistsError)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    try:
        os.link(tmp, p)
    finally:
        tmp.unlink()


def trials(judged: list[str], c4: bool) -> list[dict]:
    ids = [f"hand:hip3_c3:{m}" for m in judged] + (["hand:hl_leaders_c4:ic"] if c4 else [])
    return [{"id": i, "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for i in ids]


def judge(root: Path, now: int, closes: dict[str, dict[date, float]]) -> dict:
    ctx = pl.read_parquet(root / "free" / "hip3" / "ctx.parquet")
    sig = pl.read_parquet(root / "free" / "hl_leaders" / "signal.parquet")
    ms = markets(ctx)
    scr = {c: screen(c, rows, closes) for c, rows in ms.items()}
    todo = [c for c, s in scr.items() if not s["why"]]
    cd = coin_days(sig)
    c4 = len(cd) >= MIN_COIN_DAYS
    tr = trials(todo, c4)
    if tr:
        metrics.register(tr)                                        # before any number exists
    c3 = [judge_market(scr[c], ms[c], closes[scr[c]["etf"]]) if c in todo else {**scr[c], "verdict": "not judged"}
          for c in ms]
    return {"window": [START.isoformat(), (START + timedelta(days=DAYS - 1)).isoformat()], "run_at": _hm(now),
            "c3": c3, "c4": judge_ic(cd) if c4 else {"coin_days": len(cd), "verdict": "not judged", "why": THIN},
            "trials": [t["id"] for t in tr], "prereg": [PREREG, ADDENDUM]}


def run(root: Path | None = None, now: int | None = None, results: Path = RESULTS) -> dict:
    """The frozen verdict if there is one, "not yet" before the due time, else judge once and freeze it."""
    from ..ops import notify
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms() * 1000
    doc = read(root)
    if doc is None:
        if now < JUDGE_US:
            return {"verdict": "not yet", "text": NOT_YET}
        closes, last = read_closes(root), sessions()[-1][0]
        late = [s for s, c in closes.items() if last not in c]
        if late and now < WAIT_US:
            return {"verdict": "waiting", "text": f"due, waiting for the close of {last} of {', '.join(late)} "
                                                  f"(at the latest judged on {_hm(WAIT_US)[:10]})"}
        doc = judge(root, now, closes)
        doc["text"] = sentence(doc)
        try:
            _freeze(root / OUT, doc)
        except FileExistsError:                                     # another run was first: its verdict stands
            doc = read(root)
    md = results / RESULT
    if not md.exists():
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text(markdown(doc), encoding="utf-8")
    return doc


def sentence(doc: dict) -> str:
    def names(v: str) -> str:
        return ", ".join(m["market"] for m in doc["c3"] if m["verdict"] == v) or "none"
    c = doc["c4"]
    c4 = (f"not judged, {c['why']}" if c["verdict"] == "not judged" else
          f"{c['verdict']} (Spearman {c['ic']:+.3f}, t {c['t']:+.2f}, {c['coin_days']} coin days)")
    return f"C3: pass {names('pass')}; fail {names('fail')}. C4: {c4}."


def markdown(doc: dict) -> str:
    """results/hip3_leaders_verdict.md from the frozen verdict."""
    head = ["# C3 and C4: HIP-3 holding costs and the top traders' signal (verdict)", "",
            f"Pre-registration: `{PREREG}` (rules and bars) and `{ADDENDUM}` (days, holidays, missing hours, fee). "
            f"Computed once by `lab.experiments.hip3_leaders_verdict`, frozen in `<data>/{OUT}`.", ""]
    if "c3" not in doc:
        return "\n".join(head + [f"**{doc['text']}.**", ""])

    def cell(v: str, ok: bool) -> str:
        return f"{v} {'pass' if ok else 'fail'}"
    out = head + [f"**{doc['text']}**", "", f"Window {doc['window'][0]} to {doc['window'][1]}, judged {doc['run_at']}.",
                  "", "## C3: holding cost, tracking, spread", "",
                  f"| market | against | holding cost a year (< {MAX_COST:.0%}) | of it funding | fee a fill | tracking p95 "
                  f"(< {MAX_TRACK:.1%}) | median spread (< {MAX_SPREAD_BPS:g} bps) | hours | returns | verdict |",
                  "|---|---|--:|--:|--:|--:|--:|--:|--:|---|"]
    for m in doc["c3"]:
        if m["verdict"] != "not judged":
            ok = m["ok"]
            out.append(f"| {m['market']} | {m['etf']} | {cell(format(m['cost_year'], '.2%'), ok['cost'])} | "
                       f"{m['funding_year']:.2%} | {m['fee_bps']:.2f} bps | "
                       f"{cell(format(m['track_p95'], '.3%'), ok['tracking'])} | "
                       f"{cell(format(m['spread_bps'], '.2f') + ' bps', ok['spread'])} | {m['hours_funding']} | "
                       f"{m['returns']} | **{m['verdict']}** |")
    no = [f"{m['market']} ({m['why']})" for m in doc["c3"] if m["verdict"] == "not judged"]
    out += ["", f"Not judged: {', '.join(no) or 'none'}."]
    gaps = {m["market"]: m["missing_per_day"] for m in doc["c3"] if m["verdict"] != "not judged"}
    out += [f"Missing hours, {c}: " + (", ".join(f"{d[5:]} {n}" for d, n in g.items()) or "none") + "."
            for c, g in gaps.items()]
    won = [m["market"] for m in doc["c3"] if m["verdict"] == "pass"]
    out += ["", (f"{', '.join(won)}: named as a venue, nothing more. The `smallaccount_s2` rules on it need their own "
                 f"pre-registration." if won else "No market passes: no venue is proposed."), "",
            "## C4: the top traders' positions against the next 24 hours", ""]
    c = doc["c4"]
    if c["verdict"] == "not judged":
        out.append(f"Not judged, {c['why']}: {c['coin_days']} of 90 coin days, {MIN_COIN_DAYS} needed.")
    else:
        out += [f"Spearman {c['ic']:+.3f} (above {MIN_IC:.2f}: {'pass' if c['ok']['ic'] else 'fail'}), t {c['t']:+.2f} "
                f"(above {MIN_T:g}: {'pass' if c['ok']['t'] else 'fail'}), {c['coin_days']} coin days, at least "
                f"{c['min_accounts']} accounts read. **{c['verdict']}**", "",
                "Continue: more recording, never trading." if c["verdict"] == "pass" else
                "The idea ends. Proposal to the owner: stop the job `free-hl-leaders`; nothing was stopped here."]
    out += ["", "## Trials", "",
            f"{len(doc['trials'])}, counted only: {', '.join(f'`{t}`' for t in doc['trials']) or 'none'}.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--md" in argv:
        from ..ops import notify
        print(markdown(read(notify.data_root()) or {"text": NOT_YET}), flush=True)
        return 0
    print(run()["text"], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
