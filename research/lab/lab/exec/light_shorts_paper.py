"""The light_shorts book on Alpaca's PAPER account (results/light_shorts_paper_prereg.md). No real money.

    python -m lab.exec.light_shorts_paper --send             the rebalance: only on a month's last session, 15:45 to
                                                             15:55 New York; on any other day it ends at once
    python -m lab.exec.light_shorts_paper --report           the calculated books, the gap, the rules; no order
    python -m lab.exec.light_shorts_paper --dry-run 2026-11  that month's decision and first orders; sends, writes and
                                                             registers nothing, needs no key

Every request to Alpaca goes through EQ3's client (lab.exec.alpaca_paper), which knows the paper endpoint only. The
decision is the study's own code (lab.experiments.light_shorts) on the sessions up to the one before. The wallet of
500 USD is virtual and lives in <data>/exec/light_shorts_paper/state.json: cash, shares, every decision and order. An
order's id (ls11-<day>-<symbol>-<side>) is written there before the send; a known id is never sent again. Splits,
dividends, renamed and ended shares are booked from the price set before each rebalance.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .. import metrics, report
from ..data import WRITE_ROOT
from ..experiments import light_shorts as study
from ..experiments.long_reversal import LOSS, ended, equal, last_closes, with_loss
from ..experiments.split_drift import is_split, run
from . import alpaca_paper as A
from . import dryrun

NAME, BOOK = "light_shorts_paper", "light_shorts"
PREREG = "research/lab/results/light_shorts_paper_prereg.md"
HISTORY = Path(__file__).resolve().parents[2] / "results" / "light_shorts.json"
TRIALS = [{"id": "hand:light_shorts_paper:book", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# the pre-registered numbers
WALLET, MIN_USD = 500.0, A.MIN_NOTIONAL
OPEN_AT, SHUT_AT, CLOSE = 15 * 60 + 45, 15 * 60 + 55, "16:00"     # New York: orders from, until; the close
MAX_COST, MIN_FILLED, MIN_GAP, MAX_MISSED = 6.5, 0.98, -0.0010, 1
FIRST, SECOND, LAST = 6, 12, 24                                    # rebalances, months, months
STOP_T, MIN_T = -1.5, 2.0
MODEL_BPS = 5.0
# the build's own
EARLY = 25                                                         # minutes before OPEN_AT the job may start
WIDE, JUMP = 0.01, 1.4                                             # a wide quote; a price that is no day's move
BACK = np.timedelta64(30, "D")                                      # days of prices a decision needs
PACE = 0.4                                                         # seconds between look-ups: Alpaca allows 200 a minute
LATER = np.timedelta64(28, "D")                                     # days until FINRA's sums are read again


class NoData(RuntimeError):
    """The price set or FINRA does not have the session before: nothing is sent."""


# ---------------------------------------------------------------- the data

def prices(since, folder: Path, get=None):
    """(frame from `since` on, memberships). The set is streamed to disk and only the rows needed are read."""
    import polars as pl
    from ..experiments import equities_ranking as er
    out = []
    for f in er.FILES:
        p = folder / f
        if not p.exists():
            try:
                part = p.with_suffix(".part")
                with (get or urllib.request.urlopen)(er.SOURCE.format(f), timeout=60) as r, part.open("wb") as fh:
                    shutil.copyfileobj(r, fh, 1 << 20)
                part.replace(p)
            except OSError as e:
                raise NoData(f"{f}: {e}") from e
        out.append(p)
    px = (pl.scan_parquet(out[0]).filter(pl.col("date") >= datetime.fromisoformat(str(since)))
          .select("date", "ticker", "close", "volume", "adj_close", "stock_splits", "dividends", "source").collect())
    return px.with_columns(pl.col("date").cast(pl.Date)), pl.read_parquet(out[1])


def again(f, sleep, tries: int = 4):
    """f(), tried again after 30 seconds when no answer came; for what happens before the first order."""
    for k in range(tries):
        try:
            return f()
        except (OSError, NoData):
            if k == tries - 1:
                raise
            sleep(30)


def symbol(name: str) -> str:
    """Alpaca's spelling of the set's name: BRK.B for BRK-B."""
    return study.base(name).replace("-", ".")


def finra(win: np.ndarray, symbols: list[str], get, strict: bool) -> np.ndarray:
    """The study's sums of the window; an earlier day without files is left out as in the study, the last one only
    when a month is worked out afterwards (strict=False)."""
    sv = np.full((len(win), len(symbols), 2), np.nan)
    for i, d in enumerate(win):
        try:
            sv[i] = study.fetch(np.array([d]), symbols, get)[0]
        except RuntimeError:                                        # FINRA has no such file
            if strict and i == len(win) - 1:
                raise NoData(f"FINRA has no files of {d}") from None
        except OSError as e:
            raise NoData(f"FINRA: {e}") from e
    if np.isnan(sv[:, 0, 0]).all():
        raise NoData(f"FINRA has none of the files up to {win[-1]}")
    return sv


def decide(px, mem, day: str, before: str | None = None, get=study._get, strict: bool = True) -> dict:
    """The study's decision for a fill on `day`, from the sessions before it; `before`: the session that must be the
    last of them, else NoData."""
    import polars as pl
    from ..experiments import equities_ranking as er
    lo = np.datetime64(day) - BACK
    part = px.filter((pl.col("date") >= lo.astype(object)) & (pl.col("date") < np.datetime64(day).astype(object)))
    if part.is_empty():
        raise NoData(f"no prices before {day}")
    P = er.build_panel(part, mem, start=lo)
    last = str(P.dates[-1])
    if before and last != before:
        raise NoData(f"the price set ends on {last}, needed {before}")
    if P.T < study.DAYS:
        raise NoData(f"only {P.T} sessions before {day}")
    win = P.dates[-study.DAYS:]
    symbols = sorted({study.key(t) for n in P.names for t in study.tickers(n)})
    sv = finra(win, symbols, get, strict)
    vol = study.shares(px.filter(pl.col("date") >= lo.astype(object)), win, P.names)
    sig = study.signal(P.names, win[-1], sv, vol, {s: j for j, s in enumerate(symbols)})
    low, found, _, members = study.groups(P, sig, P.T)
    low = [P.names[j] for j in low]
    close = dict(zip(low, _raw_close(px, low, last)))
    total = np.nansum(sv, axis=0)
    return {"day": day, "read_to": last, "members": members, "low": low,
            "found": [P.names[j] for j in found], "close": {n: c for n, c in close.items() if math.isfinite(c)},
            "sums": {s: [float(a), float(b)] for s, (a, b) in zip(symbols, total) if b > 0}}


def _raw_close(px, names: list[str], day: str) -> list[float]:
    """Each name's close on a day as it was then: Yahoo's closes carry every later split and are put back."""
    import polars as pl
    on = np.datetime64(day).astype(object)
    d = px.filter((pl.col("date") == on) & pl.col("ticker").is_in(names))
    c = dict(zip(d["ticker"].to_list(), d["close"].to_list()))
    s = px.filter((pl.col("date") > on) & pl.col("ticker").is_in(names) & (pl.col("stock_splits") > 0)
                  & (pl.col("stock_splits") != 1) & (pl.col("source") == "yahoo"))
    for t, r in zip(s["ticker"].to_list(), s["stock_splits"].to_list()):
        if t in c:
            c[t] *= r
    return [float(c.get(n, math.nan)) for n in names]


# ---------------------------------------------------------------- the ledger

def load(path: Path) -> dict:
    s = dryrun._read(path) or {}
    return {"start": None, "stopped": None, "looks": {"six": None, "twelve": None, "last": None},
            "decisions": [], "marks": [], "events": [], **s,
            "books": s.get("books") or {BOOK: {"cash": WALLET, "held": {}, "traded": {}, "asset": {}}},
            "orders": s.get("orders") or []}


def corporate(book: dict, mark: dict | None, px, to: str, booked: str = "") -> list[dict]:
    """Book what happened to the held shares since the last rebalance, up to the close of `to` and after `booked`
    (what an earlier run has booked): a split changes the count, a spin-off and a dividend pay cash, an ended series
    is paid out at its last close. Returns the events."""
    import polars as pl
    if not mark:
        return []
    out, held = [], book["held"]
    of = {s.replace(".", "-"): s for s in set(held) | set(mark["before"])}
    since, to_d = np.datetime64(mark["day"]).astype(object), np.datetime64(to).astype(object)
    d = (px.filter(pl.col("ticker").is_in(list(of)) & (pl.col("date") >= since) & (pl.col("date") <= to_d))
         .sort("ticker", "date"))
    prev, seen = {}, {}
    for day, n, c, sp, dv in d.select("date", "ticker", "close", "stock_splits", "dividends").iter_rows():
        if str(day) <= booked:
            prev[n], seen[n] = c, day
            continue
        s, first = of[n], day == since
        q = float(mark["before"].get(s, 0)) if first else float(held.get(s, 0))
        if dv and dv > 0 and q > 0:                            # on the rebalance day: who held it the evening before
            book["cash"] += q * dv
            out.append({"day": str(day), "symbol": s, "what": "dividend", "usd": q * dv})
        if sp and sp > 0 and sp != 1 and q > 0 and (not first or s in mark["skipped"]):
            if sp < 1 or bool(is_split(np.array([sp]))[0]):
                held[s] = q * sp
                out.append({"day": str(day), "symbol": s, "what": f"split {sp:g}"})
            elif n in prev:                                    # a spin-off entered as a split: its worth in cash
                book["cash"] += q * prev[n] * (sp - 1)
                out.append({"day": str(day), "symbol": s, "what": "spin-off", "usd": q * prev[n] * (sp - 1)})
        prev[n], seen[n] = c, day
    for n, day in seen.items():
        s = of[n]
        if day < to_d - timedelta(days=7) and float(held.get(s, 0)) > 0:
            usd = held.pop(s) * prev[n]
            book["cash"] += usd
            out.append({"day": str(day), "symbol": s, "what": "ended", "usd": usd})
    return out


def follow_names(cl: A.Client, book: dict, sleep=time.sleep) -> list[dict]:
    """A held share whose company changed its ticker keeps its asset id at Alpaca: the ledger takes the new one."""
    out = []
    for s in [x for x, q in book["held"].items() if float(q) > 0]:
        aid = book["asset"].get(s)
        new = cl.asset(aid).get("symbol") if aid else None
        sleep(PACE)
        if new and new != s:
            for k in ("held", "asset", "traded"):
                if s in book[k]:
                    book[k][new] = book[k].pop(s)
            out.append({"symbol": s, "what": f"renamed {new}"})
    return out


# ---------------------------------------------------------------- the rebalance

def quotes(cl: A.Client, symbols: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(symbols), 50):
        st, d = cl.get(f"/v2/stocks/quotes/latest?symbols={','.join(symbols[i:i + 50])}&feed={A.FEED}", base=A.DATA)
        for s, q in ((d.get("quotes") or {}) if st == 200 else {}).items():
            b, a = float(q.get("bp") or 0), float(q.get("ap") or 0)
            if b > 0 and a >= b:
                out[s] = {"bid": b, "ask": a, "mid": (a + b) / 2, "t": q.get("t")}
    return out


def size_price(q: dict | None, close: float | None) -> tuple[float | None, str | None]:
    """(the price to size an order by, why the name must be left alone): the quote's middle, the last close where the
    quote is wide or missing (place asks again); a jump that is no day's move (a split of today) stops the name for
    this month."""
    if not q:
        return close, None if close else "no quote"
    if close and not 1 / JUMP < q["mid"] / close < JUMP and (q["ask"] - q["bid"]) / q["mid"] <= WIDE:
        return close, "price jump"
    return (close if close and (q["ask"] - q["bid"]) / q["mid"] > WIDE else q["mid"]), None


def plan(book: dict, names: list[str], q: dict, close: dict) -> list[dict]:
    """Every order to bring the wallet to 1/n in each name: sells first. Not more bought than the wallet holds."""
    n, held = len(names), {s: float(x) for s, x in book["held"].items() if float(x) > 0}
    px = {s: size_price(q.get(s), close.get(s)) for s in set(names) | set(held)}
    value = float(book["cash"]) + sum(x * (px[s][0] or 0.0) for s, x in held.items())
    sells, buys = [], []
    for s in sorted(px):
        target = value / n if s in names else 0.0
        p, why = px[s]
        have = held.get(s, 0.0) * (p or 0.0)
        row = {"symbol": s, "target": target / value if value > 0 else 0.0}
        if target > have or (why and s in names and s not in held):
            buys.append({**row, "side": "buy", "usd": target - have, "why": why})
        elif have > target or (why and s in held):
            qty = held[s] if target <= 0 or not p else min((have - target) / p, held[s])
            sells.append({**row, "side": "sell", "qty": qty, "usd": qty * (p or 0.0), "why": why})
    return sells + buys


def place(cl: A.Client, state: dict, path: Path, o: dict, day: str, asset: dict, late=lambda: False, now=time.time,
          sleep=time.sleep, log=print) -> dict:
    """One order: checked, in the ledger before the send, sent once, looked at until it is done."""
    b = state["books"][BOOK]
    cid = f"ls11-{day}-{o['symbol']}-{o['side']}"
    known = next((r for r in state["orders"] if r["cid"] == cid), None)
    if known:
        return known
    row = {"cid": cid, "book": BOOK, "day": day, "symbol": o["symbol"], "side": o["side"], "target": o["target"],
           "usd": o["usd"], "status": "not sent", "why": o.get("why")}
    body = {"symbol": o["symbol"], "side": o["side"], "type": "market", "time_in_force": "day", "client_order_id": cid}

    def ask(f, none):
        try:
            return f(o["symbol"])
        except OSError:
            row["why"] = row["why"] or "no answer"
            return none

    if o["usd"] < MIN_USD:
        row["why"] = "below 1 USD"
    elif o["side"] == "buy":
        row["usd"] = math.floor(min(o["usd"], float(b["cash"])) * 100) / 100
        body["notional"] = f"{row['usd']:.2f}"
        if row["usd"] < MIN_USD:
            row["why"] = row["why"] or "no cash left"
    else:
        qty = min(o["qty"], max(ask(cl.position, 0.0), 0.0))
        qty = math.floor(qty * 1e9 + 1e-3) / 1e9                 # nine decimals, as Alpaca keeps them
        body["qty"] = f"{qty:.9f}".rstrip("0").rstrip(".")
        row["qty"] = qty
        if qty <= 0:
            row["why"] = row["why"] or "no position in the account"
    row["why"] = (row["why"] or (None if asset.get("tradable") else "not tradable")
                  or (None if asset.get("fractionable") else "not fractionable") or ("too late" if late() else None))
    q = None if row["why"] else ask(cl.quote, None)           # the quote at the send, not the plan's
    if not row["why"] and not q:
        row["why"] = "no quote"
    if row["why"]:
        state["orders"].append(row)
        return row
    row.update(bid=q["bid"], ask=q["ask"], mid=q["mid"], quote_t=q.get("t"),
               fees_bps=A.fees_bps(o["side"], q["mid"]), status="sending", sent_s=now())
    state["orders"].append(row)
    dryrun._write(path, state)                                   # the id is known before the send: never sent twice
    try:
        st, d = cl.submit(body)
    except OSError as e:
        log(f"{NAME}: {cid} sent without an answer ({type(e).__name__}), looked up by its id")
        try:
            st, d = cl.by_client_id(cid)
        except OSError:
            st, d = 0, {}
        if st != 200:
            row["status"] = "unknown"
            dryrun._write(path, state)
            return row
    if st not in (200, 201):
        row["status"], row["why"] = "rejected", A.scrub(f"HTTP {st}: {d.get('message') or d}", cl.secrets)[:200]
        dryrun._write(path, state)
        return row
    A.take(row, d)
    for _ in range(int(A.POLL_S)):
        if row["status"] not in A.OPEN:
            break
        sleep(A.POLL_EVERY)
        try:
            st, d = cl.order(row["id"])
        except OSError:
            continue
        if st == 200:
            A.take(row, d)
    A.apply_fill(state, row)
    dryrun._write(path, state)
    return row


def _minutes(ts: str) -> float:
    m = re.match(r"^\d{4}-\d\d-\d\dT(\d\d):(\d\d):(\d\d)", ts)
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 60


def today(cl: A.Client) -> dict | None:
    """The rebalance due now, {day, before, clock}, or None: the day is a month's last session, the market is open, and
    it is at most EARLY minutes before the first order."""
    ck = cl.clock()
    ts = str(ck.get("timestamp"))
    day, m = ts[:10], _minutes(ts)
    if not ck.get("is_open") or not OPEN_AT - EARLY <= m < SHUT_AT or str(ck.get("next_close"))[11:16] != CLOSE:
        return None
    a, b = (datetime.fromisoformat(day) + timedelta(days=x) for x in (-14, 14))
    st, d = cl.get(f"/v2/calendar?start={a:%Y-%m-%d}&end={b:%Y-%m-%d}")
    days = sorted(x["date"] for x in d.get("items") or []) if st == 200 else []
    if day not in days:
        raise OSError(f"calendar: HTTP {st}")
    i = days.index(day)
    if i == 0 or i + 1 >= len(days) or days[i + 1][:7] == day[:7]:
        return None
    return {"day": day, "before": days[i - 1], "minute": m}


def rebalance(cl: A.Client, path: Path, get_prices=prices, get=study._get, now=time.time, sleep=time.sleep,
              register: bool = True, log=print) -> dict:
    """One month's orders. Returns {"sent": n or None (nothing due), "why": ...}."""
    state = load(path)
    due = again(lambda: today(cl), sleep)
    if not due:
        return {"sent": None, "why": "nothing due"}
    if state["stopped"]:
        return {"sent": None, "why": f"stopped: {state['stopped']}"}
    t0, day, b = now(), due["day"], state["books"][BOOK]
    minute = lambda: due["minute"] + (now() - t0) / 60
    if any(m["day"] == day for m in state["marks"]):
        return {"sent": None, "why": "already done"}
    if register:
        metrics.register(TRIALS)                                  # before the first order
    state["start"] = state["start"] or day                         # a first month without data is a missed one
    A.refresh(cl, state, log)
    dryrun._write(path, state)
    mark = state["marks"][-1] if state["marks"] else None
    with tempfile.TemporaryDirectory() as tmp:
        since = min(np.datetime64(day) - BACK, np.datetime64(mark["day"] if mark else day))
        px, mem = again(lambda: get_prices(since, Path(tmp)), sleep)
        dec = next((x for x in state["decisions"] if x["day"] == day), None)     # a run cut short keeps its list
        if dec is None:
            dec = decide(px, mem, day, due["before"], get)
            state["events"] += corporate(b, mark, px, due["before"], state.get("booked", ""))
            state["events"] += follow_names(cl, b, sleep)
            state["booked"] = due["before"]
            dec["before"] = {s: float(x) for s, x in b["held"].items()}
            state["decisions"].append(dec)
            dryrun._write(path, state)
        names = [symbol(n) for n in dec["low"]]
        own = [s for s in b["held"]]
        c = _raw_close(px, [s.replace(".", "-") for s in own], due["before"])
        del px, mem
    close = {**{symbol(n): x for n, x in dec["close"].items()}, **{s: x for s, x in zip(own, c) if math.isfinite(x)}}
    syms = sorted(set(names) | set(own))
    assets = {}
    for s in syms:
        assets[s] = again(lambda: cl.asset(s), sleep)
        sleep(PACE)
    while minute() < OPEN_AT:
        sleep(min((OPEN_AT - minute()) * 60 + 0.5, 30))
    try:
        q = quotes(cl, syms)
    except OSError:
        q = {}                                                      # sized by the last close, asked again per order
    todo = plan(b, names, q, close)
    late = lambda: minute() >= SHUT_AT
    go = lambda o: place(cl, state, path, o, day, assets[o["symbol"]], late, now, sleep, log)
    for o in (x for x in todo if x["side"] == "sell"):
        go(o)
    buys = [x for x in todo if x["side"] == "buy"]
    want = sum(o["usd"] for o in buys if not o["why"])
    cut = min(1.0, float(b["cash"]) / want) if want > 0 else 1.0    # the sells paid their spread: every buy gives a bit
    for o in buys:
        go({**o, "usd": o["usd"] * cut})
    A.refresh(cl, state, log)
    for s in names:
        if assets[s].get("id"):
            b["asset"][s] = assets[s]["id"]
    b["held"] = {s: x for s, x in b["held"].items() if float(x) > 1e-8}
    mine = [o for o in state["orders"] if o["day"] == day]
    state["marks"].append({"day": day, "cash": float(b["cash"]), "held": dict(b["held"]), "before": dec["before"],
                           "skipped": [o["symbol"] for o in mine if o.get("why") == "price jump"]})
    dryrun._write(path, state)
    return {"sent": sum(o["status"] != "not sent" for o in mine), "why": None}


