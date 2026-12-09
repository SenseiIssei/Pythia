"""P9: spot long against perp short of the same coin on Hyperliquid, the funding carry of one venue.

Pre-registered in results/hl_basis_p9_prereg.md; results in results/hl_basis_p9.md and .json.

    PYTHIA_FREE=<lake with hl_spot and perps_all> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hl_basis_p9 [--no-register] [--spreads <saved results/hl_basis_p9.json>]
    python -m lab.experiments.hl_basis_p9 --report      results/hl_basis_p9.md again from the .json

Reads the candidate pairs and daily candles of lab.collect.hl_spot (<free>/hl_spot), Hyperliquid's hourly funding of
every perp (<free>/perps_all/hyperliquid/funding, T12b) and HLP's stored history (results/hlp_history.json, H1), all
cut at 2026-07-01 00:00 UTC (the lockbox is not read). The mapping check and the point in time universe, then two
books (always, carry_on) at 150 and 50 USD: equal pairs of spot long and perp short (short at 2x, 1.5 x N a pair, at
most floor(C / 15) pairs), decided on Sunday's close, filled at Monday's close, a margin guard at +35 %, funding on
the short, taker fees and the half spreads of three l2Book snapshots taken at the run. Two counted trials registered
before any number. No account, key, order or book.
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from . import director_common as dc
from . import hlp_h1

NAME = "hl_basis_p9"
PREREG = "results/hl_basis_p9_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
API = "https://api.hyperliquid.xyz/info"
CUT_US = pit.us_of(date(2026, 7, 1))            # nothing at or after 2026-07-01 00:00 UTC is read
DAY_US = pit.DAY_US
MAP_DAYS, MAP_TOL = 30, 0.02                    # universe rule 2
VOL_DAYS, VOL_MIN = 30, 1_000_000.0             # universe rule 3
MARGIN = 0.5                                    # the short's margin per unit of N (2x)
PAIR_USD = 15.0                                 # 1.5 x the 10 USD minimum
GUARD = 1.35                                    # margin guard: the perp's high at 1.35 x its fill price
ENTER, LEAVE = 0.10, 0.0                        # carry_on: 7-day funding a year to enter, below which to leave
CARRY_H = 7 * 24
FEES = {"taker": {"spot": 7.0, "perp": 4.5}, "maker": {"spot": 4.0, "perp": 1.5}}   # bps a side, base tier 2026-12-09
CAPITAL = (150, 50)
JUDGED_C = 150
HALF_SPLIT = date(2025, 10, 1)
SNAPSHOTS, SNAP_GAP_S = 3, 300
BAR = {"cagr": 0.04, "sharpe": 1.0, "worst7": -0.02}
RULES = ("always", "carry_on")
TRIALS = [{"id": f"hand:{NAME}:{r}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for r in RULES]


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- the data

def load(free: Path) -> dict:
    """{"pairs": [...], "spot": {pair: frame}, "perp": {perp: frame}, "funding": {perp: frame}, "max_ts": int}.
    Candle frames: day (date), open, high, low, close, volume; only days closed before CUT_US. Funding: ts_us, f."""
    doc = json.loads((free / "hl_spot" / "pairs.json").read_text(encoding="utf-8"))
    pairs = doc["pairs"]
    c = pl.read_parquet(free / "hl_spot" / "candles.parquet")
    c = c.filter(pl.col("ts_us") + DAY_US <= CUT_US)
    max_ts = int(c["ts_us"].max()) + DAY_US if c.height else 0
    frames = {}
    for (market, kind), g in c.group_by(["market", "kind"]):
        frames[(kind, market)] = (g.sort("ts_us").unique("ts_us", keep="first", maintain_order=True)
                                  .with_columns(day=pl.from_epoch(pl.col("ts_us"), time_unit="us").dt.date())
                                  .select("day", "open", "high", "low", "close", "volume"))
    fund = {}
    for perp in sorted({p["perp"] for p in pairs}):
        f = free / "perps_all" / "hyperliquid" / "funding" / f"{perp}.parquet"
        if not f.exists():
            continue
        df = (pl.read_parquet(f, columns=["ts_us", "funding_rate"])
              .filter((pl.col("ts_us") < CUT_US) & pl.col("funding_rate").is_not_null())
              .unique("ts_us").sort("ts_us").rename({"funding_rate": "f"}))
        if df.height:
            max_ts = max(max_ts, int(df["ts_us"].max()))
            fund[perp] = df
    return {"pairs": pairs, "pairs_at_us": doc.get("at_us"),
            "spot": {m: f for (k, m), f in frames.items() if k == "spot"},
            "perp": {m: f for (k, m), f in frames.items() if k == "perp"}, "funding": fund, "max_ts": max_ts}


def mapping(pairs: list[dict], spot: dict, perp: dict) -> tuple[list[dict], list[dict]]:
    """Universe rule 2: kept and dropped, each with the median |spot / perp - 1| over the first MAP_DAYS common days
    and the last of those days (the check is known from then on)."""
    kept, dropped = [], []
    for p in pairs:
        s, q = spot.get(p["pair"]), perp.get(p["perp"])
        row = {**p, "median_dev": None, "map_day": None}
        if s is None or q is None:
            dropped.append({**row, "why": "no spot candles" if s is None else "no perp candles"})
            continue
        j = s.select("day", pl.col("close").alias("s")).join(q.select("day", pl.col("close").alias("p")), on="day")
        j = j.sort("day").head(MAP_DAYS)
        if j.height < MAP_DAYS:
            dropped.append({**row, "why": f"{j.height} common days, fewer than {MAP_DAYS}"})
            continue
        dev = float(np.median(np.abs(j["s"].to_numpy() / j["p"].to_numpy() - 1)))
        row = {**row, "median_dev": dev, "map_day": j["day"][-1]}
        (kept if dev < MAP_TOL else dropped).append(row if dev < MAP_TOL else {**row, "why": "spot does not track"})
    return kept, dropped


class Market:
    """Daily arrays of one pair on a shared calendar (NaN where a side has no candle) and its daily funding."""

    def __init__(self, p: dict, days: list[date], spot: pl.DataFrame, perp: pl.DataFrame, fund: pl.DataFrame | None):
        self.pair, self.perp, self.map_day = p["pair"], p["perp"], p["map_day"]
        idx = {d: i for i, d in enumerate(days)}
        n = len(days)

        def arr(df: pl.DataFrame, col: str) -> np.ndarray:
            a = np.full(n, np.nan)
            for d, v in zip(df["day"].to_list(), df[col].to_list()):
                if d in idx and v is not None:
                    a[idx[d]] = float(v)
            return a

        self.s, self.p, self.ph = arr(spot, "close"), arr(perp, "close"), arr(perp, "high")
        self.vol = arr(spot, "volume") * self.s                          # notional
        self.first_spot = min(spot["day"].to_list())
        # funding settled in (day 00:00, day+1 00:00]: the day's carry on a position held from the close before
        self.fd = np.zeros(n)
        self.fn = np.zeros(n, dtype=int)
        self.ts, self.f = np.array([], dtype=np.int64), np.array([])
        if fund is not None and fund.height:
            self.ts, self.f = fund["ts_us"].to_numpy(), fund["f"].to_numpy()
            d0 = pit.us_of(days[0])
            k = (self.ts - 1 - d0) // DAY_US
            ok = (k >= 0) & (k < n)
            np.add.at(self.fd, k[ok], self.f[ok])
            np.add.at(self.fn, k[ok], 1)

    def carry_year(self, t_us: int) -> float | None:
        """Mean hourly funding over the CARRY_H hours to t_us, a year (x 8,760); None without a settlement."""
        m = (self.ts > t_us - CARRY_H * pit.HOUR_US) & (self.ts <= t_us)
        return float(self.f[m].mean()) * 8760 if m.any() else None


def eligible(m: Market, days: list[date], i: int) -> tuple[bool, float]:
    """Universe rule 3 at decision day i (a Sunday): 30 spot candles to day i, median notional volume of the 30
    days to i at least VOL_MIN, the mapping known by day i, and a perp candle on the fill day i + 1."""
    if i + 1 >= len(days) or m.map_day is None or m.map_day > days[i]:
        return False, 0.0
    if (days[i] - m.first_spot).days + 1 < VOL_DAYS or np.isnan(m.p[i + 1]):
        return False, 0.0
    v = np.nan_to_num(m.vol[max(0, i - VOL_DAYS + 1): i + 1], nan=0.0)     # a day without a candle traded 0
    med = float(np.median(v))
    return med >= VOL_MIN, med


# ---------------------------------------------------------------- the book

def simulate(mk: list[Market], days: list[date], start: int, rule: str, capital: float, fee: dict,
             hs: dict, spread_x: float = 1.0) -> dict:
    """One book from the fill day `start` to the last day. Returns the daily series and its parts."""
    n = len(days)
    E = float(capital)
    held: dict[str, dict] = {}                       # pair -> {"us", "up", "fill_p"} spot and perp units
    last = {m.pair: (np.nan, np.nan) for m in mk}    # last known spot and perp close
    by = {m.pair: m for m in mk}
    rows = []
    guard_n, fills = 0, 0
    neg_days = {m.pair: [0, 0] for m in mk}
    pnl_coin = {m.pair: 0.0 for m in mk}

    def price(m: Market, i: int) -> tuple[float, float]:
        s = m.s[i] if np.isfinite(m.s[i]) else last[m.pair][0]
        p = m.p[i] if np.isfinite(m.p[i]) else last[m.pair][1]
        return s, p

    def trade(pair: str, us_new: float, up_new: float, i: int) -> tuple[float, float]:
        m = by[pair]
        s, p = price(m, i)
        h = held.get(pair, {"us": 0.0, "up": 0.0})
        ds, dp = abs(us_new - h["us"]) * s, abs(up_new - h["up"]) * p
        fs = ds * fee["spot"] / 1e4 + dp * fee["perp"] / 1e4
        ss = ds * hs[("spot", m.pair)] * spread_x / 1e4 + dp * hs[("perp", m.perp)] * spread_x / 1e4
        if us_new == 0 and up_new == 0:
            held.pop(pair, None)
        else:
            held[pair] = {"us": us_new, "up": up_new, "fill_p": p}
        return fs, ss

    for m in mk:                                     # the last closes known before the first fill
        for col, j in ((m.s, 0), (m.p, 1)):
            f = np.flatnonzero(np.isfinite(col[:start]))
            if f.size:
                v = list(last[m.pair])
                v[j] = float(col[f[-1]])
                last[m.pair] = (v[0], v[1])

    for i in range(start, n):
        d = days[i]
        # the day's P&L on what was held from the close before
        basis = fund = 0.0
        if i > start:
            for pair, h in held.items():
                m = by[pair]
                s0, p0 = last[pair]
                s1, p1 = price(m, i)
                b = h["us"] * (s1 - s0) - h["up"] * (p1 - p0)
                f = h["up"] * p0 * m.fd[i]
                basis += b
                fund += f
                pnl_coin[pair] += b + f
                if m.fn[i]:
                    neg_days[pair][0] += int(m.fd[i] < 0)
                    neg_days[pair][1] += 1
        for m in mk:
            s, p = price(m, i)
            last[m.pair] = (s, p)
        E0 = E
        E += basis + fund
        fees = spreads = 0.0
        # the fill: Monday's close, on Sunday's decision
        if i - 1 >= 0 and days[i - 1].weekday() == 6 and i - 1 >= start - 1:
            fills += 1
            ranked = []
            t_us = pit.us_of(days[i - 1]) + DAY_US
            for m in mk:
                ok, vol = eligible(m, days, i - 1)
                if not ok or not all(np.isfinite(price(m, i))):
                    continue
                if rule == "carry_on":
                    c = m.carry_year(t_us)
                    if c is None or (m.pair in held and c < LEAVE) or (m.pair not in held and c < ENTER):
                        continue
                ranked.append((vol, m.pair))
            k_max = int(E // PAIR_USD)
            want = [pr for _, pr in sorted(ranked, reverse=True)[:k_max]]
            for pair in [p for p in held if p not in want]:
                a, b = trade(pair, 0.0, 0.0, i)
                fees += a
                spreads += b
            if want:
                N = E / (PAIR_USD / 10.0 * len(want))
                for pair in want:
                    s, p = price(by[pair], i)
                    a, b = trade(pair, N / s, N / p, i)
                    fees += a
                    spreads += b
        else:
            # the margin guard on a held perp whose high reached GUARD x its fill price
            hit = [pair for pair, h in held.items() if np.isfinite(by[pair].ph[i]) and by[pair].ph[i] >= GUARD * h["fill_p"]]
            if hit:
                N = E / (PAIR_USD / 10.0 * len(held))
                for pair in hit:
                    guard_n += 1
                    s, p = price(by[pair], i)
                    a, b = trade(pair, N / s, N / p, i)
                    fees += a
                    spreads += b
        E -= fees + spreads
        rows.append({"day": d, "ret": E / E0 - 1 if E0 > 0 else 0.0, "equity": E, "funding": fund / E0,
                     "basis": basis / E0, "fees": -fees / E0, "spreads": -spreads / E0, "pairs": len(held)})
    return {"rows": rows, "guards": guard_n, "fills": fills, "neg_days": neg_days, "pnl_coin": pnl_coin}


# ---------------------------------------------------------------- the numbers

def stats_of(rows: list[dict]) -> dict:
    r = np.array([x["ret"] for x in rows])
    days = len(r)
    if not days:
        return {"days": 0}
    idx = np.cumprod(1 + r)
    yrs = days / 365.0
    cagr = idx[-1] ** (1 / yrs) - 1 if idx[-1] > 0 else -1.0
    sd = r.std()
    sharpe = float(r.mean() / sd * math.sqrt(365)) if sd > 0 else 0.0
    w7 = min(float(np.prod(1 + r[j:j + 7]) - 1) for j in range(max(1, days - 6))) if days >= 7 else float(idx[-1] - 1)
    parts = {k: float(sum(x[k] for x in rows)) / yrs for k in ("funding", "basis", "fees", "spreads")}
    halves = []
    for lo, hi in ((rows[0]["day"], HALF_SPLIT), (HALF_SPLIT, rows[-1]["day"] + timedelta(days=1))):
        h = [x["ret"] for x in rows if lo <= x["day"] < hi]
        halves.append({"from": str(lo), "to": str(hi - timedelta(days=1)), "days": len(h),
                       "ret": float(np.prod(1 + np.array(h)) - 1) if h else None})
    held = [x["pairs"] for x in rows]
    return {"days": days, "from": str(rows[0]["day"]), "to": str(rows[-1]["day"]), "ret": float(idx[-1] - 1),
            "cagr": float(cagr), "sharpe": sharpe, "worst7": w7, "max_dd": float((idx / np.maximum.accumulate(
                np.concatenate([[1.0], idx]))[1:] - 1).min()), "parts_year": parts, "halves": halves,
            "mean_pairs": float(np.mean(held)), "days_flat": int(sum(1 for h in held if h == 0))}


def hlp_over(raw: dict, lo: date, hi: date) -> float | None:
    """HLP's return a year over [lo, hi] (end of day hi), the step index interpolated linearly in time to the ends."""
    s = hlp_h1.steps(raw)
    t = np.array(s["t"], dtype=float)
    if t.size < 2:
        return None
    idx = np.concatenate([[1.0], np.cumprod(1 + s["r"])])
    a, b = pit.us_of(lo) / 1000, (pit.us_of(hi) + DAY_US) / 1000
    if a < t[0] or b > t[-1]:
        return None
    ia, ib = float(np.interp(a, t, idx)), float(np.interp(b, t, idx))
    return (ib / ia) ** (365.0 * 86_400_000 / (b - a)) - 1


