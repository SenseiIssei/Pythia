"""S1's stink bids, unchanged, on the other coins Hyperliquid lists (results/stinkbid_breadth_prereg.md).

Binance spot 5 minute bars of the coins outside S1's 3 and X17's 17, each only on days its Hyperliquid perp is 30 days old and
not delisted and its spot volume was at least 10 M USD on the median of the 30 days before; bids 2023-10-01 to 2026-06-30,
judged at 20 bps. First the 20 known coins: 5 minute bars built from their minutes must not flatter the rule by more
than 10 bps a fill, else the run stops without a number for the new coins. Then stinkbid_capital's account at 2x, the 20 alone
against all together. One trial, registered before the numbers. Reads no key, trades nothing.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.stinkbid_breadth     the one run
    python -m lab.experiments.stinkbid_breadth --report       results/stinkbid_breadth.md again from the .json
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_capital as cap
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17
from .korea_volume_fade import clustered_t

NAME = "stinkbid_breadth"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
TRIAL = {"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
MIN_US, HOUR_US, DAY_US = s1.MIN_US, s1.HOUR_US, 24 * s1.HOUR_US
BAR_MIN = 5
BAR_US = BAR_MIN * MIN_US

# the pre-registered numbers
KNOWN = s1.COINS + x17.COINS
LEFT_OUT = ("PAXG",)                                             # pegged to gold
ONE_COIN = {"MATIC": "POL", "RNDR": "RENDER", "FTM": "S"}        # renamed: one coin where coins are counted
FIRST, LAST = date(2023, 10, 1), date(2026, 6, 30)
WARM = date(2023, 9, 1)                                          # the volumes before the first day
LO, HI = s1._us("2023-10-01"), s1._us("2026-07-01")
N_DAYS = (LAST - FIRST).days + 1
AGE_D, VOL_D, MIN_VOL = 30, 30, 10e6
COST, COST_THIN = s1.COST, x17.COST_THIN
CALIB_BPS = 10.0
PARTS = (("2023-10 to 2024-08", LO, s1._us("2024-09-01")), ("2024-09 to 2025-07", s1._us("2024-09-01"), s1._us("2025-08-01")),
         ("2025-08 to 2026-06", s1._us("2025-08-01"), HI))
MIN_FILLS, MIN_COINS, MIN_NET, MIN_T, COIN_FILLS, COIN_SHARE = 500, 40, 40.0, 3.0, 10, 0.60
LEVERAGE = 2
CRASH = "2025-10-10"


# ---------------------------------------------------------------- the bars

def load(coin: str, folder: Path) -> dict:
    """One coin's bars from the month files 2023-09 to 2026-06: t (open, us), high, low, close and quote volume."""
    import polars as pl
    files = [f for f in sorted((folder / f"symbol={coin}USDT").glob("*.parquet")) if "2023-09" <= f.stem[:7] <= "2026-06"]
    cols = ["open_time_us", "high", "low", "close", "quote_volume"]
    if not files:
        return {k: np.zeros(0, dtype=np.int64 if k == "t" else float) for k in "thlcq"}
    d = (pl.concat([pl.read_parquet(f, columns=cols) for f in files]).unique("open_time_us", keep="first")
         .sort("open_time_us").filter(pl.col("open_time_us") < HI))
    return {"t": d["open_time_us"].to_numpy().astype(np.int64),
            **{k: d[c].to_numpy().astype(float) for k, c in zip("hlcq", cols[1:])}}


def five(m: dict) -> dict:
    """5 minute bars from 1 minute bars: highest high, lowest low, last close of the minutes that exist."""
    b = m["t"] - m["t"] % BAR_US
    i = np.flatnonzero(np.r_[True, b[1:] != b[:-1]])
    return {"t": b[i], "h": np.maximum.reduceat(m["h"], i), "l": np.minimum.reduceat(m["l"], i),
            "c": m["c"][np.r_[i[1:], len(b)] - 1]}


def same_bars(a: dict, b: dict) -> dict:
    """The built bars against the store's own, from the window's first day."""
    _, i, j = np.intersect1d(a["t"], b["t"], assume_unique=True, return_indices=True)
    ok = a["t"][i] >= LO
    eq = np.all([a[k][i][ok] == b[k][j][ok] for k in "hlc"], axis=0)
    return {"built": int((a["t"] >= LO).sum()), "stored": int((b["t"] >= LO).sum()), "both": int(ok.sum()), "equal": int(eq.sum())}


