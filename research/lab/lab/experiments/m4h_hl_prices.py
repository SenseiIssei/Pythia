"""M4HP: does m4_hl_small's record carry over from Binance's prices to Hyperliquid's own daily closes?

Pre-registered in results/m4h_hl_prices_prereg.md; results in results/m4h_hl_prices.md and .json. 0 trials.

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<scratch with m4h/hl_meta.json> PYTHIA_REPORTS=<scratch> \
        PYTHIA_TRIALS_REGISTRY=<a copy of the registry> OMP_WAIT_POLICY=PASSIVE flock <heavy lock> \
        python -m lab.experiments.m4h_hl_prices --stage repro|run
    ... python -m lab.experiments.m4h_hl_prices --report      results/m4h_hl_prices.md and .json again

  repro   lowvol_hl_small's step 1: m4_hl_small's stored late series and Sharpes, or a stop
  run     the stored targets, fixed once (the replay at the backtest's 01:00 prices must be the stored series), then the
          same targets one close late from 00:00 to 00:00 at Binance's spot closes and at Hyperliquid's, the split of
          the difference, the largest gaps, the thin candles, the reading
The second program (m4h_hl_prices_check) reads targets.parquet of the report folder and builds both series again.
Nothing from 2026-07-01 is read; no book, gate, job or registry changes.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone

import numpy as np
import polars as pl

from .. import data as labdata
from .. import metrics
from . import director_common as dc
from . import lowvol_hl_small as lh
from . import m4_bagged as mb
from . import m4_step2 as s2
from . import m4h

NAME = "m4h_hl_prices"
PREREG = "results/m4h_hl_prices_prereg.md"
BOOK = lh.BOOK
K, GROSS = 10, 1
CAPITAL = s2.BOOKS[BOOK]["capital"]
TOL = 1e-9
OTHER_COIN, OTHER_DAYS = 2.0, 30              # a reused ticker: the closes' ratio, median of the days to the fill
THIN_USD = 100_000.0
MAX_NONE, MAX_NONE_DEAD = 0.02, 0.05          # the reading
MIN_RETURN, MIN_SHARPE, MAX_DD, MIN_BAND = -0.05, -0.20, 0.03, -0.10
GAPS, COINS = 10, 6


# ---------------------------------------------------------------- prices

def after(px: np.ndarray) -> np.ndarray:
    """(T, N) the return from each row's price to the next row's; NaN on the last."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.vstack([px[1:] / px[:-1] - 1, np.full((1, px.shape[1]), np.nan)])


def paid(F: np.ndarray, Fb: np.ndarray) -> np.ndarray:
    """Hyperliquid's funding, Binance's where it has none, as m4h.simulate takes it."""
    return np.nan_to_num(np.where(np.isfinite(F), F, Fb))


def funding_0(days: np.ndarray, coins: list[str | None], cols: np.ndarray, root=None) -> np.ndarray:
    """(T, N) Hyperliquid's funding from each row's 00:00 close to the next (m4h.hl_funding's windows an hour earlier)."""
    root = root or labdata.ROOT / "free" / "perps_all" / "hyperliquid" / "funding"
    out = np.full((len(days), len(coins)), np.nan)
    for j in cols:
        f = root / f"{coins[j]}.parquet"
        if not coins[j] or not f.exists():
            continue
        x = (pl.read_parquet(f, columns=["ts_us", "funding_rate"]).unique("ts_us").sort("ts_us")
             .filter(pl.col("ts_us") < dc.us(m4h.LOCKBOX)))
        a = days + m4h.DAY_US
        s, n = m4h.window_sums(x["ts_us"].to_numpy(), np.nan_to_num(x["funding_rate"].to_numpy().astype(float)), a,
                               a + m4h.DAY_US)
        out[:, j] = np.where(n > 0, s, np.nan)
    return out