def reading(st: dict, hlp: float | None) -> dict:
    halves = [h["ret"] for h in st["halves"]]
    rules = [("net return a year above 4 %", st["cagr"] > BAR["cagr"]),
             ("daily Sharpe above 1", st["sharpe"] > BAR["sharpe"]),
             ("positive in both halves", all(h is not None and h > 0 for h in halves)),
             ("worst 7 days above -2 %", st["worst7"] > BAR["worst7"]),
             ("above HLP over the same days", hlp is not None and st["cagr"] > hlp)]
    ok = all(v for _, v in rules)
    return {"verdict": "worth a forward paper book" if ok else "not worth it",
            "rules": [{"rule": k, "pass": v} for k, v in rules], "failed": [k for k, v in rules if not v]}


# ---------------------------------------------------------------- spreads at the run

def l2(coin: str, poster=None) -> tuple[float, float] | None:
    body = {"type": "l2Book", "coin": coin}
    doc = (poster or (lambda b: pit.request(API, b)))(body)
    lv = (doc or {}).get("levels") or [[], []]
    if not lv[0] or not lv[1]:
        return None
    return float(lv[0][0]["px"]), float(lv[1][0]["px"])


def snapshot(markets: list[tuple[str, str]], poster=None, sleep=time.sleep) -> dict:
    """{"kind:market": half spread bps} as the median of SNAPSHOTS top-of-book reads SNAP_GAP_S apart."""
    seen: dict[str, list[float]] = {f"{k}:{m}": [] for k, m in markets}
    for j in range(SNAPSHOTS):
        if j:
            sleep(SNAP_GAP_S)
        for k, m in markets:
            try:
                bb = l2(m, poster)
            except Exception as e:     # a book that does not answer is filled below
                log(f"  l2Book {m}: {e}")
                bb = None
            if bb and bb[0] > 0 and bb[1] >= bb[0]:
                seen[f"{k}:{m}"].append((bb[1] - bb[0]) / 2 / ((bb[0] + bb[1]) / 2) * 1e4)
            if poster is None:
                time.sleep(0.3)
    return {key: (float(np.median(v)) if v else None) for key, v in seen.items()}


