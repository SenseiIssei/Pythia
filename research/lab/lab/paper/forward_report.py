"""Forward report: everything that trades with made-up money, held against what its backtest promised.

Runs daily at 06:15 UTC, after the last paper book (05:30). For every paper book
under <data>/paper/ and every autopilot of the autopilot engine it answers, in
one plain sentence each: is the forward result what the backtest led us to
expect, is it too early to tell, or is it worth watching?

Per paper book
  days running, return, worst dip (max drawdown), turnover, costs the paper
  fills paid against the costs the backtest models, funding where it applies;
  the backtest's expectation over the same number of days, as a band: a block
  bootstrap of the backtest's out-of-sample daily net returns (5 % and 95 %
  of the cumulative return over that horizon, median in the middle);
  progress toward gate 7 (30 days and 30 rebalances); for the perps books
  (FUNDING_BOOKS) the funding paid over 7 and 30 days and since the start,
  annualised, against the backtest's funding rate, flagged when the 7-day
  rate lies beyond the backtest's 95th percentile of 7-day windows
  (measurement only, the status does not move with it). The books journalled
  in USD (USD_BOOKS: stinkbid, stinkbid_cb, hlp) from their own start, with
  F1's Binance twin, C1's other fee schedules and H2's status and verdict (lab.paper.hlp_h2) in the
  sentence. The books of events (EVENT_BOOKS: upbit_fade) from their state: the events seen, entered,
  skipped and missed, and no return at all before the first closed event.

Per autopilot (read from the autopilot engine's /api/state)
  equity against its start and its stop floor, return against BTC bought and
  held over the same window, fees as a share of the result before fees,
  trades per day (orders that filled, one per order however many maker child
  orders or partial fills it took), and realised against modelled slippage per route (paper,
  demo, live) from its fill records. An autopilot that runs a single lab book
  is also held against that book's backtest band.

Where the band comes from, best first:
  1. <reports>/forward/backtest/<book>.json, the backtest's out-of-sample net
     returns written by --export-backtests (see below);
     else a band series a study stored in results/ (STORED_BANDS: FCS2's
     for funding_carry, results/funding_carry_step2.json; PNS2B's for
     perps_neutral, results/perps_neutral_step2b.json; PLS2's for
     picks_ls_v2, results/picks_ls_v2_step2.json; SB2's for stinkbid and
     stinkbid_cb, results/stinkbid_step2.json, C1's by its fee schedule);
  2. the experiment's own report (CAGR and volatility), turned into an
     approximate normal band and labelled as approximate;
  3. nothing: the sentence says there is no range to compare with.

  python -m lab.paper.forward_report
      the report: <reports>/forward/latest.json, latest.md and dated copies,
      plus evidence.json: per book and autopilot its days, return, band and
      one status word (early, ok, watch, below, none). The engine reads it for
      the autopilot's auto pick, which lets a book's forward result count
      only from EVIDENCE_MIN_DAYS days on. Then lab.paper.power (T8): what
      each record can prove and when, power.{md,json} and a section here.
  python -m lab.paper.forward_report --export-backtests [--source DIR] [--m4l-only]
      write the backtest series from whatever this machine has: the momentum
      books from the history files, the sweep candidates from the sweep's run
      caches, the tranche book re-simulated on the sweep's cached panel, M4
      from the xs_daily pick cache, m4_hl_small and m4_perps from
      lab.experiments.m4h's series in the lab cache (M4L; built there when
      missing on the panel cut frozen once, which is heavy; the band names
      the frozen panel's build day and hash). --source reads those inputs from DIR instead
      of PYTHIA_DATA (nothing is written there but a missing M4L series).
  flock <heavy lock> python -m lab.paper.forward_report --export-funding [--source DIR]
      the backtests' daily funding for the funding line (export_funding),
      <reports>/forward/backtest/funding/<book>.json, each written only when
      its replay equals the book's band day by day.

Environment: PYTHIA_AUTOPILOT_STATE_URL (default http://127.0.0.1:8788/api/state;
"off" skips the engine). The engine being down is reported, not an error.
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .. import report
from ..data import ROOT

NAME = "forward"
START_EQUITY = 10_000.0
GATE_DAYS, GATE_TRADES = 30, 30
# Below this many days a forward result says little either way; the band is wide
# and a single day can put it anywhere.
MIN_JUDGE_DAYS = 7
# The engine's auto pick lets a forward result count only from this many days
# on (evidence.json says "early" before that), and then only against it.
EVIDENCE_MIN_DAYS = 10
BAND = (0.05, 0.95)
SIMS = 4000
BLOCK_DAYS = 5
COST_WARN = 1.5           # paper costs over modelled costs that deserve a mention
FEES_WARN = 0.4           # fees over the result before fees: the Autopilot page's "costs are eating it" line
DEFAULT_STATE_URL = "http://127.0.0.1:8788/api/state"
DAY_MS = 86_400_000

# Plain names for the paper books, in the order the report lists them.
BOOKS: dict[str, str] = {
    "tsmom": "Momentum, 20 coins",
    "tsmom_regime": "Momentum with BTC regime filter",
    "tsmom_top20": "Momentum, 20 most traded coins each day",
    "breakout_top10": "Breakout, 10 most traded coins each day",
    "tsmom_tranches": "Momentum in seven weekly tranches, 20 most traded coins each day",
    "m4_ls": "M4 market-neutral (perps)",
    "picks_ls": "M2 market-neutral (perps)",
    "picks_ls_v2": "M2 v2 market-neutral (perps)",
    # Experiments: failed the lab's bar, run on paper for forward evidence (lab.paper.experimental).
    "memes_rotation": "EXPERIMENT: memecoins, top 1 by 28-day return, BTC gate",
    "memes_tsmom": "EXPERIMENT: memecoins, momentum 28d, BTC gate",
    "trend4h_pullback": "EXPERIMENT: 4h trend, pullback maker entries, Alpaca coins",
    "btc_gated": "EXPERIMENT: BTC only above its 200-day average",
    "tsmom_tranches_lowmax": "EXPERIMENT: momentum tranches without lottery coins (28-day MAX)",
    "tsmom_tranches_lowkr": "EXPERIMENT: momentum tranches without coins hot in Korea (own Upbit premium)",
}
# Books that failed the bar and run anyway: their rows and evidence say so.
EXPERIMENT_PREFIXES = ("memes_rotation", "memes_tsmom", "trend4h_pullback", "btc_gated", "tsmom_tranches_lowmax",
                       "tsmom_tranches_lowkr", "pumpfun_", "cbr_")


# The Coinbase round (lab.paper.cb_round, results/cb_round20_prereg.md): 20 books and 3 held ones from 100 USDC each, judged
# together and only after 365 and 730 days, so none of them opens a gate or moves the report's status on its own.
ROUND, ROUND_CASH, ROUND_BAND = "cbr_", 100.0, "cb_round20_band.json"


def is_experiment(book: str) -> bool:
    return book.startswith(EXPERIMENT_PREFIXES)
# Forward records frozen by the forward audit's kill rule (results/forward_audit_prereg.md):
# the rows through the date count toward no forward gate and no readiness rule; the fresh
# record starts with the first run after it. book -> (last frozen date, why).
FROZEN: dict[str, tuple[str, str]] = {
    "breakout_top10": ("2026-10-20", "the forward audit found 3 of 15 coin-days off its backtest: the book "
                                     "started from its coins' entry weights instead of the drifted weights "
                                     "the backtest held, fixed in lab.paper.families"),
    # T1b (results/leak_coverage_prereg.md): not the audit's kill rule, the same freeze.
    "tsmom_tranches_lowkr": ("2026-11-16", "T1's leak check found its Korean premium filter judging a coin new on "
                                           "Upbit on its first 30 Upbit days, days still to come, fixed in "
                                           "lab.experiments.kr_premium_xs"),
}
# Books that ran for a time without holding anything because of a fault: those runs are a gap in the record, not days at
# 0 %. The record through the last run that held and traded nothing counts toward nothing; the fresh one starts by
# itself with the first run after it (results/m4_repairs_prereg.md). The journal stays as it is. book -> why.
IDLE_GAPS: dict[str, str] = {
    "m4_ls": "it looked for yesterday's perps before Binance had published them and found none, fixed in lab.paper.m4_ls",
}
# Books the owner paused on 2026-12-01 (phase 0): their jobs are off in research/ops/jobs.yaml (pumpfun, paper-etf-books)
# or their rule is in lab.onchain.meme.PAUSED. Their records stay; the sentence says paused instead of judging them.
PAUSED_SINCE = "2026-12-01"
PAUSED_BOOKS = {"pumpfun_migration", "pumpfun_filtered", "pumpfun_filtered_quick"}
PAUSED_PREFIXES = ("eq1_",)


def paused(book: str) -> bool:
    if book.startswith("onchain_meme_"):
        from ..onchain import meme
        return book.removeprefix("onchain_meme_") in meme.PAUSED
    return book in PAUSED_BOOKS or book.startswith(PAUSED_PREFIXES)


# picks_ls journals book the modelled cost (10 bps per unit of turnover) as their fill cost.
MODELLED_ONLY = {"picks_ls": 0.0010, "picks_ls_v2": 0.0010}
# Journal model costs booked at a rate that is not the band's, restated per row (the journal is never rewritten):
# book -> (rate booked, the band's rate) per unit of turnover; a row is restated when its model cost is the turnover
# at the booked rate. m4_perps booked m4_residual's 41 bps, its band (M4L) paid Kraken's 5 bps taker plus DT1's
# proxy (results/m4_perps_forward_audit.md).
MODEL_RESTATED = {"m4_perps": (0.0041, 0.00088)}
PICKS_LS_ROW = "top 10 / bottom 10 of the 50 most liquid perps · no paying shorts"


# Books journalled in USD from their own start, one row a day under "day" (lab.paper.stinkbid, stinkbid_cb, hlp): F1's
# stink bids on Hyperliquid (results/stinkbid_f1_prereg.md) and C1's on Coinbase (results/stinkbid_c1_prereg.md) from
# S1's 90 USD book, C1 judged on the fee schedule its latest.json names default_schedule; H2's HLP book
# (results/hlp_h2_prereg.md) from its state's start_usd. book -> the equity column ("{}": the schedule).
USD_BOOKS = {"stinkbid": "equity_usd", "stinkbid_cb": "equity_usd_{}", "hlp": "equity_usd",
             "stinkbid_f2": "equity_usd", "weekend_fade": "equity_usd"}

# Books of single events, judged once at a number of events and not by days: read from their state.json, shown from their
# first run on, before their first closed event without any return (results/event_books_leak_prereg.md).
EVENT_BOOKS = {"upbit_fade": "Upbit listing fade"}


# Books whose band series a study stored in research/lab/results/ (used when no exported file exists): funding_carry's
# from FCS2 (results/funding_carry_step2_prereg.md: the paper rule on M4L's frozen panel, 10 bps, Binance's funding),
# perps_neutral's from PNS2B (results/perps_neutral_step2b_prereg.md: the paper rule on the point in time panel, the
# same costs and funding), picks_ls_v2's from PLS2 (results/picks_ls_v2_retro_prereg.md, registered after the fact:
# the paper rule on M2 v2's walk-forward scores, 10 bps, Binance's funding); the stink bid books' from SB2
# (results/stinkbid_step2_prereg.md: S1's rule on time over its judged years, F1 at 9 bps, C1 per fee schedule, the
# json's "bands" by book, C1's as "stinkbid_cb:<schedule>", bootstrapped in the stored blocks of 7 days).
RESULTS = Path(__file__).resolve().parents[2] / "results"
STORED_BANDS = {"funding_carry": "funding_carry_step2.json", "perps_neutral": "perps_neutral_step2b.json",
                "picks_ls_v2": "picks_ls_v2_step2.json", "stinkbid": "stinkbid_step2.json",
                "stinkbid_cb": "stinkbid_step2.json", "stinkbid_f2": "stinkbid_f2_band.json"}


# The perps books whose funding the report holds against their backtest's every day (measurement only), the windows
# in calendar days, and the quantile of the backtest's 7-day windows beyond which the 7-day rate is flagged.
FUNDING_BOOKS = ("m4_hl_small", "m4_perps", "funding_carry", "perps_neutral", "picks_ls_v2")
FUNDING_WINDOWS = (7, 30)
FUNDING_FLAG_Q = 0.95
FUNDING_YEAR = 365


def backtest_dir() -> Path:
    return report.REPORTS / NAME / "backtest"


def funding_dir() -> Path:
    """The backtests' daily funding written by --export-funding, one <book>.json each."""
    return backtest_dir() / "funding"


