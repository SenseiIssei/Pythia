"""R3F: R3's weekend fade on xyz's commodity perps forward, paper (results/weekend_fade_prereg.md). No real money.

    python -m lab.paper.weekend_fade              one run (the job paper-weekend-fade: Monday and Tuesday 00:00 UTC)
    python -m lab.paper.weekend_fade --dry-run    what a run would do now, write nothing

Monday 00:00 UTC: per market the weekend move w (Sunday's close over Friday's, 1M USD on the Friday); when |w| >= 1 % a
10 USD paper position against it, filled through the order book of that moment. Tuesday 00:00 UTC: out through the book,
or earlier at the fixed largest loss of 10 % (found on Monday's minutes); funding, 9 bps a fill. A run later than 00:10
UTC takes no position (the weekend is missed). The early ends and the one judgement after 52 weekends are the
registration's and happen here; an ended book takes no position any more.

Standard library only, one process of a few seconds, no state in memory between the runs. Public data, no key, no order.
Book: <data>/paper/weekend_fade/ (state.json the whole record, journal.csv with equity_usd, latest.json).
"""

from __future__ import annotations

import csv
import json
import math
import random
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ..ops import notify

NAME = "weekend_fade"
PREREG = "research/lab/results/weekend_fade_prereg.md"
API = "https://api.hyperliquid.xyz/info"
METALS = ("GOLD", "SILVER", "COPPER", "PLATINUM", "PALLADIUM")
MARKETS = METALS + ("CL", "BRENTOIL", "NATGAS")
CLOSED = {date(2026, 12, 25), date(2027, 1, 1), date(2027, 3, 26), date(2027, 12, 24), date(2028, 4, 14)}
MIN_MS, HOUR_MS, DAY_MS = 60_000, 3_600_000, 86_400_000
K, MIN_NOTIONAL = 0.01, 1_000_000.0
STOP, WIDE = 0.10, 14e-4                    # the fixed largest loss in price; R3's wide half spread
FEE = 9e-4                                  # a fill, judged
FEE_TODAY = {m: 9e-4 if m == "GOLD" else 0.9e-4 for m in MARKETS}       # beside
R3_COST = 24e-4
ORDER_USD, BIG_USD, CASH = 10.0, 1_000.0, 100.0
LATE_MS = 10 * MIN_MS
WEEKENDS, MAX_WEEKS, EARLY_N = 52, 78, 26
LOSS_SUM, LOSS_ONE, MEAN_BAR, T_BAR, MISSED_BAR = 0.15, 0.20, 0.0020, 2.0, 0.20
COLS = ["day", "weekend", "status", "equity_usd", "dd", "closed", "open", "weekends", "missed", "net_bps",
        "net_bps_no_stop", "stopped"]


def ask(body: dict, tries: int = 3):
    """One POST to the public info endpoint."""
    for k in range(tries):
        try:
            req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", "User-Agent": "pythia-lab paper"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.load(r)
        except (OSError, ValueError):
            if k == tries - 1:
                raise
            time.sleep(1 + 2 * k)