def half_spreads(spreads: dict, mk: list[Market]) -> tuple[dict, list[str]]:
    """(kind, market) -> bps; a market with no book gets its kind's 90th percentile (named)."""
    out, filled = {}, []
    for kind in ("spot", "perp"):
        have = [v for k, v in spreads.items() if k.startswith(kind + ":") and v is not None]
        p90 = float(np.quantile(have, 0.9)) if have else 50.0
        for m in mk:
            name = m.pair if kind == "spot" else m.perp
            v = spreads.get(f"{kind}:{name}")
            if v is None:
                filled.append(f"{kind}:{name}")
                v = p90
            out[(kind, name)] = v
    return out, sorted(set(filled))


# ---------------------------------------------------------------- the run

def checks(data: dict, kept: list[dict]) -> list[dict]:
    out = []
    btc = data["funding"].get("BTC")
    med = float(np.median(np.abs(btc["f"].to_numpy()))) * 1e4 if btc is not None and btc.height else None
    out.append({"check": "BTC median |hourly funding| in bps between 0.01 and 10", "value": med,
                "ok": med is not None and 0.01 <= med <= 10})
    ub = [p for p in kept if p["token"] == "UBTC" and p["perp"] == "BTC"]
    out.append({"check": "UBTC against BTC passes the mapping check", "value": ub[0]["median_dev"] if ub else None,
                "ok": bool(ub)})
    out.append({"check": "newest candle close and funding settlement read at or before 2026-07-01 00:00 UTC",
                "value": str(datetime.fromtimestamp(
        data["max_ts"] / 1e6, timezone.utc))[:19], "ok": data["max_ts"] <= CUT_US})
    return out


