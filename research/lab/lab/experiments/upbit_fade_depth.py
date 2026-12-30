"""What the Upbit fade's pair costs at each order size on the recorded Hyperliquid books, and the size limit that follows
(results/upbit_fade_depth_prereg.md).

Walks the 20 levels of the coins event_books_capital matched to its 48 events by volume (perps_books/hyperliquid, 2026-11-24
to 12-29) for legs of 250 to 10,000 USD: in at the paper book's hours, out in the books of a coin 10 % or more above its price
24 hours before, BTC's leg the other way, four taker fees. A coin's limit is the largest size whose mean round trip is at
or under 40 bps; the 10th percentile over the events replaces 992 USD in the stored accounts of event_books_capital and
three_books_capital, after both have given their stored numbers again. The listing weeks of unread markets are in no set and no
price move of theirs is computed. A measurement, 0 trials: no rule, cap or paper book changes; no key, order or book.

    python -m lab.experiments.upbit_fade_depth               the one run
    python -m lab.experiments.upbit_fade_depth_check         the second program, which must agree
    python -m lab.experiments.upbit_fade_depth --report      results/upbit_fade_depth.md again from the .json
"""

from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from . import event_books_capital as eb
from . import stinkbid_capital as k
from . import stinkbid_exit_depth as xd
from . import stinkbid_s1 as s1
from . import three_books_capital as tb
from . import upbit_listing_fade as U

NAME = "upbit_fade_depth"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
MIN_US, DAY_US = s1.MIN_US, U.DAY_US

# the pre-registered numbers
FIRST, LAST = date(2026, 11, 24), date(2026, 12, 29)         # full UTC days, both included
SIZES = (250, 500, 1000, 2000, 3500, 5000, 10_000)
HOURS = (30 * MIN_US, 210 * MIN_US)                          # 00:30 to 03:30 UTC, both slots included
RISE = 0.10
FEES = 4 * 4.5
MAX_TRIP = 40.0
MIN_STRESSED, MIN_DAYS = 30, 7
LET = 0.01                                                   # beside: this share of a set's books may be not filled
STAND_IN, REAL = 2000.0, 1250.0
WEEK = (1, 8)                                                # days after d in which an unread listing's trade runs
SAMPLE, SEED = 300, 0
UNREAD = "upbit_fade_unread_events.csv"
SETS = ("hours", "stressed")


# ---------------------------------------------------------------- one book

def walk(px: list[float], sz: list[float], usd: float, mid: float) -> float:
    """Distance of the average price from the mid in bps, against us, of usd / mid walked from the best level on (bids: a
    sale, asks: a purchase); inf when the levels end first."""
    want = left = usd / mid
    paid = 0.0
    for p, s in zip(px, sz):
        if s >= left:
            return abs((paid + left * p) / want / mid - 1) * 1e4
        left, paid = left - s, paid + s * p
    return math.inf


def middle(bp: list[float] | None, ap: list[float] | None) -> float | None:
    """The mid; None for a broken book (a side missing, or crossed)."""
    return (bp[0] + ap[0]) / 2 if bp and ap and bp[0] < ap[0] else None


def sides(b: tuple) -> tuple[list[float], list[float]]:
    """The costs of selling and of buying each size on one usable book (bid_px, bid_sz, ask_px, ask_sz)."""
    m = middle(b[0], b[2])
    return [walk(b[0], b[1], u, m) for u in SIZES], [walk(b[2], b[3], u, m) for u in SIZES]


# ---------------------------------------------------------------- the sets

def in_hours(slot: int) -> bool:
    return HOURS[0] <= slot % DAY_US <= HOURS[1]


def stressed(mids: dict[int, float], slot: int) -> bool:
    """Whether the mid is 10 % or more above the one of the same slot a day before; not without one."""
    old = mids.get(slot - DAY_US)
    return old is not None and mids[slot] / old - 1 >= RISE - 1e-12


