"""The Coinbase round: 20 paper books and 3 held ones on spot USDC pairs, live data (results/cb_round20_prereg.md).

    python -m lab.paper.cb_round              one run (the job paper-cb-round, every hour)
    python -m lab.paper.cb_round --dry-run    what a run would do now, write nothing

One process for all books: every price, order book and signal is loaded once, when the first book needs it, and shared.
A run fills the resting orders from the minutes since the last run, takes the decisions that are due (hours 00 to 05 UTC
of a due day; each book once at the start), and values the books. An immediate order walks the real order book, 0.50 %;
a resting one needs 0.2 % through its price, 0.25 %. A book decides as a whole: while one price it needs is missing
nothing is booked and the next hour tries again; after 05:59 UTC the decision is missed and never made up. A second run
in the same hour finds nothing due and no new minute.

Standard library only, a few seconds an hour, nothing kept in memory between runs. Public data, no key, no order.
Books: <data>/paper/cbr_<book>/ (state.json the whole record with its trades, journal.csv one row a day).
The market itself (Coinbase, the signal sources) is lab.paper.cb_market.Live; the backward run brings its own.
"""

from __future__ import annotations

import copy
import csv
import json
import os
import sys
from datetime import date, datetime, timezone
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

from ..ops import notify
from .cb_rules import ALL, COINS, HELD, Postpone

PREFIX = "cbr_"
PREREG = "research/lab/results/cb_round20_prereg.md"
CASH, STOP_AT, MIN_ORDER = 100.0, 70.0, 1.0
TAKER, MAKER = 0.0050, 0.0025               # read from the account on 2026-12-09, fixed for the record
THROUGH, MAX_IMPACT = 0.002, 0.01
MIN_MS, HOUR_MS, DAY_MS = 60_000, 3_600_000, 86_400_000
GAP_MS = 90 * MIN_MS
WINDOW_MS = 6 * HOUR_MS                     # hours 00 to 05 of a due day; the start's retries
RUNGS, RUNG_USD, RUNG_GAIN = (0.12, 0.18, 0.24, 0.30), 12.5, 0.10
GRID_STEP, GRID_USD, AHEAD = 0.05, 10.0, 0.005
SHARE_BAND = 0.10
SLIP, SLIP_OTHER = {"BTC": 5e-4, "ETH": 5e-4, "PAXG": 5e-4}, 20e-4      # the backward run's, the journal's model cost
COLS = ["date", "equity", "turnover", "paper_cost_bps", "model_cost_bps", "cash", "coins", "trades", "missed", "refused"]


def ordinal(ms: int) -> int:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date().toordinal()


def day_ms(o: int) -> int:
    return (o - date(1970, 1, 1).toordinal()) * DAY_MS


def cut(x: float, step: str) -> float:
    """x cut down to a multiple of the product's step."""
    s = Decimal(step)
    return float((Decimal(repr(x)) / s).to_integral_value(ROUND_DOWN) * s) if s > 0 else x


# ---------------------------------------------------------------- the orders

def note(b: dict, now: int, text: str) -> None:
    b["notes"] = (b["notes"] + [{"ms": now, "text": text}])[-20:]


def book_fill(b: dict, now: int, coin: str, side: str, qty: float, px: float, fee: float, kind: str, slip: float) -> None:
    """Books one fill; slip is its cost against the mid as a share of the notional."""
    usd, eq = qty * px, max(b["equity"], 1.0)
    p = b["pos"].setdefault(coin, {"qty": 0.0, "cost": 0.0, "px": px})
    if side == "buy":
        b["cash"] -= usd * (1 + fee)
        p["qty"] += qty
        p["cost"] += usd * (1 + fee)
    else:
        b["cash"] += usd * (1 - fee)
        p["cost"] *= max(0.0, 1 - qty / p["qty"])
        p["qty"] -= qty
        if p["qty"] * px < 0.01:                            # the dust the product's step leaves behind
            del b["pos"][coin]
    b["fees"] += usd * fee
    d = b["day"]
    d["turnover"] += usd / eq
    d["paper_cost_bps"] += usd / eq * (fee + slip) * 1e4
    d["model_cost_bps"] += usd / eq * (fee + (SLIP.get(coin, SLIP_OTHER) if kind == "taker" else 0.0)) * 1e4
    d["trades"] += 1
    b["trades"].append({"ms": now, "coin": coin, "side": side, "qty": qty, "px": px, "fee": round(usd * fee, 6),
                        "kind": kind, "slip_bps": round(slip * 1e4, 2)})


