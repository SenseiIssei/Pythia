"""The perps long/short paper records split into market exposure and residual (results/perps_forward_beta_prereg.md).

    PYTHIA_REPORTS=<scratch> PYTHIA_TRIALS_REGISTRY=<the run's copy> flock <heavy lock> \
        python -m lab.experiments.perps_forward_beta [--no-register]

Per book (m4_perps, m4_hl_small, perps_neutral, funding_carry, picks_ls_v2) its forward record from the journal
(each start to the row of LAST_ROW, row d covering the UTC days from the previous row's date to d-1) and its backtest
series (M4L's two, M4S2's perps_neutral, funding_carry rebuilt on M4L's frozen panel; picks_ls_v2 has none), each
regressed by OLS with a per-day intercept on (a) BTC, (b) the equal-weight return of the book's own universe and
(c) BTC, the universe less BTC and the universe's low-vol minus high-vol book (funding_carry's shape, price only).
Bands from a circular moving block bootstrap of the rows. Reads only: <data>/paper, <data>/lab-cache's panels,
<data>/reports/forward/backtest, <data>/free/perps_all's listings, results/m4_step2.json. Nothing a live bot, a
wallet or the engine reads changes. Writes results/perps_forward_beta.md below the marker; 9 trials in R5's
registry, counted only, before the first number.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..data import ROOT
from . import director_common as dc

NAME = "perps_forward_beta"
PREREG = "results/perps_forward_beta_prereg.md"
DAY_US = 86_400_000_000
START_EQUITY = 10_000.0
LAST_ROW = "2026-11-30"                     # its run closes 2026-11-29, the panel's last full day
SEED, DRAWS = 20261130, 2000
BLOCK = {"forward": 5, "backtest": 20}
BAND = (5, 95)
K, HOLD = 10, 3                             # funding_carry's low-vol book: 10/10, three 3-day tranches
LIQ_BACK = 3                                # days a day without perp rows looks back (fill_day)
CARRY_COST = 0.0010                         # funding_carry's judged 10 bps per unit of turnover
BT_FROM, BT_TO = "2024-01-01", "2026-06-28"  # M4L's decision days
BOOKS = {
    "m4_perps": {"venue": "kraken_futures", "n": 100, "backtest": "m4l"},
    "m4_hl_small": {"venue": "hyperliquid", "n": 100, "backtest": "m4l"},
    "perps_neutral": {"venue": "kraken_futures", "n": 100, "backtest": "m4s2"},
    "funding_carry": {"venue": "kraken_futures", "n": 100, "backtest": "carry"},
    "picks_ls_v2": {"venue": None, "n": 50, "backtest": None},
}
PANEL_COLS = ["day", "symbol", "ret", "R1", "vol28", "perp_adv28", "eligible", "fund7", "fund_hold", "perp"]


def trials() -> list[dict]:
    return [{"id": f"hand:{NAME}:{b}:{s}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
            for b, c in BOOKS.items() for s in ("forward", "backtest") if s == "forward" or c["backtest"]]


def dnum(day: str) -> int:
    return date.fromisoformat(day).toordinal() - date(1970, 1, 1).toordinal()


# ---------------------------------------------------------------- the fits

def ols(y: np.ndarray, X: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(X, y, rcond=None)[0]


def designs(span: np.ndarray, regs: dict[str, np.ndarray]) -> dict[str, tuple[list[str], np.ndarray]]:
    """The three fits' regressors after the per-day intercept (its column the days a row covers): (a) BTC, (b) U,
    (c) BTC, U - BTC and LV (LV left out when the series has none)."""
    btc, u, lv = regs["btc"], regs["u"], regs.get("lv")
    c_names, c_cols = ["btc", "u_less_btc"], [btc, u - btc]
    if lv is not None:
        c_names.append("lv")
        c_cols.append(lv)
    return {"a": (["btc"], np.column_stack([span, btc])), "b": (["u"], np.column_stack([span, u])),
            "c": (c_names, np.column_stack([span, *c_cols]))}


def fit(y: np.ndarray, span: np.ndarray, names: list[str], X: np.ndarray) -> dict:
    """OLS with the intercept per day; the residual return over the window is that intercept times the days."""
    b = ols(y, X)
    e = y - X @ b
    sst = float(((y - y.mean()) ** 2).sum())
    return {"alpha_day": float(b[0]), "residual": float(b[0] * span.sum()), **dict(zip(names, map(float, b[1:]))),
            "r2": 1 - float((e ** 2).sum()) / sst if sst > 0 else float("nan")}


def zero_beta(first: float, y: np.ndarray, X: np.ndarray, coef: np.ndarray) -> float:
    """(1 + the first row) x the product of (1 + y - the fitted exposure), less 1: the record without its exposures
    (the intercept stays)."""
    return float((1 + first) * np.prod(1 + y - X[:, 1:] @ coef[1:]) - 1)


def block_idx(n: int, block: int, draws: int, seed: int = SEED) -> np.ndarray:
    """(draws, n) row indices of a circular moving block bootstrap."""
    rng = np.random.default_rng(seed)
    nb = -(-n // block)
    starts = rng.integers(0, n, (draws, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % n
    return idx.reshape(draws, -1)[:, :n]


def study(y: np.ndarray, span: np.ndarray, regs: dict[str, np.ndarray], first: float = 0.0,
          block: int = 5, draws: int = DRAWS, seed: int = SEED) -> dict:
    """Fits (a), (b) and (c) with their bands, the record and its zero-beta records, the exposure part."""
    y, span = np.asarray(y, float), np.asarray(span, float)
    regs = {k: np.asarray(v, float) for k, v in regs.items() if v is not None}
    D = designs(span, regs)
    record = float((1 + first) * np.prod(1 + y) - 1)
    out = {"rows": int(len(y)), "days": int(span.sum()), "record": record}
    idx = block_idx(len(y), block, draws, seed)
    for k, (names, X) in D.items():
        f = fit(y, span, names, X)
        f["zero_beta"] = zero_beta(first, y, X, ols(y, X))
        boots = {n: [] for n in ["residual", *names]}
        for ii in idx:
            Xi, yi = X[ii], y[ii]
            if np.linalg.matrix_rank(Xi) < X.shape[1]:
                continue
            b = ols(yi, Xi)
            boots["residual"].append(b[0] * span.sum())
            for j, n in enumerate(names):
                boots[n].append(b[j + 1])
        f["band"] = {n: [float(np.percentile(v, BAND[0])), float(np.percentile(v, BAND[1]))] if v else [None, None]
                     for n, v in boots.items()}
        out[k] = f
    out["exposure_part"] = record - out["c"]["zero_beta"]
    out["verdict"] = verdict(out)
    out["lean"] = lean(out["a"]["band"]["btc"])
    return out


def verdict(r: dict) -> str:
    lo, hi = r["c"]["band"]["residual"]
    if lo is not None and lo > 0:
        return "not explained by exposure"
    if hi is not None and hi < 0:
        return "worse than its exposure"
    if r["record"] > 0 and r["exposure_part"] >= 0.5 * r["record"]:
        return "explained by exposure"
    return "too short to tell"


def lean(band: list) -> str:
    lo, hi = band
    if hi is not None and hi < 0:
        return "leans short"
    if lo is not None and lo > 0:
        return "leans long"
    return "no lean shown"


def matches(fwd: dict, bt: dict) -> dict[str, str]:
    """Per beta of fits (a), (b) and (c): the backtest's point inside the forward band, or not."""
    out = {}
    for k in ("a", "b", "c"):
        for n, (lo, hi) in fwd[k]["band"].items():
            if n == "residual" or n not in bt[k]:
                continue
            out[f"{k}:{n}"] = ("matches" if lo is not None and lo <= bt[k][n] <= hi else "differs")
    return out