def listing_weeks(rows: list[dict], coins: set[str]) -> dict[str, dict]:
    """{recorded coin: market, d and the days d + 1 to d + 8} of the unread listings whose week touches the window."""
    out = {}
    for r in rows:
        if r["status"] not in ("event", "waits"):
            continue
        name, d = r["market"].split("-", 1)[1], date.fromisoformat(r["day"])
        lo, hi = (d + timedelta(days=x) for x in WEEK)
        for c in (name, "k" + name):
            if c in coins and hi >= FIRST and lo <= LAST:
                out[c] = {"market": r["market"], "day": d, "days": (U.pit.us_of(lo), U.pit.us_of(hi) + DAY_US)}
    return out


def measured(books: dict[int, tuple], btc: dict[int, tuple], week: tuple[int, int] | None = None) -> dict:
    """One coin's sets: slots, costs of the pair in (coin sold, BTC bought) and out (coin bought, BTC sold). btc: {slot: its two
    sides' costs}. A slot in `week` is in no set and its mid is not compared with another."""
    lo, hi = U.pit.us_of(FIRST), U.pit.us_of(LAST) + DAY_US
    mids = {t: m for t, b in books.items() if (m := middle(b[0], b[2])) is not None}
    out = {s: {"slot": [], "in": [], "out": []} for s in (*SETS, "week")}
    n = {"books": 0, "broken": 0, "no_btc": 0}
    for t in sorted(books):
        if not lo <= t < hi:
            continue
        n["books"] += 1
        if t not in mids:
            n["broken"] += 1
            continue
        if week and week[0] <= t < week[1]:
            to = ["week"] if in_hours(t) else []
        else:
            to = [s for s, on in (("hours", in_hours(t)), ("stressed", stressed(mids, t))) if on]
        if not to:
            continue
        if t not in btc:
            n["no_btc"] += 1
            continue
        sell, buy = sides(books[t])
        for s in to:
            out[s]["slot"].append(t)
            out[s]["in"].append([x + y for x, y in zip(sell, btc[t][1])])
            out[s]["out"].append([x + y for x, y in zip(buy, btc[t][0])])
    return n | {s: {"slot": np.array(v["slot"], dtype=np.int64), **{x: np.array(v[x]).reshape(-1, len(SIZES)) for x in ("in", "out")}}
                for s, v in out.items()}


def days(slot: np.ndarray) -> list[str]:
    return sorted({k.stamp(int(t))[:10] for t in slot})


def mean(cost: np.ndarray, let: float = 0.0) -> list[float]:
    """Mean cost by size: infinite with more than the share `let` of the books not filled, else over the filled ones."""
    out = []
    for v in cost.T:
        ok = v[np.isfinite(v)]
        out.append(float(ok.mean()) if len(ok) and len(v) - len(ok) <= let * len(v) else math.inf)
    return out


# ---------------------------------------------------------------- the limit

def limit(trip: list[float]) -> float:
    """The largest size whose mean round trip is at or under 40 bps, 0 when none is."""
    return float(max((u for u, x in zip(SIZES, trip) if x <= MAX_TRIP), default=0))


def enough(m: dict) -> bool:
    return len(m["stressed"]["slot"]) >= MIN_STRESSED and len(days(m["hours"]["slot"])) >= MIN_DAYS


def coin_of(m: dict) -> dict:
    """One coin's record: its sets, mean costs, round trips and limits, None where it has none of its own."""
    h, s = m["hours"], m["stressed"]
    into, out, calm = mean(h["in"]), mean(s["out"]), mean(h["out"])
    trip = [FEES + a + b for a, b in zip(into, out)]
    full = enough(m)
    lim = limit(trip) if full else None
    empty = {"in": np.isinf(h["in"]).sum(0).tolist(), "out": np.isinf(s["out"]).sum(0).tolist()}
    i = None if lim is None or lim == SIZES[-1] else SIZES.index(int(lim)) + 1 if lim else 0
    return {**{x: m[x] for x in ("books", "broken", "no_btc")}, "hours": {"books": len(h["slot"]), "days": len(days(h["slot"]))},
            "stressed": {"books": len(s["slot"]), "days": days(s["slot"])}, "in": into, "out": out, "calm_out": calm, "trip": trip,
            "unfilled": empty, "limit": lim, "ends_by": None if i is None else "book" if empty["in"][i] + empty["out"][i] else "cost",
            "limit_calm": limit([FEES + a + b for a, b in zip(into, calm)]) if full else None,
            "limit_let": limit([FEES + a + b for a, b in zip(mean(h["in"], LET), mean(s["out"], LET))]) if full else None}