# ---------------------------------------------------------------- the band

def bootstrap_band(returns: np.ndarray, days: float, period_days: float = 1.0, sims: int = SIMS,
                   block_days: int = BLOCK_DAYS, seed: int = 7) -> dict | None:
    """What the backtest would have made over `days`, drawn from its own history.

    A moving-block bootstrap of the backtest's per-period net returns (blocks of
    about `block_days`, so calm and wild stretches stay together), compounded
    over the horizon. A horizon that is not a whole number of periods scales the
    last period's return (a weekly book judged after 10 days gets one full week
    and three sevenths of another). Returns the median, the 5 % and 95 %
    quantiles of the cumulative return, and the 95 % quantile of the worst dip
    within the horizon; None without a usable horizon or history.
    """
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    d = block_draws(len(r), days, period_days, sims, block_days, seed)
    if d is None:
        return None
    idx, weight = d
    paths = np.cumprod(1 + r[idx] * weight, axis=1)
    total = paths[:, -1] - 1
    peak = np.maximum.accumulate(np.concatenate([np.ones((sims, 1)), paths], axis=1), axis=1)[:, 1:]
    dd = (1 - paths / peak).max(axis=1)
    lo, hi = np.quantile(total, BAND)
    return {"median_pct": float(np.median(total) * 100), "low_pct": float(lo * 100), "high_pct": float(hi * 100),
            "dd_p95_pct": float(np.quantile(dd, 0.95) * 100)}


def block_draws(n: int, days: float, period_days: float = 1.0, sims: int = SIMS, block_days: int = BLOCK_DAYS,
                seed: int = 7) -> tuple[np.ndarray, np.ndarray] | None:
    """bootstrap_band's draws over a history of n periods: the (sims, k) period indices and the k weights (the last
    a fraction); None without a usable horizon or history. SB2 counts its fills on the same draws."""
    m = days / period_days
    if m <= 0 or n < 2:
        return None
    k = int(math.ceil(m - 1e-9))
    weight = np.ones(k)
    weight[-1] = m - (k - 1)
    b = max(1, min(int(round(block_days / period_days)), k, n))
    nblocks = int(math.ceil(k / b))
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n - b + 1, size=(sims, nblocks))
    return (starts[:, :, None] + np.arange(b)).reshape(sims, nblocks * b)[:, :k], weight


def normal_band(cagr: float, vol: float, days: float) -> dict | None:
    """The same band from two numbers of a report: log-normal with the backtest's
    growth rate and volatility. Coarser than the bootstrap (no fat tails)."""
    if days <= 0 or not (cagr > -1) or not (vol > 0):
        return None
    mu, sd = math.log1p(cagr) / 365 * days, vol / math.sqrt(365) * math.sqrt(days)
    z = 1.6448536269514722
    return {"median_pct": math.expm1(mu) * 100, "low_pct": math.expm1(mu - z * sd) * 100,
            "high_pct": math.expm1(mu + z * sd) * 100, "dd_p95_pct": None}


def position(ret_pct: float, band: dict | None) -> str | None:
    if band is None:
        return None
    if ret_pct < band["low_pct"]:
        return "below"
    if ret_pct > band["high_pct"]:
        return "above"
    return "inside"


# ---------------------------------------------------------------- the sentences

def _days(n: float) -> str:
    n = int(round(n))
    return f"{n} day" if n == 1 else f"{n} days"


def book_verdict(rows: int, elapsed: float, pos: str | None, dd_deeper: bool, cost_ratio: float | None,
                 ready: bool, ret_pct: float) -> tuple[str, str]:
    """(status, one plain sentence) for a paper book.

    status: none · early · watch · ahead · on_track · unknown. A drop below the
    band is worth a look even early on; everything else waits MIN_JUDGE_DAYS.
    """
    if rows == 0:
        return "none", "Not started yet."
    d = _days(elapsed)
    lead = "Ready for the gate 7 review. " if ready else ""
    tail = (f" Its fills cost {cost_ratio:.1f}x what the backtest assumes."
            if cost_ratio is not None and cost_ratio > COST_WARN else "")
    if pos == "below":
        early = f", though {d} is very little" if elapsed < MIN_JUDGE_DAYS else ""
        return "watch", f"{lead}Below the backtest's range after {d}, worth watching{early}.{tail}"
    if elapsed < MIN_JUDGE_DAYS:
        return "early", f"Too early to say: {_days(rows)} of practice, {ret_pct:+.2f} % so far.{tail}"
    if pos is None:
        return "unknown", f"{lead}No backtest range to compare with; {ret_pct:+.2f} % after {d}.{tail}"
    if dd_deeper:
        return "watch", (f"{lead}Inside the backtest's range after {d}, but its worst dip is deeper than 19 in 20 "
                         f"backtest stretches of the same length, worth watching.{tail}")
    if pos == "above":
        return "ahead", (f"{lead}Above the backtest's range after {d}: better than expected, which can be luck "
                         f"as easily as skill.{tail}")
    return "on_track", f"{lead}On track: inside the backtest's range after {d}.{tail}"


def fees_share_of_gross(fees_paid: float, gross: float) -> float | None:
    """Fees as a share of the result before fees; only meaningful when that result was a gain."""
    return fees_paid / gross if gross > 1e-9 else None


def autopilot_verdict(state: str, stop_reason: str | None, elapsed: float, ret_pct: float, btc_pct: float | None,
                      pos: str | None, floor_close: bool, fees_paid: float, gross: float) -> tuple[str, str]:
    """(status, one plain sentence) for an autopilot. A stopped one is history;
    a running one is held against its lab book's band when it has one, else
    against BTC, and its stop floor is mentioned before anything else.
    `gross` is the result before fees, `fees_paid` what the fees took."""
    d = _days(elapsed) if elapsed >= 1 else f"{elapsed * 24:.0f} hours"
    btc = f" (BTC {btc_pct:+.2f} %)" if btc_pct is not None else ""
    fees = ""
    share = fees_share_of_gross(fees_paid, gross)
    if share is not None and share > FEES_WARN:
        fees = f" Fees took {share * 100:.0f} % of what it made before fees."
    elif gross < 0 and fees_paid > 0:
        fees = " It lost money even before fees."
    if state in ("stopped", "finished"):
        why = f" ({stop_reason})" if stop_reason else ""
        return "stopped", f"{state.capitalize()}{why} after {d} at {ret_pct:+.2f} %{btc}.{fees}"
    if floor_close:
        return "watch", f"Closer to its stop than to its start after {d} ({ret_pct:+.2f} %), worth watching.{fees}"
    if pos == "below":
        return "watch", f"Below its lab book's backtest range after {d}, worth watching.{fees}"
    if elapsed < MIN_JUDGE_DAYS:
        return "early", f"Too early to say: {d} running, {ret_pct:+.2f} % so far{btc}.{fees}"
    if pos == "above":
        return "ahead", f"Above its lab book's backtest range after {d}: better than expected, which can be luck.{fees}"
    if pos == "inside":
        return "on_track", f"On track: inside its lab book's backtest range after {d}{btc}.{fees}"
    if btc_pct is None:
        return "unknown", f"No backtest range for its strategies; {ret_pct:+.2f} % after {d}.{fees}"
    side = "ahead of" if ret_pct >= btc_pct else "behind"
    return "unknown", (f"No backtest range for its strategies; {side} BTC by {abs(ret_pct - btc_pct):.2f} points "
                       f"after {d}.{fees}")


# ---------------------------------------------------------------- backtest series

def load_series(book: str, schedule: str | None = None) -> dict | None:
    """The exported out-of-sample net returns of a book's backtest, else the band a study stored for it (C1's for its
    fee schedule), or None."""
    p = backtest_dir() / f"{book}.json"
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
        if len(s.get("returns", [])) >= 30:
            return s
    except (OSError, ValueError):
        pass
    return stored_series(book, schedule=schedule)