# ---------------------------------------------------------------- what is measured

def costs(orders: list[dict]) -> dict:
    """Cost a side in bps (fees on sells included), by notional, over filled orders; how many were filled."""
    due = [o for o in orders if o.get("why") != "below 1 USD"]
    f = [o for o in due if o.get("status") == "filled" and o.get("paper_bps") is not None]
    usd = sum(o["filled_usd"] for o in f)
    each = [o["paper_bps"] + (o.get("fees_bps") or 0.0) for o in f]
    wide = [(o["ask"] - o["bid"]) / o["mid"] > WIDE for o in f]
    narrow = [(c, o["filled_usd"]) for c, o, w in zip(each, f, wide) if not w]
    return {"due": len(due), "filled": len(f), "share": len(f) / len(due) if due else None, "usd": usd,
            "bps": sum(c * o["filled_usd"] for c, o in zip(each, f)) / usd if usd > 0 else None,
            "median": float(np.median(each)) if each else None, "wide": sum(wide),
            "bps_without_wide": sum(c * u for c, u in narrow) / sum(u for _, u in narrow) if narrow else None,
            "not_filled": [{"cid": o["cid"], "why": o.get("why") or o["status"]} for o in due if o not in f][-40:]}


def month_fills(dates: np.ndarray, start: str) -> list[int]:
    """Indices of each finished month's last session from the first rebalance on."""
    m = dates.astype("datetime64[M]")
    return [int(i) for i in np.nonzero(m[1:] != m[:-1])[0] if dates[i] >= np.datetime64(start)]


