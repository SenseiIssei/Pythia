"""R8: rebalancing premium with bands, BTC, ETH and gold 1/3 each, spot (results/rebalance_r8_prereg.md).

Reads Binance spot daily closes of BTCUSDT and ETHUSDT from the lake and GLD's daily close from the lab's ETF copy
(carried over days without a US session), runs hold, band 5, 10 and 15 points and monthly rebalancing at 10 and
80 bps, judges band 10 at 10 bps against hold over the validation span on the three pre-registered rules, and writes
results/rebalance_r8.json and .md. Registers its four trials before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.rebalance_r8
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/rebalance_r8_prereg.md"
TRIALS = [{"id": f"hand:rebalance_r8:{k}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for k in ("band05", "band10", "band15", "monthly")]

# the pre-registered numbers
START = date(2017, 9, 1)
VALID = (date(2021, 11, 1), date(2026, 10, 31))
BEFORE = (START, date(2021, 10, 31))
BANDS = (0.05, 0.10, 0.15)
JUDGED_BAND = 0.10
COST_JUDGED, COST_REPORTED = 0.0010, 0.0080
MIN_EDGE = 0.02
MAX_DD_WORSE = 0.05
BLOCK, DRAWS, SEED = 20, 2000, 1
BOOK_USD, MIN_LEG_USD = 54.0, 10.0


def load(data: Path) -> tuple[list[date], np.ndarray]:
    """Days from START on with all three, and their closes (BTC, ETH, GLD carried forward)."""
    import polars as pl
    closes = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        files = sorted((data / "hist" / "binance_spot" / "klines_1d" / f"symbol={sym}").glob("*.parquet"))
        df = pl.concat([pl.read_parquet(f, columns=["day", "close"]) for f in files])
        df = df.with_columns((pl.col("day") // 1000).cast(pl.Datetime("ms")).dt.date()).unique("day").sort("day")  # us
        closes[sym] = dict(zip(df["day"].to_list(), df["close"].to_list()))
    gld = pl.read_csv(data / "etf" / "daily" / "GLD.csv", try_parse_dates=True).drop_nulls()
    gld = dict(zip([d if isinstance(d, date) else date.fromisoformat(str(d)[:10]) for d in gld["Date"].to_list()],
                   gld["Close"].to_list()))
    days = sorted(d for d in closes["BTCUSDT"] if d in closes["ETHUSDT"] and START <= d <= VALID[1])
    g, last, out_d, out = sorted(gld), None, [], []
    gi = 0
    for d in days:
        while gi < len(g) and g[gi] <= d:
            last = gld[g[gi]]
            gi += 1
        if last is None:
            continue
        out_d.append(d)
        out.append([closes["BTCUSDT"][d], closes["ETHUSDT"][d], last])
    return out_d, np.array(out, float)


def sim(rel: np.ndarray, rule: str, band: float = 0.0, cost: float = 0.0, firsts: np.ndarray | None = None) -> dict:
    """One book on daily price relatives rel (T x 3); starts at 1/3 each before the first relative."""
    h = np.full(3, 1 / 3)
    v = np.empty(len(rel))
    n_reb, traded, drag, legs, small = 0, 0.0, 0.0, 0, 0
    for t in range(len(rel)):
        h = h * rel[t]
        val = h.sum()
        do = False
        if rule == "band":
            do = bool(np.any(np.abs(h / val - 1 / 3) >= band - 1e-12))
        elif rule == "monthly":
            do = bool(firsts[t])
        if do:
            tr = np.abs(val / 3 - h)
            c = cost * tr.sum()
            val -= c
            h = np.full(3, val / 3)
            n_reb += 1
            traded += tr.sum()
            drag += c
            leg_usd = tr * BOOK_USD
            legs += int((leg_usd > 1e-9).sum())
            small += int(((leg_usd > 1e-9) & (leg_usd < MIN_LEG_USD)).sum())
        v[t] = val
    return {"v": v, "rebalances": n_reb, "turnover": traded, "drag": drag, "legs": legs, "small_legs": small}


def metrics(v: np.ndarray, ndays: int) -> dict:
    v0 = np.r_[1.0, v]
    r = v0[1:] / v0[:-1] - 1
    years = ndays / 365.0
    peak = np.maximum.accumulate(v0)
    sd = float(r.std(ddof=1))
    return {"cagr": float(v0[-1] ** (1 / years) - 1), "vol": float(sd * math.sqrt(365)),
            "sharpe": float(r.mean() / sd * math.sqrt(365)) if sd > 0 else None,
            "max_dd": float((1 - v0 / peak).max())}


def span(days: list[date], px: np.ndarray, lo: date, hi: date) -> tuple[list[date], np.ndarray]:
    """Days in [lo, hi] and the relatives into them (the first one from the day before lo)."""
    idx = [i for i, d in enumerate(days) if lo <= d <= hi]
    if idx[0] == 0:                                             # the first day is the start, no relative into it
        idx = idx[1:]
    a = idx[0]
    rel = px[a:idx[-1] + 1] / px[a - 1:idx[-1]]
    return [days[i] for i in idx], rel


def books(days: list[date], rel: np.ndarray, cost: float) -> dict:
    firsts = np.array([d.day == 1 for d in days])
    out = {"hold": sim(rel, "hold")}
    for b in BANDS:
        out[f"band{int(round(b * 100)):02d}"] = sim(rel, "band", b, cost)
    out["monthly"] = sim(rel, "monthly", 0, cost, firsts)
    return out


def summary(days: list[date], bk: dict) -> dict:
    yrs = len(days) / 365.0
    return {k: {**metrics(b["v"], len(days)), "rebalances_a_year": b["rebalances"] / yrs,
                "turnover_a_year": b["turnover"] / yrs, "cost_drag": b["drag"], "legs": b["legs"],
                "small_legs": b["small_legs"]} for k, b in bk.items()}


def bootstrap(rel: np.ndarray, ndays: int) -> np.ndarray:
    rng = np.random.default_rng(SEED)
    T = len(rel)
    out = np.empty(DRAWS)
    for k in range(DRAWS):
        starts = rng.integers(0, T - BLOCK + 1, size=math.ceil(T / BLOCK))
        r = np.concatenate([rel[s:s + BLOCK] for s in starts])[:T]
        a = sim(r, "band", JUDGED_BAND, COST_JUDGED)["v"][-1]
        b = sim(r, "hold")["v"][-1]
        out[k] = a ** (365 / ndays) - b ** (365 / ndays)
    return out


def yearly(days: list[date], bk: dict) -> list[dict]:
    out = []
    for y in range(5):
        lo, hi = date(2021 + y, 11, 1), date(2022 + y, 10, 31)
        i = [k for k, d in enumerate(days) if lo <= d <= hi]
        a, b = i[0], i[-1]

        def ret(v):
            return float(v[b] / (v[a - 1] if a else 1.0) - 1)
        out.append({"year": f"{lo:%Y-%m} to {hi:%Y-%m}", "hold": ret(bk["hold"]["v"]), "band10": ret(bk["band10"]["v"]),
                    "diff": ret(bk["band10"]["v"]) - ret(bk["hold"]["v"])})
    return out


def judge(days: list[date], px: np.ndarray) -> dict:
    res = {}
    for name, (lo, hi) in (("validation", VALID), ("before", BEFORE)):
        d, rel = span(days, px, lo, hi)
        res[name] = {"from": str(d[0]), "to": str(d[-1]), "days": len(d),
                     "cost_10": summary(d, books(d, rel, COST_JUDGED)),
                     "cost_80": summary(d, books(d, rel, COST_REPORTED))}
    d, rel = span(days, px, *VALID)
    bk = books(d, rel, COST_JUDGED)
    v = res["validation"]["cost_10"]
    edge = v["band10"]["cagr"] - v["hold"]["cagr"]
    bs = bootstrap(rel, len(d))
    p5 = float(np.percentile(bs, 5))
    rules = [{"rule": f"band 10 CAGR minus hold CAGR at least {MIN_EDGE:.0%} a year", "value": edge,
              "pass": edge >= MIN_EDGE},
             {"rule": "5th percentile of the block bootstrap difference above 0", "value": p5, "pass": p5 > 0},
             {"rule": f"band 10 drawdown at most {MAX_DD_WORSE:.0%} deeper than hold",
              "value": v["band10"]["max_dd"] - v["hold"]["max_dd"],
              "pass": v["band10"]["max_dd"] - v["hold"]["max_dd"] <= MAX_DD_WORSE}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "edge": edge,
            "bootstrap": {"p5": p5, "p50": float(np.percentile(bs, 50)), "p95": float(np.percentile(bs, 95))},
            "years": yearly(d, bk), **res}


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None else f.format(x)


def markdown(j: dict) -> str:
    out = ["# R8: rebalancing premium with bands, BTC, ETH and gold (result)", "",
           f"Pre-registered in `results/rebalance_r8_prereg.md`. Gold is GLD carried over days without a session. "
           f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "", "## The rules (validation, band 10, 10 bps)", "",
           "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {_p(r['value'])} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    b = j["bootstrap"]
    out += ["", f"Bootstrap of the CAGR difference: 5th {_p(b['p5'])}, median {_p(b['p50'])}, 95th {_p(b['p95'])}.", ""]
    for per in ("validation", "before"):
        p = j[per]
        out += [f"## {per.capitalize()} {p['from']} to {p['to']}" + (" (reported, not judged)" if per == "before" else ""),
                "", "| book | cost | CAGR | vol | Sharpe | max DD | rebalances a year | turnover a year | "
                "legs under 10 USD at 54 USD |", "|---|---|---|---|---|---|---|---|---|"]
        for cost in ("cost_10", "cost_80"):
            for k, s in p[cost].items():
                if k == "hold" and cost == "cost_80":
                    continue
                out.append(f"| {k} | {'-' if k == 'hold' else cost[5:] + ' bps'} | {_p(s['cagr'])} | "
                           f"{_p(s['vol'], '{:.0%}')} | {_p(s['sharpe'], '{:.2f}')} | {_p(s['max_dd'], '{:.1%}')} | "
                           f"{s['rebalances_a_year']:.1f} | {s['turnover_a_year']:.2f} | "
                           f"{s['small_legs']} of {s['legs']} |")
        out.append("")
    out += ["## Validation years (band 10 at 10 bps against hold)", "", "| year | hold | band 10 | difference |",
            "|---|---|---|---|"]
    out += [f"| {y['year']} | {_p(y['hold'])} | {_p(y['band10'])} | {_p(y['diff'])} |" for y in j["years"]]
    out += ["", "Four trials (`hand:rebalance_r8:*`) registered before the numbers in the run's registry copy.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from ..ops import notify
    m.register(TRIALS)                                          # before any number
    days, px = load(notify.data_root())
    j = judge(days, px)
    (RESULTS / "rebalance_r8.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "rebalance_r8.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