def stored_series(book: str, results: Path | None = None, schedule: str | None = None) -> dict | None:
    """The "band" a study stored in its results json (STORED_BANDS), in the exported file's shape, or None. A json
    with "bands" (SB2) holds one per book, C1's per fee schedule ("stinkbid_cb:<schedule>")."""
    f = ROUND_BAND if book.startswith(ROUND) else STORED_BANDS.get(book)
    if f is None:
        return None
    try:
        j = json.loads(((results or RESULTS) / f).read_text(encoding="utf-8"))
        s = j["bands"][f"{book}:{schedule}" if schedule else book] if "bands" in j else j["band"]
        if len(s.get("returns", [])) >= 30:
            return s
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def _read_json(*paths: Path) -> dict | None:
    for p in paths:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def report_stats(book: str, root: Path | None = None) -> dict | None:
    """CAGR and volatility of a book's backtest from its experiment report, for
    the approximate band. Volatility from Sharpe where a report has no vol."""
    root = root or ROOT
    reports = [report.REPORTS, root / "reports"]

    def vol_from_sharpe(cagr: float, sharpe: float) -> float | None:
        return math.log1p(cagr) / sharpe if sharpe > 0.2 and cagr > -1 else None

    try:
        if book == "tsmom":
            rep = _read_json(*(r / "tsmom" / "latest.json" for r in reports))
            one = next(c for c in rep["cost_sensitivity"] if c["costs"] == "1x")
            return {"cagr": one["cagr"], "vol": one["vol"], "max_dd": one["max_dd"], "source": "tsmom report"}
        if book == "tsmom_regime":
            rep = _read_json(*(r / "momentum2" / "latest.json" for r in reports))
            d = next(x for x in rep["details"] if x["family"] == "A regime")
            return {"cagr": d["oos_cagr"], "vol": vol_from_sharpe(d["oos_cagr"], d["oos_sharpe"]),
                    "max_dd": d["oos_max_dd"], "source": "momentum2 report"}
        if book in ("tsmom_top20", "breakout_top10"):
            variant = {"tsmom_top20": "tsmom 28d · top 20 · regime · none",
                       "breakout_top10": "Donchian 20/10 · top 10 liquid"}[book]
            out = Path(os.environ.get("PYTHIA_AGENT_OUT", str(root / "agent-strategies")))
            rep = _read_json(out / "reports" / "families_summary.json", root / "lab-cache" / "reports" / "families_summary.json")
            p = next(x for x in rep["picks"] if x["variant"] == variant)
            return {"cagr": p["oos_cagr_15bps"], "vol": p["oos_vol"], "max_dd": p["oos_max_dd_15bps"],
                    "source": "strategy-family sweep"}
        if book == "tsmom_tranches":
            out = Path(os.environ.get("PYTHIA_AGENT_OUT", str(root / "agent-strategies")))
            rep = _read_json(out / "reports" / "tsmom_tranches.json", root / "lab-cache" / "reports" / "tsmom_tranches.json")
            p = rep["rows"][0]
            return {"cagr": p["cagr_maker 15bps"], "vol": vol_from_sharpe(p["cagr_maker 15bps"], p["oos_maker 15bps"]),
                    "max_dd": p["dd_maker 15bps"], "source": "tsmom_tranches report"}
        if book == "m4_ls":
            rep = _read_json(*(r / "xs_daily" / "latest.json" for r in reports))
            p = rep["slow_pick"] if isinstance(rep.get("slow_pick"), dict) else next(
                x for x in rep["picks"] if x["family"].startswith("slower"))
            return {"cagr": p["hold_cagr_15bps"], "vol": vol_from_sharpe(p["hold_cagr_15bps"], p["hold_sharpe_15bps"]),
                    "max_dd": p["hold_max_dd_15bps"], "source": "xs_daily report"}
        if book in ("memes_rotation", "memes_tsmom", "trend4h_pullback", "btc_gated", "tsmom_tranches_lowmax",
                    "tsmom_tranches_lowkr"):
            from .experimental import evidence as experiment_evidence
            ev = experiment_evidence(book)
            vol = ev.get("oos_vol") or vol_from_sharpe(ev["oos_cagr"], ev["oos_sharpe"])
            return {"cagr": ev["oos_cagr"], "vol": vol, "max_dd": ev.get("oos_max_dd"),
                    "source": f"{ev['report']} study (experiment, failed deflation)"}
        if book in ("picks_ls", "picks_ls_v2"):
            rep = _read_json(*(r / book / "latest.json" for r in reports))
            p = next(x for x in rep["rows"] if x["strategy"] == PICKS_LS_ROW)
            return {"cagr": p["cagr"], "vol": vol_from_sharpe(p["cagr"], p["sharpe"]), "max_dd": p["max_dd"],
                    "source": f"{book} report"}
    except (TypeError, KeyError, StopIteration, AttributeError):
        return None
    return None


def expectation(book: str, days: float, schedule: str | None = None) -> dict | None:
    """The backtest's band for `days`, with where it came from (C1's for its fee schedule)."""
    if days <= 0:
        return None
    s = load_series(book, schedule)
    if s is not None:
        band = bootstrap_band(np.array(s["returns"]), days, float(s.get("period_days", 1)),
                              block_days=int(s.get("block_days") or BLOCK_DAYS))
        if band:
            pan = s.get("panel") if isinstance(s.get("panel"), dict) else {}
            return {**band, "method": "bootstrap",
                    "source": f"{s.get('source', 'backtest')}, {len(s['returns'])} out-of-sample "
                              f"{'days' if s.get('period_days', 1) == 1 else 'periods'}"
                              + (f", frozen panel built {pan.get('built')} sha256 {str(pan['sha256'])[:12]}"
                                 if pan.get("sha256") else ""),
                    "backtest_max_dd_pct": s.get("max_dd_pct")}
    st = report_stats(book)
    if st and st.get("vol"):
        band = normal_band(st["cagr"], st["vol"], days)
        if band:
            return {**band, "method": "approximate", "source": f"{st['source']} (growth and volatility only)",
                    "backtest_max_dd_pct": st["max_dd"] * 100 if st.get("max_dd") is not None else None}
    return None


# ---------------------------------------------------------------- paper books

def read_journal(book: str, root: Path | None = None) -> list[dict]:
    p = (root or ROOT) / "paper" / book / "journal.csv"
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _f(row: dict, key: str) -> float | None:
    try:
        v = float(row[key])
        return v if math.isfinite(v) else None
    except (KeyError, TypeError, ValueError):
        return None


def max_drawdown(equity: list[float], start: float = START_EQUITY) -> float:
    path = np.array([start, *equity], dtype=float)
    return float((1 - path / np.maximum.accumulate(path)).max())


def _rebalanced(r: dict) -> bool:
    if str(r.get("rebalanced", "")).lower() == "true":
        return True
    t = _f(r, "turnover")
    return t is not None and t > 0.01


def record_days(journal: list[dict]) -> int:
    """Days of record: the dates the book ran on. A re-run on the same date is one day; a date without a run counts
    nothing, its moves arrive with the next run (results/m4_perps_forward_audit.md)."""
    return len({r.get("date") for r in journal if r.get("date")})


def model_cost_bps(book: str, row: dict) -> float:
    """The row's model cost in bps, restated at the band's rate when it was booked at another (MODEL_RESTATED)."""
    m = _f(row, "model_cost_bps") or 0.0
    if book in MODEL_RESTATED:
        old, new = MODEL_RESTATED[book]
        t = _f(row, "turnover") or 0.0
        if t > 0 and abs(m - t * old * 1e4) <= 0.02:
            return t * new * 1e4
    return m


def idle(row: dict) -> bool:
    """A run that held nothing after it and traded nothing."""
    return _f(row, "held") == 0 and _f(row, "turnover") == 0


def idle_gap(book: str, journal: list[dict]) -> dict | None:
    """The runs of a book in IDLE_GAPS that held nothing: first and last date and how many days of record."""
    days = sorted({r["date"] for r in journal if r.get("date") and idle(r)}) if book in IDLE_GAPS else []
    return {"from": days[0], "through": days[-1], "days": len(days)} if days else None


def fresh_record(book: str, journal: list[dict]) -> tuple[list[dict], float, dict | None]:
    """The journal rows that count, the equity they start from, and the freeze note.

    A book in FROZEN counts nothing up to and including its cut date; its fresh
    record starts with the first run after it, measured from the equity the
    book had at the cut. A book in IDLE_GAPS is cut the same way at its last empty run, the note then holding the
    gap. Any other book counts every row from START_EQUITY."""
    f, gap = FROZEN.get(book), idle_gap(book, journal)
    if gap is not None:
        f = (gap["through"], f"it held nothing on {gap['days']} days from {gap['from']} to {gap['through']}, a gap "
                             f"and not a return of 0 %: {IDLE_GAPS[book]}")
    if f is None:
        return journal, ROUND_CASH if book.startswith(ROUND) else START_EQUITY, None
    cut, why = f
    before = [r for r in journal if (r.get("date") or "") <= cut]
    after = [r for r in journal if (r.get("date") or "") > cut]
    start = _f(before[-1], "equity") if before else None
    return after, start or START_EQUITY, {"through": cut, "why": why, "frozen_days": len(before),
                                          **({"gap": gap} if gap else {})}


