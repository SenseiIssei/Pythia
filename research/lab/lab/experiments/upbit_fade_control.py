"""Does the Upbit listing add anything to the fade? The 95 events against perps of the same size, and a late entry.

Pre-registered in results/upbit_fade_control_prereg.md; events in results/upbit_listing_fade_events.csv, results in
results/upbit_fade_control.md and .json. The trade, its costs, funding, hold and BTC leg are upbit_listing_fade's.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.upbit_fade_control [--no-register]     the one run
    python -m lab.experiments.upbit_fade_control --report       results/upbit_fade_control.md again from the .json

Reads the stored files only (<data>/hist/binance_um, hist/binance_spot/klines_1h), everything cut at 2026-07-01 00:00
UTC (the lockbox is not read). Stops before any control unless all 95 events give the stored returns within 1e-9. One
counted trial, registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics, universe
from ..collect import pit
from . import director_common as dc
from . import upbit_listing_fade as U

NAME = "upbit_fade_control"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
STORED = RESULTS / f"{U.NAME}.json"
SAME = 1e-9
K, NEAR = 5, 30                                 # controls an event; days either side of d without a won listing
HOUR_US = 3_600_000_000
BAR = {"mean": 0.0150, "t": 2.0}
# Perps that follow a price outside crypto, or an index: by hand, those old enough by the last event.
OUTSIDE = frozenset((
    "BTCDOM DEFI FOOTBALL BLUEBIRD XAU XAG XPT XPD COPPER BZ CL NATGAS TSLA INTC HOOD PLTR COIN CRCL MSTR AMZN EWY EWJ "
    "PAYP NVDA GOOGL META TSM AAPL QQQ SPY MU SNDK AVGO BABA MSFT AMD USAR QCOM MRVL LITE DIS CSCO ORCL UBER HD SOXL"
).split())
NEVER = frozenset(f"{b}USDT" for b in {"BTC"} | OUTSIDE | universe.NOT_COINS | set(U.PEGGED))
SPOT_ALIAS = {"RAYSOL": "RAY"}                  # the perp's ticker where the spot market kept the coin's own
PARTS = ("coin_px", "btc_px", "f_coin", "f_btc", "cost")
TRIALS = [{"id": f"hand:{NAME}:diff", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the data

def quote_volumes(root: Path, symbol: str, cut: int = U.CUT_US) -> dict[date, float]:
    """The perp's daily quote volume before the lockbox (upbit_listing_fade.bars does not carry it)."""
    files = sorted((root / "hist/binance_um/klines_1d" / f"symbol={symbol}").glob("*.parquet"))
    df = pl.concat([pl.read_parquet(p, columns=["open_time_us", "quote_volume"]) for p in files])
    df = df.filter(pl.col("open_time_us") + U.DAY_US <= cut).unique("open_time_us", keep="first")
    return {pit.day_of(t): q for t, q in df.iter_rows()}


def panel(root: Path, cut: int = U.CUT_US) -> dict[str, dict]:
    """{perp: bars, funding, quote volume by day} of every stored USDT perp with a bar before the lockbox (`cut` is
    upbit_fade_unread's)."""
    out = {}
    for p in sorted((root / "hist/binance_um/klines_1d").glob("symbol=*USDT")):
        s = p.name.split("=", 1)[1]
        b = U.bars(root, s, cut=cut) if any(p.glob("*.parquet")) else pl.DataFrame()
        if b.height:
            f = U.funding(root, s, cut)
            out[s] = {"bars": b, "funding": f, "qv": quote_volumes(root, s, cut), "first": b["day"][0], "last": b["day"][-1],
                      "close": dict(zip(b["day"].to_list(), b["close"].to_list())),
                      "paid": {pit.day_of(ts - 1) for ts, _ in f}}       # a settlement at 24:00 belongs to its day
    return out


def listed(root: Path, table: list[dict]) -> list[tuple[date, set[str]]]:
    """Every won market's day and its perps, a renamed coin's old ticker with them; days only, the unread ones' too."""
    out = []
    for r in table:
        c = r["market"].split("-", 1)[1]
        out.append((date.fromisoformat(r["day"]),
                    set(U.symbols_of(root, c)) | ({f"{U.RENAMED[c]}USDT"} if c in U.RENAMED else set())))
    return out


# ---------------------------------------------------------------- the controls