def candles(days: np.ndarray, coins: list[str | None], path=None) -> tuple[np.ndarray, np.ndarray]:
    """((T, N) Hyperliquid's close of each row's day, (T, N) its turnover in USD), NaN without a candle."""
    c = (pl.read_parquet(path or labdata.ROOT / "free" / "hl_perps_1d" / "candles.parquet",
                         columns=["coin", "ts_us", "close", "volume"])
         .filter((pl.col("ts_us") < dc.us(m4h.LOCKBOX)) & (pl.col("close") > 0))
         .with_columns(usd=pl.col("close") * pl.col("volume")).rename({"ts_us": "day", "coin": "symbol"}))
    names = sorted({k for k in coins if k})
    at = {k: i for i, k in enumerate(names)}
    pick = [at.get(k, len(names)) for k in coins]
    return tuple(np.hstack([m4h.panel_matrix(c, days, names, v), np.full((len(days), 1), np.nan)])[:, pick]
                 for v in ("close", "usd"))


def other_coin(ratio: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """(T, N) bool: at the coin days (rows, cols) the venue's name is another coin, by the median of the closes' ratio
    over the OTHER_DAYS to the row."""
    out = np.zeros(ratio.shape, dtype=bool)
    for t, j in zip(rows, cols):
        r = ratio[max(0, t - OTHER_DAYS + 1):t + 1, j]
        r = r[np.isfinite(r)]
        out[t, j] = len(r) > 0 and not 1 / OTHER_COIN <= np.median(r) <= OTHER_COIN
    return out


def venues(X: dict, close: np.ndarray, C: np.ndarray, F: np.ndarray, held: tuple[np.ndarray, np.ndarray]) -> dict:
    """The 00:00 prices of both venues for `account`: {"binance", "hyperliquid"}, each px (a size unit), R, F, and with
    them "ratio" (Hyperliquid's close over Binance's), "other" and "usable" of the held coin days (rows, cols)."""
    b = np.where(np.isfinite(close), close, X["P"]) * X["mult"]
    Rb = after(b)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = C / b
    other = other_coin(ratio, *held)
    usable = np.isfinite(after(C)) & ~other
    f = paid(F, X["Fb"])
    return {"binance": {"px": b, "R": np.nan_to_num(Rb), "F": f},
            "hyperliquid": {"px": np.where(np.isfinite(C) & ~other, C, b),
                            "R": np.nan_to_num(np.where(usable, after(C), Rb)), "F": f},
            "ratio": ratio, "other": other, "usable": usable}


# ---------------------------------------------------------------- the account

def account(X: dict, V: dict, S: np.ndarray, t0: int, n: int, want: np.ndarray | None = None,
            listed: np.ndarray | None = None) -> dict:
    """m4h.simulate's account of CAPITAL at the prices V (px, R, F) with the cost a side S, over n rows from t0.
    want (n, N): the side wanted of each coin, whatever the prices; None: the book's own rule on X's scores, one close
    late, and the wanted sides are returned. Adds per day and coin what it gave the return ("add") and its part from
    the price ("price"), the held weights W and the USD traded."""
    px, R, F = V["px"], V["R"], V["F"]
    N = R.shape[1]
    score = s2.late_score(X["score"]) if want is None else None
    e, cap = GROSS * 0.5 / K, GROSS / K
    pos, eq = np.zeros(N), float(CAPITAL)
    out = {k: np.zeros((n, N)) for k in ("add", "price", "W", "traded")}
    sides, ret = np.zeros((n, N), dtype=np.int8) if want is None else np.asarray(want), np.zeros(n)
    c = {"wanted": 0, "sent": 0, "skip_min": 0, "cut_skipped": 0}
    for a in range(n):
        t, w = t0 + a, pos / eq
        if want is None:
            tgt = m4h.targets(w, score[t], m4h.liquid(score[t], X["liq"][t], listed[t]), K, GROSS)
            sides[a] = np.sign(tgt)
        else:
            tgt = np.where(np.sign(w) == sides[a], np.sign(w) * np.minimum(np.abs(w), cap), e * sides[a])
        cost = np.zeros(N)
        for j in np.flatnonzero((tgt != 0) | (pos != 0)):
            goal = m4h.round_size(tgt[j] * eq, px[t, j], X["dec"][j])
            delta, entry = goal - pos[j], pos[j] == 0 and tgt[j] != 0
            c["wanted"] += entry
            if abs(delta) < 1e-12 or (goal != 0 and abs(delta) < m4h.MIN_ORDER):
                c["skip_min"] += entry
                c["cut_skipped"] += bool(pos[j] != 0 and tgt[j] != 0 and abs(tgt[j]) < abs(w[j]) - 1e-12)
                continue
            c["sent"] += entry
            cost[j] = abs(delta) * S[t, j]
            out["traded"][a, j] = abs(delta)
            pos[j] = goal
        out["W"][a] = pos / eq
        out["price"][a] = pos * R[t] / eq
        out["add"][a] = (pos * (R[t] - F[t]) - cost) / eq
        ret[a] = out["add"][a].sum()
        c["cost"] = c.get("cost", 0.0) + cost.sum() / eq
        c["funding"] = c.get("funding", 0.0) + float(pos @ F[t]) / eq
        pos = pos * (1 + R[t])
        eq *= 1 + ret[a]
    return {"ret": ret, "sides": sides, "end": eq, **c, **out}


# ---------------------------------------------------------------- the numbers

def numbers(r: dict, days: np.ndarray) -> dict:
    x = r["ret"]
    return {**s2.stats(x, days), "years": lh.year_returns(x, days), "mean_ann": float(x.mean() * m4h.YEAR),
            "end": r["end"], "cost_ann": r["cost"] / len(x) * m4h.YEAR, "funding_ann": r["funding"] / len(x) * m4h.YEAR,
            **{k: int(r[k]) for k in ("wanted", "sent", "skip_min", "cut_skipped")}}


def versus(h: dict, b: dict, days: np.ndarray) -> dict:
    """Hyperliquid's account less Binance's: a year's return, Sharpe, drawdown and the band of the daily difference."""
    d = h["ret"] - b["ret"]
    m = d[metrics.stationary_bootstrap(len(d), dc.BOOT_DRAWS, dc.BOOT_BLOCK, dc.BOOT_SEED)].mean(1) * m4h.YEAR
    return {"mean_ann": float(d.mean() * m4h.YEAR), "sharpe": m4h.ann_sharpe(h["ret"]) - m4h.ann_sharpe(b["ret"]),
            "max_dd": m4h.max_dd(h["ret"]) - m4h.max_dd(b["ret"]), "cagr": m4h.cagr(h["ret"]) - m4h.cagr(b["ret"]),
            "band": [float(np.percentile(m, 5)), float(np.percentile(m, 95))],
            "corr": float(np.corrcoef(h["ret"], b["ret"])[0, 1]), "max_day": float(np.abs(d).max()),
            "max_day_on": dc.day_str(int(days[int(np.abs(d).argmax())]))}


def reading(d: dict, none: float, dead: float) -> dict:
    """The registered reading of `versus`' numbers and the shares of the held coin days without a usable candle and
    with a dead one."""
    c = {"return": d["mean_ann"] >= MIN_RETURN, "sharpe": d["sharpe"] >= MIN_SHARPE, "drawdown": d["max_dd"] <= MAX_DD,
         "band": d["band"][0] > MIN_BAND}
    v = "not comparable" if none > MAX_NONE or none + dead > MAX_NONE_DEAD else \
        "carries over" if all(c.values()) else "worse at the venue"
    return {"verdict": v, "conditions": {k: bool(x) for k, x in c.items()}, "none": none, "dead": dead}


def split(h: dict, b: dict, dR: np.ndarray, syms: list[str], days: np.ndarray) -> dict:
    """H less B in points a year (mean day times 365) by coin, side and year; "price" the price gap at B's weights,
    "rest" what is left (weights that drifted apart, sizes, funding, costs). A day that only closes a coin counts for
    the side it was held on."""
    d, p = h["add"] - b["add"], b["W"] * dR
    f = m4h.YEAR / len(d)
    side = b["sides"].copy()
    side[1:] = np.where(side[1:] == 0, side[:-1], side[1:])
    yr = dc.years_of(days)

    def part(m) -> dict:
        x, y = float(d[m].sum() * f), float(p[m].sum() * f)
        return {"all": x, "price": y, "rest": x - y}
    coin = d.sum(0) * f
    o = [int(j) for j in np.argsort(coin, kind="stable") if coin[j] != 0]
    row = lambda j: {"coin": syms[j].removesuffix("USDT"), "held": int((b["sides"][:, j] != 0).sum()),   # noqa: E731
                     **part(np.s_[:, j])}
    return {"total": part(np.s_[:]), "side": {"long": part(side > 0), "short": part(side < 0)},
            "year": {str(y): part(yr == y) for y in s2.YEARS if (yr == y).any()},
            "coins": len(o), "worst": [row(j) for j in o[:COINS]], "best": [row(j) for j in o[::-1][:COINS]],
            "abs_median": float(np.median(np.abs(coin[o]))) if o else 0.0}


def kind(other: bool, usd_fill: float, usd_end: float) -> str:
    """What a gap is, by the candles of the fill and of the end."""
    if other:
        return "reused ticker"
    lo = min(usd_fill, usd_end)
    return "dead candle" if lo == 0 else "thin candle" if lo < THIN_USD else "real price gap"


def thin(usd: np.ndarray, sides: np.ndarray, traded: np.ndarray, t0: int, syms: list[str], days: np.ndarray) -> dict:
    """The held coin days by the candle of the day held, the orders by the candle whose close filled them."""
    n = len(sides)
    a, j = np.nonzero(sides)
    u = usd[t0 + a + 1, j]
    low, yr = u < THIN_USD, dc.years_of(days)[a]
    names, k = np.unique(j[low], return_counts=True)
    oa, oj = np.nonzero(traded)
    v = usd[t0 + oa, oj]
    return {"held": len(a), "days": n, "dead": int((u == 0).sum()), "thin": int((low & (u > 0)).sum()),
            "none": int((~np.isfinite(u)).sum()), "median_usd": float(np.nanmedian(u)),
            "by_year": {str(y): int((low & (yr == y)).sum()) for y in s2.YEARS},
            "coins": [[syms[names[i]].removesuffix("USDT"), int(k[i])] for i in np.argsort(-k, kind="stable")[:8]],
            "orders": len(oa), "orders_dead": int((v == 0).sum()), "orders_thin": int(((v < THIN_USD) & (v > 0)).sum())}


def perp_return(perp: str, day: int, root=None) -> float | None:
    """Binance's perp from the close of `day` to the next day's close."""
    d = (root or labdata.ROOT / "hist" / "binance_um" / "klines_1d") / f"symbol={perp}"
    files = sorted(d.glob("*.parquet"))
    if not files:
        return None
    k = (pl.concat([pl.read_parquet(f, columns=["open_time_us", "close"]) for f in files], how="vertical_relaxed")
         .filter(pl.col("open_time_us").is_in([day, day + m4h.DAY_US])).unique("open_time_us").sort("open_time_us"))
    return float(k["close"][1] / k["close"][0] - 1) if k.height == 2 else None


def gaps(X: dict, V: dict, usd: np.ndarray, h: dict, b: dict, t0: int, root=None) -> list[dict]:
    """The GAPS held coin days whose returns differ most between the venues."""
    n = len(b["ret"])
    d = np.where(b["sides"] != 0, V["hyperliquid"]["R"][t0:t0 + n] - V["binance"]["R"][t0:t0 + n], 0.0)
    out = []
    for i in np.argsort(-np.abs(d), axis=None, kind="stable")[:GAPS]:
        a, j = (int(q) for q in np.unravel_index(i, d.shape))
        t = t0 + a
        out.append({"coin": X["syms"][j].removesuffix("USDT"), "day": dc.day_str(int(X["days"][t]) + m4h.DAY_US),
                    "side": "long" if b["sides"][a, j] > 0 else "short", "hl": float(V["hyperliquid"]["R"][t, j]),
                    "spot": float(V["binance"]["R"][t, j]), "perp": perp_return(X["perp"][j], int(X["days"][t]), root),
                    "ratio_before": float(V["ratio"][t, j]), "ratio_after": float(V["ratio"][t + 1, j]),
                    "usd": float(usd[t + 1, j]), "points": float((h["add"] - b["add"])[a, j]),
                    "kind": kind(bool(V["other"][t, j]), float(usd[t, j]), float(usd[t + 1, j]))})
    return out


# ---------------------------------------------------------------- the stages

def rep_dir():
    from .. import report
    d = report.REPORTS / NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def handover(X: dict, S: np.ndarray, sides: np.ndarray, t0: int) -> pl.DataFrame:
    """What the second program takes over: per fill day (its 00:00) the wanted sides and the cost of every coin that is
    wanted or was the day before."""
    prev = np.vstack([np.zeros((1, sides.shape[1]), dtype=sides.dtype), sides[:-1]])
    a, j = np.nonzero((sides != 0) | (prev != 0))
    return pl.DataFrame({"fill_us": X["days"][t0 + a] + m4h.DAY_US, "symbol": [X["syms"][q] for q in j],
                         "perp": [X["perp"][q] for q in j], "coin": [X["coin"][q] for q in j],
                         "side": sides[a, j].astype(np.int64), "cost": S[t0 + a, j], "dec": [X["dec"][q] for q in j]})


def study(X: dict, S: np.ndarray, listed: np.ndarray, close: np.ndarray, C: np.ndarray, usd: np.ndarray, F: np.ndarray,
          t0: int, t1: int, stored: np.ndarray, perp_root=None) -> tuple[dict, dict]:
    """(the result, the judged pair's accounts) of the targets of rows t0..t1. Stops when the replay at the backtest's
    own prices is not the stored series."""
    n, od = t1 - t0 + 1, X["days"][t0:t1 + 1]
    own = account(X, {"px": X["P"] * X["mult"], "R": np.nan_to_num(X["R"]), "F": paid(X["F_hl"], X["Fb"])}, S, t0, n,
                  listed=listed)
    off = float(np.max(np.abs(own["ret"] - stored))) if len(stored) == n else None
    if off is None or off > TOL:
        raise SystemExit(f"the replay at the backtest's prices is not the stored series (largest difference {off})")
    a, j = np.nonzero(own["sides"])
    V = venues(X, close, C, F, (np.r_[t0 + a, t0 + a + 1], np.r_[j, j]))
    run = {(v, o): account(X, V[v], S, t0 + o, n, own["sides"]) for v in ("binance", "hyperliquid") for o in (0, 1)}
    B, H = run[("binance", 1)], run[("hyperliquid", 1)]
    d, late = versus(H, B, od), t0 + 1
    held = own["sides"] != 0
    none = held & ~V["usable"][late:late + n]
    dead = held & ~none & (np.minimum(usd[late:late + n], usd[late + 1:late + 1 + n]) == 0)
    dR = V["hyperliquid"]["R"] - V["binance"]["R"]
    out = {"replay_diff": off, "days": n, "first": dc.day_str(int(od[0])), "last": dc.day_str(int(od[-1])),
           "series": {"stored": numbers(own, od), "B-early": numbers(run[("binance", 0)], od),
                      "H-early": numbers(run[("hyperliquid", 0)], od), "B": numbers(B, od), "H": numbers(H, od)},
           "diff": d, "diff_early": versus(run[("hyperliquid", 0)], run[("binance", 0)], od),
           "reading": reading(d, float(none.sum() / held.sum()), float(dead.sum() / held.sum())),
           "no_candle": [[X["syms"][q].removesuffix("USDT"), dc.day_str(int(X["days"][late + p]) + m4h.DAY_US)]
                         for p, q in zip(*np.nonzero(none))],
           "other": sorted({X["syms"][q] for q in np.nonzero(V["other"])[1]}),
           "no_close": int((held & ~np.isfinite(close[late:late + n])).sum()),
           "no_funding": int((held & ~np.isfinite(F[late:late + n])).sum()),
           "split": split(H, B, dR[late:late + n], X["syms"], od), "gaps": gaps(X, V, usd, H, B, late, perp_root),
           "thin": thin(usd, own["sides"], H["traded"], late, X["syms"], od),
           "returns": {"B": [round(float(x), 13) for x in B["ret"]], "H": [round(float(x), 13) for x in H["ret"]]}}
    return out, {"B": B, "H": H, "sides": own["sides"], "late": late}


def run(log=print) -> int:
    rp = lh.load("repro")
    if not rp["ok"]:
        raise SystemExit("the stored m4_hl_small series was not reproduced")
    Q, st, _, X, I = lh.prepare(log)
    stored = json.loads((dc.RESULTS / f"{mb.NAME}.json").read_text(encoding="utf-8"))["books"][BOOK]["single"]["clean"]
    if st["sha256"] != rp["panel"]:
        raise SystemExit("the panel is not the one the stored series was reproduced on")
    close = m4h.panel_matrix(Q, X["days"], X["syms"], "close")
    t0, t1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
    C, usd = candles(X["days"], X["coin"])
    F = funding_0(X["days"], X["coin"], X["cols"])
    o, r = study(X, I["costs"], I["listed"], close, C, usd, F, t0, t1, np.asarray(stored["oos_returns"], dtype=float))
    handover(X, I["costs"], r["sides"], r["late"]).write_parquet(rep_dir() / "targets.parquet")
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "panel": st["sha256"],
         "repro": {k: rp[k] for k in ("ok", "days", "max_diff", "sharpes", "sharpe_diff")}, **o}
    (rep_dir() / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    write(o)
    log(f"done: {o['reading']['verdict']}, {o['diff']['mean_ann'] * 100:+.2f} points a year")
    return 0


# ---------------------------------------------------------------- the results file

HEAD = """# m4_hl_small's record at Hyperliquid's own daily closes

Pre-registered in `results/m4h_hl_prices_prereg.md` (committed first). Code: `lab.experiments.m4h_hl_prices`, a second
program `lab.experiments.m4h_hl_prices_check`, tests `tests/test_m4h_hl_prices.py`. The tables below the marker are
generated."""


def write(o: dict) -> None:
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float) + "\n", encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)