def forward(P, decisions: dict[str, dict], fills: list[int], cost: float) -> dict[str, np.ndarray]:
    """The calculated books over the forward months by the study's own accounting, from the lists as decided."""
    col = {study.base(n): j for j, n in enumerate(P.names)}         # a dead name gets its last month added
    col |= {n: j for j, n in enumerate(P.names)}
    here = lambda n: n if n in col else study.base(n)
    w = lambda names: equal(np.array([col[here(n)] for n in names if here(n) in col], int), P.N)
    ds = [decisions[str(P.dates[i])] for i in fills[:-1]]
    f = np.array(fills)
    return {"D": run(P, [w(d["low"]) for d in ds], f, cost)["m"], "A": run(P, [w(d["found"]) for d in ds], f, cost)["m"],
            "SPY": P.spy[f[1:]] / P.spy[f[:-1]] - 1}


def with_history(x: np.ndarray, cost_bps: float, hist: dict) -> dict:
    """Mean and t of D minus A over the study's months and the forward ones x, the study's at this cost a side."""
    g, n5 = hist["gross"]["mean"], hist["net"]["mean"]
    n, mean = hist["net"]["n"], g - (g - n5) / MODEL_BPS * cost_bps
    sd = hist["net"]["mean"] / hist["net"]["t"] * math.sqrt(hist["net"]["n"])
    N = n + len(x)
    m = (n * mean + x.sum()) / N
    ss = (n - 1) * sd ** 2 + n * (mean - m) ** 2 + ((x - m) ** 2).sum()
    return {"n": N, "mean": float(m), "t": float(m / math.sqrt(ss / (N - 1)) * math.sqrt(N))}