def size(x: dict, d: date) -> float:
    """Median daily quote volume from d - 30 to d - 1."""
    return float(np.median([x["qv"].get(d - timedelta(days=i), 0.0) for i in range(1, U.MIN_AGE + 1)]))


def jump(x: dict, btc: dict, d: date) -> float:
    """The return of day d minus BTC's."""
    e = d - timedelta(days=1)
    return x["close"][d] / x["close"][e] - btc["close"][d] / btc["close"][e]


def candidates(P: dict[str, dict], d: date, near: list[tuple[date, set[str]]]) -> list[str]:
    """The perps that may serve as a control for day d. Looks at d and before, but for the listing days in `near`."""
    out = NEVER.union(*[s for x, s in near if abs((x - d).days) <= NEAR])
    return [s for s, x in P.items() if s not in out and x["first"] <= d - timedelta(days=U.MIN_AGE) and x["last"] >= d
            and d in x["paid"] and U.broken(x["bars"], d) is None]


def match(P: dict[str, dict], perp: str, d: date, cand: list[str]) -> dict[str, list[dict]]:
    """The K candidates closest to the event's perp: a by volume, b by volume and the return of day d. Ties: by name."""
    btc = P["BTCUSDT"]
    v = np.array([math.log(size(P[s], d) / size(P[perp], d)) for s in cand])
    j = np.array([jump(P[s], btc, d) for s in cand])
    y = j - jump(P[perp], btc, d)
    both = np.sqrt((v / v.std(ddof=1)) ** 2 + (y / y.std(ddof=1)) ** 2)
    pick = {k: sorted(range(len(cand)), key=lambda i, w=w: (w[i], cand[i]))[:K]
            for k, w in (("a", np.abs(v)), ("b", both))}
    return {k: [{"perp": cand[i], "size": math.exp(v[i]), "jump": float(j[i])} for i in ix] for k, ix in pick.items()}


def control(P: dict[str, dict], c: dict, d: date, last: date = U.LAST_EXIT) -> dict:
    """One control's trade, the event's own in everything."""
    x, btc = P[c["perp"]], P["BTCUSDT"]
    ev = {"market": c["perp"], "day": str(d), "hyperliquid": "", "kraken": ""}
    t = U.trade(ev, (x["bars"], x["funding"]), (btc["bars"], btc["funding"]), last=last)
    w = x["bars"].filter((pl.col("day") >= d) & (pl.col("day") <= date.fromisoformat(t["exit"])))
    gap = (w["open"][1:] / w["close"][:-1]).log().abs()
    held = (date.fromisoformat(t["exit"]) - d).days
    return {**c, **{k: t[k] for k in ("net", *PARTS, "why")}, "broke": bool(len(gap) and gap.max() > math.log(U.BREAK)),
            "unpaid": sum(d + timedelta(days=i) not in x["paid"] for i in range(1, held + 1))}


def minus(t: dict, ctl: list[dict]) -> dict:
    """The event less the mean of its controls, as a row upbit_listing_fade.summary reads."""
    m = {k: float(np.mean([c[k] for c in ctl])) for k in ("net", *PARTS)}
    return {**t, **{k: t[k] - m[k] for k in m}}


# ---------------------------------------------------------------- the late entry, on spot

def spot_bars(root: Path, symbol: str, d: date) -> dict[int, float]:
    """{close time in us: close} of the stored spot hours with volume from d to d + 7, before the lockbox."""
    z = d + timedelta(days=U.HOLD)
    base = root / "hist/binance_spot/klines_1h" / f"symbol={symbol}"
    files = [p for m in sorted({f"{d:%Y-%m}", f"{z:%Y-%m}"}) for p in sorted(base.glob(f"{m}*.parquet"))]
    if not files:
        return {}
    df = pl.concat([pl.read_parquet(p, columns=["open_time_us", "close", "volume"]) for p in files])
    end = min(pit.us_of(z) + U.DAY_US, U.CUT_US)
    df = df.filter((pl.col("open_time_us") >= pit.us_of(d)) & (pl.col("open_time_us") + HOUR_US <= end)
                   & (pl.col("volume") > 0)).unique("open_time_us", keep="first").sort("open_time_us")
    return {t + HOUR_US: c for t, c in df.select("open_time_us", "close").iter_rows()}