# ---------------------------------------------------------------- the forward records

def journal(book: str, root: Path | None = None, last: str = LAST_ROW) -> list[tuple[str, float]]:
    """(date, equity) of the journal, the last row of a date, up to and including `last`."""
    p = (root or ROOT) / "paper" / book / "journal.csv"
    by: dict[str, float] = {}
    with p.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = r.get("date") or ""
            try:
                eq = float(r["equity"])
            except (KeyError, TypeError, ValueError):
                continue
            if d and d <= last and np.isfinite(eq):
                by[d] = eq
    return sorted(by.items())


def forward_rows(rows: list[tuple[str, float]]) -> tuple[float, np.ndarray, list[list[int]]]:
    """The first row's return (entry), the later rows' returns and the UTC day numbers each covers: row d after the
    row of date p covers the days p to d-1."""
    first = rows[0][1] / START_EQUITY - 1
    y, spans = [], []
    for (p, e0), (d, e1) in zip(rows, rows[1:]):
        y.append(e1 / e0 - 1)
        spans.append(list(range(dnum(p), dnum(d))))
    return first, np.array(y), spans


def compound(daily: dict[int, float], spans: list[list[int]]) -> np.ndarray | None:
    """A regressor compounded over each row's days; None when a day is missing."""
    out = []
    for s in spans:
        if any(d not in daily or not np.isfinite(daily[d]) for d in s):
            return None
        out.append(float(np.prod([1 + daily[d] for d in s]) - 1))
    return np.array(out)


