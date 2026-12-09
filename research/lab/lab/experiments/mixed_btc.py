"""Mixed books with bands, 60/40 and three pots, with and without 5 % bitcoin (results/mixed_btc_prereg.md).

Reads the lab's adjusted ETF closes (SPY, IEF, GLD) and Binance BTCUSDT daily closes from the lake, on US trading
days, runs the four books (A0, A5, B0, B5) under the band rule (a leg 20 % of its target away) and monthly, plus SPY
held, at base and stress costs, judges A5 band against A0 band over the validation span on the three pre-registered
rules, and writes results/mixed_btc.json and .md. Registers its eight trials before the numbers. Reads no key,
trades nothing.

  python -m lab.experiments.mixed_btc
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/mixed_btc_prereg.md"
ASSETS = ("SPY", "IEF", "GLD", "BTC")
BOOKS = {"A0": (0.60, 0.40, 0.0, 0.0), "A5": (0.57, 0.38, 0.0, 0.05),
         "B0": (0.50, 0.30, 0.20, 0.0), "B5": (0.475, 0.285, 0.19, 0.05)}
RULES = ("band", "monthly")
TRIALS = [{"id": f"hand:mixed_btc:{b}:{r}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for b in BOOKS for r in RULES]

# the pre-registered numbers
START = date(2017, 9, 1)
VALID = (date(2021, 12, 1), date(2026, 11, 30))
BEFORE = (START, date(2021, 11, 30))
BAND = 0.20                                         # relative to each leg's own target
COST_BASE = np.array([0.0005, 0.0005, 0.0005, 0.0035])
COST_STRESS = COST_BASE * 2
MIN_SHARPE_EDGE = 0.10
MAX_DD_WORSE = 0.03
BLOCK, DRAWS, SEED = 20, 2000, 1
BOOK_USD, MIN_LEG_USD, BTC_MIN_QTY = 500.0, 1.0, 0.0001   # Alpaca: 1 USD a share order, 0.0001 BTC (asset API)


def _etf(data: Path, sym: str) -> dict[date, float]:
    import polars as pl
    df = pl.read_csv(data / "etf" / "daily" / f"{sym}.csv", try_parse_dates=True).drop_nulls()
    return {d if isinstance(d, date) else date.fromisoformat(str(d)[:10]): float(c)
            for d, c in zip(df["Date"].to_list(), df["Close"].to_list())}


def _btc(data: Path) -> dict[date, float]:
    import polars as pl
    files = sorted((data / "hist" / "binance_spot" / "klines_1d" / "symbol=BTCUSDT").glob("*.parquet"))
    df = pl.concat([pl.read_parquet(f, columns=["day", "close"]) for f in files])
    df = df.with_columns((pl.col("day") // 1000).cast(pl.Datetime("ms")).dt.date()).unique("day").sort("day")  # us
    return dict(zip(df["day"].to_list(), [float(x) for x in df["close"].to_list()]))


def align(etfs: dict[str, dict[date, float]], btc: dict[date, float], lag: int = 0) -> tuple[list[date], np.ndarray]:
    """SPY's dates from START to the end of VALID with every leg's close (an ETF missing a day carries its last close;
    bitcoin's close of the same UTC date, or of `lag` days before)."""
    days, rows, last = [], [], {}
    for d in sorted(etfs["SPY"]):
        for s in ("IEF", "GLD"):
            if d in etfs[s]:
                last[s] = etfs[s][d]
        if not START <= d <= VALID[1]:
            continue
        b = btc.get(d - timedelta(days=lag))
        if b is None or "IEF" not in last or "GLD" not in last:
            continue
        days.append(d)
        rows.append([etfs["SPY"][d], last["IEF"], last["GLD"], b])
    return days, np.array(rows, float)


def load(data: Path, lag: int = 0) -> tuple[list[date], np.ndarray]:
    return align({s: _etf(data, s) for s in ("SPY", "IEF", "GLD")}, _btc(data), lag)


def out_of_band(w_now: np.ndarray, w: np.ndarray) -> np.ndarray:
    """True where any held leg is more than BAND of its own target away (last axis = legs)."""
    held = w > 0
    return np.any(held & (np.abs(w_now - w) > BAND * w + 1e-12), axis=-1)


def sim(rel: np.ndarray, w, rule: str, cost=COST_BASE, firsts: np.ndarray | None = None,
        btc_px: np.ndarray | None = None) -> dict:
    """One book on daily price relatives rel (T x 4), at its targets w before the first relative."""
    w = np.asarray(w, float)
    cost = np.asarray(cost, float)
    h = w.copy()
    v = np.empty(len(rel))
    n_reb, btc_trades, traded, drag, legs, small = 0, 0, 0.0, 0.0, 0, 0
    for t in range(len(rel)):
        h = h * rel[t]
        val = h.sum()
        if rule == "band":
            do = bool(out_of_band(h / val, w))
        elif rule == "monthly":
            do = bool(firsts[t])
        else:
            do = False
        if do:
            tr = np.abs(val * w - h)
            c = float((cost * tr).sum())
            val -= c
            h = val * w
            n_reb += 1
            btc_trades += int(tr[3] > 1e-12)
            traded += float(tr.sum())
            drag += c
            usd = tr * BOOK_USD
            live = usd > 1e-9
            mins = np.full(4, MIN_LEG_USD)
            if btc_px is not None:
                mins[3] = max(MIN_LEG_USD, BTC_MIN_QTY * btc_px[t])
            legs += int(live.sum())
            small += int((live & (usd < mins)).sum())
        v[t] = val
    return {"v": v, "rebalances": n_reb, "btc_trades": btc_trades, "turnover": traded, "drag": drag,
            "legs": legs, "small_legs": small}


def sim_band_many(rels: np.ndarray, w, cost=COST_BASE) -> np.ndarray:
    """The band book on D paths at once (rels D x T x 4); the values (D x T). Same arithmetic as sim."""
    w = np.asarray(w, float)
    cost = np.asarray(cost, float)
    D, T, _ = rels.shape
    h = np.tile(w, (D, 1))
    v = np.empty((D, T))
    for t in range(T):
        h = h * rels[:, t]
        val = h.sum(axis=1)
        do = out_of_band(h / val[:, None], w)
        if do.any():
            tr = np.abs(val[do, None] * w - h[do])
            val[do] = val[do] - (tr * cost).sum(axis=1)
            h[do] = val[do, None] * w
        v[:, t] = val
    return v


def daily(v: np.ndarray) -> np.ndarray:
    v0 = np.r_[1.0, v] if v.ndim == 1 else np.c_[np.ones(len(v)), v]
    return v0[..., 1:] / v0[..., :-1] - 1


def sharpe(v: np.ndarray):
    r = daily(v)
    sd = r.std(ddof=1, axis=-1)
    return r.mean(axis=-1) / sd * math.sqrt(252)


def metrics(v: np.ndarray, days: list[date], d0: date) -> dict:
    """d0: the day of the start value (the close before the first relative)."""
    v0 = np.r_[1.0, v]
    years = (days[-1] - d0).days / 365.25
    peak = np.maximum.accumulate(v0)
    r = daily(v)
    sd = float(r.std(ddof=1))
    dates = [d0] + list(days)
    longest, since = 0, None
    for i in range(len(v0)):
        if v0[i] >= peak[i] - 1e-15:
            since = dates[i]
        else:
            longest = max(longest, (dates[i] - since).days)
    return {"cagr": float(v0[-1] ** (1 / years) - 1), "vol": float(sd * math.sqrt(252)),
            "sharpe": float(r.mean() / sd * math.sqrt(252)) if sd > 0 else None,
            "max_dd": float((1 - v0 / peak).max()), "under_water_days": longest}


def span(days: list[date], px: np.ndarray, lo: date, hi: date) -> tuple[list[date], np.ndarray, date]:
    """Days in [lo, hi], the relatives into them (the first one from the trading day before lo) and that day."""
    idx = [i for i, d in enumerate(days) if lo <= d <= hi]
    if idx[0] == 0:
        idx = idx[1:]
    a = idx[0]
    return [days[i] for i in idx], px[a:idx[-1] + 1] / px[a - 1:idx[-1]], days[a - 1]


def firsts_of(days: list[date], d0: date) -> np.ndarray:
    """The first trading day of each month (a day whose month differs from the trading day before)."""
    prev = [d0] + days[:-1]
    return np.array([d.month != p.month for d, p in zip(days, prev)])


def run_books(days: list[date], rel: np.ndarray, d0: date, cost, btc_px: np.ndarray | None = None) -> dict:
    f = firsts_of(days, d0)
    out = {"SPY": sim(rel, (1.0, 0, 0, 0), "hold")}
    for b, w in BOOKS.items():
        for r in RULES:
            out[f"{b} {r}"] = sim(rel, w, r, cost, f, btc_px)
    return out


def summary(days: list[date], d0: date, bk: dict) -> dict:
    yrs = (days[-1] - d0).days / 365.25
    return {k: {**metrics(b["v"], days, d0), "rebalances_a_year": b["rebalances"] / yrs,
                "btc_trades_a_year": b["btc_trades"] / yrs, "turnover_a_year": b["turnover"] / yrs,
                "cost_drag_a_year": b["drag"] / yrs, "legs": b["legs"], "small_legs": b["small_legs"]}
            for k, b in bk.items()}


def bootstrap(rel: np.ndarray) -> np.ndarray:
    """Sharpe of A5 band minus A0 band on block-resampled joint daily relatives, DRAWS of them."""
    rng = np.random.default_rng(SEED)
    T = len(rel)
    n = math.ceil(T / BLOCK)
    idx = np.empty((DRAWS, n * BLOCK), int)
    for k in range(DRAWS):
        starts = rng.integers(0, T - BLOCK + 1, size=n)
        idx[k] = (starts[:, None] + np.arange(BLOCK)).ravel()
    out = np.empty(DRAWS)
    for a in range(0, DRAWS, 250):                              # 250 paths at a time keeps the copy near 10 MB
        rels = rel[idx[a:a + 250, :T]]
        out[a:a + 250] = sharpe(sim_band_many(rels, BOOKS["A5"])) - sharpe(sim_band_many(rels, BOOKS["A0"]))
    return out


def yearly(days: list[date], d0: date, bk: dict, pair=("A5 band", "A0 band")) -> list[dict]:
    out = []
    for y in range(5):
        lo, hi = date(2021 + y, 12, 1), date(2022 + y, 11, 30)
        i = [k for k, d in enumerate(days) if lo <= d <= hi]
        a, b = i[0], i[-1]

        def ret(v):
            return float(v[b] / (v[a - 1] if a else 1.0) - 1)
        x, z = ret(bk[pair[0]]["v"]), ret(bk[pair[1]]["v"])
        out.append({"year": f"{lo:%Y-%m} to {hi:%Y-%m}", "a": x, "b": z, "diff": x - z,
                    "spy": ret(bk["SPY"]["v"])})
    return out


def judge(days: list[date], px: np.ndarray, lag_days: list[date] | None = None, lag_px: np.ndarray | None = None
          ) -> dict:
    res = {}
    for name, (lo, hi) in (("validation", VALID), ("before", BEFORE)):
        d, rel, d0 = span(days, px, lo, hi)
        btc = px[[days.index(x) for x in d], 3]
        res[name] = {"from": str(d[0]), "to": str(d[-1]), "start_close": str(d0), "days": len(d),
                     "base": summary(d, d0, run_books(d, rel, d0, COST_BASE, btc)),
                     "stress": summary(d, d0, run_books(d, rel, d0, COST_STRESS, btc))}
    d, rel, d0 = span(days, px, *VALID)
    bk = run_books(d, rel, d0, COST_BASE)
    v = res["validation"]["base"]
    edge = v["A5 band"]["sharpe"] - v["A0 band"]["sharpe"]
    dd = v["A5 band"]["max_dd"] - v["A0 band"]["max_dd"]
    bs = bootstrap(rel)
    p5 = float(np.percentile(bs, 5))
    rules = [{"rule": f"Sharpe of A5 band minus A0 band at least {MIN_SHARPE_EDGE:.2f}", "value": edge,
              "fmt": "{:+.2f}", "pass": edge >= MIN_SHARPE_EDGE},
             {"rule": "5th percentile of the block bootstrap of that difference above 0", "value": p5,
              "fmt": "{:+.2f}", "pass": p5 > 0},
             {"rule": f"A5 band drawdown at most {MAX_DD_WORSE * 100:.0f} points deeper than A0 band", "value": dd,
              "fmt": "{:+.1%}", "pass": dd <= MAX_DD_WORSE}]
    out = {"pass": all(r["pass"] for r in rules), "rules": rules, "sharpe_edge": edge,
           "bootstrap": {k: float(np.percentile(bs, q)) for k, q in (("p5", 5), ("p50", 50), ("p95", 95))},
           "years": yearly(d, d0, bk), "years_b": yearly(d, d0, bk, ("B5 band", "B0 band")), **res}
    if lag_px is not None:
        ld, lrel, ld0 = span(lag_days, lag_px, *VALID)
        s = summary(ld, ld0, run_books(ld, lrel, ld0, COST_BASE))
        out["btc_lag"] = {k: s[k] for k in ("A0 band", "A5 band", "B0 band", "B5 band")}
        out["btc_lag"]["edge"] = s["A5 band"]["sharpe"] - s["A0 band"]["sharpe"]
    return out


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None else f.format(x)


def markdown(j: dict) -> str:
    out = ["# Mixed books with bands, with and without 5 % bitcoin (result)", "",
           "Pre-registered in `results/mixed_btc_prereg.md`. Code: `python -m lab.experiments.mixed_btc`. ETFs at "
           "their adjusted close, bitcoin at the Binance close of the same UTC date, US trading days. "
           f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "",
           "## The rules (validation, A5 band against A0 band, base costs)", "",
           "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {_p(r['value'], r['fmt'])} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    b = j["bootstrap"]
    out += ["", f"Bootstrap of the Sharpe difference: 5th {_p(b['p5'], '{:+.2f}')}, median {_p(b['p50'], '{:+.2f}')}, "
            f"95th {_p(b['p95'], '{:+.2f}')}.", ""]
    for per in ("validation", "before"):
        p = j[per]
        out += [f"## {per.capitalize()} {p['from']} to {p['to']}" + (" (reported, not judged)" if per == "before" else "")
                + f", from the close of {p['start_close']}", "",
                "| book | cost | CAGR | vol | Sharpe | max DD | longest under water | rebalances a year | "
                "BTC trades a year | turnover a year | cost a year | legs under the minimum at 500 USD |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for cost in ("base", "stress"):
            for k, s in p[cost].items():
                if k == "SPY" and cost == "stress":
                    continue
                out.append(f"| {k} | {'-' if k == 'SPY' else cost} | {_p(s['cagr'])} | {_p(s['vol'], '{:.1%}')} | "
                           f"{_p(s['sharpe'], '{:.2f}')} | {_p(s['max_dd'], '{:.1%}')} | {s['under_water_days']} days | "
                           f"{s['rebalances_a_year']:.1f} | {s['btc_trades_a_year']:.1f} | "
                           f"{s['turnover_a_year']:.2f} | {_p(s['cost_drag_a_year'], '{:.2%}')} | "
                           f"{s['small_legs']} of {s['legs']} |")
        out.append("")
    out += ["## Validation years, base costs", "",
            "| year | A5 band | A0 band | A5 minus A0 | B5 band | B0 band | B5 minus B0 | SPY |",
            "|---|---|---|---|---|---|---|---|"]
    out += [f"| {a['year']} | {_p(a['a'])} | {_p(a['b'])} | {_p(a['diff'])} | {_p(c['a'])} | {_p(c['b'])} | "
            f"{_p(c['diff'])} | {_p(a['spy'])} |" for a, c in zip(j["years"], j["years_b"])]
    if "btc_lag" in j:
        lg = j["btc_lag"]
        out += ["", "## Bitcoin's close of the day before (rerun, validation, base costs)", "",
                "| book | CAGR | Sharpe | max DD |", "|---|---|---|---|"]
        out += [f"| {k} | {_p(lg[k]['cagr'])} | {_p(lg[k]['sharpe'], '{:.2f}')} | {_p(lg[k]['max_dd'], '{:.1%}')} |"
                for k in ("A0 band", "A5 band", "B0 band", "B5 band")]
        out += ["", f"Sharpe of A5 band minus A0 band with the lag: {_p(lg['edge'], '{:+.2f}')}."]
    out += ["", "Minimums at a 500 USD start: 1 USD a share order (Alpaca's fractional page); for bitcoin 0.0001 BTC "
            "at the day's close (Alpaca's asset object for BTC/USD, `min_order_size`), or 1 USD when that is more.",
            "", "Eight trials (`hand:mixed_btc:*`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from ..ops import notify
    m.register(TRIALS)                                          # before any number
    data = notify.data_root()
    days, px = load(data)
    ld, lpx = load(data, lag=1)
    j = judge(days, px, ld, lpx)
    (RESULTS / "mixed_btc.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "mixed_btc.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