def markdown(o: dict) -> str:
    d, r, s, th = o["diff"], o["reading"], o["split"], o["thin"]
    pt = lambda x: f"{x * 100:+.2f}"                                              # noqa: E731
    yes = lambda k: "yes" if r["conditions"][k] else "no"                         # noqa: E731
    L = [f"Generated {o['generated']}. The targets of {o['first']} to {o['last']} ({o['days']} days), 230 USD at the "
         f"start, era's costs, Hyperliquid's funding. Clean panel {o['panel'][:12]}. Nothing from 2026-07-01 read. 0 "
         f"trials.", "",
         f"Reproduction: the stored late series within {o['repro']['max_diff']:.1e} a day on a refit, and the replay "
         f"used here at the backtest's 01:00 prices within {o['replay_diff']:.1e}.", "",
         f"## Reading: {r['verdict']}", "", "| H less B | value | bar | holds |", "|---|---|---|---|",
         f"| yearly return, points | {pt(d['mean_ann'])} | at least {MIN_RETURN * 100:.0f} | {yes('return')} |",
         f"| Sharpe | {d['sharpe']:+.3f} | at least {MIN_SHARPE:.2f} | {yes('sharpe')} |",
         f"| worst drawdown, points deeper | {pt(d['max_dd'])} | at most {MAX_DD * 100:.0f} | {yes('drawdown')} |",
         f"| band 5 to 95 %, points a year | {pt(d['band'][0])} to {pt(d['band'][1])} | lower end above "
         f"{MIN_BAND * 100:.0f} | {yes('band')} |",
         f"| held coin days without a usable candle / with a dead one | {r['none']:.3%} / {r['dead']:.3%} | at most "
         f"{MAX_NONE:.0%} / together {MAX_NONE_DEAD:.0%} | {'no' if r['verdict'] == 'not comparable' else 'yes'} |", "",
         f"The two daily series correlate {d['corr']:.4f}; the widest day is {d['max_day'] * 100:.2f} points "
         f"(targets of {d['max_day_on']}).", "", "## The series", "",
         "| series | Sharpe | mean a year | CAGR | worst drawdown | 230 USD became | 2024 / 2025 / 2026 | costs | funding "
         "| entries wanted / sent | cuts under 10 USD |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    name = {"stored": "stored, 01:00, Binance", "B-early": "B-early, 00:00 an hour before, Binance",
            "H-early": "H-early, the same, Hyperliquid", "B": "**B**, 00:00 one close late, Binance",
            "H": "**H**, the same, Hyperliquid"}
    L += [f"| {name[k]} | {v['sharpe']:.2f} | {v['mean_ann']:.1%} | {v['cagr']:.1%} | {v['max_dd']:.1%} | {v['end']:.0f} | "
          f"{' / '.join(f'{y:.1%}' for y in v['years'].values())} | {v['cost_ann']:.1%} | {v['funding_ann']:+.1%} | "
          f"{v['wanted']} / {v['sent']} | {v['cut_skipped']} |" for k, v in o["series"].items()]
    e = o["diff_early"]
    L += ["", f"H-early less B-early, not judged: {pt(e['mean_ann'])} points a year (band {pt(e['band'][0])} to "
              f"{pt(e['band'][1])}), Sharpe {e['sharpe']:+.3f}, drawdown {pt(e['max_dd'])}.", "",
          "## Where H less B comes from, points a year", "",
          "| part | all | price at B's weights | the rest |", "|---|---|---|---|"]
    row = lambda t, p: f"| {t} | {pt(p['all'])} | {pt(p['price'])} | {pt(p['rest'])} |"          # noqa: E731
    L += [row("**all**", s["total"]), *(row(k, v) for k, v in s["side"].items()),
          *(row(f"decided in {k}", v) for k, v in s["year"].items())]
    L += ["", f"By coin, {s['coins']} coins, the median one moves it {s['abs_median'] * 100:.3f} points:", "",
          "| coin | days held | all | price | the rest |", "|---|---|---|---|---|"]
    L += [f"| {c['coin']} | {c['held']} | {pt(c['all'])} | {pt(c['price'])} | {pt(c['rest'])} |"
          for c in s["worst"] + s["best"][::-1]]
    L += ["", "## The ten widest held coin days", "", "The day is the one held (00:00 to 00:00). Ratio: Hyperliquid's "
          "close over Binance's spot, before and after.", "",
          "| coin | day | side | Hyperliquid | Binance spot | Binance perp | ratio | turnover, USD | points of the day | "
          "what it is |", "|---|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {g['coin']} | {g['day']} | {g['side']} | {g['hl']:+.2%} | {g['spot']:+.2%} | "
          f"{'none' if g['perp'] is None else format(g['perp'], '+.2%')} | {g['ratio_before']:.4f} to "
          f"{g['ratio_after']:.4f} | {g['usd']:,.0f} | {pt(g['points'])} | {g['kind']} |" for g in o["gaps"]]
    none = ", ".join(f"{a} {b}" for a, b in o["no_candle"]) or "none"
    L += ["", "## Where a paper fill is doubtful", "",
          f"Of {th['held']:,} held coin days {th['dead']} had a candle without volume and {th['thin']} one under "
          f"{THIN_USD:,.0f} USD ({th['thin'] / th['held']:.1%}); by year "
          + ", ".join(f"{k} {v}" for k, v in th["by_year"].items()) + "; most: "
          + ", ".join(f"{a} {b}" for a, b in th["coins"]) + f". The median held candle turned over "
          f"{th['median_usd']:,.0f} USD. Of {th['orders']:,} orders {th['orders_dead']} were filled at a close of a dead "
          f"candle and {th['orders_thin']} at one of a thin candle.", "",
          f"Held days without a candle, at Binance's return in both: {none}. Reused tickers: "
          f"{', '.join(o['other']) or 'none'}. Held days without a Binance close: {o['no_close']}, without Hyperliquid's "
          f"funding: {o['no_funding']}."]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--report" in argv:
        write(json.loads((rep_dir() / "latest.json").read_text(encoding="utf-8")))
        return 0
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)         # noqa: E731
    return {"repro": lh.repro, "run": run}[argv[argv.index("--stage") + 1]](log)


if __name__ == "__main__":
    raise SystemExit(main())