# ---------------------------------------------------------------- the regressors

def listing(venue: str | None, root: Path | None = None) -> dict | None:
    """{coin: (first us, end us or None)} from T12b's listing history (reachable_venues_t12.listings). Kraken from its
    opening date: the collector's first funding record starts 2025-10-15 for the older perps, before the backtest's
    days would have none."""
    if venue is None:
        return None
    from . import reachable_venues_t12 as t12
    p = (root or ROOT) / "free" / "perps_all" / venue / "listings.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    if venue == "kraken_futures":
        doc = {k: {**e, "first_ts_us": e.get("opening_us") or e.get("first_ts_us")} for k, e in doc.items()}
    return t12.listings(venue, doc)


def load_panel(path: Path, last_day: str | None = None) -> dict:
    """Day x symbol matrices of the columns the regressors and the carry rebuild need."""
    lf = pl.scan_parquet(path).select(PANEL_COLS)
    if last_day:
        lf = lf.filter(pl.col("day") <= dc.us(last_day))
    P = lf.collect()
    days = np.sort(P["day"].unique().to_numpy())
    syms = np.sort(P["symbol"].unique().to_numpy())
    di = {d: i for i, d in enumerate(days)}
    si = {s: i for i, s in enumerate(syms)}
    r = np.array([di[d] for d in P["day"].to_numpy()], dtype=np.int64)
    c = np.array([si[s] for s in P["symbol"].to_numpy()], dtype=np.int64)
    out = {"days": days, "syms": syms}
    elig = P["eligible"].fill_null(False).to_numpy()
    perp = P["perp"].is_not_null().to_numpy()
    for col in ("ret", "R1", "vol28", "perp_adv28", "fund7", "fund_hold"):
        m = np.full((len(days), len(syms)), np.nan)
        v = P[col].cast(pl.Float64).to_numpy()
        keep = np.isfinite(v)
        if col in ("vol28", "perp_adv28", "fund7"):
            keep &= elig & perp                 # scores and liquidity from the eligible perps (xs_daily.matrices)
        m[r[keep], c[keep]] = v[keep]
        out[col] = m
    return out


def fill_day(liq: np.ndarray, back: int = LIQ_BACK) -> np.ndarray:
    """A day the panel holds no perp row for (2026-10-28 and 10-31: perp, perp_adv28 null for every coin) takes the
    last day's values that has them, up to `back` days before: 28-day means a day old (a deviation from the prereg,
    stated in the result)."""
    out = liq.copy()
    for t in range(1, len(out)):
        if not np.isfinite(out[t]).any():
            for k in range(1, back + 1):
                if t - k >= 0 and np.isfinite(liq[t - k]).any():
                    out[t] = liq[t - k]
                    break
    return out


def listed_next(M: dict, lst: dict | None) -> np.ndarray:
    """(T, N) the column's coin is on the venue on the UTC day after row t (the day its return accrues)."""
    if lst is None:
        return np.ones((len(M["days"]), len(M["syms"])), dtype=bool)
    from . import reachable_venues_t12 as t12
    return t12.on_venue(M["days"] + DAY_US, [t12.coin_key(s) for s in M["syms"]], lst)