def ms_of(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def day_of(ms: int) -> date:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date()


def counted(sat: date) -> bool:
    """The futures trade on the weekend's Friday and Monday."""
    return sat - timedelta(days=1) not in CLOSED and sat + timedelta(days=2) not in CLOSED


def candles(m: str, interval: str, lo: int, hi: int) -> list[dict]:
    """The candles opening in [lo, hi)."""
    raw = ask({"type": "candleSnapshot", "req": {"coin": f"xyz:{m}", "interval": interval, "startTime": lo,
                                                 "endTime": hi - 1}}) or []
    return [c for c in raw if lo <= int(c["t"]) < hi]


# ---------------------------------------------------------------- prices

def walk(levels: list[dict], usd: float) -> float | None:
    """The average price of `usd` filled through one side of the book, None when it does not hold them."""
    left, size = usd, 0.0
    for lv in levels:
        px, sz = float(lv["px"]), float(lv["sz"])
        take = min(left, px * sz)
        size += take / px
        left -= take
        if left <= 1e-9:
            return usd / size
    return None


def snapshot(m: str) -> dict:
    """{"ms", "mid", "buy", "sell", "half_bps", "big_bps"} of the order book now (big: half the cost of 1,000 USD in
    and out at once, None when the 20 levels do not hold it)."""
    b = ask({"type": "l2Book", "coin": f"xyz:{m}"})
    bids, asks = b["levels"]
    if not bids or not asks:
        raise ValueError("an empty side")
    mid = (float(bids[0]["px"]) + float(asks[0]["px"])) / 2
    big = walk(asks, BIG_USD), walk(bids, BIG_USD)
    return {"ms": int(b["time"]), "mid": mid, "buy": walk(asks, ORDER_USD), "sell": walk(bids, ORDER_USD),
            "half_bps": round((float(asks[0]["px"]) - float(bids[0]["px"])) / 2 / mid * 1e4, 3),
            "big_bps": None if None in big else round((big[0] - big[1]) / 2 / mid * 1e4, 3)}


def signal(m: str, sat: date) -> dict | None:
    """The market's weekend {"w", "sun"}, or None (a missing day or under 1M USD on the Friday)."""
    fri, mon = ms_of(sat - timedelta(days=1)), ms_of(sat + timedelta(days=2))
    c = {int(x["t"]): x for x in candles(m, "1d", fri, mon)}
    if not all(t in c for t in (fri, fri + DAY_MS, fri + 2 * DAY_MS)):
        return None
    f, s = float(c[fri]["c"]), float(c[fri + 2 * DAY_MS]["c"])
    if float(c[fri]["v"]) * f < MIN_NOTIONAL:
        return None
    return {"w": s / f - 1, "sun": s}


def stop_out(side: int, entry: float, bars: list[dict], bar_ms: int) -> tuple[float, int] | None:
    """(exit price, time) at the first bar that reaches the stop, or None."""
    stop = entry * (1 - side * STOP)
    for b in bars:
        if (float(b["l"]) <= stop) if side > 0 else (float(b["h"]) >= stop):
            c = float(b["c"])
            return (min(stop, c) if side > 0 else max(stop, c)) * (1 - side * WIDE), int(b["t"]) + bar_ms
    return None


def funding(m: str, entry_ms: int, exit_ms: int, side: int) -> tuple[float, int]:
    """(received as a share of the notional, settlements filled with the mean) after the entry up to the exit."""
    due = exit_ms // HOUR_MS - entry_ms // HOUR_MS
    raw = ask({"type": "fundingHistory", "coin": f"xyz:{m}", "startTime": entry_ms, "endTime": exit_ms}) or []
    got = [float(r["fundingRate"]) for r in raw if entry_ms < int(r["time"]) <= exit_ms]
    miss = max(0, due - len(got))
    total = sum(got) + (miss * sum(got) / len(got) if got else 0.0)
    return -side * total, miss


# ---------------------------------------------------------------- the two runs

def enter(sat: date, errors: dict) -> list[dict]:
    """The weekend's positions, filled now."""
    want = {}
    for m in MARKETS:
        try:
            s = signal(m, sat)
            if s and abs(s["w"]) >= K:
                want[m] = s
        except Exception as e:  # noqa: BLE001 - one market failing leaves the others
            errors[m] = f"{type(e).__name__}: {e}"[:200]
    if len(errors) == len(MARKETS):
        raise RuntimeError(f"no market answered: {errors}")
    out = []
    for m, s in want.items():
        try:
            b = snapshot(m)
        except Exception as e:  # noqa: BLE001
            errors[m] = f"{type(e).__name__}: {e}"[:200]
            continue
        side = -1 if s["w"] > 0 else 1
        px = b["buy"] if side > 0 else b["sell"]
        if px is None or b["ms"] > ms_of(sat + timedelta(days=2)) + LATE_MS:
            errors[m] = "the book does not hold 10 USD" if px is None else "the book came after 00:10 UTC"
            continue
        out.append({"m": m, "side": side, "w": s["w"], "sun": s["sun"], "entry": px, "entry_ms": b["ms"],
                    "in_half_bps": b["half_bps"], "in_big_bps": b["big_bps"]})
    return out


def settle(p: dict, tue: int, book: dict | None) -> dict:
    """The position with its exit, funding and nets. book: the order book of Tuesday 00:00 UTC, None when late."""
    m, side, entry = p["m"], p["side"], p["entry"]
    lo = -(-p["entry_ms"] // MIN_MS) * MIN_MS
    bars, bar = candles(m, "1m", lo, tue), MIN_MS
    if len(bars) < 0.9 * (tue - lo) / MIN_MS:
        bars, bar = candles(m, "1h", tue - DAY_MS, tue), HOUR_MS
    if not bars:
        raise ValueError("no candle of the Monday")
    last = float(bars[-1]["c"])
    px = None if book is None else book["sell" if side > 0 else "buy"]
    late = px is None
    plain, plain_ms = (last * (1 - side * WIDE), tue) if late else (px, book["ms"])
    hit = stop_out(side, entry, bars, bar)
    out, out_ms = hit or (plain, plain_ms)
    f_all, miss = funding(m, p["entry_ms"], plain_ms, side)
    f = funding(m, p["entry_ms"], out_ms, side)[0] if hit else f_all
    gross, gross_all = side * (out / entry - 1), side * (plain / entry - 1)
    return {**p, "exit": out, "exit_ms": out_ms, "stopped": bool(hit), "late": late, "bars": f"{bar // MIN_MS}m",
            "out_half_bps": None if late else book["half_bps"], "out_big_bps": None if late else book["big_bps"],
            "fund": f, "fund_missing": miss, "net": gross + f - 2 * FEE, "net_no_stop": gross_all + f_all - 2 * FEE,
            "net_today_fees": gross + f - 2 * FEE_TODAY[m], "net_r3": side * (last / p["sun"] - 1) + f_all - R3_COST}


def lost(p: dict, tue: int) -> dict:
    """A position whose Monday cannot be read any more: booked at the fixed largest loss in every sum."""
    net = -STOP - WIDE - 2 * FEE
    return {**p, "exit": p["entry"] * (1 - p["side"] * STOP), "exit_ms": tue, "stopped": False, "late": True,
            "bars": "none", "out_half_bps": None, "out_big_bps": None, "fund": 0.0, "fund_missing": 24,
            **dict.fromkeys(("net", "net_no_stop", "net_today_fees", "net_r3"), net)}


def close_open(st: dict, now: int) -> list[str]:
    """Settle the open weekend when its Monday is over. A position whose data fail keeps its exit book and waits for
    the next run; when that one fails too (from two days on) it is booked as lost. Returns the markets that wait."""
    o = st.get("open")
    if not o:
        return []
    tue = ms_of(date.fromisoformat(o["sat"]) + timedelta(days=3))
    if now < tue:
        return []
    if now <= tue + LATE_MS:                                # the books first, all at the same moment
        for p in o["positions"]:
            try:
                b = snapshot(p["m"])
                if b["ms"] <= tue + LATE_MS:
                    p["out_book"] = b
            except Exception as e:  # noqa: BLE001 - that position leaves at the last close, marked late
                print(f"  {p['m']}: no book ({type(e).__name__}: {e})", flush=True)
    wait = []
    for i, p in enumerate(o["positions"]):
        if "exit" in p:
            continue
        base = {k: v for k, v in p.items() if k != "out_book"}
        try:
            o["positions"][i] = settle(base, tue, p.get("out_book"))
        except Exception as e:  # noqa: BLE001 - one market failing leaves the others
            print(f"  {p['m']}: not settled ({type(e).__name__}: {e})", flush=True)
            if now >= tue + 2 * DAY_MS:
                o["positions"][i] = lost(base, tue)
            else:
                wait.append(p["m"])
    if not wait:
        st["weekends"].append(o)
        st["open"] = None
    return wait


def mark_missed(st: dict, upto: date) -> None:
    """Every counted weekend from the first one to before `upto` without a record is missed."""
    have = {w["sat"] for w in st["weekends"]} | ({st["open"]["sat"]} if st.get("open") else set())
    d = date.fromisoformat(st["first"])
    while d < upto:
        if counted(d) and str(d) not in have:
            st["weekends"].append({"sat": str(d), "missed": True, "positions": []})
        d += timedelta(days=7)
    st["weekends"].sort(key=lambda w: w["sat"])


# ---------------------------------------------------------------- the registered rules

def nets(st: dict, key: str = "net", only=None) -> list[float]:
    """The weekends' equal-weight means, weekends without a position left out."""
    out = []
    for w in st["weekends"]:
        v = [p[key] for p in w["positions"] if only is None or p["m"] in only]
        if v:
            out.append(sum(v) / len(v))
    return out


def stats(x: list[float]) -> dict:
    n = len(x)
    if n < 2:
        return {"weekends": n, "mean": x[0] if x else None}
    m = sum(x) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1))
    s = sorted(x)
    return {"weekends": n, "mean": m, "t": m / (sd / math.sqrt(n)) if sd > 0 else 0.0,
            "won": sum(v > 0 for v in x) / n, "halves": [sum(x[:n // 2]) / (n // 2), sum(x[n // 2:]) / (n - n // 2)],
            "without_best": sum(s[:-1]) / (n - 1), "without_best_two": sum(s[:-2]) / (n - 2) if n > 2 else None}


def boot5(x: list[float], draws: int = 2000) -> float:
    rng = random.Random(0)
    return sorted(sum(rng.choices(x, k=len(x))) / len(x) for _ in range(draws))[int(0.05 * draws)]


def fall(x: list[float]) -> float:
    """How far the running sum stands below its highest value so far (0 at the start)."""
    c = top = 0.0
    for v in x:
        c += v
        top = max(top, c)
    return top - c


def ended(st: dict, today: date) -> str | None:
    """Why the book is over, or None: the early ends first, then the one judgement."""
    x = nets(st)
    if fall(x) >= LOSS_SUM:
        return "not passed: the sum of the weekends fell 1,500 bps or more below its peak"
    if any(p["net"] < -LOSS_ONE for w in st["weekends"] for p in w["positions"]):
        return "not passed: a position lost more than 20 %, the stop does not hold"
    if len(x) == EARLY_N and sum(x) <= 0:                   # once, at the 26th
        return f"not passed: the mean is 0 or below after {EARLY_N} weekends"
    if len(x) >= WEEKENDS:
        bad = [r["rule"] for r in judge(st) if not r["pass"]]
        return "not passed: " + "; ".join(bad) if bad else "passed: a proposal to the owner, nothing more"
    if st.get("first") and today >= date.fromisoformat(st["first"]) + timedelta(days=7 * MAX_WEEKS + 3):
        return f"not passed: fewer than {WEEKENDS} weekends after {MAX_WEEKS} weeks"
    return None


def judge(st: dict) -> list[dict]:
    x, missed = nets(st), sum(bool(w.get("missed")) for w in st["weekends"])
    s = stats(x)
    return [{"rule": k, "pass": bool(v)} for k, v in (
        ("mean weekend net above 20 bps", s["mean"] > MEAN_BAR),
        ("t above 2 and bootstrap 5th percentile above 0", s["t"] > T_BAR and boot5(x) > 0),
        ("both halves positive", min(s["halves"]) > 0),
        ("mean without the two best weekends above 0", s["without_best_two"] > 0),
        ("at most 20 % of the weekends missed", missed <= MISSED_BAR * len(st["weekends"])))]


# ---------------------------------------------------------------- the files

def _bps(v: float | None) -> float | None:
    return None if v is None else round(v * 1e4, 1)


def journal(st: dict) -> list[dict]:
    """One row a settled, missed or empty weekend, the book's numbers up to it."""
    out, eq, top, closed, n, missed, a, b = [], CASH, CASH, 0, 0, 0, [], []
    for w in st["weekends"]:
        ps = w["positions"]
        eq += ORDER_USD * sum(p["net"] for p in ps)
        top = max(top, eq)
        closed, n, missed = closed + len(ps), n + bool(ps), missed + bool(w.get("missed"))
        if ps:
            a.append(sum(p["net"] for p in ps) / len(ps))
            b.append(sum(p["net_no_stop"] for p in ps) / len(ps))
        out.append({"day": str(date.fromisoformat(w["sat"]) + timedelta(days=3)), "weekend": w["sat"],
                    "status": "missed" if w.get("missed") else "settled" if ps else "no signal",
                    "equity_usd": round(eq, 4), "dd": round(1 - eq / top, 6), "closed": closed, "open": 0,
                    "weekends": n, "missed": missed, "net_bps": _bps(sum(a) / len(a)) if a else None,
                    "net_bps_no_stop": _bps(sum(b) / len(b)) if b else None, "stopped": sum(p["stopped"] for p in ps)})
    if out:
        out[-1]["open"] = len((st.get("open") or {}).get("positions") or [])
    return out


def summary(st: dict) -> dict:
    """The report's numbers: the judged case, then the views beside it."""
    s = stats(nets(st))
    by: dict[str, list[float]] = {}
    for w in st["weekends"]:
        for p in w["positions"]:
            by.setdefault(p["m"], []).append(p["net"])
    beside = {k: stats(nets(st, key)) for k, key in (("without the stop", "net_no_stop"), ("R3's sum", "net_r3"),
                                                     ("today's fees", "net_today_fees"))}
    beside |= {"metals": stats(nets(st, only=METALS)), "energy": stats(nets(st, only=set(MARKETS) - set(METALS)))}
    return {"judged case": s, "below_peak": fall(nets(st)), "beside": beside,
            "markets": {m: {"positions": len(v), "net_bps": _bps(sum(v) / len(v))} for m, v in sorted(by.items())}}


def save(d: Path, st: dict, now: int) -> None:
    notify.write_json(d / "state.json", st)
    rows = journal(st)
    if rows:
        tmp = d / "journal.csv.tmp"
        with tmp.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            w.writerows(rows)
        tmp.replace(d / "journal.csv")
    notify.write_json(d / "latest.json", {"prereg": PREREG, "at_ms": now, "cash_usd": CASH, "first": st.get("first"),
                                          "ended": st.get("ended"), "judged_after_weekends": WEEKENDS,
                                          "open": st.get("open"), "row": rows[-1] if rows else None,
                                          "summary": summary(st)})


def run(root: Path | None = None, now: int | None = None, write: bool = True) -> dict:
    """One run: settle what is due, check the registered ends, take the weekend's positions on a Monday."""
    d = (Path(root) if root is not None else notify.data_root()) / "paper" / NAME
    now = now or notify.clock_ms()
    p = d / "state.json"
    # a record that is there but cannot be read stops the run: starting over would lose the weekends taken
    st = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"first": None, "open": None, "weekends": [],
                                                                       "ended": None}
    if st["ended"]:
        return st
    today = day_of(now)
    was_open = bool(st["open"])
    wait = close_open(st, now)
    if was_open and write:
        save(d, st, now)                                    # what is settled is kept whatever comes after
    if wait:
        raise RuntimeError(f"not settled, the next run tries again: {', '.join(wait)}")
    sat = today - timedelta(days=2)
    monday = today.weekday() == 0
    if monday and counted(sat) and st["first"] is None:
        st["first"] = str(sat)
    if st["first"]:
        mark_missed(st, sat if monday else today - timedelta(days=(today.weekday() - 5) % 7))
        st["ended"] = ended(st, today)
    if monday and counted(sat) and not st["ended"] and not (st["open"] or {}).get("sat") == str(sat) \
            and str(sat) not in {w["sat"] for w in st["weekends"]}:
        errors: dict[str, str] = {}
        if now > ms_of(today) + LATE_MS:
            st["weekends"].append({"sat": str(sat), "missed": True, "positions": []})
        else:
            try:
                pos = enter(sat, errors)
            except RuntimeError:
                if write:                                   # nothing answered: the first weekend stays on record
                    save(d, st, now)
                raise
            o = {"sat": str(sat), "positions": pos, **({"errors": errors} if errors else {})}
            if pos:
                st["open"] = o
            else:
                st["weekends"].append(o)
    if write and st["first"]:
        save(d, st, now)
    return st


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    st = run(write="--dry-run" not in argv)
    s = stats(nets(st))
    o = st["open"]
    print(f"{NAME}: first weekend {st['first'] or 'not yet'}, {s['weekends']} of {WEEKENDS} weekends with a position, "
          f"mean {_bps(s['mean'])} bps, {sum(bool(w.get('missed')) for w in st['weekends'])} missed; open: "
          + (", ".join(f"{p['m']} {'long' if p['side'] > 0 else 'short'} at {p['entry']:.6g}" for p in o["positions"])
             if o else "none") + (f"; ended, {st['ended']}" if st["ended"] else ""), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