def usd_record(book: str, journal: list[dict], root: Path | None = None) -> tuple[list[dict], float, dict]:
    """A USD_BOOKS journal in the report's shape: its rows with "date" (the day) and "equity" (its USD equity, C1's
    default schedule), the USD it started from and its line ("usd": the book's own numbers, "text" for the
    sentence: F1's twin, C1's other schedules, H2's status and withdrawal reason)."""
    d = (root or ROOT) / "paper" / book
    try:
        latest = json.loads((d / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        latest = {}
    latest = latest if isinstance(latest, dict) else {}
    col, line = USD_BOOKS[book], {}
    if book == "stinkbid_cb":
        from .stinkbid_cb import DEFAULT_SCHEDULE, SCHEDULES
        sched = str(latest.get("default_schedule") or DEFAULT_SCHEDULE)
        col, line["schedule"] = col.format(sched), sched
        others = [s for s in (latest.get("schedules") or SCHEDULES) if s != sched]
    rows = [{**r, "date": r.get("day"), "equity": r.get(col)} for r in journal]
    if book == "hlp":
        st = latest.get("state") if isinstance(latest.get("state"), dict) else {}
        start = _f(st, "start_usd")
        if start is None and rows:
            e, i = _f(rows[0], "equity"), _f(rows[0], "index")
            start = e / i if e is not None and i else e
    elif book == "stinkbid_f2":
        from .stinkbid_f2 import CASH
        start = CASH
    elif book == "weekend_fade":
        from .weekend_fade import CASH
        start = CASH
    else:
        from ..experiments.stinkbid_s1 import CASH
        start = CASH
    start = start or START_EQUITY
    if not rows:
        return rows, start, line
    last = rows[-1]
    eq = _f(last, "equity")
    head = f"{eq:.2f} of {start:.2f} USD" if eq is not None else f"n/a of {start:.2f} USD"

    def n(k: str) -> int:
        return int(_f(last, k) or 0)

    def bps(k: str) -> str:
        v = _f(last, k)
        return "n/a" if v is None else f"{v:+.1f} bps"
    if book == "stinkbid":
        tw = _f(last, "twin_equity_usd")
        line["closed"] = n("closed")
        text = (f"Hyperliquid book {head}, {n('closed')} closed fills ({n('open')} open), {bps('net_bps')} net a fill; "
                f"Binance twin {'n/a' if tw is None else f'{tw:.2f}'} USD, {n('twin_closed')} closed, "
                f"{bps('twin_net_bps')}; fills on both {n('both')}, hl_only {n('hl_only')}, twin_only {n('twin_only')}.")
    elif book == "stinkbid_f2":
        line["closed"] = n("closed")
        # the band's expected fills a month (results/stinkbid_f2_fillgap_prereg.md: the prereg's band defines them)
        fq = (((stored_series(book) or {}).get("horizons") or {}).get("30") or {}).get("fills")
        text = (f"X17's 17 coins on Hyperliquid, {str(last.get('status') or 'n/a')}"
                + (f" from {last.get('start_day')}" if last.get("start_day") else "")
                + f": {head}, {n('closed')} closed fills ({n('open')} open), {bps('net_bps')} net a fill "
                f"({bps('net_bps_20')} at 20 bps); lowest coin coverage yesterday {last.get('low_coin') or 'n/a'} "
                f"{_f(last, 'low_coverage') or 0:.1%}."
                + (f" Expected fills in 30 days by X17's band {fq['low']:.0f} / {fq['median']:.0f} / {fq['high']:.0f}"
                   " (5th / 50th / 95th percentile)." if isinstance(fq, dict) else ""))
    elif book == "weekend_fade":
        line["closed"] = n("closed")
        over = str(latest.get("ended") or "").strip()
        text = (f"Commodity perps, the weekend move faded over the Monday: {head}, {n('weekends')} of 52 weekends with a "
                f"position, {bps('net_bps')} net a weekend ({bps('net_bps_no_stop')} without the 10 % stop), "
                f"{n('missed')} missed; " + (f"ended, {over}." if over else "judged only after 52."))
    elif book == "stinkbid_cb":
        line["closed"] = n("closed")
        oth = "; ".join(f"{s} {_f(last, f'equity_usd_{s}') or 0:.2f} USD ({bps(f'net_bps_{s}')})" for s in others)
        text = (f"Fee schedule {line['schedule']} (its default): {head}, {bps('net_bps_' + line['schedule'])} net a "
                f"fill; beside it {oth}; {n('closed')} closed fills ({n('open')} open), {bps('gross_bps')} gross; "
                f"Binance twin {n('twin_closed')} closed, on both {n('both')}, cb_only {n('cb_only')}, "
                f"twin_only {n('twin_only')}.")
    else:
        from .hlp_h2 import read as h2_read, sentence as h2_sentence
        why = str(last.get("why") or "").strip()
        line["status"], line["why"] = str(last.get("status") or ""), why
        text = (f"HLP {head}, status {line['status'] or 'n/a'}"
                + (f", withdrawal reason: {why}" if why else ", no withdrawal reason") + ". "
                + h2_sentence(h2_read(root or ROOT)))
    line["text"] = text
    return rows, start, line


def round_info(book: str, root: Path | None = None) -> dict:
    """A round book's own numbers from its state: trades, missed decisions, the day of its loss stop, its comparison."""
    from .cb_rules import ALL
    st = _read_json((root or ROOT) / "paper" / book / "state.json") or {}
    against = (ALL.get(book.removeprefix(ROUND)) or (None, None, None))[2]
    return {"trades": len(st.get("trades") or []), "missed": int(st.get("missed") or 0), "stopped": st.get("stopped"),
            "equity": st.get("equity"), "held": sorted(st.get("pos") or {}), "against": against and ROUND + against}


def book_row(book: str, journal: list[dict], variant: str = "", root: Path | None = None) -> dict:
    """Everything the report says about one paper book, from its journal."""
    base = {"kind": "book", "name": book, "label": BOOKS.get(book, book), "variant": variant,
            "experimental": is_experiment(book)}
    if paused(book):
        base["paused"] = PAUSED_SINCE
    if book.startswith(ROUND):
        from ..ops.i18n import CATALOG
        base["label"] = CATALOG["en"].get(f"book_{book}", book)
        base["round"] = round_info(book, root)
    usd = None
    if book in USD_BOOKS:
        journal, usd_start, usd = usd_record(book, journal, root)
    journal, start, frozen = fresh_record(book, journal)
    if usd is not None:
        start = usd_start
        base["usd"] = {**usd, "start_usd": usd_start}
    if frozen is not None:
        base["frozen"] = frozen
    if not journal:
        status, text = book_verdict(0, 0, None, False, None, False, 0.0)
        if frozen is not None:
            status, text = "early", (f"Its record through {frozen['through']} is frozen and counts toward nothing "
                                     f"({frozen['why']}); a fresh record starts with the next run.")
        return {**base, "days": 0, "status": status, "sentence": text,
                "gate7": {"days": 0, "days_needed": GATE_DAYS, "trades": 0, "trades_needed": GATE_TRADES,
                          "trades_label": "rebalances", "progress": 0.0, "ready": False}}
    equity = [e for e in (_f(r, "equity") for r in journal) if e is not None]
    dates = [datetime.strptime(r["date"], "%Y-%m-%d") for r in journal if r.get("date")]
    if frozen is not None:
        # A fresh record's first row already holds a day of returns since the cut.
        dates = [datetime.strptime(frozen["through"], "%Y-%m-%d"), *dates]
    elapsed = float((dates[-1] - dates[0]).days) if len(dates) >= 2 else 0.0
    ret_pct = (equity[-1] / start - 1) * 100 if equity else 0.0
    turnover = sum(_f(r, "turnover") or 0.0 for r in journal)
    rebalances = sum(_rebalanced(r) for r in journal)
    if usd is not None and "closed" in usd:      # the stink bid books count their closed fills
        rebalances = usd["closed"]
    if book in MODELLED_ONLY:
        paper_cost = model_cost = turnover * MODELLED_ONLY[book] * 100
        cost_ratio = None
    else:
        paper_cost = sum(_f(r, "paper_cost_bps") or 0.0 for r in journal) / 100
        model_cost = sum(model_cost_bps(book, r) for r in journal) / 100
        cost_ratio = paper_cost / model_cost if model_cost > 0.01 else None
    funding = None
    if "funding_pct" in journal[0]:
        funding = sum(_f(r, "funding_pct") or 0.0 for r in journal)
    elif "funding_pnl" in journal[0]:
        funding = sum(_f(r, "funding_pnl") or 0.0 for r in journal) / START_EQUITY * 100
    dd_pct = max_drawdown(equity, start) * 100
    exp = expectation(book, elapsed, (usd or {}).get("schedule"))
    pos = position(ret_pct, exp)
    dd_deeper = bool(exp and exp.get("dd_p95_pct") is not None and dd_pct > exp["dd_p95_pct"] and dd_pct > 0.5)
    days = record_days(journal)
    ready = days >= GATE_DAYS and rebalances >= GATE_TRADES and "round" not in base
    status, text = book_verdict(days, elapsed, pos, dd_deeper, cost_ratio, ready, ret_pct)
    if frozen is not None:
        text = f"Fresh record since {frozen['through']} (the one before is frozen: {frozen['why']}). {text}"
    if "paused" in base:
        text = f"Paused since {PAUSED_SINCE} (the owner): no new entry, its record stays as it is. {text}"
    if usd is not None:
        text = f"{text} {usd['text']}"
    if "round" in base:
        r = base["round"]
        text += (f" Coinbase round: {equity[-1]:.2f} of {start:.0f} USDC, {r['trades']} trades, {r['missed']} decisions missed"
                 + (f", 30 % lost on {r['stopped']}, it buys nothing more" if r["stopped"] else "")
                 + "; judged with all 20 together after 365 days.")
    if book in FUNDING_BOOKS:
        base["funding_line"] = funding_line(book, journal, start)
        if base["funding_line"]["sentence"]:
            text = f"{text} {base['funding_line']['sentence']}"
    return {
        **base,
        "since": journal[0].get("date"),
        "last": journal[-1].get("date"),
        "days": days,
        "elapsed_days": elapsed,
        "return_pct": ret_pct,
        "max_dd_pct": dd_pct,
        "turnover": turnover,
        "costs": {"paper_pct": paper_cost, "model_pct": model_cost, "ratio": cost_ratio,
                  "modelled_only": book in MODELLED_ONLY},
        "funding_pct": funding,
        "expected": exp,
        "position": pos,
        "gate7": {"days": days, "days_needed": GATE_DAYS, "trades": rebalances,
                  "trades_needed": GATE_TRADES,
                  "trades_label": "closed fills" if usd is not None and "closed" in usd else "rebalances",
                  "progress": min(days / GATE_DAYS, rebalances / GATE_TRADES, 1.0), "ready": ready},
        "status": status,
        "sentence": text,
    }


def held_days(events: list[dict]) -> int:
    """The UTC days on which at least one of the closed events was held: a book of events' days of record."""
    return len({d for e in events for d in range(int(e["entry_ms"]) // DAY_MS, int(e["exit_ms"]) // DAY_MS + 1)})


def event_row(book: str, root: Path | None = None) -> dict | None:
    """A book of events from its state.json (None before its first run). Until an event has closed it has no return, no
    drawdown and no turnover: none of them is 0 %, there is none."""
    from . import upbit_fade as uf
    d = (root or ROOT) / "paper" / book
    if not (d / "state.json").exists():
        return None
    base = {"kind": "book", "name": book, "label": EVENT_BOOKS[book], "variant": "", "experimental": False}
    gate = {"days": 0, "days_needed": GATE_DAYS, "trades": 0, "trades_needed": uf.EVENTS, "trades_label": "events",
            "progress": 0.0, "ready": False}                     # never ready by days: the registration's one judgement
    st = _read_json(d / "state.json")
    if not isinstance(st, dict) or not isinstance(st.get("events"), dict):
        return {**base, "days": 0, "status": "watch", "gate7": gate, "events": None,
                "sentence": "Its record (state.json) cannot be read: no number."}
    c, done = uf.counts(st), uf.closed(st)
    ev = {k: c[k] for k in ("seen", "entered", "skipped", "missed", "out", "open")} | {
        "closed": len(done), "judged_at": uf.EVENTS, "ended": st.get("ended")}
    gate |= {"trades": c["entered"], "progress": min(c["entered"] / uf.EVENTS, 1.0)}
    head = ("No event yet" if not c["entered"] else f"No closed event yet, {c['open']} open" if not done else
            f"{len(done)} closed events, {c['open']} open")
    text = (f"{head}: {c['seen']} new markets seen, {c['entered']} entered, {c['skipped']} skipped, {c['missed']} missed, "
            f"{c['out']} ruled out. ")
    row = {**base, "days": 0, "status": "early", "gate7": gate, "events": ev}
    if c["entered"]:
        row["since"] = _day(min(e["entry_ms"] for e in uf.entered(st)) * 1000)
    if done:
        curve = np.array([_f(r, "equity_usd") for r in uf.journal(st)])
        ev["net_bps"] = float(np.mean([e["net"] for e in done]) * 1e4)
        first, last = (_day(f(e[k] for e in done) * 1000) for f, k in ((min, "entry_ms"), (max, "exit_ms")))
        row |= {"last": last, "days": held_days(done), "return_pct": float(curve[-1] / uf.CASH - 1) * 100,
                "elapsed_days": float((datetime.fromisoformat(last) - datetime.fromisoformat(first)).days),
                "max_dd_pct": max_drawdown(list(curve), uf.CASH) * 100}
        gate["days"] = row["days"]
        text += f"{ev['net_bps']:+.1f} bps net an event, {curve[-1]:.2f} of {uf.CASH:.0f} USD. "
    row["sentence"] = text + (f"Ended, {st['ended']}." if st.get("ended") else
                              f"Judged once, at the {uf.EVENTS}th entered event.")
    return row


# ---------------------------------------------------------------- funding drag of the perps books

def journal_funding(journal: list[dict], start: float = START_EQUITY) -> list[tuple[datetime, float]] | None:
    """(date, funding paid as a share of the equity before the row, positive when paid) per journal row; None when
    the journal books no funding apart (perps_neutral's sits inside its legs' returns). funding_pct is booked on the
    equity before the row, funding_pnl (picks_ls) in USD and divided by the equity before it."""
    if not journal:
        return None
    out, prev = [], start
    for r in journal:
        if not r.get("date"):
            continue
        d = datetime.strptime(r["date"], "%Y-%m-%d")
        if "funding_pct" in r:
            out.append((d, -(_f(r, "funding_pct") or 0.0) / 100))
        elif "funding_pnl" in r:
            out.append((d, -(_f(r, "funding_pnl") or 0.0) / prev if prev > 0 else 0.0))
            prev = _f(r, "equity") or prev
        else:
            return None
    return out


def funding_window(rows: list[tuple[datetime, float]], days: int | None) -> dict | None:
    """Funding paid over the last `days` calendar days of the record (None: since its start), in % of equity and
    annualised over the days it covers (a younger record covers fewer than `days`)."""
    if not rows:
        return None
    first, last = rows[0][0], rows[-1][0]
    span = float((last - first).days)
    if days is not None:
        span = min(span, float(days))
    paid = sum(x for d, x in rows if days is None or (last - d).days < days)
    return {"days": span, "paid_pct": paid * 100,
            "ann_pct": paid / span * FUNDING_YEAR * 100 if span > 0 else None}


def backtest_funding(book: str) -> dict | None:
    """The backtest's daily funding paid (share of equity, positive when paid) that --export-funding replayed from
    the band's own inputs, reduced to its rate a year and the 95th percentile of its 7-day windows; None without."""
    try:
        s = json.loads((funding_dir() / f"{book}.json").read_text(encoding="utf-8"))
        x = np.asarray(s["funding"], dtype=float)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    x = x[np.isfinite(x)]
    w = FUNDING_WINDOWS[0]
    if len(x) < 30:
        return None
    sums = np.convolve(x, np.ones(w), mode="valid")
    return {"ann_pct": float(x.mean() * FUNDING_YEAR * 100),
            "d7_p95_ann_pct": float(np.quantile(sums, FUNDING_FLAG_Q) / w * FUNDING_YEAR * 100),
            "days": int(len(x)), "first": s.get("first"), "last": s.get("last"), "source": s.get("source")}


def _paid(v: float) -> str:
    return f"paid {v:.1f}" if v >= 0 else f"received {-v:.1f}"


def funding_line(book: str, journal: list[dict], start: float = START_EQUITY) -> dict:
    """The funding a perps book paid over 7 and 30 days and since its start, annualised, against its backtest's rate
    and flagged when the 7-day rate lies beyond the backtest's 95th percentile of 7-day windows (measurement only:
    neither the status nor evidence.json move with it)."""
    ref = backtest_funding(book)
    rows = journal_funding(journal, start)
    out: dict = {"booked": rows is not None, "backtest": ref, "beyond_p95": None}
    if rows is None:
        out["sentence"] = "Its journal books no funding apart."
        return out
    w7, w30 = (funding_window(rows, n) for n in FUNDING_WINDOWS)
    out.update({"d7": w7, "d30": w30, "since_start": funding_window(rows, None)})
    if w7 is None or w7["ann_pct"] is None:
        out["sentence"] = ""
        return out
    text = f"Funding {_paid(w7['ann_pct'])} % a year over the last {_days(w7['days'])}"
    if ref is not None:
        if w7["days"] >= FUNDING_WINDOWS[0]:
            out["beyond_p95"] = w7["ann_pct"] > ref["d7_p95_ann_pct"]
        text += f" (backtest {_paid(ref['ann_pct'])} % a year)"
    text += "."
    if out["beyond_p95"]:
        text += (f" A 7-day drag beyond 19 in 20 of the backtest's 7-day windows (their 95th percentile "
                 f"{_paid(ref['d7_p95_ann_pct'])} % a year), worth watching.")
    out["sentence"] = text
    return out


def paper_books(root: Path | None = None) -> list[dict]:
    root = root or ROOT
    names = list(BOOKS)
    d = root / "paper"
    if d.exists():
        names += sorted(p.name for p in d.iterdir() if p.is_dir() and p.name not in BOOKS)
    out = []
    for b in names:
        if b in EVENT_BOOKS:
            row = event_row(b, root)
            out += [row] if row else []
            continue
        j = read_journal(b, root)
        if not j and b not in BOOKS:
            continue
        variant = ""
        try:
            variant = json.loads((d / b / "state.json").read_text(encoding="utf-8")).get("variant", "")
        except (OSError, ValueError):
            pass
        out.append(book_row(b, j, variant, root))
    return out


# ---------------------------------------------------------------- autopilots

def fetch_state(url: str, timeout: float = 10) -> tuple[dict | None, str | None]:
    if url.strip().lower() == "off":
        return None, "switched off (PYTHIA_AUTOPILOT_STATE_URL=off)"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.load(r), None
    except Exception as e:  # noqa: BLE001 - the engine being down is a finding, not a crash
        return None, f"{type(e).__name__}: {e}"


def btc_price_at(ms: int) -> float | None:
    """BTCUSDT on Binance at a moment: the open of that minute, else the last trade."""
    try:
        url = f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1m&startTime={int(ms)}&limit=1"
        with urllib.request.urlopen(url, timeout=15) as r:
            k = json.load(r)
        if k:
            return float(k[0][1])
        with urllib.request.urlopen("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=15) as r:
            return float(json.load(r)["price"])
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- BTC above its 200-day average

GATE_SMA = 200
GATE_KEEP_DAYS = 400


def btc_daily_closes(limit: int = 700, timeout: float = 15) -> list[tuple[int, float]]:
    """BTCUSDT's closed UTC days on Binance as (day start ms, close); [] when it does not answer."""
    try:
        url = f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1d&limit={int(limit)}"
        with urllib.request.urlopen(url, timeout=timeout) as r:
            k = json.load(r)
        now = int(time.time() * 1000)
        return [(int(x[0]), float(x[4])) for x in k if int(x[6]) < now]
    except Exception:  # noqa: BLE001
        return []


def gate_calendar(closes: list[tuple[int, float]], now_ms: int, sma: int = GATE_SMA,
                  keep: int = GATE_KEEP_DAYS) -> dict | None:
    """BTC's 200-day gate per UTC day, the second benchmark of every crypto autopilot
    (results/gated_btc.md, G at k = 1): a day is on when the close before it is above
    the average of the `sma` closes up to and including that close (fam_common's rule),
    and BTC is held over that day. One row per day up to today, today's close unknown.
    None with fewer than sma closes or a gap in the days."""
    xs = sorted((int(d), float(c)) for d, c in closes if c and c > 0)
    if len(xs) < sma:
        return None
    if any(b[0] - a[0] != DAY_MS for a, b in zip(xs, xs[1:])):
        return None
    today = now_ms // DAY_MS * DAY_MS
    days = []
    for i in range(sma, len(xs) + 1):
        prev_day, prev_close = xs[i - 1]
        day = prev_day + DAY_MS
        if day > today:
            break
        avg = sum(c for _, c in xs[i - sma:i]) / sma
        days.append({"day_ms": day, "on": prev_close > avg, "close": xs[i][1] if i < len(xs) else None})
    return {"sma_days": sma, "days": days[-keep:]} if days else None


def gated_return_pct(gate: dict | None, start_ms: int, p0: float | None, end_ms: int, p1: float | None) -> float | None:
    """Gated BTC's return in % from start_ms (BTC at p0) to end_ms (BTC at p1): BTC's move over
    the days the gate is on, nothing over the others; None when a day is not in the calendar.
    The engine computes the same (lab::BtcGate::return_pct)."""
    if not gate or not p0 or not p1 or p0 <= 0 or p1 <= 0:
        return None
    if end_ms <= start_ms:
        return 0.0
    by = {int(g["day_ms"]): g for g in gate.get("days") or []}
    growth = 1.0
    d = start_ms // DAY_MS * DAY_MS
    while d < end_ms:
        g = by.get(d)
        if g is None:
            return None
        if g.get("on"):
            lo, hi = max(start_ms, d), min(end_ms, d + DAY_MS)
            prev = by.get(d - DAY_MS)
            px0 = p0 if lo == start_ms else (prev or {}).get("close")
            px1 = p1 if hi == end_ms else g.get("close")
            if not px0 or not px1:
                return None
            growth *= px1 / px0
        d += DAY_MS
    return (growth - 1) * 100


def _median(xs: list[float]) -> float | None:
    return float(np.median(xs)) if xs else None


def slippage_by_route(orders: list[dict], strategies: set[str], start_ms: int, end_ms: int) -> list[dict]:
    """Realised against modelled slippage of one autopilot's fills, per route."""
    by: dict[str, tuple[list[float], list[float]]] = {}
    for o in orders:
        if o.get("strategyId") not in strategies or o.get("status") != "filled":
            continue
        ts = o.get("ts") or 0
        if not (start_ms <= ts <= end_ms):
            continue
        r, m = o.get("realisedSlippageBps"), o.get("modelledSlippageBps")
        if r is None or m is None:
            continue
        lst = by.setdefault(o.get("route") or o.get("mode") or "paper", ([], []))
        lst[0].append(float(r))
        lst[1].append(float(m))
    rank = {"live": 0, "demo": 1, "paper": 2}
    rows = []
    for route, (re_, mo) in sorted(by.items(), key=lambda kv: rank.get(kv[0], 9)):
        mr, mm = _median(re_), _median(mo)
        rows.append({"route": route, "fills": len(re_), "median_realised_bps": mr, "median_modelled_bps": mm,
                     "ratio": mr / mm if mm and mm > 1e-9 else None})
    return rows


def autopilot_row(ap: dict, orders: list[dict], now_ms: int, price_at=btc_price_at, gate: dict | None = None) -> dict:
    cfg = ap.get("config", {})
    start_ms = int(ap["startedMs"]) if ap.get("startedMs") is not None else now_ms
    end_ms = int(ap["stoppedMs"]) if ap.get("stoppedMs") is not None else now_ms
    elapsed = max(end_ms - start_ms, 0) / DAY_MS
    start = float(ap.get("startCapital") or cfg.get("capitalUsd") or 0) or 1.0
    equity = float(ap.get("equity") or start)
    fees = float(ap.get("fees") or 0.0)
    pnl = float(ap.get("pnl") if ap.get("pnl") is not None else equity - start)
    # Its dollars were made on the amount it worked with, weighted by time
    # (the engine's avgCapital): after a cut, P&L over the new amount is not a
    # return (ap_29742: -9.95 % of $20,000, -1.98 % of the $99,424 it traded).
    base = float(ap.get("avgCapital") or 0.0) or start
    ret_pct = pnl / base * 100
    gross = pnl + fees
    fees_share = fees_share_of_gross(fees, gross)
    trades = int(ap.get("trades") or 0)
    # Orders, one per order: the engine's closed-trade count used to tick on
    # every fill, so a maker order worked through child orders and partial
    # fills counted several times. An engine from before `orders` existed
    # reports only closed trades.
    orders_n = ap.get("orders")
    per_day = int(orders_n) if orders_n is not None else trades
    floor = ap.get("floorEquity")
    floor_close = bool(floor is not None and start > floor and (equity - floor) / (start - floor) < 0.5)

    b0, b1 = price_at(start_ms), price_at(end_ms)
    btc_pct = (b1 / b0 - 1) * 100 if b0 and b1 else None
    gated_pct = gated_return_pct(gate, start_ms, b0, end_ms, b1)

    sleeves = ap.get("bySleeve") or []
    strategies = {s.get("strategyId") for s in sleeves} | {s.get("strategyId") for s in cfg.get("sleeves", [])}
    strategies.discard(None)
    # A single lab book in the sleeves: its backtest is the yardstick.
    lab = [s for s in sleeves if str(s.get("strategyId", "")).startswith("lab:") and (s.get("weight") or 0) >= 0.99]
    lab_book = lab[0]["strategyId"][4:] if len(lab) == 1 else None
    exp = expectation(lab_book, round(elapsed)) if lab_book and elapsed >= 1 else None
    pos = position(ret_pct, exp)
    state = ap.get("state", "running")
    status, text = autopilot_verdict(state, ap.get("stopReason"), elapsed, ret_pct, btc_pct, pos, floor_close,
                                     fees, gross)
    if abs(base - start) > 0.005 * start:
        text += (f" Measured on the ${base:,.0f} it worked with on average; its amount is ${start:,.0f} now.")
    if ap.get("curveNote"):
        text += f" {ap['curveNote']}"
    days = int(elapsed)
    return {
        "kind": "autopilot",
        "name": cfg.get("id", "?"),
        "label": cfg.get("name", "Autopilot"),
        "variant": ", ".join(s.get("name", s.get("strategyId", "?")) for s in sleeves),
        "mode": cfg.get("mode"),
        "venue": cfg.get("venue"),
        "state": state,
        "since": datetime.fromtimestamp(start_ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "started_ms": start_ms,
        "days": days,
        "elapsed_days": elapsed,
        "start_equity": start,
        "equity": equity,
        "floor_equity": floor,
        "return_pct": ret_pct,
        "max_dd_pct": float(ap.get("drawdownPct") or 0.0),
        "btc_return_pct": btc_pct,
        "btc_gated_return_pct": gated_pct,
        "fees": fees,
        "fees_share_of_gross": fees_share,
        "fees_pct_of_capital": fees / base * 100,
        "gross_pct": gross / base * 100,
        "avg_capital": base,
        "trades": trades,
        "orders": int(orders_n) if orders_n is not None else None,
        # Orders per day, only once there is a day to divide by; three hours times eight says little.
        "trades_per_day": per_day / elapsed if elapsed >= 1 else None,
        "slippage": slippage_by_route(orders, strategies, start_ms, end_ms),
        "lab_book": lab_book,
        "expected": exp,
        "position": pos,
        "gate7": {"days": days, "days_needed": GATE_DAYS, "trades": trades, "trades_needed": GATE_TRADES,
                  "trades_label": "closed trades",
                  "progress": min(days / GATE_DAYS, trades / GATE_TRADES, 1.0),
                  "ready": days >= GATE_DAYS and trades >= GATE_TRADES},
        "status": status,
        "sentence": text,
    }


def autopilots(url: str, now_ms: int, price_at=btc_price_at, gate: dict | None = None) -> tuple[list[dict], dict]:
    state, err = fetch_state(url)
    engine = {"url": url, "reachable": state is not None, "error": err, "slippage": []}
    if state is None:
        return [], engine
    engine["slippage"] = [{"venue": s.get("venue"), "route": s.get("route"), "fills": s.get("fills"),
                           "median_realised_bps": s.get("medianRealisedBps"),
                           "median_modelled_bps": s.get("medianModelledBps"), "ratio": s.get("ratio"),
                           "enough": s.get("enough")} for s in state.get("slippage") or []]
    orders = state.get("orders") or []
    engine["orders_kept"] = len(orders)
    aps = sorted(state.get("autopilots") or [], key=lambda a: (a.get("state") != "running", -(a.get("startedMs") or 0)))
    return [autopilot_row(a, orders, now_ms, price_at, gate) for a in aps], engine


# ---------------------------------------------------------------- report

def summary(books: list[dict], aps: list[dict], engine: dict) -> str:
    def count(rows: list[dict]) -> str:
        names = {"on_track": "on track", "ahead": "above range", "watch": "worth watching", "early": "too early",
                 "unknown": "no range", "stopped": "stopped", "none": "not started"}
        c: dict[str, int] = {}
        for r in rows:
            c[r["status"]] = c.get(r["status"], 0) + 1
        return ", ".join(f"{n} {names.get(s, s)}" for s, n in sorted(c.items(), key=lambda kv: -kv[1]))

    running = [a for a in aps if a["status"] != "stopped"]
    ap_text = (f"{len(running)} autopilot{'' if len(running) == 1 else 's'} running ({count(running)})"
               if running else "no autopilot running") \
        if engine["reachable"] else "autopilot engine not reachable"
    return f"{len(books)} paper books: {count(books)}. {ap_text[0].upper()}{ap_text[1:]}."


def _pct(v, digits: int = 2) -> str:
    return "n/a" if v is None else f"{v:+.{digits}f} %"


def funding_section(books: list[dict]) -> list[str]:
    """The funding drag table of the perps books: paid over 7 and 30 days and since the start, against the backtest."""
    rows = []

    def cell(w: dict | None) -> str:
        if not w:
            return "n/a"
        ann = f"{w['ann_pct']:+.1f} % a year" if w.get("ann_pct") is not None else "n/a a year"
        return f"{w['paid_pct']:+.3f} % ({ann})"
    for b in books:
        f = b.get("funding_line")
        if f is None:
            continue
        ref = f.get("backtest") or {}
        rows.append({"book": b["name"], "since": b.get("since", ""),
                     "paid_7d": cell(f.get("d7")) if f["booked"] else "not booked apart",
                     "paid_30d": cell(f.get("d30")) if f["booked"] else "n/a",
                     "paid_since_start": cell(f.get("since_start")) if f["booked"] else "n/a",
                     "backtest": f"{ref['ann_pct']:+.1f} % a year" if ref else "n/a",
                     "backtest_7d_p95": f"{ref['d7_p95_ann_pct']:+.1f} % a year" if ref else "n/a",
                     "flag": {True: "beyond p95", False: "inside p95", None: "n/a"}[f.get("beyond_p95")]})
    if not rows:
        return []
    return ["## Funding drag (perps books)\n",
            "Funding paid in % of equity (negative: received) over the last 7 and 30 calendar days and since the start, "
            "annualised over the days covered; the backtest's rate a year and the 95th percentile of its 7-day windows "
            "come from its daily funding as `--export-funding` replayed it on the band's own inputs (n/a until then). "
            "Flagged when the 7-day rate lies beyond that percentile. Measurement only: no status moves with it.\n",
            report.table(rows, ["book", "since", "paid_7d", "paid_30d", "paid_since_start", "backtest",
                                "backtest_7d_p95", "flag"])]


def markdown(data: dict) -> str:
    books, aps, engine = data["books"], data["autopilots"], data["engine"]
    lines = [f"# Forward tests: paper books and autopilots against their backtests\n",
             f"{data['generated']}. {data['verdict']}\n",
             "Band: where the backtest's own out-of-sample days put the cumulative return over the same number of "
             f"days (5 % to 95 %, block bootstrap). Gate 7: {GATE_DAYS} days and {GATE_TRADES} rebalances or closed "
             "trades.\n", "## Paper books\n"]
    for b in books:
        lines.append(f"- **{b['label']}** (`{b['name']}`): {b['sentence']}")
    rows = []
    for b in books:
        e = b.get("expected") or {}
        c = b.get("costs") or {}
        rows.append({"book": b["name"], "since": b.get("since", ""), "days": b["days"],
                     "return": _pct(b.get("return_pct")),
                     "max_dd": "n/a" if "events" in b and b.get("max_dd_pct") is None else
                     _pct(-(b.get("max_dd_pct") or 0)),
                     "band": f"{e['low_pct']:+.2f} to {e['high_pct']:+.2f} %" if e else "n/a",
                     "band_from": e.get("method", "none") if e else "none",
                     "turnover": "n/a" if "events" in b else b.get("turnover", 0.0),
                     "costs_paper_vs_model": (f"{c['paper_pct']:.3f} / {c['model_pct']:.3f} %" if c else "n/a"),
                     "gate7": f"{b['gate7']['trades']}/{b['gate7']['trades_needed']} events" if "events" in b else
                              f"{b['gate7']['days']}/{GATE_DAYS} d, {b['gate7']['trades']}/{GATE_TRADES} "
                                  f"{'fills' if b['gate7'].get('trades_label') == 'closed fills' else 'reb'}",
                     "status": b["status"]})
    lines.append("\n" + report.table(rows, ["book", "since", "days", "return", "max_dd", "band", "band_from",
                                            "turnover", "costs_paper_vs_model", "gate7", "status"]))
    lines += funding_section(books)
    lines.append("## Autopilots\n")
    if not engine["reachable"]:
        lines.append(f"The autopilot engine at {engine['url']} did not answer ({engine['error']}).\n")
    elif not aps:
        lines.append("The autopilot engine has no autopilots.\n")
    for a in aps:
        lines.append(f"- **{a['label']}** (`{a['name']}`, {a['mode']}, {a['state']}): {a['sentence']}")
    if aps:
        rows = []
        for a in aps:
            slip = "; ".join(f"{s['route']} {s['fills']} fills, {s['median_realised_bps']:.1f} vs "
                             f"{s['median_modelled_bps']:.1f} bps" for s in a["slippage"]) or "no fills kept"
            rows.append({"autopilot": a["name"], "since": a["since"], "days": f"{a['elapsed_days']:.1f}",
                         "equity": f"{a['equity']:,.2f} of {a['start_equity']:,.0f}",
                         "floor": f"{a['floor_equity']:,.0f}" if a["floor_equity"] is not None else "none",
                         "return": _pct(a["return_pct"]), "btc": _pct(a["btc_return_pct"]),
                         "btc_gated": _pct(a.get("btc_gated_return_pct")),
                         "fees": f"{a['fees_pct_of_capital']:.2f} % of capital"
                                 + (f", {a['fees_share_of_gross'] * 100:.0f} % of gross"
                                    if a["fees_share_of_gross"] is not None else f", gross {a['gross_pct']:+.2f} %"),
                         "trades_per_day": f"{a['trades_per_day']:.1f}" if a["trades_per_day"] is not None else "n/a",
                         "slippage_realised_vs_model": slip, "status": a["status"]})
        lines.append("\n" + report.table(rows, ["autopilot", "since", "days", "equity", "floor", "return", "btc",
                                                "btc_gated", "fees", "trades_per_day", "slippage_realised_vs_model",
                                                "status"]))
        lines.append("`btc_gated`: BTC held only while its close is above its 200-day average (results/gated_btc.md), "
                     "over the same period, no costs; n/a while the day calendar does not cover it.\n")
    if engine.get("slippage"):
        lines.append("Engine-wide fills, realised against modelled slippage:\n")
        lines.append(report.table([{**s, "ratio": s["ratio"] if s["ratio"] is not None else "n/a"}
                                   for s in engine["slippage"]],
                                  ["venue", "route", "fills", "median_realised_bps", "median_modelled_bps", "ratio",
                                   "enough"]))
    if engine.get("orders_kept"):
        lines.append(f"Per-autopilot slippage comes from the last {engine['orders_kept']} orders the engine keeps.\n")
    if data.get("power"):
        from .power import section
        lines += section(data["power"])
    return "\n".join(lines) + "\n"


def build(now_ms: int | None = None, url: str | None = None, price_at=btc_price_at, root: Path | None = None,
          closes_fetch=None) -> dict:
    """The report. closes_fetch gives BTC's daily closes for the 200-day gate; by default
    Binance's, when the prices come from Binance too (a test that hands in prices hands in
    closes or goes without)."""
    now_ms = now_ms or int(time.time() * 1000)
    url = url or os.environ.get("PYTHIA_AUTOPILOT_STATE_URL", DEFAULT_STATE_URL)
    if closes_fetch is None and price_at is btc_price_at:
        closes_fetch = btc_daily_closes
    gate = gate_calendar(closes_fetch(), now_ms) if closes_fetch else None
    books = paper_books(root)
    aps, engine = autopilots(url, now_ms, price_at, gate)
    data = {"generated": datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "generated_ms": now_ms, "gate7": {"days": GATE_DAYS, "trades": GATE_TRADES},
            "min_judge_days": MIN_JUDGE_DAYS, "band": list(BAND),
            "books": books, "autopilots": aps, "engine": engine, "btc_gate": gate}
    data["verdict"] = summary(books, aps, engine)
    data.update(feed(books, aps, data["verdict"], now_ms))
    return _finite(data)


def feed(books: list[dict], aps: list[dict], verdict: str, now_ms: int) -> dict:
    """The common feed header (docs/LAB-FEEDS.md): watch when any book or
    autopilot is worth watching, one item per row, a book below its band first."""
    rows = [b for b in books if "round" not in b] + aps      # 20 books at once: one is always below its band
    items = [{"label": r.get("label") or r.get("name"),
              "value": None if r.get("return_pct") is None else f"{r['return_pct']:+.2f} %",
              "status": "watch" if r.get("status") == "watch" else "ok",
              "detail": r.get("sentence"),
              "importance": 70 if r.get("position") == "below" else 40 if r.get("status") == "watch" else 10}
             for r in rows if r.get("label") or r.get("name")]
    items.sort(key=lambda it: -it["importance"])
    status = "watch" if any(r.get("status") == "watch" for r in rows) else "ok"
    return report.feed_header("Forward tests", status, verdict, items, now_ms)


def _finite(v):
    """NaN and infinity become null: the engine parses this file as strict JSON."""
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, dict):
        return {k: _finite(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_finite(x) for x in v]
    return v


# ---------------------------------------------------------------- export

def _save_series(book: str, returns: np.ndarray, source: str, period_days: float = 1.0, first: str = "",
                 last: str = "", panel: dict | None = None) -> None:
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    eq = np.cumprod(1 + r)
    dd = float((1 - eq / np.maximum.accumulate(eq)).max()) * 100 if len(r) else None
    d = backtest_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{book}.json").write_text(json.dumps({
        "book": book, "source": source, "period_days": period_days, "first": first, "last": last,
        "max_dd_pct": dd, "exported": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **({"panel": panel} if panel else {}), "returns": [round(float(x), 8) for x in r]}), encoding="utf-8")
    print(f"{book}: {len(r)} periods from {source} ({first} to {last}), worst dip {dd:.1f} %")


def _day(us: int) -> str:
    return datetime.fromtimestamp(int(us) / 1e6, timezone.utc).strftime("%Y-%m-%d")


def export_backtests(source: Path) -> None:
    """Out-of-sample daily net returns (15 bps per unit of turnover, as the
    backtests report them) of every book this machine can rebuild."""
    from .. import data as labdata

    # Momentum books: the backtest itself, as lab.paper.review runs it.
    old = labdata.ROOT
    labdata.ROOT = source
    try:
        from ..experiments.momentum2 import run
        from ..experiments.tsmom import SPLIT, daily_matrix, rolling_mean, target_weights
        from .tsmom import BOOKS as TS_BOOKS
        days, close, rv, names = daily_matrix()
        if len(days):
            sigma = np.sqrt(rolling_mean(rv, 30, 20))
            history = np.cumsum(np.isfinite(close), axis=0)
            btc = close[:, names.index("BTC")]
            ma200 = rolling_mean(btc[:, None], 200, 200)[:, 0]
            risk_on = np.nan_to_num(btc > ma200, nan=0.0).astype(bool)
            oos = days >= SPLIT
            for book, cfg in TS_BOOKS.items():
                fn = (lambda t, cfg=cfg: target_weights(close, sigma, history, t, cfg["lookbacks"], cfg["target"])
                      * (risk_on[t] if cfg["regime"] else 1.0))
                _, _, net, _ = run(close, fn, 1, 200)
                _save_series(book, net[oos], "momentum backtest", 1, _day(days[oos][0]), _day(days[oos][-1]))
        else:
            print("momentum books: no history files under", source, file=sys.stderr)
    except Exception as e:  # noqa: BLE001 - one missing input must not stop the others
        print("momentum books skipped:", type(e).__name__, e, file=sys.stderr)
    finally:
        labdata.ROOT = old

    # Sweep candidates: the sweep's own run caches.
    try:
        runs = next(p for p in (Path(os.environ["PYTHIA_AGENT_OUT"]) / "runs" if "PYTHIA_AGENT_OUT" in os.environ else None,
                                source / "agent-strategies" / "runs", source / "lab-cache" / "runs")
                    if p is not None and p.exists())
        summ = _read_json(runs.parent / "reports" / "families_summary.json") or {}
        for book, (fam, variant) in {"tsmom_top20": ("volmom", "tsmom 28d · top 20 · regime · none"),
                                     "breakout_top10": ("breakout", "Donchian 20/10 · top 10 liquid")}.items():
            meta = json.loads((runs / f"{fam}.json").read_text(encoding="utf-8"))
            i = next(k for k, m in enumerate(meta) if m["name"] == variant)
            z = np.load(runs / f"{fam}.npz")
            net = z["gross"][i] - z["turnover"][i] * 0.0015
            n_oos = next((p["oos_days"] for p in summ.get("picks", []) if p["variant"] == variant), 1010)
            # The sweep's out-of-sample window starts 2024-01-01 and runs to the panel's end.
            first = datetime(2024, 1, 1, tzinfo=timezone.utc)
            last = datetime.fromtimestamp(first.timestamp() + (n_oos - 1) * 86400, timezone.utc)
            _save_series(book, net[-n_oos:], "strategy-family sweep", 1, f"{first:%Y-%m-%d}", f"{last:%Y-%m-%d}")
    except (StopIteration, OSError, KeyError, ValueError) as e:
        print("sweep candidates skipped:", type(e).__name__, e, file=sys.stderr)

    # The tranche book: re-simulated on the sweep's cached panel (its own run is not cached).
    try:
        from ..experiments import fam_common as fc
        from ..experiments import tsmom_tranches as tranches
        cache = fc.OUT / "cache" / "daily_panel.parquet"
        if not cache.exists():
            raise OSError(f"no cached sweep panel at {cache}")
        P = fc.load_panel()
        g, tv, _, _, _, _ = tranches.simulate(P, tranches.targets(P))
        _, oos = fc.masks(P)
        net = (g - 0.0015 * np.r_[0.0, tv[:-1]])[oos]
        _save_series("tsmom_tranches", net, "tsmom_tranches backtest", 1, _day(P.days[oos][0]), _day(P.days[oos][-1]))
    except (OSError, KeyError, ValueError) as e:
        print("tsmom_tranches skipped:", type(e).__name__, e, file=sys.stderr)

    # M4: the xs_daily pick cache (holdout from 2024).
    try:
        import polars as pl

        caches = [Path(os.environ["PYTHIA_CACHE"])] if "PYTHIA_CACHE" in os.environ else []
        caches += [source / "agent-models" / "reports" / "_cache", source / "reports" / "_cache", source / "lab-cache"]
        reps = [c.parent / "xs_daily" / "latest.json" for c in caches] + [source / "reports" / "xs_daily" / "latest.json"]
        rep = _read_json(*reps)
        slow = rep["slow_pick"]["variant"] if isinstance(rep.get("slow_pick"), dict) else next(
            p["variant"] for p in rep["picks"] if p["family"].startswith("slower"))
        fam = next(p["family"] for p in rep["picks"] if p["variant"] == slow)
        slug = fam.split(" (")[0].replace("/", "_").replace(", ", "_").replace(" ", "_")
        f = next(c / f"xs_daily_pick_{slug}.parquet" for c in caches if (c / f"xs_daily_pick_{slug}.parquet").exists())
        holdout = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp() * 1e6)
        df = pl.read_parquet(f).filter(pl.col("day") >= holdout).sort("day")
        net = (df["gross"] + df["funding"].fill_null(0.0) - df["turnover"] * 0.0015).to_numpy()
        _save_series("m4_ls", net, f"xs_daily holdout ({slow})", 1, _day(df["day"][0]), _day(df["day"][-1]))
    except (StopIteration, OSError, KeyError, ValueError, TypeError, ImportError, AttributeError) as e:
        print("m4_ls skipped:", type(e).__name__, e, file=sys.stderr)

    export_m4l(source)


def export_m4l(source: Path) -> None:
    """M4L: M4H's judged cell for m4_hl_small and reg7n on Kraken Futures' coins for m4_perps, lab.experiments.m4h's
    export in the lab cache (out of sample 2024-01 to 2026-06), rebuilt there on the frozen panel cut when missing
    (heavy: the reg7n refit). Alone: --export-backtests --m4l-only (the other books' files stay as they are)."""
    from .. import data as labdata

    old = labdata.ROOT
    labdata.ROOT = source
    try:
        from ..experiments import m4h
        cache = Path(os.environ["PYTHIA_CACHE"]) if "PYTHIA_CACHE" in os.environ else source / "lab-cache"
        for book, df in m4h.series(cache).items():
            _save_series(book, df["ret"].to_numpy(), m4h.SERIES[book]["source"], 1, _day(df["day"][0]),
                         _day(df["day"][-1]), m4h.series_stamp(cache))
    except Exception as e:  # noqa: BLE001 - one missing input must not stop the others
        print("m4_hl_small and m4_perps skipped:", type(e).__name__, e, file=sys.stderr)
    finally:
        labdata.ROOT = old


FUNDING_TOL = 1e-9          # the replay's net returns against the band's, a day


def save_funding(book: str, paid: np.ndarray, net: np.ndarray, band: np.ndarray | None, source: str, first: str,
                 last: str) -> bool:
    """<backtest>/funding/<book>.json when the replay's net returns equal the band's (FUNDING_TOL a day), else
    nothing: a funding series of another book than the band's is no yardstick."""
    net = np.asarray(net, dtype=float)
    ok = band is not None and len(band) == len(net) and bool(np.nanmax(np.abs(net - np.asarray(band, float)),
                                                                        initial=0.0) <= FUNDING_TOL)
    if not ok:
        diff = (float(np.nanmax(np.abs(net - np.asarray(band, float)))) if band is not None and len(band) == len(net)
                else f"{len(net)} days against {None if band is None else len(band)}")
        print(f"{book}: the replay differs from its band ({diff}), nothing written", file=sys.stderr)
        return False
    paid = np.asarray(paid, dtype=float)
    d = funding_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{book}.json").write_text(json.dumps({
        "book": book, "source": source, "first": first, "last": last, "days": int(len(paid)),
        "check": {"max_diff": float(np.nanmax(np.abs(net - np.asarray(band, float)), initial=0.0)),
                  "tol": FUNDING_TOL},
        "exported": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "funding": [round(float(x), 10) if np.isfinite(x) else None for x in paid]}), encoding="utf-8")
    print(f"{book}: funding {np.nanmean(paid) * FUNDING_YEAR * 100:+.1f} % a year paid over {len(paid)} days "
          f"({first} to {last})")
    return True


