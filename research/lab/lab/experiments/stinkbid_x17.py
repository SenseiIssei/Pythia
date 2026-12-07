"""X17: S1's stink-bid rule, unchanged, on 17 Binance coins it never saw (results/stinkbid_x17_prereg.md).

Runs lab.experiments.stinkbid_s1's code on AAVE, ADA, ATOM, AVAX, BCH, DOGE, DOT, FIL, LINK, LTC, NEAR, PEPE, SUI,
TRX, UNI, XLM, XRP (Binance spot 1 minute candles from the lake, minutes before 2026-12-01): levels 4, 7, 10 %, filled
0.2 % through, +3 % or 6 h, one position per coin and level, 10 USD orders, a 510 USD book. Judges the six
pre-registered rules over 2022-12 to 2026-11 at 9 bps a round trip; reports the 20 bps run, the period before, net
per fill by block and by tercile of the coin's 30 day volatility at the fill (pooled with BTC, ETH, SOL rerun on the
same cut, which must reproduce S1's result), the capital the resting orders tie up and which coins Hyperliquid lists
(free/hyperliquid in the lake). Writes results/stinkbid_x17.json and .md. Registers its one trial before the
numbers. Reads no key, trades nothing.

  python -m lab.experiments.stinkbid_x17                 run on <PYTHIA_DATA>/hist/binance_spot/klines_1m
  python -m lab.experiments.stinkbid_x17 --hist DIR      the 1 minute archive somewhere else
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

from . import stinkbid_s1 as s1

RESULTS = s1.RESULTS
PREREG = "research/lab/results/stinkbid_x17_prereg.md"
TRIAL = {"id": "hand:stinkbid_x17:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

# the pre-registered numbers
COINS = ("AAVE", "ADA", "ATOM", "AVAX", "BCH", "DOGE", "DOT", "FIL", "LINK", "LTC", "NEAR", "PEPE", "SUI", "TRX",
         "UNI", "XLM", "XRP")
CUT = s1.VALID[1]                                                # minutes open before 2026-12-01 00:00 UTC
COST = s1.COST                                                   # 9 bps, judged
COST_THIN = 20 / 1e4                                             # 20 bps, reported
CASH = s1.ORDER_USD * len(COINS) * len(s1.LEVELS)
MIN_FILLS = 150
MIN_NET_BPS = 40.0
MIN_YEARS = 3
COIN_MIN_FILLS = 10
COIN_SHARE = 0.60
MAX_DD = 0.15
VOL_HOURS = 720
HL_NAME = {"PEPE": "kPEPE"}                                      # Hyperliquid's thousand-coin name


def vol_at(m: dict, fills: list[dict]) -> list[float]:
    """Per fill the annualised std of hourly log returns of the closes before each full hour over the 720 hours
    before the hour of the fill (nan with less history)."""
    t0 = int(m["t"][0])
    g0 = t0 - t0 % s1.HOUR_US + s1.HOUR_US
    grid = np.arange(g0, int(m["t"][-1]) + s1.HOUR_US, s1.HOUR_US, dtype=np.int64)
    lr = np.diff(np.log(s1.marks(m, grid)))
    c1, c2 = np.r_[0.0, np.cumsum(lr)], np.r_[0.0, np.cumsum(lr * lr)]
    out = []
    for f in fills:
        k = int((f["fill_t"] - f["fill_t"] % s1.HOUR_US - g0) // s1.HOUR_US)   # grid index of the fill's hour
        if k < VOL_HOURS or k >= len(grid):
            out.append(float("nan"))
            continue
        a1, a2 = c1[k] - c1[k - VOL_HOURS], c2[k] - c2[k - VOL_HOURS]
        var = max((a2 - a1 * a1 / VOL_HOURS) / (VOL_HOURS - 1), 0.0)
        out.append(math.sqrt(var * 24 * 365))
    return out


def judge(fills: list[dict], ms: dict[str, dict]) -> dict:
    """The six rules over the judged blocks (whatever cost the fills carry), the breakdowns and the period before."""
    val = [f for f in fills if s1.VALID[0] <= f["fill_t"] < s1.VALID[1]]
    pre = [f for f in fills if f["fill_t"] < s1.VALID[0]]
    years = []
    for name, a, b in s1.YEARS:
        s = s1.stats([f for f in val if a <= f["fill_t"] < b])
        years.append({"year": name, **s, "positive": s["fills"] > 0 and s["pnl_usd"] > 0})
    pooled = s1.stats(val)
    bk = s1.book(val, ms, s1.VALID[0], s1.VALID[1], CASH)
    coins = {c: s1.stats([f for f in val if f["coin"] == c]) for c in ms}
    big = [c for c, s in coins.items() if s["fills"] >= COIN_MIN_FILLS]
    pos = [c for c in big if coins[c]["pnl_usd"] > 0]
    share = len(pos) / len(big) if big else 0.0
    last = years[-1]["net_bps"]
    rules = [
        {"rule": f"at least {MIN_FILLS} fills", "value": pooled["fills"], "pass": pooled["fills"] >= MIN_FILLS},
        {"rule": f"mean net per fill above {MIN_NET_BPS:.0f} bps", "value": pooled["net_bps"],
         "pass": pooled["net_bps"] is not None and pooled["net_bps"] > MIN_NET_BPS},
        {"rule": f"at least {MIN_YEARS} of 4 years positive", "value": sum(y["positive"] for y in years),
         "pass": sum(y["positive"] for y in years) >= MIN_YEARS},
        {"rule": "last block (2025-12 to 2026-11) mean net per fill above 0 bps", "value": last,
         "pass": last is not None and last > 0},
        {"rule": f"at least {COIN_SHARE:.0%} of coins with {COIN_MIN_FILLS} or more fills positive",
         "value": f"{len(pos)} of {len(big)} ({share:.0%})", "pass": bool(big) and share >= COIN_SHARE},
        {"rule": f"book drawdown below {MAX_DD:.0%}", "value": bk["dd"], "pass": bk["dd"] < MAX_DD}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "pooled": pooled, "book": bk, "years": years,
            "coins": coins, "positive_coins": pos, "coins_10": big,
            "levels": {f"{d:.0%}": s1.stats([f for f in val if f["level"] == d]) for d in s1.LEVELS},
            "before": {"from": {c: s1._day(int(m["t"][0])) for c, m in ms.items()}, **s1.stats(pre)}}


def terciles(fills: list[dict], s1_coins: tuple[str, ...] = s1.COINS) -> dict:
    """Net per fill by tercile of the volatility at the fill and by block, the judged fills of all coins given
    (the cuts from all of them), for all, the new coins and S1's."""
    val = [f for f in fills if s1.VALID[0] <= f["fill_t"] < s1.VALID[1]]
    v = np.array([np.nan if f["vol"] is None else f["vol"] for f in val], dtype=float)
    ok = np.isfinite(v)
    if not ok.any():
        return {"cuts": None, "no_vol": len(val), "rows": []}
    q1, q2 = (float(x) for x in np.quantile(v[ok], [1 / 3, 2 / 3]))

    def ter(x):
        return None if x is None else 0 if x <= q1 else 1 if x <= q2 else 2
    groups = {"all": lambda f: True, "17 new": lambda f: f["coin"] not in s1_coins,
              "S1's 3": lambda f: f["coin"] in s1_coins}
    rows = []
    for g, keep in groups.items():
        for k, name in enumerate(("low", "mid", "high")):
            sel = [f for f in val if keep(f) and ter(f["vol"]) == k]
            rows.append({"group": g, "tercile": name, **s1.stats(sel),
                         "years": [s1.stats([f for f in sel if a <= f["fill_t"] < b]) for _, a, b in s1.YEARS]})
    return {"cuts": [q1, q2], "no_vol": int((~ok).sum()), "rows": rows}