def _t(x: np.ndarray) -> float | None:
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return float(x.mean() / sd * math.sqrt(len(x))) if sd > 0 else None


def first_six(state: dict, months: list[dict], fills: list[str]) -> dict | None:
    """The numbers of the first look: the first six rebalances, their orders, the months between them."""
    if len(state["marks"]) < FIRST:
        return None
    end, done = state["marks"][FIRST - 1]["day"], {m["day"] for m in state["marks"]}
    gaps = [m["gap"] for m in months if m["to"] <= end and m["gap"] is not None]
    return {"cost": costs([o for o in state["orders"] if o["day"] <= end]),
            "gap": float(np.mean(gaps)) if gaps else None, "missed": sum(d <= end and d not in done for d in fills)}


def judge(six: dict | None, F: dict, C: dict, counted: float, hist: dict) -> dict:
    """The three looks; None where it is too early. F: the calculated forward months at the model's cost, C: at the
    cost that counts for the verdict (bps a side)."""
    out = {"six": None, "twelve": None, "last": None}
    if six:
        c, g = six["cost"], six["gap"]
        out["six"] = {"cost": c["bps"] is not None and c["bps"] <= MAX_COST,
                      "filled": c["share"] is not None and c["share"] >= MIN_FILLED,
                      "gap": g is not None and g >= MIN_GAP, "missed": six["missed"] <= MAX_MISSED}
    if len(F["D"]) >= SECOND:
        t = _t((F["D"] - F["A"])[:SECOND])
        out["twelve"] = {"t": t, "goes_on": t is None or t > STOP_T}
    if len(C["D"]) >= LAST:
        d, a, spy = (C[k][:LAST] for k in ("D", "A", "SPY"))
        h = with_history(d - a, counted, hist)
        out["last"] = {"above_0": bool((d - a).mean() > 0), "t_all": h["t"], "t_holds": h["t"] >= MIN_T,
                       "ahead_of_spy": bool(np.prod(1 + d) > np.prod(1 + spy))}
        out["last"]["pass"] = all(out["last"][k] for k in ("above_0", "t_holds", "ahead_of_spy"))
    return out


