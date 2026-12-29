"""Gate 7 for the perps paper books (results/gate7_perps_prereg.md): m4_perps, perps_neutral, funding_carry and
m4_hl_small against their band's replay run over the paper days only.

lab.paper.review calls review() every day: the rows and sentences of the four books for reports/paper_review, from
each journal and the replay stored in results/gate7_perps.json (the days it covers; later rows wait for the next
replay). Gate 7 as review.py applies it (30 days, 30 rebalances, cost ratio 1.5, daily correlation 0.7 over 11 rows
or more); days of record and m4_perps' restated model cost as the forward report counts them. Costs twice: as booked
and as C2's recorded order books charged (results/m4_fill_c2.md); the paper return at C2 cost and W2's capital line
on both beside it.

  flock <heavy lock> python -m lab.paper.review_perps --replay
      the replay (today's xs_daily panel, reg7n's walk-forward fold of the paper quarter, M4L's two, FCS2's band case,
      PNS2B's legs at the start weights), after the check on M4L's frozen panel; writes results/gate7_perps.json and
      the generated part of results/gate7_perps.md
  python -m lab.paper.review_perps --results
      results/gate7_perps.md again from the journals and the stored replay

The replay ends at the last decision day the panel really has (last_days: a dead coin's carried rows do not count). A
book that fails is named with its reason, the others are written and the run ends with exit 1
(results/gate7_replay_fix_prereg.md).

Beside it a second line (results/gate7_book_hour_prereg.md): the same replay filled at the hour the book really ran
(gate7_gap's pricing), its book kept on a decision day without perp rows, judged on the journal rows after
HOUR_REGISTERED only; the older rows are a description. The same --replay computes both ("book_hour" in the json).
The ladder, the weekly page and the promotion code read the first line ("gate7") only.

picks_ls_v2 (results/gate7_picks_prereg.md, lab.paper.gate7_picks) is the fifth book: PLS2's band case on M2 v2's fold
of the paper quarter, filled at 00:00 UTC, after PLS2's stored band has come back. Its journal books the model's own
cost, and its line at the run hour counts rows after its own registration day.

Reads only (<data> is never written; the scores of the paper quarter are cached under <reports>/paper_review).
Nothing a live bot, a wallet or the engine reads changes. No trial.
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from .. import report
from ..data import ROOT

NAME = "gate7_perps"
PREREG = "results/gate7_perps_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
START_EQUITY = 10_000.0
MIN_DAYS, MIN_REBALANCES = 30, 30       # review.py's
COST_MAX, CORR_MIN, CORR_ROWS = 1.5, 0.7, 11
CHECK_TOL = 5e-11
WIDEST = 5
DAY_US = 86_400_000_000
COST_PICKS = 10.0                       # bps a unit of turnover, picks_ls.COST
HOUR_PREREG = "results/gate7_book_hour_prereg.md"
HOUR_REGISTERED = "2026-12-26"          # the second line's verdict counts journal rows dated after this day only
# Per book: the venue's taker and C2's book cost per unit traded, bps (results/m4_fill_c2.md); "dear" beside it.
BOOKS = {
    "m4_perps": {"taker": 5.0, "c2": 11.0, "c2_src": "the book's own orders on Kraken's book, notional weighted"},
    "perps_neutral": {"taker": 5.0, "c2": 6.6, "c2_src": "Kraken's mean at 500 USD (median 4.4)"},
    "funding_carry": {"taker": 5.0, "c2": 6.6, "c2_src": "Kraken's mean at 500 USD (median 4.4)"},
    "m4_hl_small": {"taker": 4.5, "c2": 1.3, "dear": 11.6,
                    "c2_src": "Hyperliquid's median at 11.5 USD (the paper orders' weighted 11.6 as the dear reading)"},
    # taker + c2: the mean per unit the book traded, its coins without a recorded book left at the booked 10 bps
    # (results/gate7_picks.md). "modelled": the journal's cost is the model's, their ratio 1.00 says nothing.
    "picks_ls_v2": {"taker": 5.0, "c2": 3.9, "modelled": True, "registered": "2026-12-28",
                    "c2_src": "Kraken's median half spreads at 05:30 UTC, weighted by the weight traded; the 18 % of "
                              "it in 14 coins without a book there stay at the booked 10 bps"},
}
PICKS = "picks_ls_v2"
LEGS = ("M4", "Carry", "LowVol")
REPLAY = {
    "m4_perps": "M4L's m4_perps series replayed (reg7n 10/10 on Kraken Futures' coins, the ideal account, 5 bps taker "
                "plus DT1's proxy, Binance's funding)",
    "m4_hl_small": "M4L's m4_hl_small series replayed (230 USD, k 10, 1x, taker, Hyperliquid's coins and funding)",
    "funding_carry": "FCS2's band case replayed (carry F7 10/10 on Kraken's coins, 10 bps, Binance's funding)",
    "perps_neutral": "PNS2B's legs replayed (M4, carry F7, low vol on Kraken's coins, 10 bps, Binance's funding) at "
                     "the start weights, reset each month",
    "picks_ls_v2": "PLS2's band case replayed (M2 v2's walk-forward fold, top 10 / bottom 10 of the 50 most liquid "
                   "perps, no paying shorts, every 7 days, 10 bps, Binance's funding)",
}


def dnum(day: str) -> int:
    return date.fromisoformat(day).toordinal() - date(1970, 1, 1).toordinal()


def dstr(n: int) -> str:
    return date.fromordinal(int(n) + date(1970, 1, 1).toordinal()).isoformat()


def _f(r: dict, k: str) -> float:
    try:
        v = float(r.get(k) or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return v if np.isfinite(v) else 0.0


# ---------------------------------------------------------------- the journal side

def journal(book: str, root: Path | None = None) -> list[dict]:
    """The journal's rows, the last row of a date (a re-run replaces the run before it on the same date)."""
    p = (root or ROOT) / "paper" / book / "journal.csv"
    if not p.exists():
        return []
    by: dict[str, dict] = {}
    with p.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("date") and r.get("equity") not in (None, ""):
                by[r["date"]] = r
    rows = [by[d] for d in sorted(by)]
    if book == PICKS:
        from .gate7_picks import journal_rows
        return journal_rows(rows)
    return rows


def model_bps(book: str, r: dict) -> float:
    from .forward_report import model_cost_bps
    return model_cost_bps(book, r)


def c2_bps(book: str, r: dict, dear: bool = False) -> float:
    """The row's cost at C2's recorded books: turnover x (the venue's taker + C2's book cost), bps of equity."""
    c = BOOKS[book]
    return _f(r, "turnover") * (c["taker"] + (c.get("dear", c["c2"]) if dear else c["c2"]))