def hl_listed(data_root: Path, coins: tuple[str, ...] = COINS) -> dict:
    """Which coins Hyperliquid lists as perps today: a snapshot in free/hyperliquid/ctx.parquet within a day of its
    last one, with the day volume and open interest of the last snapshot (the collector's universe only)."""
    import polars as pl
    p = data_root / "free" / "hyperliquid" / "ctx.parquet"
    if not p.exists():
        return {"at": None, "coins": {}}
    d = pl.read_parquet(p, columns=["ts_us", "coin", "day_volume_usd", "oi_usd"])
    last = int(d["ts_us"].max())
    d = d.filter(pl.col("ts_us") > last - 86_400_000_000).sort("ts_us").unique("coin", keep="last")
    row = {r["coin"]: r for r in d.iter_rows(named=True)}
    out = {}
    for c in coins:
        r = row.get(HL_NAME.get(c, c))
        out[c] = {"name": HL_NAME.get(c, c), "listed": r is not None,
                  "day_volume_usd": r and r["day_volume_usd"], "oi_usd": r and r["oi_usd"]}
    return {"at": s1._day(last), "coins": out}


def reproduces(fills: list[dict], ms: dict[str, dict], ref: Path) -> dict:
    """S1's three coins rerun on the cut against results/stinkbid_s1.json: the judged result and the fills."""
    if not ref.exists():
        return {"result": None, "fills": None}
    r = json.loads(ref.read_text())
    mine = json.loads(json.dumps({"result": s1.judge(fills, ms), "fills": fills}, default=float))
    theirs = [f for f in r["fills"] if f["fill_t"] < CUT]
    return {"result": mine["result"] == r["result"], "fills": mine["fills"] == theirs,
            "fills_n": len(mine["fills"]), "fills_ref": len(theirs)}