def reread(dec: dict, px, mem, get) -> dict:
    """The same decision from the files as they are a month later: how many sums moved, how many names would differ."""
    new = decide(px, mem, dec["day"], get=get, strict=False)
    old = dec["sums"]
    moved = [abs(new["sums"].get(s, [0, 0])[1] / v[1] - 1) for s, v in old.items()]
    return {"sums": len(old), "moved": sum(m > 1e-6 for m in moved), "most": max(moved, default=0.0),
            "names_kept": len(set(new["low"]) & set(dec["low"])), "names": len(dec["low"])}


def evaluate(path: Path, get_prices=prices, get=study._get, cl: A.Client | None = None, log=print) -> dict:
    """The report's numbers from the ledger and the price set; a missed month's list is decided now, for the
    calculated books only. Writes the ledger back (late lists, the closing values, a stop)."""
    from ..experiments import equities_ranking as er
    state = load(path)
    res = {"start": state["start"], "stopped": state["stopped"], "rebalances": len(state["marks"]), "missed": 0,
           "cost": costs(state["orders"]), "months": [], "gap_mean": None, "events": state["events"][-40:],
           "cash": state["books"][BOOK]["cash"], "names_held": len(state["books"][BOOK]["held"])}
    hist = json.loads(HISTORY.read_text(encoding="utf-8"))["judged"]
    if cl:
        A.refresh(cl, state, log)
    if not state["start"]:
        return {**res, "rules": state["looks"]}
    with tempfile.TemporaryDirectory() as tmp:
        px, mem = get_prices(np.datetime64(state["start"]) - BACK, Path(tmp))
        P = er.build_panel(px, mem, start=np.datetime64(state["start"]) - BACK)
        fills = month_fills(P.dates, state["start"])
        dec = {x["day"]: x for x in state["decisions"]}
        done = {m["day"] for m in state["marks"]}
        for i in fills:
            day = str(P.dates[i])
            if day not in dec:
                dec[day] = {**decide(px, mem, day, str(P.dates[i - 1]), get, strict=False), "late": True}
                state["decisions"].append(dec[day])
        for x in state["decisions"]:
            if "reread" not in x and not x.get("late") and np.datetime64(x["day"]) + LATER <= P.dates[-1]:
                x["reread"] = reread(x, px, mem, get)
        res["missed"] = sum(str(P.dates[i]) not in done for i in fills)
        for m in state["marks"]:
            if m.get("value") is None and np.datetime64(m["day"]) <= P.dates[-1]:
                own = list(m["held"])
                c = _raw_close(px, [s.replace(".", "-") for s in own], m["day"])
                m["unpriced"] = [s for s, x in zip(own, c) if not math.isfinite(x)]
                m["value"] = m["cash"] + sum(m["held"][s] * x for s, x in zip(own, c) if math.isfinite(x))
            wait = {o["symbol"]: o for o in state["orders"] if o["day"] == m["day"] and o.get("filled_usd")}
            if m.get("wait_bps") is None and wait and np.datetime64(m["day"]) <= P.dates[-1]:
                c = _raw_close(px, [s.replace(".", "-") for s in wait], m["day"])
                v = [((1 if o["side"] == "buy" else -1) * (o["fill_price"] / x - 1) * 1e4, o["filled_usd"])
                     for o, x in zip(wait.values(), c) if math.isfinite(x)]
                m["wait_bps"] = sum(a * u for a, u in v) / sum(u for _, u in v) if v else None
        P = with_loss(P, *ended(P, last_closes(px.select("date", "ticker", "close"), P.names)), LOSS) 
        del px, mem
    counted = max(res["cost"]["bps"] or MODEL_BPS, MODEL_BPS)
    z = np.zeros(0)
    F = C = {"D": z, "A": z, "SPY": z}
    if len(fills) > 1:
        F = forward(P, dec, fills, MODEL_BPS / 1e4)
        C = F if counted == MODEL_BPS else forward(P, dec, fills, counted / 1e4)
    value = {m["day"]: m.get("value") for m in state["marks"]}
    for k, (i, j) in enumerate(zip(fills, fills[1:])):
        a, b = value.get(str(P.dates[i])), value.get(str(P.dates[j]))
        w = b / a - 1 if a and b else None
        res["months"].append({"from": str(P.dates[i]), "to": str(P.dates[j]), **{n: float(F[n][k]) for n in F},
                              "wallet": w, "gap": None if w is None else w - float(F["D"][k])})
    gaps = [m["gap"] for m in res["months"] if m["gap"] is not None]
    res["gap_mean"] = float(np.mean(gaps)) if gaps else None
    res["wait_bps"] = [m.get("wait_bps") for m in state["marks"]]
    x = F["D"] - F["A"]
    res["forward"] = {"n": len(x), "mean": float(x.mean()) if len(x) else None, "t": _t(x),
                      "with_history": with_history(x, counted, hist)}
    res["reread"] = [x["reread"] for x in state["decisions"] if "reread" in x]
    now = judge(first_six(state, res["months"], [str(P.dates[i]) for i in fills]), F, C, counted, hist)
    res["rules"] = r = {k: v or now[k] for k, v in state["looks"].items()}      # each look is taken once
    new = [k for k in r if r[k] and not state["looks"][k]]
    state["looks"] = r
    if not state["stopped"]:
        bad = [k for k, v in (r["six"] or {}).items() if not v] if "six" in new else []
        if bad:
            state["stopped"] = "after six: " + ", ".join(bad)
        elif "twelve" in new and not r["twelve"]["goes_on"]:
            state["stopped"] = "after twelve months"
        elif "last" in new:
            state["stopped"] = "after 24 months: " + ("PASS" if r["last"]["pass"] else "FAIL")
    res["stopped"] = state["stopped"]
    dryrun._write(path, state)
    return res