def restated(book: str, rows: list[dict], dear: bool = False) -> np.ndarray:
    """The equity path at C2's cost: each row's booked cost swapped for C2's, the rest of its return kept."""
    eq = np.array([_f(r, "equity") for r in rows])
    step = np.r_[eq[0] / START_EQUITY, eq[1:] / eq[:-1]]
    k = np.array([(1 - c2_bps(book, r, dear) / 1e4) / (1 - _f(r, "paper_cost_bps") / 1e4) for r in rows])
    return START_EQUITY * np.cumprod(step * k)


def capital_line(rows: list[dict], equity: np.ndarray) -> dict:
    """W2's arithmetic on the journal's dates (weekly.lower_monthly, weekly.GOAL_EUR): the lower monthly end and the
    EUR it asks for 180 EUR a month; "short" under 30 days of record, "none" at or below 0."""
    from ..ops import weekly
    if len(rows) < weekly.MIN_RECORD_DAYS:
        return {"kind": "short", "days": len(rows)}
    m = weekly.lower_monthly([(dnum(r["date"]) * 86_400_000, float(e), 0.0) for r, e in zip(rows, equity)])
    if m is None:
        return {"kind": "unknown"}
    if m <= 0:
        return {"kind": "none", "m": m}
    return {"kind": "cap", "m": m, "eur": weekly.GOAL_EUR / m}


# ---------------------------------------------------------------- paper against the replay