def daily(h: dict[int, float]) -> dict[date, float]:
    """The last close of each day."""
    return {pit.day_of(t - 1): h[t] for t in sorted(h)}


def spot_symbol(coin: str) -> str:
    b = U.ALIAS.get(coin, coin)
    return f"{SPOT_ALIAS.get(b, b)}USDT"


def uncovered(ev: dict, h: dict[int, float], perp_close: float) -> str | None:
    """Why the event cannot be entered on spot at both times, or None."""
    d, coin = date.fromisoformat(ev["day"]), ev["market"].split("-", 1)[1]
    t0 = pit.us_of(d) + U.DAY_US
    if not h:
        return "no spot bars"
    if t0 not in h or t0 + HOUR_US not in h:
        return "no spot bar at the entry"
    if abs(math.log(h[t0] / (perp_close / U.multiple(ev["perp"], coin)))) > math.log(U.CLASH):
        return "another coin's price"
    return None


def spot_trade(d: date, late: bool, coin: tuple[dict, list], btc: tuple[dict, list]) -> dict:
    """The trade at spot prices from the daily close of d or one hour later; the perps' settlements after the entry."""
    t = pit.us_of(d) + U.DAY_US + (HOUR_US if late else 0)
    x = max(coin[0])
    end = pit.day_of(x - 1)

    def leg(h: dict[int, float], rates: list) -> tuple[float, float]:
        c = daily(h)
        return h[x] / h[t] - 1, U.fund_sum([r for r in rates if r[0] > t], c, d, end) * c[d] / h[t]
    (px, f), (bpx, bf) = leg(*coin), leg(*btc)
    return {"coin_px": -px, "btc_px": bpx, "f_coin": f, "f_btc": -bf, "cost": -U.COST,
            "net": -px + bpx + f - bf - U.COST}


def late_entry(root: Path, P: dict[str, dict], events: list[dict], perp_net: dict[str, float]) -> dict:
    rows, out = [], []
    for e in events:
        d, x = date.fromisoformat(e["day"]), P[e["perp"]]
        h = spot_bars(root, spot_symbol(e["market"].split("-", 1)[1]), d)
        why = uncovered(e, h, x["close"][d])
        if why:
            out.append({"market": e["market"], "day": e["day"], "reason": why})
            continue
        b, legs = spot_bars(root, "BTCUSDT", d), (x["funding"], P["BTCUSDT"]["funding"])
        close, late = (spot_trade(d, k, (h, legs[0]), (b, legs[1])) for k in (False, True))
        rows.append({"market": e["market"], "day": e["day"], "close": close["net"], "late": late["net"],
                     "perp": perp_net[e["market"]], "net": late["net"] - close["net"]})
    one = lambda k: U.brief([{"net": r[k]} for r in rows])  # noqa: E731
    return {"events": len(events), "covered": len(rows), "left_out": out, "rows": rows, "close": one("close"),
            "late": one("late"), "perp": one("perp"), "diff": one("net")}


# ---------------------------------------------------------------- the run

def reading(s: dict) -> dict:
    h = [x["mean"] for x in s["halves"]]
    rules = [("mean difference above 150 bps", s["mean"] > BAR["mean"]), ("t above 2", (s["t"] or 0) > BAR["t"]),
             ("month bootstrap 5 % bound above 0", s["boot5"] > 0), ("both halves above 0", len(h) == 2 and min(h) > 0)]
    return {"verdict": "pass" if all(v for _, v in rules) else "fail",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules]}


def reproduce(rows: list[dict], stored: list[dict]) -> float:
    """The largest difference to the first study's stored events; the run stops above SAME or on another set."""
    old = {r["market"]: r for r in stored}
    if len(rows) != len(old) or {r["market"] for r in rows} != set(old):
        raise SystemExit(f"{len(rows)} events against {len(old)} stored, the run stops")
    w = max(abs(r[k] - old[r["market"]][k]) for r in rows for k in ("net", *PARTS))
    if not w <= SAME:
        raise SystemExit(f"the events differ from the stored returns by up to {w:.3g}, the run stops")
    return w