def take(b: dict, M, coin: str, side: str, usd: float = 0.0, qty: float = 0.0) -> bool:
    """One immediate order through the order book: `usd` to spend with the fee (a buy) or `qty` coins (a sell)."""
    p = M.product(coin)
    if p is None or not p["open"]:
        raise Postpone(f"{coin} does not trade now")
    bids, asks = M.depth(coin)
    levels, mid = (asks if side == "buy" else bids), (bids[0][0] + asks[0][0]) / 2
    if side == "buy":
        left, qty = usd / (1 + TAKER), 0.0
        for px, sz in levels:
            t = min(left / px, sz)
            qty, left = qty + t, left - t * px
            if left <= 1e-9:
                break
        if left > 1e-6:
            b["refused"] += 1
            note(b, M.now, f"buy {coin}: the order book is too thin")
            return False
    qty = cut(qty, p["base_increment"])
    left, worth = qty, 0.0
    for px, sz in levels:
        t = min(left, sz)
        worth, left = worth + t * px, left - t
        if left <= 1e-15:
            break
    if qty <= 0 or qty < p["base_min"] or worth < max(MIN_ORDER, p["quote_min"]):
        return False                                        # too small for an order
    avg = worth / qty
    slip = avg / mid - 1 if side == "buy" else 1 - avg / mid
    if left > 1e-9 * qty or slip > MAX_IMPACT:
        b["refused"] += 1
        note(b, M.now, f"{side} {coin}: more than 1 % from the mid")
        return False
    book_fill(b, M.now, coin, side, qty, avg, TAKER, "taker", slip)
    return True


def rest(b: dict, M, coin: str, side: str, px: float, qty: float, tag: str) -> None:
    """Places one resting order, when it is large enough."""
    p = M.product(coin)
    if p is None:
        return
    px, qty = cut(px, p["price_increment"]), cut(qty, p["base_increment"])
    if qty >= p["base_min"] and qty * px >= max(MIN_ORDER, p["quote_min"]):
        b["orders"].append({"coin": coin, "side": side, "px": px, "qty": qty, "ms": M.now, "tag": tag})


def fill_resting(b: dict, M) -> None:
    """The resting orders against the closed minutes since the last run. After a gap of more than 90 minutes nothing in
    it counts and the orders count as placed again now."""
    lo, hi = b["seen"], M.now // MIN_MS * MIN_MS - MIN_MS            # the newest minute may still be on its way
    if not b["orders"]:
        b["seen"] = max(lo, hi)
        return
    if M.now - lo > GAP_MS:
        note(b, M.now, f"no run for {(M.now - lo) // MIN_MS} minutes: they do not count for the resting orders")
        b["orders"] = [{**o, "ms": M.now} for o in b["orders"] if (o["px"] < M.price(o["coin"])) == (o["side"] == "buy")]
        b["seen"] = hi
        return
    if hi <= lo:
        return
    bars = sorted((t, c, low, high) for c in {o["coin"] for o in b["orders"]} for t, low, high in M.minutes(c, lo, hi))
    for t, c, low, high in bars:
        for o in sorted(b["orders"], key=lambda o: (o["side"] != "buy", -o["px"])):
            if o["coin"] != c or t < o["ms"] or o not in b["orders"]:
                continue
            if not (low <= o["px"] * (1 - THROUGH) if o["side"] == "buy" else high >= o["px"] * (1 + THROUGH)):
                continue
            b["orders"].remove(o)
            book_fill(b, M.now, c, o["side"], o["qty"], o["px"], MAKER, "maker", 0.0)
            b["trades"][-1]["filled_ms"] = t
            if o["tag"] == "grid":
                b["mem"]["grid"] = o["px"]
                b["orders"] = []                            # both sides move to the new level (place_resting)
            elif o["side"] == "buy":
                b["mem"]["rungs"][o["tag"]] = {"coin": c, "qty": o["qty"], "px": o["px"]}
            else:
                b["mem"]["rungs"].pop(o["tag"], None)
    b["seen"] = hi


def place_resting(b: dict, M) -> None:
    """The offers of filled rungs and the grid's two orders, where one is missing. A level the market has already passed
    cannot rest: the offer of a rung then goes 0.5 % above the market, a grid level moves on by further 5 % steps."""
    have = {(o["tag"], o["side"]) for o in b["orders"]}
    for tag, r in (b["mem"].get("rungs") or {}).items():
        if (tag, "sell") not in have:
            px, now = r["px"] * (1 + RUNG_GAIN), M.price(r["coin"])
            rest(b, M, r["coin"], "sell", px if px > now else now * (1 + AHEAD), r["qty"], tag)
    a = b["mem"].get("grid")
    if a:
        now = M.price("BTC")
        if ("grid", "buy") not in have and not b["stopped"] and b["cash"] >= GRID_USD:
            px = a * (1 - GRID_STEP)
            while px >= now:
                px *= 1 - GRID_STEP
            rest(b, M, "BTC", "buy", px, GRID_USD / (1 + MAKER) / px, "grid")
        if ("grid", "sell") not in have and "BTC" in b["pos"]:
            px = a * (1 + GRID_STEP)
            while px <= now:
                px *= 1 + GRID_STEP
            rest(b, M, "BTC", "sell", px, min(GRID_USD / px, b["pos"]["BTC"]["qty"]), "grid")