def export_funding(source: Path) -> None:
    """The backtest's daily funding of the perps books (paid, a share of the day's starting equity), replayed on the
    band's own inputs and written only where the replay's net returns equal the band's (save_funding). Measurement
    only: no trial, nothing registered, no band changed. Heavy (M4L's frozen panel and reg7n's cached scores):
    m4_hl_small and m4_perps from m4h.simulate's funding on the frozen cut, funding_carry from xs.book's funding of
    FCS2's band case on the same cut, picks_ls_v2 as PLS2's band case less the same replay without funding (needs
    PLS2's frozen scores under <reports>/picks_ls_v2_step2). perps_neutral is not replayed: PNS2B's band needs the
    point in time panel's reg7n refit, and its journal books no funding apart anyway."""
    from .. import data as labdata

    old = labdata.ROOT
    labdata.ROOT = source
    try:
        from ..experiments import m4h
        cache = Path(os.environ["PYTHIA_CACHE"]) if "PYTHIA_CACHE" in os.environ else source / "lab-cache"
        try:
            from ..experiments import daytrade_dt1 as dt
            X = m4h.frozen_build(cache)
            days = X["days"]
            o0, o1 = m4h.window_rows(days, m4h.OOS_FROM, m4h.OOS_TO)
            listed = {"hyperliquid": X["listed"],
                      "kraken_futures": m4h.listed_matrix(days, X["perp"],
                                                          {s: (f, None) for s, f in dt.kf_listings().items()})}
            nan = np.full(X["R"].shape, np.nan)
            stored = m4h.series(cache, build_missing=False)
            for book, c in m4h.SERIES.items():
                X["F"], X["F2"] = (X["F_hl"] if c["venue"] == "hyperliquid" else nan), nan
                r = m4h.simulate(X, o0, o1, 10, 1, c["capital"], c["fee"], "base", listed[c["venue"]])
                band = stored[book]["ret"].to_numpy() if book in stored else None
                save_funding(book, r["fund"], r["ret"], band, c["source"], _day(days[o0]), _day(days[o1]))
            del X
        except Exception as e:  # noqa: BLE001 - one missing input must not stop the others
            print("m4_hl_small and m4_perps skipped:", type(e).__name__, e, file=sys.stderr)

        try:
            from ..experiments import funding_carry as fcy
            from ..experiments import funding_carry_step2 as fcs2
            from ..experiments import m4_step2 as s2
            from ..experiments import xs_daily as xs
            P, _ = m4h.frozen_panel(cache)
            F = s2.carry_matrices(P)
            del P
            days = F["days"]
            jm = fcs2.rows_of(days, fcs2.OOS_FROM, fcs2.OOS_TO)
            s = np.where(s2.coin_listed(days, F["syms"], s2.kraken_by_coin()), F["s_F7"], np.nan)
            g, cost, fu, _ = xs.book(F, s, 10, 3, fcy.N_LIQUID, True, C=np.full(F["R"].shape, fcs2.BAND_COST))
            band = stored_series("funding_carry")
            save_funding("funding_carry", -fu[jm], (g + fu - cost)[jm], None if band is None else band["returns"],
                         "FCS2's band case replayed (carry F7 10/10 on Kraken's coins, 10 bps, Binance's funding)",
                         _day(days[jm][0]), _day(days[jm][-1]))
            del F
        except Exception as e:  # noqa: BLE001
            print("funding_carry skipped:", type(e).__name__, e, file=sys.stderr)

        try:
            import polars as pl

            from ..experiments import picks_ls
            from ..experiments import picks_ls_v2_step2 as pls2
            scores, _ = pls2.frozen_scores(pls2.VERSIONS["v2"])
            perps = picks_ls.perp_panel(exact=True).filter(pl.col("day") <= pls2.dc.us(pls2.CUT))
            G = pls2.grid(perps)
            on = pls2.frame(scores, perps)
            del perps
            flat = np.full(G["C"].shape, pls2.BAND_COST)
            weeks = pls2.weeks(on)
            _, jm = pls2.window(G, on, pls2.OOS_FROM, pls2.OOS_TO)
            net = pls2.simulate(on, G, pls2.K, pls2.N, False, flat, "paper", weeks)["ret"]
            dry = pls2.simulate(on, {**G, "F": np.zeros_like(G["F"])}, pls2.K, pls2.N, False, flat, "paper",
                                weeks)["ret"]
            band = stored_series("picks_ls_v2")
            save_funding("picks_ls_v2", (dry - net)[jm], net[jm], None if band is None else band["returns"],
                         "PLS2's band case replayed, less the same replay without funding (M2 v2's frozen scores, "
                         "10 bps, Binance's funding)", _day(G["days"][jm][0]), _day(G["days"][jm][-1]))
        except Exception as e:  # noqa: BLE001
            print("picks_ls_v2 skipped:", type(e).__name__, e, file=sys.stderr)
    finally:
        labdata.ROOT = old