def group(rows: list[dict], k: str) -> dict:
    """The difference of every event to its controls of kind k, and what the controls did."""
    diff = [minus(r["event"], r[k]) for r in rows]
    all_ = [c for r in rows for c in r[k]]
    clean = [minus(r["event"], [c for c in r[k] if not c["broke"]] or r[k]) for r in rows]
    years = sorted({x["day"][:4] for x in diff})
    ctl = [{**r["event"], **{q: float(np.mean([c[q] for c in r[k]])) for q in ("net", *PARTS)}} for r in rows]
    return {"summary": U.summary(diff), "control": U.summary(ctl),
            "no_funding": U.brief([{"net": x["net"] - x["f_coin"] - x["f_btc"]} for x in diff]),
            "without_broken": U.brief(clean), "perps": len({c["perp"] for c in all_}), "trades": len(all_),
            "stopped": sum(c["why"] != "hold" for c in all_), "unpaid": sum(c["unpaid"] for c in all_),
            "broken": [f"{c['perp']} for {r['event']['market']}" for r in rows for c in r[k] if c["broke"]],
            "jump": float(np.mean([np.mean([c["jump"] for c in r[k]]) for r in rows])),
            "jump_gap": float(np.median([abs(np.mean([c["jump"] for c in r[k]]) - r["jump"]) for r in rows])),
            "size_gap": float(np.median([math.exp(np.mean([abs(math.log(c["size"])) for c in r[k]])) for r in rows])),
            "beside": {**{y: U.brief([x for x in diff if x["day"][:4] == y]) for y in years},
                       "in sample (to 2023)": U.brief([x for x in diff if x["day"] < str(U.VALIDATION)]),
                       "validation (from 2024)": U.brief([x for x in diff if x["day"] >= str(U.VALIDATION)])}}