# ---------------------------------------------------------------- the decisions

def due_day(schedule: str, o: int) -> int:
    """The latest due day of a schedule up to the day o."""
    d = date.fromordinal(o)
    if schedule == "month":
        return d.replace(day=1).toordinal()
    if schedule in ("week", "saturday"):
        return o - (d.weekday() - (5 if schedule == "saturday" else 0)) % 7
    return o


def dues_between(schedule: str, a: int, b: int) -> int:
    """Due days after a and before b."""
    n, x = 0, due_day(schedule, b - 1)
    while x > a:
        n, x = n + 1, due_day(schedule, x - 1)
    return n


def equity(b: dict, M) -> float:
    """Cash and coins at the last trade prices; a coin gone from Coinbase stays at its last known one."""
    for c, p in b["pos"].items():
        if M.product(c) is not None:
            p["px"] = M.price(c)
    return b["cash"] + sum(p["qty"] * p["px"] for p in b["pos"].values())


def act(b: dict, M, a: tuple | None) -> None:
    """Brings the book to what its rule returned."""
    if a is None:
        return
    b["equity"] = eq = equity(b, M)
    if a[0] == "hold":
        _, coins, slots = a
        for c in [c for c in b["pos"] if c not in coins and not M.gone(c)]:
            take(b, M, c, "sell", qty=b["pos"][c]["qty"])
        new = [] if b["stopped"] else [c for c in coins if c not in b["pos"]]
        for i, c in enumerate(new):
            take(b, M, c, "buy", usd=min(eq / slots, b["cash"] / (len(new) - i)))
    elif a[0] in ("share", "value"):
        _, c, x = a
        have = b["pos"].get(c, {}).get("qty", 0.0) * M.price(c)
        gap = (x * eq if a[0] == "share" else x) - have
        if a[0] == "share" and abs(gap) < SHARE_BAND * eq:
            return
        if gap > 0 and not b["stopped"]:
            take(b, M, c, "buy", usd=min(gap, b["cash"]))
        elif gap < 0:
            take(b, M, c, "sell", qty=min(-gap / M.price(c), b["pos"][c]["qty"]))
    elif a[0] == "ladder":
        rungs = b["mem"].setdefault("rungs", {})
        b["orders"] = [o for o in b["orders"] if o["side"] == "sell"]
        free = b["cash"]
        for c, high in a[1].items():
            for x in RUNGS:
                px, tag = high * (1 - x), f"{c} {x:.2f}"
                if tag not in rungs and px < M.price(c) and free >= RUNG_USD - 1e-6 and not b["stopped"]:
                    rest(b, M, c, "buy", px, RUNG_USD / (1 + MAKER) / px, tag)
                    free -= RUNG_USD
    elif a[0] == "grid":
        if not b["stopped"] and take(b, M, a[1], "buy", usd=b["cash"] / 2):
            b["mem"]["grid"] = b["trades"][-1]["px"]


def decide(b: dict, M, name: str) -> dict:
    """The book after its rule's decision, on a copy: a Postpone anywhere leaves the old one as it was."""
    w = copy.deepcopy(b)
    act(w, M, ALL[name][0](w["mem"], list(w["pos"]), M))
    w["decided"] += 1
    w["waiting"] = None
    return w


def decisions(b: dict, M, name: str) -> dict:
    """Takes what is due, or counts it as missed once its hours are over."""
    schedule, today = ALL[name][1], ordinal(M.now)
    start = b["last"] is None
    if start:
        key, until = today, b["start_ms"] + WINDOW_MS if name not in HELD else M.now + 1
    elif schedule is None:
        return b
    else:
        key = due_day(schedule, today)
        if key <= b["last"]:
            return b
        until = day_ms(key) + WINDOW_MS
        gone = dues_between(schedule, b["last"], key)
        if gone:
            b["missed"] += gone
            b["last"] = due_day(schedule, key - 1)
            note(b, M.now, f"{gone} decisions missed, no run in their hours")
    last = due_day(schedule, today) if schedule else today
    if M.now < until:
        try:
            w = decide(b, M, name)
            w["last"] = last
            return w
        except Postpone as e:
            b["waiting"] = str(e)
        except Exception as e:  # noqa: BLE001 - one book's odd answer must not stop the others
            b["waiting"] = f"{type(e).__name__}: {e}"
            print(f"{name}: {b['waiting']}", file=sys.stderr)
        return b
    b["missed"] += 1
    note(b, M.now, f"{'the start' if start else date.fromordinal(key)} missed: {b['waiting'] or 'no run in its hours'}")
    b["waiting"], b["last"] = None, last
    return b