def study_limit(events: list[dict], lims: dict[str, float | None], old: float, fill: bool = False) -> float:
    """The 10th percentile over the events: each weighs 1, shared by its coins that have a limit (fill: `old` for the
    others); `old` for an event without any."""
    v, w = [], []
    for e in events:
        x = [lims.get(c) for c in e["coins"]]
        x = [old if y is None else y for y in x] if fill else [y for y in x if y is not None] or [old]
        v += x
        w += [1 / len(x)] * len(x)
    return eb.quantile(np.array(v), np.array(w), 0.1)


def shares(events: list[dict], lims: dict[str, float | None]) -> list[list]:
    """[limit, share of the events' weight at it, its coins, events with such a coin], smallest limit first: where the percentile
    falls. Added after the run, decides nothing."""
    out: dict[float, list] = {}
    for e in events:
        own = [c for c in e["coins"] if lims.get(c) is not None]
        for c in own:
            o = out.setdefault(lims[c], [0.0, set(), set()])
            o[0] += 1 / len(own) / len(events)
            o[1].add(c)
            o[2].add(e["market"])
    return [[v, w, sorted(c), sorted(m)] for v, (w, c, m) in sorted(out.items())]


def by_event(events: list[dict], lims: dict[str, float | None], old: float) -> float:
    """numpy's 10th percentile over the events' medians."""
    return float(np.quantile([np.median([y for c in e["coins"] if (y := lims.get(c)) is not None] or [old]) for e in events], 0.1))


def reading(v: float) -> str:
    return "the limit was the stand-in" if v >= STAND_IN else "the limit is real" if v < REAL else "in between"


# ---------------------------------------------------------------- the stored numbers again

def needs_three(c: dict, books: list[str], split: dict, limit: dict[str, float], fx: float) -> dict:
    share = {"bids": split["bids"], "fade": split["fade"], "m4": tb.CAP * split["m4"]}
    return tb.needs(c, {b: share[b] for b in books}, {b: limit[b] for b in books}, fx)