# ---------------------------------------------------------------- the report

def markdown(res: dict) -> str:
    p = lambda x, f="+.2%": "-" if x is None else format(x, f)
    c, r = res["cost"], res["rules"]
    out = ["# The light_shorts book on Alpaca's paper account", "",
           f"Pre-registered in `results/light_shorts_paper_prereg.md`. Paper only, {WALLET:.0f} USD virtual. "
           + (f"First rebalance {res['start']}, {res['rebalances']} done, {res['missed']} missed." if res["start"] else
              "Not started."), ""]
    if res["stopped"]:
        out += [f"**Stopped: {res['stopped']}.**", ""]
    out += ["## Trading", "", "| what | value |", "|---|---|",
            f"| orders of 1 USD or more, filled | {c['filled']} of {c['due']} ({p(c['share'], '.1%')}) |",
            f"| cost a side with fees | {p(c['bps'], '+.1f')} bps (median {p(c['median'], '+.1f')}) |",
            f"| orders with a quote wider than 1 % | {c['wide']} (cost without them "
            f"{p(c['bps_without_wide'], '+.1f')} bps) |",
            f"| gap to the calculated book, a month | {p(res['gap_mean'], '+.3%')} |",
            f"| held now | {res['names_held']} names, {res['cash']:.2f} USD cash |", "", "## Rules", ""]
    six, tw, last = r["six"], r["twelve"], r["last"]
    out.append("- After 6 rebalances: " + ("open" if six is None else ", ".join(f"{k} {'yes' if v else 'NO'}" for k, v in
                                                                                 six.items())))
    out.append("- After 12 months: " + ("open" if tw is None else f"t {p(tw['t'], '+.2f')}, "
                                        + ("goes on" if tw["goes_on"] else "STOP")))
    out.append("- After 24 months: " + ("open" if last is None else f"{'PASS' if last['pass'] else 'FAIL'} (above 0 "
               f"{last['above_0']}, t over all months {last['t_all']:+.2f}, ahead of SPY {last['ahead_of_spy']})"))
    if res["months"]:
        f = res["forward"]
        out += ["", "## Months (close to close, D and A after 5 bps a side)", "",
                "| from | to | D | A | SPY | D minus A | wallet | gap |", "|---|---|---|---|---|---|---|---|"]
        out += [f"| {m['from']} | {m['to']} | {p(m['D'])} | {p(m['A'])} | {p(m['SPY'])} | {p(m['D'] - m['A'])} | "
                f"{p(m['wallet'])} | {p(m['gap'])} |" for m in res["months"]]
        out += ["", f"D minus A forward: {p(f['mean'], '+.3%')} a month, t {p(f['t'], '+.2f')} over {f['n']}; with the "
                f"study's months t {f['with_history']['t']:+.2f} over {f['with_history']['n']}. "
                "Two years can not prove it."]
    if res.get("reread"):
        x = res["reread"][-1]
        out += ["", f"FINRA's files of the last decision, read again a month later: {x['moved']} of {x['sums']} sums "
                f"moved (most {x['most']:.1%}), {x['names_kept']} of {x['names']} names the same."]
    w = [x for x in res.get("wait_bps") or [] if x is not None]
    if w:
        out += ["", f"The wait (fill against the official close, luck both ways): {np.mean(w):+.1f} bps a side."]
    if c["not_filled"]:
        out += ["", "## Not filled", ""] + [f"- {o['cid']}: {o['why']}" for o in c["not_filled"]]
    return "\n".join(out) + "\n"