def run(register: bool = True, root: Path | None = None, table: list[dict] | None = None,
        stored: list[dict] | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    root = root or U.data_root()
    table = U.read_events() if table is None else table
    stored = json.loads(STORED.read_text(encoding="utf-8"))["events"] if stored is None else stored
    events = [e for e in table if e["status"] == "event"]
    btc = (U.bars(root, "BTCUSDT"), U.funding(root, "BTCUSDT"))
    mine = [U.trade(e, (U.bars(root, e["perp"]), U.funding(root, e["perp"])), btc) for e in events]
    worst = reproduce(mine, stored)
    U.log(f"{len(mine)} events reproduce the stored returns (largest difference {worst:.1g})")
    P, near = panel(root), listed(root, table)
    rows = []
    for e, t in zip(events, mine):
        d = date.fromisoformat(e["day"])
        cand = candidates(P, d, near)
        if len(cand) < K:
            raise SystemExit(f"{e['market']} has {len(cand)} candidates, the run stops")
        m = match(P, e["perp"], d, cand)
        rows.append({"event": t, "perp": e["perp"], "candidates": len(cand),
                     "jump": jump(P[e["perp"]], P["BTCUSDT"], d), **{k: [control(P, c, d) for c in m[k]] for k in m}})
    a, b = group(rows, "a"), group(rows, "b")
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
         "trials": [t["id"] for t in TRIALS], "pool": metrics.trial_pool(None)["n_trials"], "reproduced": worst,
         "event": U.summary(mine), "event_jump": float(np.mean([r["jump"] for r in rows])),
         "candidates": [min(r["candidates"] for r in rows), max(r["candidates"] for r in rows)],
         "a": a, "b": b, "reading": reading(a["summary"]),
         "late": late_entry(root, P, events, {t["market"]: t["net"] for t in mine}), "rows": rows}
    s = a["summary"]
    U.log(f"event minus control A {s['mean'] * 1e4:+.0f} bps, t {s['t'] or 0:.2f}: {o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# Upbit listing fade: matched control group and a late entry

Pre-registered in `{PREREG}` (committed first), the events in `results/{U.NAME}_events.csv`. Code:
`lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _sets(g: dict) -> list[dict]:
    s = g["summary"]
    h = [U._row(f"{n} half ({x['from']} to {x['to']})", x) for n, x in zip(("first", "second"), s["halves"])]
    return [U._row("all events", s), *h, U._row("reachable (Hyperliquid or Kraken)", s["reachable"]),
            U._row("not reachable", s["not_reachable"]), U._row("without the best three", s["without_best3"]),
            U._row("without funding", g["no_funding"]), U._row("without controls that broke", g["without_broken"])]


def _split(name: str, s: dict) -> dict:
    p = s["parts"]
    return {"": name, "net": U._b(s["mean"]), "coin": U._b(p["coin_px"]), "BTC": U._b(p["btc_px"]),
            "coin's funding": U._b(p["f_coin"]), "BTC's funding": U._b(p["f_btc"]), "costs": U._b(p["cost"])}


def markdown(o: dict) -> str:
    a, b, lt, cols = o["a"], o["b"], o["late"], ["set", "events", "mean", "median", "won", "t"]
    why: dict[str, list[str]] = {}
    for r in lt["left_out"]:
        why.setdefault(r["reason"], []).append(r["market"][4:])

    def facts(g: dict) -> str:
        return (f"{g['trades']} control trades in {g['perps']} perps; {g['stopped']} stopped trading inside, "
                f"{len(g['broken'])} opened more than 1.5 times away from the close before"
                + (f" ({', '.join(g['broken'])})" if g["broken"] else "")
                + f", {g['unpaid']} days held without a stored settlement. Distance to the event, median: volume a "
                f"factor of {g['size_gap']:.2f}, day d's return "
                f"{g['jump_gap'] * 100:.1f} points.")

    def mean(r: dict, k: str) -> float:
        return float(np.mean([c["net"] for c in r[k]]))
    ev = [{"market": r["event"]["market"], "day": r["event"]["day"], "event": U._b(r["event"]["net"]),
           "A": U._b(mean(r, "a")), "minus A": U._b(r["event"]["net"] - mean(r, "a")),
           "minus B": U._b(r["event"]["net"] - mean(r, "b")), "day d": f"{r['jump'] * 100:+.0f} %",
           "controls A": " ".join(c["perp"][:-4] for c in r["a"])} for r in o["rows"]]
    best = ", ".join(f"{r['market']} {r['day']} ({U._b(r['net'])})" for r in a["summary"]["best3"])
    split = ["", "net", "coin", "BTC", "coin's funding", "BTC's funding", "costs"]
    return "\n".join([
        f"Generated {o['generated']}. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg; won "
        f"is the share above 0. Trials: {', '.join(o['trials'])}; pool {o['pool']:,}. The {len(o['rows'])} events give the "
        f"stored returns (largest difference {o['reproduced']:.1g}).\n",
        f"## Verdict: {o['reading']['verdict']}\n",
        dc.table([{"rule": r["rule"], "holds": r["pass"]} for r in o["reading"]["rules"]], ["rule", "holds"]),
        "\n## Event minus control A (judged)\n", dc.table(_sets(a), cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(a['summary']['boot5'])} bps. Best three: {best}. "
        f"{o['candidates'][0]} to {o['candidates'][1]} candidates an event. " + facts(a) + "\n",
        "## Where it comes from\n",
        dc.table([_split("events", o["event"]), _split("control A", a["control"]), _split("event minus A", a["summary"]),
                  _split("control B", b["control"]), _split("event minus B", b["summary"])], split),
        "\n## Event minus control B, matched on day d's return too (judging nothing)\n", dc.table(_sets(b), cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(b['summary']['boot5'])} bps. Mean return of day d against BTC: "
        f"events {o['event_jump'] * 100:+.1f} %, control A {a['jump'] * 100:+.1f} %, control B {b['jump'] * 100:+.1f} %. "
        + facts(b) + "\n",
        "## The controls themselves\n",
        dc.table([U._row("events", o["event"]), U._row("control A", a["control"]), U._row("control B", b["control"])],
                 cols),
        "\n## Late entry, on spot prices (judging nothing)\n",
        f"{lt['covered']} of {lt['events']} events have the spot bars. Left out: "
        + "; ".join(f"{len(v)} {k} ({', '.join(v)})" for k, v in sorted(why.items())) + ".\n",
        dc.table([U._row("daily close of d, spot", lt["close"]), U._row("one hour later, spot", lt["late"]),
                  U._row("later minus daily close", lt["diff"]), U._row("the same events on the perp", lt["perp"])], cols),
        "\n## Beside, judging nothing: event minus control A\n",
        dc.table([U._row(n, x) for n, x in a["beside"].items()], cols),
        "\n## Every event\n\nDay d: the coin's return on the listing day minus BTC's.\n",
        dc.table(ev, ["market", "day", "event", "A", "minus A", "minus B", "day d", "controls A"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(json.dumps(run("--no-register" not in argv), indent=1), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