def stored_again(root: Path, hist: Path, one: dict, three: dict) -> dict[str, float]:
    """Both studies' stored numbers with 992 USD: how far each part is away, or a stop."""
    study = json.loads((RESULTS / f"{U.NAME}.json").read_text(encoding="utf-8"))["events"]
    events, _ = eb.fades_of(root, study)
    d = {e["market"]: date.fromisoformat(e["day"]) for e in events}
    depth = eb.stand_in(events, {e["market"]: eb.median_volume(root, e["perp"], d[e["market"]]) for e in events}, eb.recorded(root))
    out = {"depth": xd.apart(xd.plain(depth), one["depth"], f"{eb.NAME}.depth")}
    every = eb.rebuilt(hist)
    check = {s: eb.same_fills(every, RESULTS / f"{s}.json", cs) for s, cs in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", eb.x17.COINS))}
    xd.apart(xd.plain(check), one["check"], f"{eb.NAME}.check")
    out["one"] = tb.stored_again(eb.window(every), events, one)
    fills, _ = tb.reached(every, root, hist)
    D = {"n": (eb.CUT - eb.LO) // MIN_US, "fills": eb.window(fills), "events": events, "limit": three["limit"], "fx": three["eurusd"]}
    apart, again = [], []
    with mock.patch.dict(eb.COST, bids=k.COSTS[tb.BID_COST]):
        for c in three["cells"]:
            split = next(x for x in three["split"] if x["leverage"] == c["leverage"])
            for s, x in c["cells"].items():
                n = needs_three(x, s.split("+"), split, three["limit"], three["eurusd"])
                apart.append(xd.apart(xd.plain(n), x["needs"], f"{tb.NAME}.{c['leverage']}x.{c['case']}.{s}.needs"))
                if c["case"] == "stored" and "m4" not in s:
                    got = tb.cell(tuple(s.split("+")), c["leverage"], D, split, "stored")
                    again.append(xd.apart(xd.plain(got), x, f"{tb.NAME}.{c['leverage']}x.{s}"))
    return out | {"three_needs": max(apart), "three_cells": max(again), "three_rebuilt": len(again)}


def up_to(c: dict, needs: dict, limit: dict[str, float]) -> dict:
    """Where the fade's limit and the first limit bind and the income a month up to there, before tax. needs: the
    study's own with this limit."""
    first = needs["room_eur"][needs["first"]]
    return {"limit": limit["fade"], "fade_eur": needs["room_eur"]["fade"], "first": needs["first"], "first_eur": first,
            "mean": first * c["net_year"] / 12, "lower": first * k.lower_year(c["weeks"]) / 12}


def accounts(one: dict, three: dict, new: float) -> list[dict]:
    """Every stored account with the fade in it, with 992 USD and with the new limit."""
    rows = []

    def add(study, books, lev, case, c, needs, lim):
        w = {x: up_to(c, needs(l), l) for x, l in (("old", lim), ("new", lim | {"fade": new}))}
        rows.append({"study": study, "books": books, "leverage": lev, "case": case, "net_year": c["net_year"],
                     "lower_year": k.lower_year(c["weeks"]), "liquidations": c["liquidations"], **w})
    for c in one["cells"]:
        for b, s in (("fade", "fade"), ("pair", "bids+fade")):
            add(eb.NAME, s, c["leverage"], None, c[b], lambda l, x=c[b]: eb.needs(x, l, one["eurusd"]), one["limit"])
    for c in three["cells"]:
        split = next(x for x in three["split"] if x["leverage"] == c["leverage"])
        for s, x in c["cells"].items():
            if "fade" in s.split("+") and ("m4" in s or c["case"] == "stored"):
                add(tb.NAME, s, c["leverage"], c["case"] if "m4" in s else None, x,
                    lambda l, x=x, s=s, p=split: needs_three(x, s.split("+"), p, l, three["eurusd"]), three["limit"])
    return rows


# ---------------------------------------------------------------- the run

def load(root: Path, coins: set[str]) -> dict[str, dict[int, tuple]]:
    """{coin: {slot: (bid_px, bid_sz, ask_px, ask_sz)}} of the window and the day before it."""
    import polars as pl
    out: dict[str, dict[int, tuple]] = {}
    d = FIRST - timedelta(days=1)
    while d <= LAST:
        df = (pl.scan_parquet(root / "perps_books/hyperliquid" / f"{d}.parquet").filter(pl.col("coin").is_in(sorted(coins)))
              .select("coin", "slot_us", "bid_px", "bid_sz", "ask_px", "ask_sz").collect())
        for c, t, *b in df.iter_rows():
            out.setdefault(c, {})[t] = tuple(x or [] for x in b)
        d += timedelta(days=1)
    return out


def recorded_coins(root: Path) -> set[str]:
    import polars as pl
    files = [root / "perps_books/hyperliquid" / f"{FIRST + timedelta(days=i)}.parquet" for i in range((LAST - FIRST).days + 1)]
    return set(pl.concat([pl.scan_parquet(p).select("coin") for p in files]).unique().collect()["coin"])


def sample(books: dict[str, dict[int, tuple]], got: dict[str, dict]) -> list[dict]:
    """Books of both sets drawn with a fixed seed, with the coin's own two costs, for the second program."""
    pool = sorted({(c, int(t)) for c, m in got.items() for s in SETS for t in m[s]["slot"]})
    pick = np.random.default_rng(SEED).choice(len(pool), min(SAMPLE, len(pool)), replace=False)
    return [{"coin": c, "slot": t, "sell": sell, "buy": buy} for c, t in (pool[i] for i in sorted(pick)) for sell, buy in [sides(books[c][t])]]


def listing(m: dict, w: dict) -> dict:
    """An unread listing's books in the paper book's hours of d + 1 and d + 8: costs of the pair, no price."""
    out = {"market": w["market"], "day": str(w["day"])}
    for x, after in zip(("in", "out"), WEEK):
        on = m["week"]["slot"] // DAY_US * DAY_US == U.pit.us_of(w["day"] + timedelta(days=after))
        out[x] = {"books": int(on.sum()), "cost": mean(m["week"][x][on]), "unfilled": np.isinf(m["week"][x][on]).sum(0).tolist()}
    return out


def total(coins: dict[str, dict], got: dict[str, dict]) -> dict:
    out = {}
    for s in SETS:
        on = {c: got[c][s]["slot"] for c in coins if len(got[c][s]["slot"])}
        out[s] = {"books": sum(map(len, on.values())), "coins": len(on), "days": len(days(np.concatenate(list(on.values())))) if on else 0,
                  "coin_days": sum(len(days(v)) for v in on.values())}
    return out


def run(root: Path, hist: Path) -> dict:
    one, three = (json.loads((RESULTS / f"{x}.json").read_text(encoding="utf-8")) for x in (eb.NAME, tb.NAME))
    check = stored_again(root, hist, one, three)                  # stops the run before any book is walked at a size
    events, old = one["depth"]["events"], one["limit"]["fade"]
    comparable = {c for e in events for c in e["coins"]}
    have = recorded_coins(root)
    judged = {e["market"].split("-", 1)[1]: e["market"] for e in U.read_events() if e["status"] == "event"}
    past = {c: judged[n] for c in have for n in (c, c[1:] if c[0] == "k" else c) if n in judged}
    with (RESULTS / UNREAD).open(encoding="utf-8", newline="") as fh:
        weeks = listing_weeks(list(csv.DictReader(fh)), have)
    books = load(root, comparable | set(past) | set(weeks) | {"BTC"})
    btc = {t: sides(b) for t, b in books["BTC"].items() if middle(b[0], b[2]) is not None}
    got = {c: measured(books[c], btc, weeks[c]["days"] if c in weeks else None) for c in sorted(comparable | set(past) | set(weeks))}
    coins = {c: coin_of(m) for c, m in got.items() if c in comparable or c in past}
    main = {c: coins[c] for c in sorted(comparable)}
    lims = {x: {c: o[x] for c, o in main.items()} for x in ("limit", "limit_calm", "limit_let")}
    new = study_limit(events, lims["limit"], old)
    beside = {"calm": study_limit(events, lims["limit_calm"], old), "let": study_limit(events, lims["limit_let"], old),
              "median": by_event(events, lims["limit"], old), "old_for_none": study_limit(events, lims["limit"], old, fill=True)}
    own = {c: o["limit"] for c, o in coins.items() if c in past}
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trials": 0, "check": check, "sizes": SIZES,
            "old": old, "new": new, "reading": reading(new), "beside": {x: {"limit": v, "reading": reading(v)} for x, v in beside.items()},
            "events": {"n": len(events), "none": sum(all(lims["limit"][c] is None for c in e["coins"]) for e in events),
                       "least_coins": min(sum(lims["limit"][c] is not None for c in e["coins"]) for e in events)},
            "shares": shares(events, lims["limit"]), "sets": {"comparable": total(main, got), "past": total({c: coins[c] for c in past}, got)},
            "coins": main, "past": {c: {"market": past[c], "limit": own[c], **{x: coins[c][x] for x in ("hours", "stressed", "trip", "unfilled")}}
                                    for c in sorted(past)},
            "listings": [listing(got[c], w) for c, w in sorted(weeks.items(), key=lambda x: x[1]["day"])],
            "accounts": accounts(one, three, new), "sample": sample(books, {c: got[c] for c in main})}


# ---------------------------------------------------------------- the results file

BOOKS = {"fade": "fade alone", "bids+fade": "bids and fade", "fade+m4": "fade and M4", "bids+fade+m4": "all three"}
WHO = {"bids": "the bids", "fade": "the fade", "m4": "M4"}


def _c(x) -> str:
    return "not filled" if x is None or not math.isfinite(x) else f"{x:.1f}"


def _lim(v) -> str:
    return "none" if v is None else f"at least {v:,.0f}" if v == SIZES[-1] else f"under {SIZES[0]}" if v == 0 else f"{v:,.0f}"


def _row(o: dict, study: str, books: str, lev: int, case: str | None) -> dict:
    return next(r for r in o["accounts"] if (r["study"], r["books"], r["leverage"], r["case"]) == (study, books, lev, case))


def _change(r: dict) -> str:
    a, b = r["old"], r["new"]
    return (f"the fade's limit binds from {b['fade_eur']:,.0f} EUR instead of {a['fade_eur']:,.0f}; {WHO[b['first']]} bind{'' if b['first'] == 'bids' else 's'} "
            f"first, from {b['first_eur']:,.0f} EUR, and up to there {b['mean']:,.0f} EUR a month from the mean and {b['lower']:,.0f} at the lower end "
            f"(before {WHO[a['first']]}, {a['first_eur']:,.0f} EUR, {a['mean']:,.0f} and {a['lower']:,.0f})")


def words(o: dict) -> list[str]:
    """The result in plain sentences, every number from the stored result."""
    s, b, cs = o["sets"]["comparable"], o["beside"], o["coins"]
    own = {c: v["limit"] for c, v in cs.items() if v["limit"] is not None}
    tag = lambda x: f"{_lim(b[x]['limit'])} USD (\"{b[x]['reading']}\")"                                       # noqa: E731
    out = [f"- The study's limit goes from {o['old']:,.0f} to **{_lim(o['new'])} USD** a leg, the 10th percentile over {o['events']['n']} events: "
           f"**{o['reading']}**.",
           f"- **What it rests on.** Stressed: {s['stressed']['books']:,} books of {s['stressed']['coins']} coins on {s['stressed']['days']} days, "
           f"{s['stressed']['coin_days']} coin days in all. Trading hours: {s['hours']['books']:,} books of {s['hours']['coins']} coins on "
           f"{s['hours']['days']} days. {len(own)} of {len(cs)} coins have a limit of their own; every event has at least {o['events']['least_coins']} "
           "of them among its five.",
           f"- Beside it, not deciding: with a calm exit {tag('calm')}; with 1 % of the books allowed not to hold the size {tag('let')}; one median an "
           f"event {tag('median')}; with {o['old']:,.0f} USD for the coins without a limit {tag('old_for_none')}."]
    thin = [x for x in o["shares"] if x[0] < STAND_IN]
    if thin:
        under = sum(x[1] for x in thin if x[0] < o["new"])
        out.append(f"- **It hangs on a few thin coins** (looked at after the run, decides nothing). {', '.join(c for x in thin for c in x[2])} are the only "
                   f"coins under {STAND_IN:,.0f} USD and hold {sum(x[1] for x in thin):.1%} of the events' weight; the 10th percentile falls among them, and "
                   f"{under:.1%} lie under the {o['new']:,.0f} USD. The other {1 - sum(x[1] for x in thin):.1%} carry 2,000 USD or more. A little less weight on these "
                   f"coins would read \"{reading(STAND_IN)}\", a little more would give a still smaller limit.")
    none = next((x for x in o["shares"] if x[0] == 0), None)
    if none:
        dear, short = ([c for c in none[2] if cs[c]["ends_by"] == w] for w in ("cost", "book"))
        held = ", ".join(f"{c} ({cs[c]['unfilled']['in'][0] + cs[c]['unfilled']['out'][0]})" for c in short) or "none"
        out.append(f"- **No size passes for {', '.join(none[2])}**, not even {SIZES[0]} USD: by the mean cost {', '.join(dear) or 'none'}, because of books that "
                   f"did not hold it {held}. They stand beside "
                   f"{len(none[3])} of the {o['events']['n']} events, for which {MAX_TRIP:.0f} bps may have been too kind.")
    ends = [c for c in own if cs[c]["ends_by"] == "book"]
    out.append(f"- In {len(ends)} of the {sum(v['ends_by'] is not None for v in cs.values())} coins whose limit is under {SIZES[-1]:,} USD the next size "
               "fails because at least one book did not hold it, not by the mean cost. The recorder keeps 20 levels, so there the limit is a lower bound. "
               f"Of the coins under 2,000 USD that is {', '.join(c for c in ends if own[c] < 2000) or 'none'}; the others end at the cost.")
    low = sorted((v, c) for c, v in own.items() if v < 2000)
    out.append(f"- Under 2,000 USD: {', '.join(f'{c} {_lim(v)}' for v, c in low) or 'none'}.")
    for lev in tb.LEVERAGE:
        out.append(f"- {lev}x, `{eb.NAME}`, bids and fade: {_change(_row(o, eb.NAME, 'bids+fade', lev, None))}.")
        out.append(f"- {lev}x, `{tb.NAME}`, all three, M4 halved: {_change(_row(o, tb.NAME, 'bids+fade+m4', lev, 'halved'))}.")
    return out


def markdown(o: dict) -> str:
    ck, rec = o["check"], [f"{x['market'][4:]} (listed {x['day']})" for x in o["listings"]]
    out = ["# The Upbit fade: the order size limit from recorded Hyperliquid books, result", "",
           "**No listing week is recorded yet by the collector made for it (`upbit_quotes` still waits for one), so this is measured on comparable coins "
           "in ordinary weeks. It proposes no real money and no larger order.** The paper book, its rule and its caps stay as they are."
           + (f" The general recorder did run through the weeks of {', '.join(rec)}; they belong to the unread look (`results/upbit_fade_unread.md`), are in none "
              "of the sets, and only their costs are shown, apart." if rec else ""), "",
           f"**Reading: {o['reading']}.** The limit goes from {o['old']:,.0f} to {_lim(o['new'])} USD a leg.", "",
           f"Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, a second program `lab.experiments.{NAME}_check`, tests "
           f"`tests/test_{NAME}.py`. Generated {o['generated']}. Books of the full days {FIRST} to {LAST}. 0 trials: a cost measurement on events already "
           "counted.", "", "## In words", "", *words(o), "", "## In the accounts, before tax", "",
           "Only the fade's limit changes; the stored returns, shares and other limits stay. Income: EUR a month up to the first limit, mean / lower end. "
           "**Arithmetic, not a plan**: it applies a month of ordinary books to stored returns.", ""]
    out += k._tab(["account", "books", "leverage", "M4", "net a year per 100, mean / lower end", "fade binds from EUR, before", "after",
                   "first limit before, EUR", "income", "first limit after, EUR", "income"],
                  [[f"`{r['study']}`", BOOKS[r["books"]], f"{r['leverage']}x", r["case"] or "-", f"{r['net_year'] * 100:.2f} / {r['lower_year'] * 100:.2f}",
                    f"{r['old']['fade_eur']:,.0f}", f"{r['new']['fade_eur']:,.0f}",
                    *(y for w in ("old", "new") for y in (f"{WHO[r[w]['first']]}, {r[w]['first_eur']:,.0f}", f"{r[w]['mean']:,.0f} / {r[w]['lower']:,.0f}"))]
                   for r in o["accounts"]])
    head = [f"{u:,} USD" for u in SIZES]

    def trips(v):
        if not v["stressed"]["books"]:
            return ["-"] * len(SIZES)
        return [_c(t) if math.isfinite(t) else f"{a + b} not filled" for t, a, b in zip(v["trip"], v["unfilled"]["in"], v["unfilled"]["out"])]
    out += ["", "## The size limit per comparable coin", "",
            f"Mean round trip of the pair in bps: {FEES:.0f} of fees, in at 00:30 to 03:30 UTC, out in the stressed books; the limit is the largest size at or "
            f"under {MAX_TRIP:.0f}. \"n not filled\": so many books of the two sets did not hold the size. "
            f"No limit of its own: under {MIN_STRESSED} stressed books or {MIN_DAYS} days.", ""]
    out += k._tab(["coin", "books in hours", "stressed books", "days", *head, "limit USD", "ends by", "limit, calm exit", "limit, 1 % not filled allowed"],
                  [[c, v["hours"]["books"], v["stressed"]["books"], len(v["stressed"]["days"]), *trips(v), _lim(v["limit"]), v["ends_by"] or "-",
                    _lim(v["limit_calm"]), _lim(v["limit_let"])] for c, v in o["coins"].items()])
    p = o["sets"]["past"]
    out += ["", "## Past event coins that are recorded, apart", "",
            f"Not deciding. {len(o['past'])} coins with a judged event, books of the same days and not of their listing weeks; stressed: "
            f"{p['stressed']['books']:,} books of {p['stressed']['coins']} coins on {p['stressed']['days']} days.", ""]
    out += k._tab(["coin", "event", "stressed books", "days", *head, "limit USD"],
                  [[c, v["market"], v["stressed"]["books"], len(v["stressed"]["days"]), *trips(v), _lim(v["limit"])] for c, v in o["past"].items()])
    out += ["", "## The listing weeks the general recorder ran through, apart", "",
            "Costs only, bps, without fees: the pair in on d + 1 and out on d + 8, 00:30 to 03:30 UTC. No price move of these markets was computed, so it is "
            "not said whether any of them was in a squeeze. Too few to say anything.", ""]
    rows = []
    for x in o["listings"]:
        for w, name in (("in", "in, d + 1"), ("out", "out, d + 8")):
            n = x[w]["books"]
            rows.append([x["market"], x["day"], name, n, *([_c(v) if math.isfinite(v) else f"{u} not filled" for v, u in zip(x[w]["cost"], x[w]["unfilled"])]
                                                          if n else ["-"] * len(SIZES))])
    out += k._tab(["market", "d", "side", "books", *head], rows) if rows else ["None."]
    broken = {c: v["broken"] for c, v in o["coins"].items() if v["broken"]}
    out += ["", "## Checks", "",
            f"- With 992 USD the stored numbers came back first. `{eb.NAME}`: the depth of every event {ck['depth']:.1g}, all fills equal, all cells "
            f"{ck['one']:.1g} (largest relative differences). `{tb.NAME}`: the {ck['three_rebuilt']} cells without M4 rebuilt {ck['three_cells']:.1g}, needs, orders "
            f"and limits of all cells from the stored weeks {ck['three_needs']:.1g}. M4's own path was not fitted again.",
            f"- Broken books among the comparable coins: {', '.join(f'{c} {n}' for c, n in broken.items()) or 'none'}; books of a set without a usable BTC book in "
            f"the same slot: {sum(v['no_btc'] for v in o['coins'].values())}.",
            f"- After the run: the second program, which shares no code with this one, walks the {len(o['sample'])} sampled books to the same costs on both sides "
            "(largest difference under 1e-10 bps) and gives every coin's limit and the study's again.", "",
            "## Limits of this measurement", "",
            "- Comparable coins, not listing weeks. A listing week's book can be deeper or thinner.",
            "- One book every 5 minutes: the seconds in which a squeeze empties the asks are mostly missed, and a shown quote can be pulled.",
            "- Stressed is 10 % in 24 hours, on one month. The fade's worst event more than doubled.",
            "- After a rise the short is worth more than N, so buying it back is a larger order than the size walked here.",
            f"- Nothing above {SIZES[-1]:,} USD was walked.", ""]
    return "\n".join(out)


def _plain(x):
    """json without NaN or infinity: an order not filled is null."""
    if isinstance(x, dict):
        return {a: _plain(b) for a, b in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return None if isinstance(x, float) and not math.isfinite(x) else x


def _back(o: dict) -> dict:
    """The stored nulls among the costs as infinity again."""
    inf = lambda v: [math.inf if x is None else x for x in v]                                                   # noqa: E731
    for v in (*o["coins"].values(), *o["past"].values()):
        for x in ("in", "out", "calm_out", "trip"):
            if x in v:
                v[x] = inf(v[x])
    for v in o["listings"]:
        for x in ("in", "out"):
            v[x]["cost"] = inf(v[x]["cost"])
    return o


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        o = run(data.ROOT, data.ROOT / "hist" / "binance_spot" / "klines_1m")
        out.write_text(json.dumps(_plain(o), indent=1, default=float, allow_nan=False), encoding="utf-8")
    md = markdown(_back(json.loads(out.read_text(encoding="utf-8"))))
    (RESULTS / f"{NAME}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