def build(data: dict, kept: list[dict]) -> tuple[list[Market], list[date]]:
    first = min(min(data["spot"][p["pair"]]["day"].to_list()) for p in kept)
    last = (datetime.fromtimestamp(CUT_US / 1e6, timezone.utc).date() - timedelta(days=1))
    days = [first + timedelta(days=j) for j in range((last - first).days + 1)]
    mk = [Market(p, days, data["spot"][p["pair"]], data["perp"][p["perp"]], data["funding"].get(p["perp"]))
          for p in kept]
    return mk, days


def first_fill(mk: list[Market], days: list[date]) -> int | None:
    for i in range(len(days) - 1):
        if days[i].weekday() == 6 and any(eligible(m, days, i)[0] for m in mk):
            return i + 1
    return None


def run(register: bool = True, free: Path | None = None, spreads: dict | None = None, poster=None,
        sleep=time.sleep, raw_hlp: dict | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    data = load(free)
    kept, dropped = mapping(data["pairs"], data["spot"], data["perp"])
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "free": str(free), "trials": [t["id"] for t in TRIALS], "fees": FEES,
               "candidates": len(data["pairs"]), "kept": [_pub(p) for p in kept], "dropped": [_pub(p) for p in dropped]}
    o["checks"] = checks(data, kept)
    bad = [c for c in o["checks"] if not c["ok"]]
    if bad:
        raise SystemExit(f"check failed, the run stops: {bad}")
    mk, days = build(data, kept)
    start = first_fill(mk, days)
    if start is None:
        raise SystemExit("no pair is ever eligible")
    ever = sorted({m.pair for m in mk for i in range(start - 1, len(days) - 1)
                   if days[i].weekday() == 6 and eligible(m, days, i)[0]})
    o["ever_eligible"] = [{"pair": m.pair, "perp": m.perp, "token": next(p["token"] for p in kept if p["pair"] == m.pair)}
                          for m in mk if m.pair in ever]
    if spreads is None:
        markets = [("spot", m.pair) for m in mk if m.pair in ever] + [("perp", m.perp) for m in mk if m.pair in ever]
        spreads = snapshot(markets, poster, sleep)
        o["spreads_taken"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    o["spreads"] = spreads
    hs, filled = half_spreads(spreads, mk)
    o["spreads_filled"] = filled
    raw_hlp = raw_hlp or json.loads((RESULTS / "hlp_history.json").read_text(encoding="utf-8"))["raw"]
    o["window"] = {"from": str(days[start]), "to": str(days[-1])}
    o["hlp_year"] = hlp_over(raw_hlp, days[start], days[-1])
    o["books"] = []
    for rule in RULES:
        for c in CAPITAL:
            sim = simulate(mk, days, start, rule, c, FEES["taker"], hs)
            st = stats_of(sim["rows"])
            maker = stats_of(simulate(mk, days, start, rule, c, FEES["maker"], hs)["rows"])
            wide = stats_of(simulate(mk, days, start, rule, c, FEES["taker"], hs, spread_x=3.0)["rows"])
            r = np.array([x["ret"] for x in sim["rows"]])
            tot = sum(sim["pnl_coin"].values())
            book = {"rule": rule, "capital": c, "judged": c == JUDGED_C, "stats": st,
                    "reading": reading(st, o["hlp_year"]), "guards": sim["guards"], "fills": sim["fills"],
                    "maker": {k: maker[k] for k in ("cagr", "sharpe", "worst7")},
                    "spreads_x3": {k: wide[k] for k in ("cagr", "sharpe", "worst7")},
                    "neg_funding_share": {p: (a / b if b else None) for p, (a, b) in sim["neg_days"].items() if b},
                    "coin_share": {p: (v / tot if tot else None) for p, v in sim["pnl_coin"].items() if v},
                    "dsr_all": metrics.dsr(r), "dsr_hand": metrics.dsr(r, family="hand"),
                    "series": [[str(x["day"]), round(x["equity"], 6)] for x in sim["rows"]]}
            o["books"].append(book)
            log(f"{rule} C {c}: {st['cagr'] * 100:+.1f} % a year, Sharpe {st['sharpe']:.2f}, "
                f"{book['reading']['verdict']}")
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


def _pub(p: dict) -> dict:
    return {k: (str(v) if isinstance(v, date) else v) for k, v in p.items()}


# ---------------------------------------------------------------- the results file

HEAD = """# P9: spot long against perp short on Hyperliquid itself

Pre-registered in `results/hl_basis_p9_prereg.md` (committed first). Code: `lab.experiments.hl_basis_p9`, data
`lab.collect.hl_spot`, tests `tests/test_hl_basis_p9.py`. The tables below the marker are generated.
"""


def _pc(v, f: str = "+.1f") -> str:
    return "n/a" if v is None or (isinstance(v, float) and not math.isfinite(v)) else f"{v * 100:{f}} %"


def markdown(o: dict) -> str:
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing at or after 2026-07-01 00:00 UTC read. Window "
          f"{o['window']['from']} (the first fill) to {o['window']['to']}. Fees a side: spot "
          f"{o['fees']['taker']['spot']}, perp {o['fees']['taker']['perp']} bps taker (judged); maker "
          f"{o['fees']['maker']['spot']} and {o['fees']['maker']['perp']} beside. Half spreads: {SNAPSHOTS} l2Book "
          f"snapshots {SNAP_GAP_S // 60} minutes apart" + (f", taken {o['spreads_taken']}" if o.get("spreads_taken")
                                                            else " (saved)")
          + f". Trials: {', '.join(o['trials'])} (counted); pool {o['pool']:,}.\n"]
    md.append("## Checks\n")
    md.append(dc.table([{**c, "value": c["value"] if not isinstance(c["value"], float) else f"{c['value']:.4f}"}
                        for c in o["checks"]], ["check", "value", "ok"]))
    md.append(f"\n## Universe\n\n{o['candidates']} candidate pairs; kept by the mapping check {len(o['kept'])}, "
              f"dropped {len(o['dropped'])}; ever eligible {len(o['ever_eligible'])}: "
              + ", ".join(f"{e['token']} ({e['perp']})" for e in o["ever_eligible"]) + ".\n")
    md.append(dc.table([{"pair": p["pair"], "token": p["token"], "perp": p["perp"],
                         "median |spot / perp - 1|": _pc(p["median_dev"], ".2f"), "why": p.get("why", "")}
                        for p in o["dropped"]], ["pair", "token", "perp", "median |spot / perp - 1|", "why"]))
    if o.get("spreads_filled"):
        md.append(f"\nNo book at the run, filled with the kind's 90th percentile: {', '.join(o['spreads_filled'])}.")
    md.append("\nHalf spreads at the run (bps): " + ", ".join(
        f"{k} {v:.2f}" if v is not None else f"{k} n/a" for k, v in sorted(o["spreads"].items())) + ".\n")
    md.append(f"## Books\n\nHLP over the same days: {_pc(o['hlp_year'])} a year (H1's points interpolated).\n")
    md.append(dc.table([{"rule": b["rule"], "C": b["capital"], "a year": _pc(b["stats"]["cagr"]),
                         "Sharpe": f"{b['stats']['sharpe']:.2f}", "worst 7 d": _pc(b["stats"]["worst7"]),
                         "max DD": _pc(b["stats"]["max_dd"]),
                         "half 1 / half 2": f"{_pc(b['stats']['halves'][0]['ret'])} / {_pc(b['stats']['halves'][1]['ret'])}",
                         "pairs (mean)": f"{b['stats']['mean_pairs']:.1f}", "days flat": b["stats"]["days_flat"],
                         "guards": b["guards"], "verdict": b["reading"]["verdict"] + (" (judged)" if b["judged"] else "")}
                        for b in o["books"]],
                       ["rule", "C", "a year", "Sharpe", "worst 7 d", "max DD", "half 1 / half 2", "pairs (mean)",
                        "days flat", "guards", "verdict"]))
    md.append("\nA year on capital, the parts (simple sums of the daily shares over the years):\n")
    md.append(dc.table([{"rule": b["rule"], "C": b["capital"], **{k: _pc(v) for k, v in b["stats"]["parts_year"].items()},
                         "maker: a year / Sharpe": f"{_pc(b['maker']['cagr'])} / {b['maker']['sharpe']:.2f}",
                         "3x spreads: a year / Sharpe": f"{_pc(b['spreads_x3']['cagr'])} / {b['spreads_x3']['sharpe']:.2f}",
                         "DSR all / hand": f"{b['dsr_all']:.3f} / {b['dsr_hand']:.3f}"} for b in o["books"]],
                       ["rule", "C", "funding", "basis", "fees", "spreads", "maker: a year / Sharpe",
                        "3x spreads: a year / Sharpe", "DSR all / hand"]))
    md.append("\n## Reading (C = 150, taker)\n")
    for b in o["books"]:
        if b["judged"]:
            md.append(f"- **{b['rule']}: {b['reading']['verdict']}**" + (
                "." if not b["reading"]["failed"] else ": fails " + "; ".join(b["reading"]["failed"]) + "."))
    tok = {p["pair"]: p["token"] for p in o["kept"]}
    md.append("\nPer coin (judged books): share of the P&L and of held days with negative funding:\n")
    for b in o["books"]:
        if b["judged"]:
            md.append(f"\n{b['rule']}:\n")
            md.append(dc.table([{"token": tok.get(p, p), "pair": p, "share of P&L": _pc(s, ".0f"),
                                 "held days with negative funding": _pc(b["neg_funding_share"].get(p), ".0f")}
                                for p, s in sorted(b["coin_share"].items(), key=lambda kv: -(kv[1] or 0))],
                               ["token", "pair", "share of P&L", "held days with negative funding"]))
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
        return 0
    spreads = None
    if "--spreads" in argv:
        spreads = json.loads(Path(argv[argv.index("--spreads") + 1]).read_text(encoding="utf-8"))["spreads"]
    o = run("--no-register" not in argv, spreads=spreads)
    out.write_text(json.dumps(o, indent=1, default=str), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