def factors(M: dict, lst: dict | None, n: int) -> dict[str, dict[int, float]]:
    """{btc, u, lv: {UTC day number: return}}: BTC's day, the equal-weight day of the n most liquid eligible perps on
    the venue at the close before, and funding_carry's low-vol book of that universe (price only, no costs)."""
    from . import xs_daily as xs
    days = M["days"]
    T = len(days)
    nxt = np.full_like(M["ret"], np.nan)
    nxt[:-1] = M["ret"][1:]
    liq = np.where(listed_next(M, lst), fill_day(M["perp_adv28"]), np.nan)
    score = -fill_day(M["vol28"])
    u = np.full(T, np.nan)
    for t in range(T - 1):
        ok = np.isfinite(score[t]) & np.isfinite(liq[t])
        idx = np.flatnonzero(ok)
        idx = idx[np.argsort(-liq[t, idx])][:n]
        if len(idx) >= 2 * K:
            u[t] = float(np.nan_to_num(nxt[t, idx]).mean())
    B = {"R": nxt, "perp_adv28": liq, "fund": np.zeros_like(nxt), "fund7_raw": M["fund7"]}
    lv = xs.book(B, score, K, HOLD, n, True)[0]
    lv = np.where(np.isfinite(u), lv, np.nan)
    j = int(np.flatnonzero(M["syms"] == "BTCUSDT")[0])
    dn = days // DAY_US
    out = {"btc": {int(d): float(x) for d, x in zip(dn, M["ret"][:, j]) if np.isfinite(x)}}
    out["u"] = {int(d) + 1: float(x) for d, x in zip(dn, u) if np.isfinite(x)}
    out["lv"] = {int(d) + 1: float(x) for d, x in zip(dn, lv) if np.isfinite(x)}
    return out


# ---------------------------------------------------------------- the backtest series

def backtest_series(book: str, root: Path | None = None, results: Path | None = None) -> tuple[list[int], np.ndarray] | None:
    """(UTC return day numbers, returns) of a stored backtest series: M4L's (decision day + 1) or M4S2's (return
    days). None for funding_carry (rebuilt) and picks_ls_v2 (none)."""
    kind = BOOKS[book]["backtest"]
    if kind == "m4l":
        s = json.loads(((root or ROOT) / "reports" / "forward" / "backtest" / f"{book}.json").read_text("utf-8"))
        d0 = dnum(s["first"]) + 1
    elif kind == "m4s2":
        s = json.loads(((results or dc.RESULTS) / "m4_step2.json").read_text("utf-8"))["books"][book]
        s = {**s, "returns": s["oos_returns"]}
        d0 = dnum(s["first"])
    else:
        return None
    r = np.asarray(s["returns"], float)
    return list(range(d0, d0 + len(r))), r