# ---------------------------------------------------------------- evidence for the engine

def evidence_status(days: float, pos: str | None, status: str) -> str:
    """The forward verdict the engine's auto pick reads, one word.

    early: fewer than EVIDENCE_MIN_DAYS days, so it must not count either way;
    below: under the backtest's band; watch: inside it but worth a look (worst
    dip deeper than the backtest's, or an autopilot close to its floor);
    ok: inside or above the band; none: no band to compare with.
    """
    if days < EVIDENCE_MIN_DAYS:
        return "early"
    if pos == "below":
        return "below"
    if status == "watch":
        return "watch"
    if pos is None:
        return "none"
    return "ok"


def evidence_entry(row: dict) -> dict:
    exp = row.get("expected") or {}
    days = float(row.get("elapsed_days") or 0.0)
    out = {"days": days, "return_pct": row.get("return_pct"),
           "band_low_pct": exp.get("low_pct"), "band_high_pct": exp.get("high_pct"),
           "band_method": exp.get("method"),
           "status": evidence_status(days, row.get("position"), row.get("status", ""))}
    if row.get("kind") == "autopilot":
        out["state"] = row.get("state")
        out["started_ms"] = row.get("started_ms")
    if row.get("experimental"):
        out["experimental"] = True
    if row.get("frozen"):
        out["frozen"] = row["frozen"]
    return out