def load_replay(results: Path | None = None) -> dict | None:
    try:
        return json.loads(((results or RESULTS) / f"{NAME}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def spans(rows: list[dict]) -> list[list[int]]:
    """The UTC return days of each row after the first: row d after the row of date p covers p to d-1."""
    return [list(range(dnum(p["date"]), dnum(d["date"]))) for p, d in zip(rows, rows[1:])]


def over(daily: dict[int, float], span: list[int], add: bool = False) -> float | None:
    """A daily series over a row's days, compounded (or summed); None when a day is missing."""
    if any(d not in daily or daily[d] is None for d in span):
        return None
    x = [float(daily[d]) for d in span]
    return float(sum(x)) if add else float(np.prod([1 + v for v in x]) - 1)


def reasons(book: str, r: dict, span: list[int], diff: float, rep: dict, holes: set[int]) -> list[str]:
    """The visible reasons of a row's difference, in the pre-registered order (points of equity)."""
    out = []
    if any(d - 1 in holes for d in span):
        out.append("panel: no perp row on " + ", ".join(dstr(d - 1) for d in span if d - 1 in holes))
    if len(span) > 1:
        out.append(f"gap: {len(span)} days in one row")
    if "funding_pct" in r and "fund" in rep:
        f = over(rep["fund"], span, add=True)
        if f is not None and abs(_f(r, "funding_pct") - f * 100) >= abs(diff) / 3:
            out.append(f"funding: paper {_f(r, 'funding_pct'):+.3f}, replay {f * 100:+.3f} points")
    if "cost" in rep:
        c = over(rep["cost"], span, add=True)
        if c is not None and abs(_f(r, "paper_cost_bps") / 100 - c * 100) >= abs(diff) / 3:
            out.append(f"costs: paper {_f(r, 'paper_cost_bps') / 100:.3f}, replay {c * 100:.3f} points")
    if "legs" in rep:
        from .perps_neutral import START_WEIGHTS
        gaps = {}
        for g in LEGS:
            x = over(rep["legs"][g], span)
            if x is not None and f"ret_{g}_pct" in r:
                gaps[g] = START_WEIGHTS[g] * (_f(r, f"ret_{g}_pct") - x * 100)
        if gaps:
            g = max(gaps, key=lambda k: abs(gaps[k]))
            out.append(f"legs: {g} {gaps[g]:+.2f} points at its start weight")
    return out or ["none visible (marks, timing, targets)"]


def verdict(days: int, rebalances: int, corr: float | None, cost: float | None) -> str:
    """Gate 7 as review.py applies it: not yet, pass or fail with the condition that failed."""
    if days < MIN_DAYS or rebalances < MIN_REBALANCES:
        return f"not yet: {days}/{MIN_DAYS} days, {rebalances}/{MIN_REBALANCES} rebalances"
    if corr is None:
        return "not yet: no replay over enough rows"
    bad = ([f"costs {cost:.2f}x the model"] if cost is not None and cost > COST_MAX else []) + \
          ([f"correlation {corr:.2f}"] if corr < CORR_MIN else [])
    return "fail: " + ", ".join(bad) if bad else "pass"


def hour_review(book: str, rows: list[dict], paper: np.ndarray, replay: dict | None) -> dict:
    """The second line of a book: the replay at its own run hour (BookHour's rows), gate 7's limits on the rows after
    HOUR_REGISTERED (picks_ls_v2: its own day) alone. "known": the correlation of the rows up to that day, a
    description no verdict reads. The counted rows' correlation is given only once there are enough days and rebalances
    to judge it."""
    h = (replay or {}).get("book_hour") or {}
    got = {(x["prev"], x["date"]): x for x in (h.get("books", {}).get(book) or {}).get("rows", [])}
    since = BOOKS[book].get("registered", HOUR_REGISTERED)
    new = [i for i, r in enumerate(rows) if r["date"] > since]
    pairs = {i: (paper[i], got[k]["ret"]) for i in range(1, len(rows))
             if (k := (rows[i - 1]["date"], rows[i]["date"])) in got}

    def corr(idx: list[int]) -> tuple[int, float | None]:
        x = [pairs[i] for i in idx if i in pairs]
        return len(x), float(np.corrcoef([a for a, _ in x], [b for _, b in x])[0, 1]) if len(x) >= CORR_ROWS else None
    days, rebalances = len(new), sum(1 for i in new if _f(rows[i], "turnover") > 0.01)
    model = sum(model_bps(book, rows[i]) for i in new)
    cost = sum(_f(rows[i], "paper_cost_bps") for i in new) / model if model > 0 else None
    n, c = corr(new)
    enough = days >= MIN_DAYS and rebalances >= MIN_REBALANCES
    kn, kc = corr([i for i in range(len(rows)) if rows[i]["date"] <= since])
    return {"registered": since, "days": days, "rebalances": rebalances, "rows_compared": n,
            "daily_corr": c if enough else None, "cost_ratio": cost,
            "gate7": verdict(days, rebalances, c, cost) if enough else
            f"not yet, {rebalances} of {MIN_REBALANCES} rebalances ({days} of {MIN_DAYS} days)",
            "known": {"rows": kn, "daily_corr": kc}, "error": (h.get("errors") or {}).get(book),
            "filled": max(got.values(), key=lambda x: x["date"])["filled"] if got else None}


def book_review(book: str, rows: list[dict], replay: dict | None) -> dict | None:
    """One book's gate 7 row: the record, the replay over the rows it covers, both cost ratios, both verdicts, the
    return at C2's cost, W2's line on both and the widest rows with their reasons."""
    if not rows:
        return None
    rep = (replay or {}).get("books", {}).get(book)
    holes = {dnum(d) for d in (replay or {}).get("holes", [])}
    eq = np.array([_f(r, "equity") for r in rows])
    paper = np.r_[eq[0] / START_EQUITY, eq[1:] / eq[:-1]] - 1
    rebalances = sum(1 for r in rows if _f(r, "turnover") > 0.01)
    booked = sum(_f(r, "paper_cost_bps") for r in rows)
    model = sum(model_bps(book, r) for r in rows)
    c2 = sum(c2_bps(book, r) for r in rows)
    cost = booked / model if model > 0 else None
    cost_c2 = c2 / model if model > 0 else None
    ret = {}
    if rep:
        ret = {k: {dnum(d): v for d, v in zip(rep["days"], rep[k])} for k in ("ret", "fund", "cost") if k in rep}
        if "legs" in rep:
            ret["legs"] = {g: {dnum(d): v for d, v in zip(rep["days"], rep["legs"][g])} for g in LEGS}
    pairs = []
    for i, s in enumerate(spans(rows), start=1):
        b = over(ret.get("ret", {}), s) if rep else None
        if b is not None:
            pairs.append((i, s, paper[i], b))
    corr = None
    if len(pairs) >= CORR_ROWS:
        corr = float(np.corrcoef([p[2] for p in pairs], [p[3] for p in pairs])[0, 1])
    days = len(rows)
    widest = []
    for i, s, p, b in sorted(pairs, key=lambda x: -abs(x[2] - x[3]))[:WIDEST]:
        d = (p - b) * 100
        widest.append({"date": rows[i]["date"], "days": f"{dstr(s[0])} to {dstr(s[-1])}", "paper_pct": p * 100,
                       "backtest_pct": b * 100, "diff_pts": d, "reasons": reasons(book, rows[i], s, d, ret, holes)})
    c2eq = restated(book, rows)
    out = {
        "book": book, "since": rows[0]["date"], "last": rows[-1]["date"], "days": days, "rebalances": rebalances,
        "paper_return_pct": (eq[-1] / START_EQUITY - 1) * 100,
        "backtest_return_pct": (float(np.prod([1 + p[3] for p in pairs])) - 1) * 100 if pairs else None,
        "daily_corr": corr, "cost_ratio": cost, "gate7": verdict(days, rebalances, corr, cost),
        "rows_compared": len(pairs), "paper_compared_pct": (float(np.prod([1 + p[2] for p in pairs])) - 1) * 100
        if pairs else None,
        "compared": f"{dstr(pairs[0][1][0])} to {dstr(pairs[-1][1][-1])}" if pairs else None,
        "replay": (rep or {}).get("source"), "cost_ratio_c2": cost_c2,
        "gate7_c2": verdict(days, rebalances, corr, cost_c2),
        "paper_cost_pct": booked / 100, "model_cost_pct": model / 100, "c2_cost_pct": c2 / 100,
        "c2_bps": BOOKS[book]["c2"], "c2_src": BOOKS[book]["c2_src"],
        "paper_return_c2_pct": (c2eq[-1] / START_EQUITY - 1) * 100,
        "capital": capital_line(rows, eq), "capital_c2": capital_line(rows, c2eq), "widest": widest,
        "book_hour": hour_review(book, rows, paper, replay),
    }
    if book in ((replay or {}).get("errors") or {}):
        out["replay_error"] = replay["errors"][book]
    if book == PICKS:
        from .gate7_picks import names_shared
        out["names"] = names_shared(rows, rep)
    if "dear" in BOOKS[book]:
        out["paper_return_c2_dear_pct"] = (restated(book, rows, True)[-1] / START_EQUITY - 1) * 100
    return out


def _cap(c: dict) -> str:
    if c["kind"] == "cap":
        return f"{c['m'] * 100:+.2f} % a month, {c['eur']:,.0f} EUR for 180 EUR a month"
    if c["kind"] == "none":
        return f"{c['m'] * 100:+.2f} % a month: keins"
    return "under 30 days" if c["kind"] == "short" else "n/a"


def hour_sentence(h: dict) -> str:
    """The second line's words."""
    k = h["known"]
    known = (f"correlation {k['daily_corr']:.2f} over {k['rows']} rows" if k["daily_corr"] is not None
             else f"its last run failed ({h['error']})" if h["error"] else "after the next weekly replay")
    corr = f", correlation {h['daily_corr']:.2f} over {h['rows_compared']} rows" if h["daily_corr"] is not None else ""
    return (f"\n  Replay at the book's own run hour{' (' + h['filled'] + ' UTC)' if h['filled'] else ''}, rows after "
            f"{h['registered']} only: gate 7 {h['gate7']}{corr}. The known rows up to that day, a description, never "
            f"judged: {known}.")


def sentence(r: dict) -> str:
    """The review's line of a book, as review.py words its own, plus the C2 line and the line at the book's hour."""
    v = []
    if BOOKS[r["book"]].get("modelled"):
        v.append(f"costs are booked at the model's own {COST_PICKS:.0f} bps, so their ratio says nothing")
    elif r["cost_ratio"] is not None:
        v.append(f"paper fills cost {r['cost_ratio']:.2f}x what the backtest assumes"
                 + (" (fine)" if r["cost_ratio"] <= COST_MAX else " (too much: the cost model is optimistic)"))
    if r["daily_corr"] is not None:
        v.append(f"daily returns correlate {r['daily_corr']:.2f} with the replay over {r['rows_compared']} rows"
                 + (" (fine)" if r["daily_corr"] >= CORR_MIN else " (low: find out why before going further)"))
    if r.get("names"):
        n = [x["shared"] for x in r["names"]]
        v.append(f"{np.mean(n):.1f} of 20 legs a rebalance are the replay's (from {min(n)} to {max(n)}, {len(n)} "
                 "rebalances)")
    bt = (f"replay {r['backtest_return_pct']:+.2f} % over the rows it covers ({r['compared']}, paper "
          f"{r['paper_compared_pct']:+.2f} % there)" if r["backtest_return_pct"] is not None
          else f"no replay, its last run failed ({r['replay_error']})" if r.get("replay_error") else "no replay yet")
    line = (f"- **{r['book']}**, since {r['since']}: paper {r['paper_return_pct']:+.2f} %, {bt}. "
            + ("; ".join(v) + ". " if v else "Too early for comparisons. ") + f"Gate 7: {r['gate7']}.")
    c2 = (f"\n  At C2's recorded books ({r['c2_bps']:.1f} bps plus the taker): paper "
          f"{r['paper_return_c2_pct']:+.2f} %"
          + (f" ({r['paper_return_c2_dear_pct']:+.2f} % at the dear 11.6 bps)"
             if "paper_return_c2_dear_pct" in r else "")
          + (f", costs {r['cost_ratio_c2']:.2f}x the model, gate 7 {r['gate7_c2']}" if r["cost_ratio_c2"] else "")
          + f"; W2's line {_cap(r['capital'])} as booked, {_cap(r['capital_c2'])} at C2.")
    return line + c2 + hour_sentence(r["book_hour"])


def review(root: Path | None = None, results: Path | None = None) -> tuple[list[dict], list[str]]:
    """The perps books' rows and lines for lab.paper.review (books without a journal left out)."""
    rep = load_replay(results)
    rows, lines = [], []
    for book in BOOKS:
        r = book_review(book, journal(book, root), rep)
        if r is not None:
            rows.append(r)
            lines.append(sentence(r))
    return rows, lines


COLS = ["book", "since", "days", "rebalances", "paper_return_pct", "backtest_return_pct", "daily_corr", "cost_ratio",
        "gate7", "rows_compared", "cost_ratio_c2", "paper_return_c2_pct"]


def markdown(rows: list[dict], rep: dict | None) -> str:
    """results/gate7_perps.md's generated part: the verdicts, the replay and its check, the widest rows, C2."""
    md = [f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}. Journals through "
          f"{max((r['last'] for r in rows), default='')}; replay "
          + (f"generated {rep['generated']}, panel's last day {rep['panel_last']}, decision days without perp rows: "
             f"{', '.join(rep.get('holes') or []) or 'none'}." if rep else "not run yet."), ""]
    if rep and rep.get("last_decision"):
        md += [f"Last decision day replayed: {rep['last_decision']} (its return is booked on the day after). Left out: "
               + ("; ".join(f"{x['day']} ({x['why']})" for x in rep.get("left_out") or []) or "none") + ".", ""]
    if rep and rep.get("errors"):
        md += ["**Failed, no replay:** " + "; ".join(f"{b} ({e})" for b, e in rep["errors"].items()) + ".", ""]
    if rep:
        md += ["## The check on M4L's frozen panel (picks_ls_v2: PLS2's stored band)", "",
               "| book | days | max diff | ok |", "|---|---|---|---|"]
        md += [f"| {b} | {c.get('days', '')} | {c.get('max_diff', c.get('error', ''))} | {c.get('ok')} |"
               for b, c in (rep.get("check") or {}).items()]
        md.append("")
    h = (rep or {}).get("book_hour") or {}
    if h.get("errors"):
        md += ["**Failed, no line at the book's hour:** " + "; ".join(f"{b} ({e})" for b, e in h["errors"].items())
               + ".", ""]
    left = [f"{b} {x['date']} ({x['why']})" for b, v in (h.get("books") or {}).items() for x in v["left_out"]]
    if left:
        md += ["Rows left out of the line at the book's hour: " + "; ".join(left) + ".", ""]
    md += ["## Gate 7", "", report.table(rows, COLS), ""]
    for r in rows:
        md += [f"### {r['book']}", "", sentence(r)[2:], "",
               f"Replay: {r['replay'] or 'none'}. Costs: paper {r['paper_cost_pct']:.3f} %, model "
               f"{r['model_cost_pct']:.3f} %, C2 {r['c2_cost_pct']:.3f} % ({r['c2_src']}).", "",
               "| row | days | paper | replay | difference (points) | reasons |", "|---|---|---|---|---|---|"]
        md += [f"| {w['date']} | {w['days']} | {w['paper_pct']:+.3f} % | {w['backtest_pct']:+.3f} % | "
               f"{w['diff_pts']:+.3f} | {'; '.join(w['reasons'])} |" for w in r["widest"]]
        md.append("")
    return "\n".join(md)


HEAD = """# Gate 7 for the perps paper books

Pre-registered in `results/gate7_perps_prereg.md` (committed first). Code: `lab.paper.review_perps`, called by
`lab.paper.review`; tests `tests/test_review_perps.py`. The tables below the marker are generated.
"""


MARKER = "<!-- generated below by lab.paper.review_perps; edit above this line only -->"


def write_results(rows: list[dict], rep: dict | None, results: Path | None = None) -> Path:
    """results/gate7_perps.md: the hand-written part above the marker kept, the rest replaced."""
    path = (results or RESULTS) / f"{NAME}.md"
    above = HEAD
    if path.exists() and MARKER in (text := path.read_text(encoding="utf-8")):
        above = text.split(MARKER)[0].rstrip() + "\n"
    path.write_text(above.rstrip() + "\n\n" + MARKER + "\n\n" + markdown(rows, rep).rstrip() + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------- the replay (heavy)

@contextmanager
def constants(mod, **kw):
    """A module's constants set for the block only."""
    old = {k: getattr(mod, k) for k in kw}
    for k, v in kw.items():
        setattr(mod, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(mod, k, v)


def m4_replay(X: dict, t0: int, t1: int, book: str, listed: np.ndarray, costs: bool = True,
              keep: bool = False) -> dict:
    """M4L's series of one book (m4h.SERIES) over decision rows t0..t1 from an empty book, as export_funding runs it."""
    from ..experiments import m4h
    c = m4h.SERIES[book]
    nan = np.full(X["R"].shape, np.nan)
    Xc = {**X, "F": X["F_hl"] if c["venue"] == "hyperliquid" else nan, "F2": nan}
    return m4h.simulate(Xc, t0, t1, 10, 1, c["capital"], c["fee"] if costs else 0.0, "base", listed, slip=costs,
                        keep_weights=keep)


def carry_replay(F: dict, rows: slice) -> dict:
    """FCS2's band case on the rows of F (from an empty book at the slice's start): net, funding received, cost."""
    return band_case(F, rows)


class BandTies:
    """numpy for xs_daily.book as FCS2's band was stored: argsort without the fixed order of true ties that m4_repairs
    gave it on 2026-12-23. For check() only; the replay runs the book as it is."""

    def __getattr__(self, name):
        return getattr(np, name)

    @staticmethod
    def argsort(a, *args, kind=None, **kw):
        return np.argsort(a, *args, **kw)


def band_rows(F: dict, rows: slice) -> tuple[dict, np.ndarray]:
    """F's rows and their score on Kraken's coins."""
    from ..experiments import m4_step2 as s2
    T = len(F["days"])
    G = {k: (v[rows] if isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] == T else v) for k, v in F.items()}
    return G, np.where(s2.coin_listed(G["days"], G["syms"], s2.kraken_by_coin()), G["s_F7"], np.nan)


def band_case(F: dict, rows: slice) -> dict:
    from ..experiments import funding_carry as fcy
    from ..experiments import funding_carry_step2 as fcs2
    from ..experiments import xs_daily as xs
    G, s = band_rows(F, rows)
    g, cost, fu, _ = xs.book(G, s, 10, 3, fcy.N_LIQUID, True, C=np.full(G["R"].shape, fcs2.BAND_COST))
    return {"days": G["days"], "net": g + fu - cost, "fund": fu, "cost": cost}


def check(log=print) -> dict:
    """The replay's calls on M4L's frozen panel against the stored series: M4L's two and FCS2's band (5e-11), the
    latter with ties in the order it was stored with (BandTies)."""
    from ..experiments import daytrade_dt1 as dt
    from ..experiments import funding_carry_step2 as fcs2
    from ..experiments import m4_step2 as s2
    from ..experiments import m4h
    from ..experiments import xs_daily as xs
    from .forward_report import stored_series
    out: dict = {}
    try:
        X = m4h.frozen_build(log=log)
        o0, o1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
        stored = m4h.series(build_missing=False)
        kf = m4h.listed_matrix(X["days"], X["perp"], {s: (f, None) for s, f in dt.kf_listings().items()})
        for book in ("m4_perps", "m4_hl_small"):
            lst = X["listed"] if m4h.SERIES[book]["venue"] == "hyperliquid" else kf
            r = m4_replay(X, o0, o1, book, lst)["ret"]
            band = stored[book]["ret"].to_numpy() if book in stored else None
            out[book] = diff_check(r, band)
        del X
    except Exception as e:  # noqa: BLE001 - one missing input fails that book's check only
        out.setdefault("m4_perps", {"ok": False, "error": f"{type(e).__name__}: {e}"})
        out.setdefault("m4_hl_small", {"ok": False, "error": f"{type(e).__name__}: {e}"})
    try:
        P, _ = m4h.frozen_panel(log=log)
        F = s2.carry_matrices(P)
        del P
        with constants(xs, np=BandTies()):
            c = band_case(F, slice(None))
        jm = fcs2.rows_of(c["days"], fcs2.OOS_FROM, fcs2.OOS_TO)
        band = stored_series("funding_carry")
        out["funding_carry"] = diff_check(c["net"][jm], None if band is None else band["returns"])
    except Exception as e:  # noqa: BLE001
        out["funding_carry"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    log(f"check: {out}")
    return out


def diff_check(x: np.ndarray, band) -> dict:
    if band is None or len(band) != len(x):
        return {"ok": False, "error": f"{len(x)} days against {None if band is None else len(band)}"}
    d = float(np.nanmax(np.abs(np.asarray(x, float) - np.asarray(band, float)), initial=0.0))
    return {"ok": d <= CHECK_TOL, "max_diff": d, "days": int(len(x))}


def quarter_scores(P, first_us: int, log=print):
    """reg7n's walk-forward scores (two_leads_t6b.reg7n_scores' folds, embargo and parameters) for the folds whose
    test quarter holds a decision day from first_us on; NaN elsewhere. P carries xs_daily's net labels."""
    import lightgbm as lgb
    import polars as pl

    from ..cv import walk_forward
    from ..experiments import xs_daily as xs
    E = xs.ranked(P.with_columns(adv28_raw=pl.col("adv28"), r1_raw=pl.col("r1"), r28_raw=pl.col("r28"),
                                 fund7_raw=pl.col("fund7"), vol28_raw=pl.col("vol28")))
    days = E["day"].to_numpy()
    X = E.select(xs.FEATURES).to_numpy().astype(np.float32)
    yv = np.asarray(E["y7n"].to_numpy(), dtype=float)
    s = np.full(E.height, np.nan)
    for fold in walk_forward(days, xs.FIRST_TEST, embargo_h=8 * 24):
        if not (days[fold.test] >= first_us).any():
            continue
        tr = fold.train & np.isfinite(yv)
        s[fold.test] = lgb.LGBMRegressor(**xs.REG_PARAMS).fit(X[tr], yv[tr]).predict(X[fold.test])
        log(f"  reg7n {fold.name}: {int(tr.sum()):,} rows")
    return E.select("day", "symbol").with_columns(reg7n=pl.Series(s))


def first_rows(root: Path | None = None) -> dict[str, str]:
    """{book: its first journal date}."""
    return {b: j[0]["date"] for b in BOOKS if (j := journal(b, root))}


def series(days_us: np.ndarray, **cols) -> dict:
    """A replay's daily columns on its UTC return days (decision day + 1)."""
    out = {"days": [dstr(int(d) // DAY_US + 1) for d in days_us]}
    for k, v in cols.items():
        out[k] = [round(float(x), 10) if np.isfinite(x) else None for x in v]
    return out


def neutral(legs: dict[str, np.ndarray], days: list[str]) -> np.ndarray:
    """perps_neutral at the start weights, set on the first day and each month's first day (its first with all three
    legs, as the paper book resets on a month's first run), drifting with the legs, a reweight charged BAND_COST per
    unit of weight moved."""
    from ..experiments.perps_neutral_step2b import BAND_COST
    from .perps_neutral import START_WEIGHTS
    w0 = np.array([START_WEIGHTS[g] for g in LEGS])
    R = np.column_stack([legs[g] for g in LEGS])
    out = np.full(len(days), np.nan)
    w, month = None, None
    for t, d in enumerate(days):
        if not np.isfinite(R[t]).all():
            continue
        reb = 0.0
        if d[:7] != month:                                  # the first day of a month with all three legs
            reb = float(np.abs(w0 - (w if w is not None else 0.0)).sum())
            w, month = w0.copy(), d[:7]
        g = float(w @ R[t])
        out[t] = g - BAND_COST * reb
        w = w * (1 + R[t]) / (1 + g) if 1 + g > 0 else w
        w = w / w.sum()
    return out


def sweep_panel(root: Path | None = None):
    """The sweep's daily panel as the paper jobs keep it (<data>/lab-cache/cache), loaded from a temporary copy:
    fam_common writes its perp cache again, and other books read that file. The perps are built anew, never taken from
    there: paper-families writes them each morning from the owner's live copy of the lab, which may not know the filled
    days yet (results/perp_bars_switch.md). Left as fam_common's loaded panel, so load_panel() gives the same one
    afterwards."""
    from ..experiments import fam_common as fc
    src = (root or ROOT) / "lab-cache" / "cache"
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "cache"
        dst.mkdir()
        shutil.copy2(src / "daily_panel.parquet", dst)
        with constants(fc, OUT=Path(tmp), _PANEL=None):
            P = fc.load_panel()
    fc._PANEL = P
    return P


def lowvol_weights(P, first_decision: str, last_us: int, log=print):
    """PNS2B's low-vol targets on the sweep panel P cut at last_us, from first_decision with the last weekly target
    taken on that close: (the cut panel, targets, first row)."""
    from ..experiments import director_common as dc
    from ..experiments import m4_step2 as s2
    Pw = dc.cut_panel(P, dc.day_str(last_us))
    if int(Pw.days[-1]) != last_us:
        raise ValueError(f"the sweep panel ends on {dc.day_str(int(Pw.days[-1]))}, the replay on {dc.day_str(last_us)}")
    W = s2.lowvol_targets(Pw, s2.coin_listed(Pw.days, Pw.names, s2.kraken_by_coin()))
    t0 = int(np.searchsorted(Pw.days, dc.us(first_decision)))
    last = max(t for t in range(t0 + 1) if np.isfinite(W[t]).any())
    w0 = W[last].copy()
    W = np.where(np.arange(Pw.T)[:, None] < t0, np.nan, W)
    W[t0] = w0
    log(f"low vol: the weekly target of {dc.day_str(int(Pw.days[last]))} from {first_decision}")
    return Pw, W, t0


def lowvol_leg(first_decision: str, last_us: int, log=print) -> tuple[np.ndarray, np.ndarray]:
    """PNS2B's low-vol leg on the sweep panel from the close of first_decision to the return day last_us, holding the
    last weekly target taken on that close: (return days, net) on the panel's return days after it."""
    from ..experiments import pit_universe_t5 as t5
    from ..experiments.perps_neutral_step2b import BAND_COST
    Pw, W, t0 = lowvol_weights(sweep_panel(), first_decision, last_us, log)
    net, _ = t5.simulate(Pw, W, np.ones(Pw.T, dtype=bool), np.full(W.shape, BAND_COST), True, t0)
    return Pw.days[t0 + 1:], net[t0 + 1:]


def last_days(P) -> dict:
    """Where the panel really ends. Only rows with a daily bar of their own count: xs_daily carries a dead coin at its
    last close for 10 days, past the last bar of every living one. "panel": the last day with such a row; "decision":
    the last day on which at least half of them have their next return, perp rows exist and the funding of the holding
    day is complete (add_net_labels' rule); "left_out": the days after it, each with its reason."""
    import polars as pl

    from ..experiments import xs_daily as xs
    real = P.filter(pl.col("close").is_not_null())
    fund_end = xs.add_net_labels(real)[1]
    by = (real.group_by("day").agg(n=pl.len(), nxt=pl.col("R1").is_not_null().sum(),
                                   perps=(pl.col("perp_qv") > 0).sum()).sort("day"))
    why = {}
    for d, n, nxt, perps in by.iter_rows():
        why[d] = [w for w, bad in (("no next return yet", 2 * nxt < n), ("no perp rows", perps == 0),
                                   ("funding incomplete", d > fund_end)) if bad]
    if all(why.values()):
        raise ValueError("the panel has no complete decision day")
    panel, dec = max(why), max(d for d, w in why.items() if not w)
    left = [{"day": dstr(d // DAY_US), "why": ", ".join(why[d])} for d in sorted(why) if d > dec]
    after = P.filter(pl.col("day") > panel)
    for d in sorted(after["day"].unique().to_list()):
        names = sorted(after.filter(pl.col("day") == d)["symbol"].to_list())
        left.append({"day": dstr(d // DAY_US), "why": "carried rows only: " + ", ".join(names)})
    return {"panel": panel, "decision": dec, "left_out": left}


def row_of(days: np.ndarray, day_us: int) -> int:
    """The row of a decision day; the replay never starts or ends on another day than the one asked for."""
    t = int(np.searchsorted(days, day_us))
    if t >= len(days) or int(days[t]) != day_us:
        raise ValueError(f"no row for {dstr(day_us // DAY_US)} in the matrices")
    return t


def common(pn: dict) -> tuple[list[int], dict]:
    """perps_neutral's legs {leg: (decision days, net)} on the days all three have: (days, {leg: net})."""
    cal = sorted(set.intersection(*(set(int(d) for d in v[0]) for v in pn.values())))
    by = {g: dict(zip((int(d) for d in pn[g][0]), pn[g][1])) for g in LEGS}
    return cal, {g: np.array([by[g][d] for d in cal]) for g in LEGS}


def hour_rows(rows: list[dict], rb: dict, bars, times: dict) -> tuple[list[dict], list[dict]]:
    """(the replay's return of each journal row it covers, filled at the book's own runs; the rows left out and why).
    The replay's return over the row plus gate7_gap's part (a) for the weights it holds. A run without a known time is
    never given one, and a row with more than half of its weight without a bar is not compared."""
    from . import gate7_gap as gg
    out, left = [], []
    for p, r, s in zip(rows, rows[1:], spans(rows)):
        R0 = over(rb["ret"], s) if s else None
        if R0 is None:
            continue
        no = [d for d in (p["date"], r["date"]) if times[d][1] not in ("signal", "run log")]
        if no:
            left.append({"date": r["date"], "why": "no run time of " + ", ".join(no)})
            continue
        t0, t1 = times[p["date"]][0], times[r["date"]][0]
        seen = {"priced": 0.0, "unpriced": 0.0}
        timed, base = gg.fill_shift(s, gg.boundaries(s, t0, t1), rb["legs"], bars, seen)
        if seen["unpriced"] > seen["priced"]:
            left.append({"date": r["date"], "why": "no bars yet for most of its weight"})
            continue
        m = t0 % DAY_US // 60_000_000
        out.append({"prev": p["date"], "date": r["date"], "filled": f"{m // 60:02d}:{m % 60:02d}",
                    "ret": round(R0 + timed - base, 10)})
    return out, left


class BookHour:
    """The second line (HOUR_PREREG), collected while replay() has the matrices: every book's rule run again with its
    weights kept, trading nothing on a decision day without perp rows, then priced at the book's own runs (hour_rows).
    Nothing it does reaches replay()'s own numbers; a book that fails here is in `errors`. still=False leaves the holes
    as the first line has them, for the check against gate7_gap."""

    def __init__(self, log=print, still: bool = True):
        self.log, self.still = log, still
        self.books: dict = {}
        self.kept: dict = {"m4": {}, "m4_leg": {}, "carry": {}}
        self.pn: dict = {}
        self.errors: dict[str, str] = {}

    def add(self, book: str, f, *a) -> None:
        if book in self.errors:
            return
        try:
            f(*a)
        except Exception as e:  # noqa: BLE001 - neither the first line nor another book stops on it
            self.errors[book] = f"{type(e).__name__}: {e}"
            self.log(f"{book} at its own hour: FAILED, {self.errors[book]}")

    def filled(self, X: dict, t0: int, t1: int) -> dict:
        """X deciding a day without perp rows on the last day that has some: the rank buffer keeps its book."""
        from . import gate7_gap as gg
        if not self.still:
            return X
        S, L = X["score"].copy(), X["liq"].copy()
        for t, s in gg.hl_sources(X["days"], X["liq"], t0, t1, {})[0].items():
            S[t], L[t] = X["score"][s], X["liq"][s]
        return {**X, "score": S, "liq": L}

    @staticmethod
    def leg(days: np.ndarray, W, R, liq, syms, fund, cost, shift: int = 1) -> dict:
        """A leg as gate7_gap.assemble reads it: weights, returns, funding received and cost per return day."""
        from . import gate7_gap as gg
        at = [int(d) // DAY_US + shift for d in days]
        return {**gg._rows_of(days, W, R, liq, syms, shift), "fund": dict(zip(at, map(float, fund))),
                "cost": dict(zip(at, map(float, cost)))}

    def m4(self, book: str, X: dict, t0: int, t1: int, listed: np.ndarray) -> None:
        X, w = self.filled(X, t0, t1), slice(t0, t1 + 1)
        r, z = m4_replay(X, t0, t1, book, listed, keep=True), m4_replay(X, t0, t1, book, listed, costs=False)
        cost = z["ret"] - r["ret"]
        self.kept["m4"][book] = self.leg(X["days"][w], r["W"], X["R"][w], X["liq"][w], X["syms"], -r["fund"], cost)
        self.books[book] = {"first_decision": dstr(int(X["days"][t0]) // DAY_US),
                            **series(X["days"][w], ret=r["ret"], fund=-r["fund"], cost=cost)}

    def m4_leg(self, X: dict, t0: int, t1: int, listed: np.ndarray) -> None:
        """perps_neutral's M4 leg, as m4_step2.m4_run runs it for replay()."""
        from ..experiments import m4_step2 as s2
        from ..experiments import m4h
        from ..experiments.perps_neutral_step2b import BAND_COST
        nan, w = np.full(X["R"].shape, np.nan), slice(t0, t1 + 1)
        X = {**self.filled(X, t0, t1), "F": nan, "F2": nan}
        a, z = (m4h.simulate({**X, "slip": np.full(nan.shape, c)}, t0, t1, 10, 1, s2.BOOKS["m4_perps"]["capital"], 0.0,
                             "base", listed, keep_weights=True) for c in (BAND_COST, 0.0))
        self.kept["m4_leg"][int(X["days"][t0]) // DAY_US + 1] = self.leg(
            X["days"][w], a["W"], X["R"][w], X["liq"][w], X["syms"], -a["fund"], z["ret"] - a["ret"])
        self.pn["M4"] = (X["days"][w], a["ret"])

    def carry(self, book: str, F: dict, rows: slice) -> None:
        from ..experiments import funding_carry as fcy
        from ..experiments import funding_carry_step2 as fcs2
        from . import gate7_gap as gg
        G, s = band_rows(F, rows)
        hole = ~np.isfinite(G["perp_adv28"]).any(1) if self.still else None
        g, cost, fu, W = gg.book_kept(G, s, 10, 3, fcy.N_LIQUID, np.full(G["R"].shape, fcs2.BAND_COST), hole)
        self.kept["carry"][int(G["days"][0]) // DAY_US + 1] = self.leg(G["days"], W, G["R"], G["perp_adv28"], G["syms"],
                                                                       fu, cost)
        if book == "perps_neutral":
            self.pn["Carry"] = (G["days"], g + fu - cost)
        else:
            self.books[book] = {"first_decision": dstr(int(G["days"][0]) // DAY_US),
                                **series(G["days"], ret=g + fu - cost, fund=fu, cost=cost)}

    def neutral(self, first_decision: str, last_us: int) -> None:
        """The low vol leg on the panel replay() left loaded, and the three legs at the start weights."""
        from ..experiments import fam_common as fc
        from ..experiments.perps_neutral_step2b import BAND_COST
        from . import gate7_gap as gg
        Pw, W, t0 = lowvol_weights(fc.load_panel(), first_decision, last_us, self.log)
        hole = ~Pw.perp_ok.any(1) if self.still else None
        price, fund, cost, H = gg.t5_kept(Pw, W, np.full(W.shape, BAND_COST), t0, hole)
        a = slice(t0 + 1, None)
        self.kept["lowvol"] = self.leg(Pw.days[a], H[a], Pw.ret[a], None, Pw.names, fund[a], cost[a], shift=0)
        self.pn["LowVol"] = (Pw.days[a] - DAY_US, (price + fund - cost)[a])
        cal, legs = common(self.pn)
        s = series(np.array(cal), **legs)
        net, BW, reb = gg.neutral_kept(legs, s["days"])
        self.kept["neutral"] = {"days": [dnum(d) for d in s["days"]], "BW": BW, "cost": reb}
        self.books["perps_neutral"] = {"first_decision": first_decision, **series(np.array(cal), ret=net)}

    def picks(self, o: dict) -> None:
        from .gate7_picks import hour_leg
        self.kept[PICKS] = hour_leg(o)

    def price(self, book: str, root: Path, out: dict) -> None:
        from . import gate7_gap as gg
        rows = journal(book, root)
        rb = self.kept[PICKS] if book == PICKS else gg.assemble({"books": {book: self.books[book]}}, self.kept)[book]
        got, left = hour_rows(rows, rb, gg.Bars(root), gg.run_times(book, [r["date"] for r in rows], root))
        out[book] = {"rows": got, "left_out": left}
        self.log(f"{book} at its own hour: {len(got)} rows, {len(left)} left out")

    def result(self, first: dict, root: Path) -> dict:
        """The json's "book_hour" part. first: replay()'s own output; a book without a replay there has none here."""
        out: dict = {}
        for book in BOOKS:
            if book in first["errors"]:
                self.errors[book] = "no replay: " + first["errors"][book]
            elif book in first["books"]:
                self.add(book, self.price, book, root, out)
        return {"prereg": HOUR_PREREG, "registered": HOUR_REGISTERED, "books": out, "errors": self.errors}


def replay(log=print, root: Path | None = None, hour: BookHour | None = None, picks: bool = True) -> dict:
    """Every book's replay over its paper days on today's xs_daily panel (heavy), after the frozen check. A book that
    fails, or whose check failed, is in "errors" with its reason and gets no replay; the others are not touched. hour:
    the second line, run beside each book and stored under "book_hour". picks: False leaves picks_ls_v2 out (its own
    panel and fit), for the studies of the four others."""
    import polars as pl

    from ..experiments import daytrade_dt1 as dt
    from ..experiments import director_common as dc
    from ..experiments import m4_step2 as s2
    from ..experiments import m4h
    from ..experiments.perps_neutral_step2b import BAND_COST
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
           "check": check(log), "books": {}, "errors": {}}
    firsts = {b: d for b, d in first_rows(root).items() if picks or b != PICKS}
    first_dec = {b: dstr(dnum(d) - 1) for b, d in firsts.items()}
    # picks_ls_v2 has its own panel: its earlier start moves nothing of the others.
    start = min((d for b, d in first_dec.items() if b != PICKS), default=min(first_dec.values()))
    P = pl.read_parquet((root or ROOT) / "lab-cache" / "xs_daily_panel.parquet")
    end = last_days(P)
    P = P.filter(pl.col("day") <= end["panel"])
    dec = end["decision"]
    out.update(panel_last=dc.day_str(end["panel"]), last_decision=dc.day_str(dec), left_out=end["left_out"], holes=[])
    log(f"panel to {out['panel_last']}, last decision day {out['last_decision']}, left out: {out['left_out']}")

    def fail(book: str, e: Exception | str) -> None:
        if book in first_dec and book not in out["errors"]:
            out["errors"][book] = e if isinstance(e, str) else f"{type(e).__name__}: {e}"
            log(f"{book}: FAILED, {out['errors'][book]}")

    def runs(book: str) -> bool:
        return book in first_dec and book not in out["errors"]

    for book, c in out["check"].items():
        if not c.get("ok"):
            fail(book, "check on M4L's frozen panel failed: "
                 + str(c.get("error") or f"largest difference {c.get('max_diff')}"))
    pn = {}
    try:
        cache = report.REPORTS / "paper_review" / "replay_cache"
        cache.mkdir(parents=True, exist_ok=True)
        meta = m4h.CACHE / "hl_meta.json"
        if meta.exists() and not (cache / "hl_meta.json").exists():
            shutil.copy(meta, cache / "hl_meta.json")
        tag = f"_paper_{out['panel_last']}_{m4h.panel_hash(P)[:12]}"
        with constants(m4h, CUT=out["panel_last"], LOCKBOX=dc.day_str(end["panel"] + DAY_US), CACHE=cache):
            from ..experiments import xs_daily as xs
            f = cache / f"reg7n_scores{tag}.parquet"
            if not f.exists():
                Pl, _ = xs.add_net_labels(P)
                quarter_scores(Pl, dc.us(start), log).write_parquet(f)
                del Pl
            X = m4h.build(log, P, tag)
        days = X["days"]
        t1 = row_of(days, dec)
        out["holes"] = [dc.day_str(int(d)) for d in days[(days >= dc.us(start)) & (days <= dec)
                                                        & ~np.isfinite(X["liq"]).any(1)]]
        kf = m4h.listed_matrix(days, X["perp"], {s: (f, None) for s, f in dt.kf_listings().items()})
    except Exception as e:  # noqa: BLE001 - what the M4 books share: funding_carry does not need it
        X = None
        for book in ("m4_perps", "m4_hl_small", "perps_neutral"):
            fail(book, e)
    for book in ("m4_perps", "m4_hl_small"):
        if not runs(book):
            continue
        try:
            t0 = row_of(days, dc.us(first_dec[book]))
            lst = X["listed"] if m4h.SERIES[book]["venue"] == "hyperliquid" else kf
            r, z = m4_replay(X, t0, t1, book, lst), m4_replay(X, t0, t1, book, lst, costs=False)
            out["books"][book] = {"source": REPLAY[book], "first_decision": first_dec[book],
                                  **series(days[t0:t1 + 1], ret=r["ret"], fund=-r["fund"], cost=z["ret"] - r["ret"])}
            log(f"{book}: {t1 - t0 + 1} days")
            if hour:
                hour.add(book, hour.m4, book, X, t0, t1, lst)
        except Exception as e:  # noqa: BLE001 - one book never stops the others
            fail(book, e)
    if runs("perps_neutral"):
        try:
            t0 = row_of(days, dc.us(first_dec["perps_neutral"]))
            pn["M4"] = (days[t0:t1 + 1], s2.m4_run(X, t0, t1, "m4_perps", np.full(X["R"].shape, BAND_COST), kf,
                                                   False)["ret"])
            if hour:
                hour.add("perps_neutral", hour.m4_leg, X, t0, t1, kf)
        except Exception as e:  # noqa: BLE001
            fail("perps_neutral", e)
    del X
    try:
        F = s2.carry_matrices(P)
    except Exception as e:  # noqa: BLE001
        F = None
        for book in ("funding_carry", "perps_neutral"):
            fail(book, e)
    del P
    for book in ("funding_carry", "perps_neutral"):
        if not runs(book):
            continue
        try:
            w = slice(row_of(F["days"], dc.us(first_dec[book])), row_of(F["days"], dec) + 1)
            c = carry_replay(F, w)
            if hour:
                hour.add(book, hour.carry, book, F, w)
            if book == "perps_neutral":
                pn["Carry"] = (c["days"], c["net"])
                continue
            out["books"][book] = {"source": REPLAY[book], "first_decision": first_dec[book],
                                  **series(c["days"], ret=c["net"], fund=c["fund"], cost=c["cost"])}
            log(f"{book}: {len(c['days'])} days")
        except Exception as e:  # noqa: BLE001
            fail(book, e)
    del F
    if runs("perps_neutral"):
        try:
            lv_days, lv = lowvol_leg(first_dec["perps_neutral"], dec + DAY_US, log)
            pn["LowVol"] = (lv_days - DAY_US, lv)              # on the decision calendar like the other two
            cal, legs = common(pn)
            s = series(np.array(cal), **legs)
            net = neutral({g: legs[g] for g in LEGS}, s["days"])
            out["books"]["perps_neutral"] = {"source": REPLAY["perps_neutral"],
                                             "first_decision": first_dec["perps_neutral"], "days": s["days"],
                                             "ret": [round(float(x), 10) if np.isfinite(x) else None for x in net],
                                             "legs": {g: s[g] for g in LEGS}}
            log(f"perps_neutral: {len(cal)} days")
            if hour:
                hour.add("perps_neutral", hour.neutral, first_dec["perps_neutral"], dec + DAY_US)
        except Exception as e:  # noqa: BLE001
            fail("perps_neutral", e)
    if runs(PICKS):
        try:
            from . import gate7_picks as gp
            out["check"][PICKS], o = gp.replay(first_dec[PICKS], log)
            if o is None:
                c = out["check"][PICKS]
                fail(PICKS, "PLS2's stored band did not come back: "
                     + str(c.get("error") or f"largest difference {c.get('max_diff')}"))
            else:
                out["books"][PICKS] = gp.entry(o, first_dec[PICKS], REPLAY[PICKS])
                if hour:
                    hour.add(PICKS, hour.picks, o)
        except Exception as e:  # noqa: BLE001
            fail(PICKS, e)
    if hour:
        out["book_hour"] = hour.result(out, root or ROOT)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    failed, late = {}, {}
    if "--replay" in argv:
        o = replay(log, hour=BookHour(log))
        failed = o.get("errors") or {}
        late = {b: e for b, e in o["book_hour"]["errors"].items() if b not in failed}
        (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1), encoding="utf-8")
    rows, _ = review()
    write_results(rows, load_replay())
    if failed:
        log(f"{len(failed)} of {len(BOOKS)} books without a replay: {', '.join(failed)}; the others are written")
    if late:
        log(f"{len(late)} of {len(BOOKS)} books without a line at their own hour: {', '.join(late)}; the rest is "
            "written")
    return 1 if failed or late else 0


if __name__ == "__main__":
    sys.exit(main())