def capital(j9: dict, j20: dict, s1_pnl: float | None) -> dict:
    years = (s1.VALID[1] - s1.VALID[0]) / (365.25 * 86_400e6)
    return {"tied_usd": CASH, "years": years,
            "usd_per_100_a_year": j9["pooled"]["pnl_usd"] / years / CASH * 100,
            "usd_per_100_a_year_20": j20["pooled"]["pnl_usd"] / years / CASH * 100,
            "s1_tied_usd": s1.CASH,
            "s1_usd_per_100_a_year": None if s1_pnl is None else s1_pnl / years / s1.CASH * 100}


def _row(name, s):
    n = s1._n
    return (f"| {name} | {s['fills']} | {n(s['net_bps'])} | {n(s['gross_bps'])} | {n(s['pnl_usd'], '{:.2f}')} "
            f"| {n(s['tp_share'], '{:.0%}')} | {n(s['worst_bps'], '{:.0f}')} | {n(s['t'], '{:.2f}')} |")


HEAD = ["| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |",
        "|---|---|---|---|---|---|---|---|"]


def _rules(j: dict) -> list[str]:
    out = ["| rule | value | pass |", "|---|---|---|"]
    for r in j["rules"]:
        v = r["value"]
        v = f"{v:.1%}" if "drawdown" in r["rule"] else s1._n(v, "{:.1f}") if isinstance(v, float) else str(v)
        out.append(f"| {r['rule']} | {v} | {'yes' if r['pass'] else 'no'} |")
    return out


def markdown(r: dict) -> str:
    j, j20, n = r["judged"], r["thin"], s1._n
    out = ["# X17: S1's stink bids on 17 coins it never saw, result", "",
           "Pre-registered in `stinkbid_x17_prereg.md` (committed before any price of these coins was read). S1's rule "
           "unchanged (`lab.experiments.stinkbid_s1`): bids at 4, 7 and 10 % below the last close before every full "
           "hour, filled 0.2 % through, out at +3 % (0.2 % through) or after 6 h, one position per coin and level, "
           "10 USD orders, a 510 USD book; Binance spot 1 minute candles, minutes before 2026-12-01. One trial, "
           "`hand:stinkbid_x17:rule`.", "",
           f"**Verdict: {'PASS' if j['pass'] else 'FAIL'}** (judged 2022-12-01 to 2026-11-30, 17 coins and 3 levels "
           "pooled, 9 bps a round trip).", ""] + _rules(j)
    out += ["", f"Book drawdown {j['book']['dd']:.1%} (deepest on {j['book']['dd_at']}), equity at the end "
            f"{j['book']['end_equity']:.2f} USD of {CASH:.0f}. Coins with {COIN_MIN_FILLS} or more fills: "
            f"{len(j['coins_10'])}, positive: {', '.join(j['positive_coins']) or 'none'}.", ""]
    rp = r["s1_repro"]
    out += [f"S1 rerun on BTC, ETH, SOL with the same code and cut: result block "
            f"{'identical' if rp['result'] else 'DIFFERENT' if rp['result'] is False else 'not checked'} to "
            f"`stinkbid_s1.json`, fills before 2026-12-01 "
            f"{'identical' if rp['fills'] else 'DIFFERENT' if rp['fills'] is False else 'not checked'}"
            + (f" ({rp['fills_n']} against {rp['fills_ref']})." if rp["result"] is not None else "."), "",
            "## Blocks (judged, 9 bps)", ""] + HEAD
    out += [_row(y["year"], y) for y in j["years"]] + [_row("pooled", j["pooled"])]
    out += ["", "## Coins and levels (reported, not judged, 9 bps)", ""] + HEAD
    out += [_row(k, s) for k, s in j["coins"].items()] + [_row(k, s) for k, s in j["levels"].items()]
    b = j["before"]
    out += ["", "## Before 2022-12 (reported, not judged, 9 bps)", "",
            "From " + ", ".join(f"{c} {d}" for c, d in b["from"].items()) + " to 2022-11-30.", ""] + HEAD
    out += [_row("before", b)]
    out += ["", "## At 20 bps a round trip (reported, not judged)", "",
            f"The same rules read as a description: {'all hold' if j20['pass'] else 'not all hold'}; book drawdown "
            f"{j20['book']['dd']:.1%}, end {j20['book']['end_equity']:.2f} USD of {CASH:.0f}.", ""] + _rules(j20)
    out += ["", ""] + HEAD + [_row(y["year"], y) for y in j20["years"]] + [_row("pooled", j20["pooled"])]
    tv = r["terciles"]
    out += ["", "## Volatility at the fill (reported, not judged, 9 bps)", ""]
    if tv["cuts"]:
        out += [f"The coin's 30 day realized volatility at the fill (hourly closes, 720 hours before the fill's hour, "
                f"annualised; gaps carried flat); terciles over the judged fills of all 20 coins, cuts at "
                f"{tv['cuts'][0]:.0%} and {tv['cuts'][1]:.0%}; {tv['no_vol']} fills without 30 days of history left "
                "out. A cell: fills / net bps per fill.", "",
                "| group | tercile | fills | net bps | " + " | ".join(y[0][:2] for y in s1.YEARS) + " |",
                "|---|---|---|---|" + "---|" * len(s1.YEARS)]
        for x in tv["rows"]:
            out.append(f"| {x['group']} | {x['tercile']} | {x['fills']} | {n(x['net_bps'])} | "
                       + " | ".join(f"{y['fills']} / {n(y['net_bps'], '{:.0f}')}" for y in x["years"]) + " |")
    else:
        out.append("No fill with 30 days of history.")
    c = r["capital"]
    out += ["", "## Capital (reported, not judged)", "",
            f"The resting orders tie up {c['tied_usd']:.0f} USD (17 coins x 3 levels x 10 USD) for the bids to be "
            f"funded at once. Net USD a year per 100 USD tied over the {c['years']:.2f} judged years: "
            f"{c['usd_per_100_a_year']:.2f} at 9 bps, {c['usd_per_100_a_year_20']:.2f} at 20 bps; S1's 90 USD book: "
            f"{n(c['s1_usd_per_100_a_year'], '{:.2f}')}.", ""]
    hl = r["hl"]
    if hl["coins"]:
        listed = [k for k, v in hl["coins"].items() if v["listed"]]
        out += [f"Hyperliquid perps on {hl['at']} (`free/hyperliquid/ctx.parquet`, the collector's universe, no new "
                f"fetch): {len(listed)} of 17 listed.", "", "| coin | Hyperliquid name | listed | day volume USD | "
                "open interest USD |", "|---|---|---|---|---|"]
        for k, v in hl["coins"].items():
            out.append(f"| {k} | {v['name']} | {'yes' if v['listed'] else 'no'} | "
                       f"{n(v['day_volume_usd'], '{:,.0f}')} | {n(v['oi_usd'], '{:,.0f}')} |")
    else:
        out.append("Hyperliquid's listing not in the lake.")
    out += ["", "## What follows", "",
            ("Pass: S1's edge is not three coins' luck; at most a pre-registration to extend F1's forward paper record, "
             "still no money." if j["pass"] else
             "Fail: S1's pass stands as a record but reads as likely luck on BTC, ETH and SOL; F1 and C1 keep running "
             "as measurement only, nothing is added."),
            "No coin, level or variant is picked from these numbers.", ""]
    return "\n".join(out)