# ---------------------------------------------------------------- one book, one run

def fresh(name: str, now: int) -> dict:
    return {"book": name, "prereg": PREREG, "start_ms": now, "cash": CASH, "pos": {}, "orders": [], "mem": {},
            "equity": CASH, "peak": CASH, "stopped": None, "last": None, "seen": now // MIN_MS * MIN_MS, "decided": 0,
            "missed": 0, "refused": 0, "waiting": None, "fees": 0.0, "notes": [], "trades": [], "day": None, "at_ms": now}


def step(b: dict, M, name: str) -> dict:
    """One run of one book."""
    today = str(date.fromordinal(ordinal(M.now)))
    if b["day"] is None or b["day"]["date"] != today:
        b["day"] = {"date": today, "turnover": 0.0, "paper_cost_bps": 0.0, "model_cost_bps": 0.0, "trades": 0}
    try:
        fill_resting(b, M)
    except Postpone as e:
        note(b, M.now, f"minutes: {e}")
    b = decisions(b, M, name)
    b["equity"] = equity(b, M)
    if b["equity"] <= STOP_AT and not b["stopped"] and name not in HELD:
        b["stopped"] = today
        b["orders"] = [o for o in b["orders"] if o["side"] == "sell"]
        note(b, M.now, f"{b['equity']:.2f} USDC, 30 % lost: it buys nothing more")
    place_resting(b, M)
    b["peak"], b["at_ms"] = max(b["peak"], b["equity"]), M.now
    return b


def row(b: dict) -> dict:
    d = b["day"]
    return {"date": d["date"], "equity": round(b["equity"], 4), "turnover": round(d["turnover"], 6),
            "paper_cost_bps": round(d["paper_cost_bps"], 3), "model_cost_bps": round(d["model_cost_bps"], 3),
            "cash": round(b["cash"], 4), "coins": " ".join(sorted(b["pos"])) or "-", "trades": d["trades"],
            "missed": b["missed"], "refused": b["refused"]}


def save(root: Path, b: dict) -> None:
    """The state first (it is the record), then the day's journal row, which the next run of the day writes anew."""
    d = root / (PREFIX + b["book"])
    notify.write_json(d / "state.json", b)
    p, r, rows = d / "journal.csv", row(b), []
    if p.exists():
        with p.open(encoding="utf-8", newline="") as fh:
            rows = [x for x in csv.DictReader(fh) if x["date"] < r["date"]]
    tmp = p.with_name("journal.csv.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows([*rows, r])
    os.replace(tmp, p)


# ---------------------------------------------------------------- the run

def run(root: Path | None = None, M=None, write: bool = True) -> dict[str, dict]:
    d = (Path(root) if root is not None else notify.data_root()) / "paper"
    if M is None:
        from .cb_market import Live
        M = Live()
    books = {}
    for name in ALL:
        p = d / (PREFIX + name) / "state.json"
        # a record that is there but cannot be read stops the run: starting over would lose it
        books[name] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    first = min((b["start_ms"] for b in books.values() if b), default=M.now)
    try:
        M.load_products({*COINS, *(c for b in books.values() if b for c in b["pos"])})
    except Postpone as e:
        raise RuntimeError(f"no prices, nothing done: {e}") from e
    for name, b in books.items():
        books[name] = step(b or fresh(name, first), M, name)
        if write:
            save(d, books[name])                            # one book after the other: a stop between them loses nothing
    return books


def alone(d: Path):
    """The round's lock, None while another run holds it; True where the system has no flock."""
    try:
        import fcntl
    except ImportError:
        return True
    d.mkdir(parents=True, exist_ok=True)
    fh = (d / ".cb_round.lock").open("w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return fh


def main(argv: list[str] | None = None) -> int:
    dry = "--dry-run" in (sys.argv[1:] if argv is None else argv)
    lock = True if dry else alone(notify.data_root() / "paper")
    if lock is None:
        print("another run is at work")
        return 0
    for name, b in run(write=not dry).items():
        extra = f"  waits: {b['waiting']}" if b["waiting"] else f"  {b['notes'][-1]['text']}" if b["notes"] else ""
        print(f"{name:17} {b['equity']:8.2f} USDC  {len(b['trades']):3d} trades  {len(b['orders'])} resting  "
              f"{' '.join(sorted(b['pos'])) or '-'}{extra}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