def carry_rebuild(M: dict, lst: dict | None) -> tuple[list[int], np.ndarray]:
    """funding_carry's paper rule on M4L's frozen panel: F7 10/10 of the 100 most liquid perps the venue lists on the
    fill day, three 3-day tranches, funding both ways, 10 bps (xs_daily.book on R1, decision day t booked on t+1)."""
    from . import xs_daily as xs
    liq = np.where(listed_next(M, lst), fill_day(M["perp_adv28"]), np.nan)
    B = {"R": M["R1"], "perp_adv28": liq, "fund": np.nan_to_num(M["fund_hold"]), "fund7_raw": M["fund7"]}
    score = np.where(np.isfinite(liq), -fill_day(M["fund7"]), np.nan)
    g, tu, fu, _ = xs.book(B, score, K, HOLD, 100, True)
    net = g + fu - tu * CARRY_COST
    keep = (M["days"] >= dc.us(BT_FROM)) & (M["days"] <= dc.us(BT_TO))
    return [int(d) + 1 for d in M["days"][keep] // DAY_US], net[keep]


def on_days(F: dict[str, dict[int, float]], days: list[int], y: np.ndarray) -> tuple[np.ndarray, dict, list[str]]:
    """The series and its regressors on the days all of BTC and U have; LV left out when it has none of them."""
    keep = np.array([d in F["btc"] and d in F["u"] for d in days])
    ds = [d for d, k in zip(days, keep) if k]
    regs = {"btc": np.array([F["btc"][d] for d in ds]), "u": np.array([F["u"][d] for d in ds])}
    missing = []
    if all(d in F["lv"] for d in ds):
        regs["lv"] = np.array([F["lv"][d] for d in ds])
    else:
        missing.append("lv")
    return np.asarray(y)[keep], regs, missing


# ---------------------------------------------------------------- the run

def run(log=print) -> dict:
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "books": {}}
    lsts = {v: listing(v) for v in {c["venue"] for c in BOOKS.values()}}
    log("forward panel")
    Mf = load_panel(ROOT / "lab-cache" / "xs_daily_panel.parquet")
    Ff = {b: factors(Mf, lsts[c["venue"]], c["n"]) for b, c in BOOKS.items()}
    btc_days = sorted(Ff["m4_perps"]["btc"])
    del Mf
    log("backtest panel (M4L, frozen)")
    Mb = load_panel(ROOT / "lab-cache" / "m4l_panel.parquet", "2026-06-30")
    Fb = {b: factors(Mb, lsts[c["venue"]], c["n"]) for b, c in BOOKS.items() if c["backtest"]}
    carry = carry_rebuild(Mb, lsts["kraken_futures"])
    del Mb
    for b, c in BOOKS.items():
        rows = journal(b)
        first, y, spans = forward_rows(rows)
        F = Ff[b]
        regs = {k: compound(F[k], spans) for k in ("btc", "u", "lv")}
        missing = [k for k, v in regs.items() if v is None]
        if regs["btc"] is None or regs["u"] is None:
            out["books"][b] = {"forward": None, "missing": missing}
            continue
        span = np.array([len(s) for s in spans], float)
        res = {"first": rows[0][0], "last": rows[-1][0], "missing": missing,
               "btc_window": float(np.prod([1 + F["btc"][d] for d in range(dnum(rows[0][0]), dnum(rows[-1][0]))]) - 1),
               "forward": study(y, span, regs, first, BLOCK["forward"])}
        log(f"{b}: forward {res['forward']['verdict']}")
        if c["backtest"]:
            s = carry if c["backtest"] == "carry" else backtest_series(b)
            yb, rb, mb = on_days(Fb[b], *s)
            res["backtest"] = study(yb, np.ones(len(yb)), rb, 0.0, BLOCK["backtest"])
            res["backtest"].update({"first": dc.day_str(s[0][0] * DAY_US), "last": dc.day_str(s[0][-1] * DAY_US),
                                    "missing": mb, "source": c["backtest"]})
            res["match"] = matches(res["forward"], res["backtest"])
        out["books"][b] = res
    out["panel_last"] = dc.day_str(btc_days[-1] * DAY_US)
    return out


# ---------------------------------------------------------------- the results file

HEAD = """# The perps long/short paper records split into market exposure and residual

Pre-registered in `results/perps_forward_beta_prereg.md` (committed first). Code: `lab.experiments.perps_forward_beta`,
tests `tests/test_perps_forward_beta.py`. The tables below the marker are generated.
"""

SOURCE = {"m4l": "M4L frozen panel", "m4s2": "M4S2 tested (one close late)", "carry": "rebuilt on M4L's panel"}


def _p(v, digits: int = 2) -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v * 100:+.{digits}f} %"


def _b(v) -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v:+.2f}"


def _band(lo, hi, pct: bool = False) -> str:
    f = _p if pct else _b
    return f"{f(lo)} to {f(hi)}"