# ---------------------------------------------------------------- which coins count, and when

def daily_volume(m: dict) -> np.ndarray:
    """Quote volume per UTC day from WARM, nan on a day without a bar."""
    n = (LAST - WARM).days + 1
    d = ((m["t"] - s1._us(WARM.isoformat())) // DAY_US).astype(int)
    ok = (d >= 0) & (d < n)
    v = np.bincount(d[ok], weights=m["q"][ok], minlength=n)
    return np.where(np.bincount(d[ok], minlength=n) > 0, v, np.nan)


def counts(listing: dict, vol: np.ndarray) -> np.ndarray:
    """Per day of the window: the perp is 30 days old and not in or past its last day, and the median volume of the 30
    days before, all with bars, reaches the limit."""
    start = date.fromisoformat(listing["first_day"]) + timedelta(days=AGE_D)
    end = date.fromisoformat(listing["last_day"]) if listing["delisted"] else LAST + timedelta(days=1)
    out, off = np.zeros(N_DAYS, dtype=bool), (FIRST - WARM).days
    for i in range(N_DAYS):
        if start <= FIRST + timedelta(days=i) < end:
            w = vol[i + off - VOL_D:i + off]
            out[i] = np.isfinite(w).all() and np.median(w) >= MIN_VOL
    return out


def new_coins(listings: dict, folder: Path) -> dict[str, dict]:
    """The store's symbols outside the known 20 that are the base of a Hyperliquid perp, with its listing."""
    have = {p.name[len("symbol="):-len("USDT")] for p in folder.glob("symbol=*USDT")}
    return {r["base"]: r for _, r in sorted(listings.items()) if r["base"] in have and r["base"] not in KNOWN + LEFT_OUT}


def top33_days() -> dict[str, str]:
    """The first day each symbol was in W15's daily top 33 by 28 day volume, the list the store was fetched by."""
    from . import fast_maker as fm
    sets, _ = fm.twin_sets()
    out: dict[str, str] = {}
    for n, a in sets.items():
        d = (fm.T0 + timedelta(days=int(np.argmax(a)))).isoformat()
        c = n.split("~")[0][:-len("USDT")]
        out[c] = min(out.get(c, d), d)
    return out


# ---------------------------------------------------------------- the fills

def trades(coin: str, m: dict, on: np.ndarray | None = None) -> list[dict]:
    """S1's fills of one coin (gross; cost comes later), bids only in the window and, when given, on the days it counts."""
    hr = s1.hours(m)
    d = (hr["start"] - LO) // DAY_US
    ok = (d >= 0) & (d < N_DAYS)
    if on is not None:
        ok &= on[np.clip(d, 0, N_DAYS - 1)]
    hr = hr | {"ref": np.where(ok, hr["ref"], np.nan)}
    out = []
    for lv in s1.LEVELS:
        out += [{"coin": coin, "name": ONE_COIN.get(coin, coin), "day": s1._day(f["fill_t"]), **f}
                for f in s1.simulate(m, lv, hr, 0.0)]
    return out


def paths(m: dict, fills: list[dict]) -> None:
    """stinkbid_capital.paths for 5 minute bars: a bar's low and close hold for its five minutes, the position is open to
    the end of its exit bar; a missing bar carries the last close."""
    for f in fills:
        t = np.arange(f["fill_t"], f["exit_t"] + 1, BAR_US, dtype=np.int64)
        i = np.searchsorted(m["t"], t, side="right") - 1
        c = m["c"][i]
        a = int((f["fill_t"] - LO) // MIN_US)
        f |= {"a": a, "b": a + len(t) * BAR_MIN - 1, "closes": np.repeat(c / f["entry"], BAR_MIN),
              "lows": np.repeat(np.where(m["t"][i] == t, m["l"][i], c) / f["entry"], BAR_MIN)}


def priced(fills: list[dict], cost: float) -> list[dict]:
    return [f | {"net": f["gross"] - cost} for f in fills]


def calibration(one: list[dict], fives: list[dict]) -> dict:
    a, b = s1.stats(priced(one, COST)), s1.stats(priced(fives, COST))
    d = None if a["net_bps"] is None or b["net_bps"] is None else b["net_bps"] - a["net_bps"]
    return {"one": a, "five": b, "diff_bps": d, "ok": d is not None and d <= CALIB_BPS}


# ---------------------------------------------------------------- the account

def accounts(old: list[dict], new: list[dict], most: int, ever: int) -> dict:
    """stinkbid_capital's account at 2x. It takes one cost, so what a fill costs above it comes off its gross."""
    n = N_DAYS * 1440

    def one(fills, coins, c_old, c_new):
        fs = [f | {"gross": f["gross"] - ((c_old if f["coin"] in KNOWN else c_new) - COST)} for f in fills]
        fs.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
        r = cap.account(fs, LEVERAGE, COST, n, coins * len(s1.LEVELS), LO)
        r.pop("windows")
        low = cap.lower_year(r.pop("weeks"))

        def eur(net):
            return cap.GOAL_EUR * 12 / net if net > 0 else None
        return r | {"slots": coins * len(s1.LEVELS), "lower_year": low, "eur_mean": eur(r["net_year"]), "eur_lower": eur(low)}
    k, both = len(KNOWN), old + new
    return {"judged": {"known": one(old, k, COST, COST_THIN), "all": one(both, k + most, COST, COST_THIN)},
            "all at 9 bps": {"known": one(old, k, COST, COST), "all": one(both, k + most, COST, COST)},
            "all at 20 bps": {"known": one(old, k, COST_THIN, COST_THIN), "all": one(both, k + most, COST_THIN, COST_THIN)},
            "a slot for every coin that ever counts": {"all": one(both, k + ever, COST, COST_THIN)}}


# ---------------------------------------------------------------- the reading

def summary(fills: list[dict]) -> dict:
    by: dict[str, list[dict]] = {}
    for f in fills:
        by.setdefault(f["name"], []).append(f)
    return {**s1.stats(fills), "t": clustered_t(fills) if fills else None, "days": len({f["day"] for f in fills}),
            "coins": {c: s1.stats(fs) for c, fs in sorted(by.items())}}


def judge(fills: list[dict], acc: dict) -> dict:
    """The six conditions; fills carry the judged cost, acc the two judged accounts."""
    s = summary(fills)
    parts = [{"part": p, **s1.stats([f for f in fills if a <= f["fill_t"] < b])} for p, a, b in PARTS]
    big = [c for c, x in s["coins"].items() if x["fills"] >= COIN_FILLS]
    pos = [c for c in big if s["coins"][c]["pnl_usd"] > 0]
    k, w = acc["known"]["eur_lower"], acc["all"]["eur_lower"]
    less = w is not None and (k is None or w < k)

    def e(x):
        return "none is enough" if x is None else f"{x:,.0f} EUR"
    rules = [(f"at least {MIN_FILLS} fills in at least {MIN_COINS} coins", f"{s['fills']:,} in {len(s['coins'])}",
              s["fills"] >= MIN_FILLS and len(s["coins"]) >= MIN_COINS),
             (f"mean net above {MIN_NET:.0f} bps a fill", s1._n(s["net_bps"]), s["net_bps"] is not None and s["net_bps"] > MIN_NET),
             (f"t above {MIN_T:.0f}, one UTC day one cluster", s1._n(s["t"], "{:.2f}"), s["t"] is not None and s["t"] > MIN_T),
             ("each of the three parts above 0", ", ".join(s1._n(p["net_bps"]) for p in parts),
              all(p["net_bps"] is not None and p["net_bps"] > 0 for p in parts)),
             (f"at least {COIN_SHARE:.0%} of the coins with {COIN_FILLS} or more fills positive",
              f"{len(pos)} of {len(big)}" + (f" ({len(pos) / len(big):.0%})" if big else ""),
              bool(big) and len(pos) >= COIN_SHARE * len(big)),
             (f"at {LEVERAGE}x all coins together not liquidated and less equity than the 20 alone",
              f"{acc['all']['liquidations']} liquidations, {e(w)} against {e(k)}", acc["all"]["liquidations"] == 0 and less)]
    return {"pass": all(ok for *_, ok in rules), "rules": [{"rule": r, "value": v, "pass": bool(ok)} for r, v, ok in rules],
            "pooled": s, "parts": parts}


def crowd(fills: list[dict], cost: float) -> dict:
    """The ten busiest days, the crash day and the most open at once."""
    c = cap.concurrency(fills, N_DAYS * 1440, cost, LO)
    return {k: c[k] for k in ("most", "most_at", "busy", "busy_fills", "busy_net")} | {
        "crash": s1.stats([f for f in fills if f["day"] == CRASH])}


# ---------------------------------------------------------------- the run

def run(root: Path) -> dict:
    from .. import metrics
    spot = root / "hist" / "binance_spot"
    metrics.register([TRIAL])                                    # before any number
    one, old, bars = [], [], {}
    for c in KNOWN:
        m = load(c, spot / "klines_1m")
        m5 = five(m)
        one += trades(c, m)
        fs = trades(c, m5)
        paths(m5, fs)
        old += fs
        bars[c] = same_bars(m5, load(c, spot / "klines_5m"))
        del m
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trials": [TRIAL["id"]],
           "pool": metrics.trial_pool()["n_trials"], "calibration": calibration(one, old) | {"bars": bars}}
    if not out["calibration"]["ok"]:
        return out
    listed = json.loads((root / "free" / "perps_all" / "hyperliquid" / "listings.json").read_text(encoding="utf-8"))
    coins, new, days = new_coins(listed, spot / "klines_5m"), [], {}
    for c, r in coins.items():
        m = load(c, spot / "klines_5m")
        on = counts(r, daily_volume(m))
        if on.any():
            days[c] = on
            fs = trades(c, m, on)
            paths(m, fs)
            new += fs
    per_day = np.sum(list(days.values()), axis=0)
    new.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    first = top33_days()
    thin, cheap = priced(new, COST_THIN), priced(new, COST)
    late = [f["day"] > first.get(f["coin"], "9999") for f in thin]        # in the top 33 at an earlier day's close
    acc = accounts(old, new, int(per_day.max()), len(days))
    return out | {
        "coins": {"in_store": len(coins), "count": len(days), "coin_days": int(per_day.sum()), "median": float(np.median(per_day)),
                  "most": int(per_day.max()), "most_at": (FIRST + timedelta(days=int(per_day.argmax()))).isoformat(),
                  "least": int(per_day.min()), "days": {c: int(a.sum()) for c, a in days.items()}},
        "result": judge(thin, acc["judged"]), "cheap": summary(cheap),
        "cheap_parts": [s1.stats([f for f in cheap if a <= f["fill_t"] < b]) for _, a, b in PARTS],
        "levels": {f"{d:.0%}": s1.stats([f for f in thin if f["level"] == d]) for d in s1.LEVELS},
        "how": {h: s1.stats([f for f in thin if f["how"] == h]) for h in ("tp", "time", "end")},
        "after_top33": summary([f for f, x in zip(thin, late) if x]), "before_top33": summary([f for f, x in zip(thin, late) if not x]),
        "known": summary(priced(old, COST)), "known_parts": [s1.stats([f for f in priced(old, COST) if a <= f["fill_t"] < b])
                                                             for _, a, b in PARTS],
        "crowd": {"new": crowd(new, COST_THIN), "all": crowd(old + new, COST_THIN), "known": crowd(old, COST)}, "accounts": acc,
        "fills": [[f["coin"], f["level"], f["fill_t"] // MIN_US, f["exit_t"] // MIN_US, f["how"], round(f["gross"] * 1e4, 4)] for f in new]}


# ---------------------------------------------------------------- the results file

def _s(name: str, s: dict) -> list:
    n = s1._n
    return [name, f"{s['fills']:,}", n(s["net_bps"]), n(s["gross_bps"]), n(s["tp_share"], "{:.0%}"), n(s["worst_bps"], "{:.0f}")]


HEAD = ["", "fills", "net bps a fill", "gross bps", "take profit", "worst bps"]


def _calibration(c: dict) -> list[str]:
    b = c["bars"].values()
    built, both, eq = (sum(x[k] for x in b) for k in ("built", "both", "equal"))
    out = ["## Calibration on the 20 known coins", "", f"9 bps, the same window. 5 minute less 1 minute: {s1._n(c['diff_bps'], '{:+.1f}')} bps a "
           f"fill, at most +{CALIB_BPS:.0f} allowed: {'the study goes on' if c['ok'] else 'the study stops here'}.", ""]
    out += cap._tab(HEAD, [_s("1 minute bars", c["one"]), _s("5 minute bars built from them", c["five"])])
    return out + ["", f"Of {built:,} built bars {both:,} are in the store's own 5 minute file and {eq:,} are equal there in high, low "
                  "and close.", ""]


def _accounts(acc: dict) -> list[str]:
    rows = []
    for k, v in acc.items():
        for w, a in v.items():
            rows.append([k, "the 20 alone" if w == "known" else "all coins", a["slots"], a["liquidations"], s1._n(a["lowest_ratio"], "{:.1%}"),
                         a["lowest_at"], f"{a['dd_low']:.1%}", f"{a['net_year'] * 100:.2f}", f"{a['lower_year'] * 100:.2f}",
                         *(f"{a[e]:,.0f}" if a[e] else "none is enough" for e in ("eur_mean", "eur_lower"))])
    out = cap._tab(["cost", "account", "slots", "liquidations", "lowest margin ratio", "at", "drawdown", "net a year", "lower end",
                    "EUR for 180 a month, mean", "EUR, lower end"], rows)
    ev = [[k, "the 20 alone" if w == "known" else "all coins", e["at"], e["positions"], f"{e['ratio']:.1%}", f"{e['ratio_closes']:.1%}"]
          for k, v in acc.items() for w, a in v.items() for e in a["events"]]
    return out + (["", "Liquidations:", ""] + cap._tab(["cost", "account", "minute", "positions", "ratio at the lows", "at the closes"], ev) if ev else [])


def words(o: dict) -> list[str]:
    """The result in plain sentences, every number from the stored result (written after the run)."""
    j, k, w, a, n = o["result"], o["known"], o["crowd"], o["accounts"]["judged"], s1._n
    lv, b4, af = o["levels"], o["before_top33"], o["after_top33"]
    return ["## In words", "",
            f"- The new coins keep {n(j['pooled']['net_bps'])} bps a fill at 20 bps, t {n(j['pooled']['t'], '{:.2f}')}. On the same bars the 20 known coins make "
            f"{n(k['net_bps'])} at 9 bps, which is {n(k['gross_bps'] - COST_THIN * 1e4)} at 20. Cost is not the reason: at 9 bps the new coins make "
            f"{n(o['cheap']['net_bps'])}, still under {MIN_NET:.0f}.",
            f"- By part: {', '.join(n(p['net_bps']) for p in j['parts'])} bps. The 4 % level holds {lv['4%']['fills'] / j['pooled']['fills']:.0%} of the fills and "
            f"makes {n(lv['4%']['net_bps'])}; 7 and 10 % make {n(lv['7%']['net_bps'])} and {n(lv['10%']['net_bps'])}. That was seen after the run, is no "
            "result of its own and picks no level.",
            f"- They fill in the same crash: up to {w['all']['most']} positions open at once ({w['all']['most_at']}), and on {CRASH} "
            f"{w['new']['crash']['fills']} new fills made {n(w['new']['crash']['net_bps'], '{:.0f}')} bps each, the known coins' {w['known']['crash']['fills']} made "
            f"{n(w['known']['crash']['net_bps'], '{:.0f}')}.",
            f"- The wide account makes {a['all']['net_year'] * 100:.1f} a year per 100 against {a['known']['net_year'] * 100:.1f} for the 20 alone. Its "
            f"margin ratio stays higher ({n(a['all']['lowest_ratio'], '{:.0%}')} against {n(a['known']['lowest_ratio'], '{:.0%}')} at the lowest), with "
            f"orders of {a['all']['order_share']:.2%} of the starting equity against {a['known']['order_share']:.2%}.",
            f"- The store's hindsight does not show in the numbers: {n(b4['net_bps'])} bps before a coin's first day in the top 33, {n(af['net_bps'])} after. The "
            "missing coins (9 % of the coin days) stay untested."]


def markdown(o: dict) -> str:
    out = ["# S1's stink bids on the other coins Hyperliquid lists, 5 minute bars, result", "",
           f"Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. Generated "
           f"{o['generated']}. One trial, `{o['trials'][0]}`; R5's pool {o['pool']:,}. **Binance spot bars stand in for "
           "Hyperliquid's perps**; funding is not in it.", ""]
    if "result" not in o:
        return "\n".join(out + ["**Verdict: STOPPED at the calibration**, no number for the new coins.", ""] + _calibration(o["calibration"]))
    j, c, w = o["result"], o["coins"], o["crowd"]
    out += [f"**Verdict: {'PASS' if j['pass'] else 'FAIL'}** (new coins, 2023-10-01 to 2026-06-30, 20 bps a round trip).", ""]
    out += cap._tab(["condition", "value", "holds"], [[r["rule"], r["value"], "yes" if r["pass"] else "no"] for r in j["rules"]])
    out += ["", *words(o), "", *_calibration(o["calibration"]), "## The new coins", "",
            f"{c['count']} symbols of {c['in_store']} count on at least one day, {c['coin_days']:,} coin days, a median of {c['median']:.0f} a day, the most "
            f"{c['most']} ({c['most_at']}), the least {c['least']}. Net at 20 bps:", ""]
    out += cap._tab(HEAD, [_s(p["part"], p) for p in j["parts"]] + [_s("all", j["pooled"])] + [_s(f"level {k}", s) for k, s in o["levels"].items()]
                    + [_s({"tp": "out at the target", "time": "out after 6 hours", "end": "bars ended"}[k], s) for k, s in o["how"].items()]
                    + [_s("after the coin's first day in the top 33", o["after_top33"]), _s("before it (chosen with hindsight)", o["before_top33"])])
    n = s1._n
    out += ["", f"t by day: all {n(j['pooled']['t'], '{:.2f}')} on {j['pooled']['days']} days, after the first day in the top 33 "
            f"{n(o['after_top33']['t'], '{:.2f}')}, before it {n(o['before_top33']['t'], '{:.2f}')}. At 9 bps: {n(o['cheap']['net_bps'])} bps a fill, t "
            f"{n(o['cheap']['t'], '{:.2f}')}, parts {', '.join(n(p['net_bps']) for p in o['cheap_parts'])}.", "",
            f"The 20 known coins on the same bars at 9 bps: {o['known']['fills']:,} fills, {n(o['known']['net_bps'])} bps, t by day "
            f"{n(o['known']['t'], '{:.2f}')}, parts {', '.join(n(p['net_bps']) for p in o['known_parts'])}.", "", "## In the same crash", ""]
    out += cap._tab(["", "fills on the ten busiest days", "their share of the net", f"{CRASH}: fills", "net bps a fill", "most open at once", "at"],
                    [[k, f"{x['busy_fills']:.0%}", n(x["busy_net"], "{:.0%}"), x["crash"]["fills"], n(x["crash"]["net_bps"]), x["most"], x["most_at"]]
                     for k, x in (("new coins, 20 bps", w["new"]), ("the 20 known, 9 bps", w["known"]), ("all, 20 bps", w["all"]))])
    out += ["", "New coins' busiest days: " + ", ".join(f"{b['day']} ({b['fills']})" for b in w["new"]["busy"]) + ".", "",
            f"## The account at {LEVERAGE}x", "", "Net a year and its lower end per 100 EUR of starting equity; 5 % maintenance is a stand-in. Judged: 9 bps "
            "for the known coins, 20 for the new. Tax, funding and the order size limits are not in it.", "", *_accounts(o["accounts"])]
    out += ["", "## Coins (20 bps)", ""] + cap._tab(HEAD, [_s(k, s) for k, s in j["pooled"]["coins"].items()])
    out += ["", "## What follows", "", "Pass: minute recording for these coins on Hyperliquid is proposed, later a forward book, each separately "
            "registered." if j["pass"] else "Fail: the idea ends here. No other coin list, volume limit, level or leverage is tried. F1, F2 and C1 "
            "stay as they are.", ""]
    return "\n".join(out)


def dump(o: dict) -> str:
    """The .json, the fills one a line so the file stays small."""
    head = json.dumps({k: v for k, v in o.items() if k != "fills"}, indent=1, default=float)
    if "fills" not in o:
        return head
    return head[:-2] + ',\n "fills": [\n' + ",\n".join(json.dumps(f, default=float, separators=(",", ":")) for f in o["fills"]) + "\n ]\n}"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(dump(run(data.ROOT)), encoding="utf-8")
    md = markdown(json.loads(out.read_text(encoding="utf-8")))
    (RESULTS / f"{NAME}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