def study(hist: Path, data_root: Path, coins: tuple[str, ...] = COINS, ref: Path | None = None) -> dict:
    """Coin by coin (only times and closes kept for the books): the fills at 9 and 20 bps, the volatility at each
    fill, then the judgements, S1's rerun, the terciles, the capital and the listing."""
    keep, k9, k20, f9, f20 = {}, {}, {}, [], []
    for c in coins + s1.COINS:
        m = s1.load(c, hist, CUT)
        a = s1.run_all({c: m}, COST)
        for f, v in zip(a, vol_at(m, a)):
            f["vol"] = v if math.isfinite(v) else None
        (k9 if c in coins else keep)[c] = {"t": m["t"], "c": m["c"]}
        f9 += a
        if c in coins:
            f20 += s1.run_all({c: m}, COST_THIN)
        del m
    f9.sort(key=lambda f: f["fill_t"])
    f20.sort(key=lambda f: f["fill_t"])
    new = [f for f in f9 if f["coin"] in coins]
    old = [{k: v for k, v in f.items() if k != "vol"} for f in f9 if f["coin"] in s1.COINS]
    j9, j20 = judge(new, k9), judge(f20, k9)
    rp = reproduces(old, keep, ref or RESULTS / "stinkbid_s1.json")
    s1_pnl = s1.stats([f for f in old if s1.VALID[0] <= f["fill_t"] < s1.VALID[1]])["pnl_usd"] if old else None
    return {"judged": j9, "thin": j20, "s1_repro": rp, "terciles": terciles(f9), "capital": capital(j9, j20, s1_pnl),
            "hl": hl_listed(data_root, coins), "fills": new}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data, metrics
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else data.ROOT / "hist" / "binance_spot" / "klines_1m"
    metrics.register([TRIAL])                                   # before any number
    r = study(hist, data.ROOT)
    fills = r.pop("fills")
    (RESULTS / "stinkbid_x17.json").write_text(json.dumps({"result": r, "fills": fills}, indent=1, default=float))
    (RESULTS / "stinkbid_x17.md").write_text(markdown(r), encoding="utf-8")
    print(markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