def markdown(o: dict) -> str:
    md = [f"Generated {o['generated']}. Forward rows to {LAST_ROW} (the panel's last day {o.get('panel_last')}); "
          f"bands {BAND[0]} % to {BAND[1]} %, circular block bootstrap of the rows ({BLOCK['forward']} forward, "
          f"{BLOCK['backtest']} backtest), {DRAWS:,} draws, seed {SEED}.\n"]
    md.append("## Forward: record, betas, residual\n")
    rows = []
    for b, r in o["books"].items():
        f = r.get("forward")
        if not f:
            rows.append({"book": b, "verdict": "no fit: " + ", ".join(r.get("missing", []))})
            continue
        rows.append({"book": b, "window": f"{r['first']} to {r['last']}", "days": f["days"], "record": _p(f["record"]),
                     "BTC": _p(r["btc_window"], 1),
                     "beta_btc (a)": f"{_b(f['a']['btc'])} ({_band(*f['a']['band']['btc'])})",
                     "beta_u (b)": f"{_b(f['b']['u'])} ({_band(*f['b']['band']['u'])})",
                     "residual (c)": f"{_p(f['c']['residual'])} ({_band(*f['c']['band']['residual'], pct=True)})",
                     "zero beta (a)": _p(f["a"]["zero_beta"]), "zero beta (c)": _p(f["c"]["zero_beta"]),
                     "verdict": f"{f['verdict']}; {f['lean']}"})
    md.append(dc.table(rows, ["book", "window", "days", "record", "BTC", "beta_btc (a)", "beta_u (b)", "residual (c)",
                              "zero beta (a)", "zero beta (c)", "verdict"]))
    md.append("\n(a) y on BTC, (b) y on the universe U, (c) y on BTC, U - BTC and LV; the residual is (c)'s intercept "
              "per day times the days. Zero beta: the record with the fitted exposure taken out of every row.\n")
    md.append("## Fit (c) in full\n")
    rows = []
    for b, r in o["books"].items():
        for s in ("forward", "backtest"):
            f = r.get(s)
            if not f:
                continue
            c = f["c"]
            rows.append({"book": b, "series": s if s == "forward" else f"backtest ({SOURCE[f['source']]})",
                         "window": f"{r['first']} to {r['last']}" if s == "forward" else f"{f['first']} to {f['last']}",
                         "rows": f["rows"], "record": _p(f["record"]),
                         "btc": f"{_b(c['btc'])} ({_band(*c['band']['btc'])})",
                         "u_less_btc": f"{_b(c['u_less_btc'])} ({_band(*c['band']['u_less_btc'])})",
                         "lv": f"{_b(c['lv'])} ({_band(*c['band']['lv'])})" if "lv" in c else "left out",
                         "r2": f"{c['r2']:.2f}",
                         "residual": f"{_p(c['residual'])} ({_band(*c['band']['residual'], pct=True)})",
                         "residual_a_year": _p(c["alpha_day"] * 365, 1)})
    md.append(dc.table(rows, ["book", "series", "window", "rows", "record", "btc", "u_less_btc", "lv", "r2", "residual",
                              "residual_a_year"]))
    md.append("\n## Backtest against forward\n")
    rows = []
    for b, r in o["books"].items():
        bt = r.get("backtest")
        if not bt:
            rows.append({"book": b, "backtest": "none on disk, left out"})
            continue
        f = r["forward"]
        m = r["match"]
        rows.append({"book": b, "backtest": SOURCE[bt["source"]],
                     "beta_btc (a)": f"{_b(bt['a']['btc'])} vs {_b(f['a']['btc'])}: {m['a:btc']}",
                     "beta_u (b)": f"{_b(bt['b']['u'])} vs {_b(f['b']['u'])}: {m['b:u']}",
                     "btc (c)": f"{_b(bt['c']['btc'])} vs {_b(f['c']['btc'])}: {m['c:btc']}",
                     "lv (c)": (f"{_b(bt['c']['lv'])} vs {_b(f['c']['lv'])}: {m['c:lv']}" if "c:lv" in m else "n/a"),
                     "backtest verdict": bt["verdict"]})
    md.append(dc.table(rows, ["book", "backtest", "beta_btc (a)", "beta_u (b)", "btc (c)", "lv (c)", "backtest verdict"]))
    md.append("\nBacktest point against the forward point; \"matches\" when the backtest's point is inside the forward "
              "band.\n")
    miss = [f"{b} {s}: {', '.join(m)}" for b, r in o["books"].items()
            for s, m in (("forward", r.get("missing") or []), ("backtest", (r.get("backtest") or {}).get("missing") or []))
            if m]
    md.append("Regressors left out: " + ("; ".join(miss) if miss else "none") + ".\n")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--no-register" not in argv:
        metrics.register(trials())                          # the nine trials, before the numbers
    o = run()
    from .. import report
    d = report.REPORTS / NAME
    d.mkdir(parents=True, exist_ok=True)
    (d / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