def evidence(data: dict) -> dict:
    """The small machine-readable summary the engine reads (evidence.json):
    per paper book and per autopilot, its days, return, band and one status
    word. Books that have not started are left out, and so are the books of
    events: they have neither a band nor days to be judged by."""
    return _finite({
        "generated_ms": data["generated_ms"],
        "min_days": EVIDENCE_MIN_DAYS,
        "books": {b["name"]: evidence_entry(b) for b in data["books"]
                  if (b.get("days") or b.get("frozen")) and b["name"] not in EVENT_BOOKS},
        "autopilots": {a["name"]: evidence_entry(a) for a in data["autopilots"]},
        # The engine holds every crypto autopilot against BTC above its 200-day average with it.
        "btc_gate": data.get("btc_gate"),
    })


def write_evidence(data: dict) -> Path:
    """evidence.json next to latest.md, replaced in one step so the engine
    never reads half a file."""
    d = report.REPORTS / NAME
    d.mkdir(parents=True, exist_ok=True)
    p = d / "evidence.json"
    tmp = d / "evidence.json.tmp"
    tmp.write_text(json.dumps(evidence(data), indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return p


def main() -> int:
    if "--export-backtests" in sys.argv:
        src = ROOT
        if "--source" in sys.argv:
            src = Path(sys.argv[sys.argv.index("--source") + 1])
        (export_m4l if "--m4l-only" in sys.argv else export_backtests)(src)
        return 0
    if "--export-funding" in sys.argv:
        export_funding(Path(sys.argv[sys.argv.index("--source") + 1]) if "--source" in sys.argv else ROOT)
        return 0
    data = build()
    try:  # T8: what each record can prove (reports/forward/power.md); evidence.json does not carry it
        from . import power
        data["power"] = power.summary(power.run())
    except Exception as e:  # noqa: BLE001 - the forward report itself must not fail on it
        print("power skipped:", type(e).__name__, e, file=sys.stderr)
    report.write(NAME, markdown(data), data)
    write_evidence(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