def dry_run(month: str, get_prices=prices, get=study._get) -> str:
    """That month's decision and the orders an empty wallet would send, priced at the closes before. Nothing is sent."""
    first = np.datetime64(month + "-01")
    with tempfile.TemporaryDirectory() as tmp:
        px, mem = get_prices(first - BACK, Path(tmp))
        days = np.unique(px["date"].to_numpy().astype("datetime64[D]"))
        day = str(days[days.astype("datetime64[M]") == np.datetime64(month)][-1])
        d = decide(px, mem, day, get=get)
    close = {symbol(n): c for n, c in d["close"].items()}
    q = {s: {"bid": c, "ask": c, "mid": c} for s, c in close.items()}
    o = plan({"cash": WALLET, "held": {}}, [symbol(n) for n in d["low"]], q, close)
    return (f"DRY RUN, nothing sent. Fill {day}, read to {d['read_to']}: {len(d['low'])} of {len(d['found'])} names "
            f"found ({d['members']} members)\n" + "\n".join(f"{x['side']} {x['symbol']:6} {x['usd']:7.2f} USD  " +
                                                     (x["why"] or "") for x in o) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lab.exec.light_shorts_paper", description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)                # no flag, no order
    g.add_argument("--send", action="store_true")
    g.add_argument("--report", action="store_true")
    g.add_argument("--dry-run", metavar="YYYY-MM")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if a.dry_run:
        print(dry_run(a.dry_run))
        return 0
    path = WRITE_ROOT / "exec" / NAME / "state.json"
    cl = None
    if a.send:
        try:
            A.base_url()
            hdr = A.keys()
            if not hdr:
                print(f"{NAME}: the paper account's keys are not set: no order", file=sys.stderr)
                return 1
            cl = A.Client(hdr)
            r = rebalance(cl, path)
        except A.Refused as e:
            print(f"{NAME}: refused: {e}", file=sys.stderr)
            return 2
        except NoData as e:
            print(f"{NAME}: nothing sent, the month is missed: {e}", file=sys.stderr)
            return 1
        print(f"{NAME}: {r['why'] or str(r['sent']) + ' orders sent'}")
        return 0
    try:
        res = evaluate(path)
    except NoData as e:
        print(f"{NAME}: no report now: {e}", file=sys.stderr)
        return 1
    res["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    report.write(NAME, markdown(res), res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
