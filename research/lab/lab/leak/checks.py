"""The harness on each kind of function the lab has (T1, results/leak_harness_prereg.md).

  genome     a G1 genome of the strategy factory: build.weights on the factory's context (F2: small.weights on
             its own), every array of the context and its panel changed after t
  feature    a feature of lab.features at one frequency: registry.frame on its group's table, the rows known
             after t (end_us + delay) changed. The table is the newest rows of the real one when there are any,
             else synthetic, a column for every one the feature reads (synthetic_table)
  candles    C1/C2's window candles (features.candles.windowed) on one coin's bars
  zoo        the zoo's feature builders from their raw rows: M8 (and the 7-day forward target, the same panel)
             and M10 from hourly bars (M10 with funding and open interest too), M12 from BTC's and SPY's closes;
             only the inputs (FEATURES), not the targets, are compared
  spec       a G2 spec: its features as the target's panel has them and its G1 trees (tree_column) on that panel
  book       a paper book's weight function on a fam_common.Panel, compared as held (NaN "leave it" carried
             forward); and the panel builder (fam_common.panel_from) on its long frame. T1b
             (results/leak_coverage_prereg.md): EQ1's rules on their closes, S2's on their market, and funding_carry,
             m4_perps and m4_hl_small from the xs_daily panel's rows to their daily choice; xs_daily_pit
             (results/xs_daily_pit_prereg.md): that panel's builder from its raw rows; picks_ls_v2
             (results/picks_ls_v2_retro_prereg.md): its daily choice from its raw rows; stinkbid
             (results/stinkbid_step2_prereg.md): S1's fills from the three coins' minutes; stinkbid_f2, stinkbid_cb,
             weekend_fade, upbit_fade and hlp (results/event_books_leak_prereg.md): each book's own decisions from
             its stored rows, cut at the decisions

Each returns check()'s dict with "kind" and "name". A table's own reading of raw files is not part of a feature's
check (the raw rows are where "known at" is set: registry and store say how).
"""

from __future__ import annotations

import dataclasses
import json
import os
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import polars as pl

from . import check

HOUR = 3_600_000_000
DAY = 24 * HOUR
START = 1_577_836_800_000_000            # 2020-01-01


def _tag(res: dict, kind: str, name: str) -> dict:
    return {"kind": kind, **res, "name": name}


@contextmanager
def patched(obj, **attrs):
    """Module attributes swapped for the duration (a builder that reads a loader by name)."""
    old = {k: getattr(obj, k) for k in attrs}
    for k, v in attrs.items():
        setattr(obj, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(obj, k, v)


# ---------------------------------------------------------------- factory genomes

def genome(c, g: dict, n_cuts: int = 3, small: bool = False) -> dict:
    """A genome's target weights on the factory's context; small: F2's context and weights."""
    if small:
        from ..factory import small as sm
        fn = lambda x: sm.weights(dataclasses.replace(x, memo={}), g)       # noqa: E731
        cols = list(sm.ASSETS)
    else:
        from ..factory import build
        fn = lambda x: build.weights(dataclasses.replace(x, memo={}), g)    # noqa: E731
        cols = c.names
    from ..factory import grammar
    key = grammar.key(g)
    return _tag(check(fn, dataclasses.replace(c, memo={}), n_cuts=n_cuts, columns=cols, name=key), "genome", key)


# ---------------------------------------------------------------- features

def synthetic_table(cols, freq: str, market: bool = False, n: int = 240, seed: int = 0) -> pl.DataFrame:
    """A group table (ts_us, asset, end_us, cols) of positive noise on a regular grid with a few gaps."""
    from ..features import registry as R
    p = R.PERIOD[freq]
    rng = np.random.default_rng(seed)
    assets = [R.MARKET] if market else ["AAA", "BBB", "CCC"]
    ts = START + np.arange(n, dtype=np.int64) * p
    rows = []
    for a in assets:
        keep = rng.random(n) > 0.03
        d = {"ts_us": ts[keep], "asset": [a] * int(keep.sum()), "end_us": ts[keep] + p}
        for c in cols:
            d[c] = np.exp(rng.normal(0, 1, int(keep.sum())))
        rows.append(pl.DataFrame(d))
    return pl.concat(rows).sort("asset", "ts_us")


def feature_columns(name: str, freq: str) -> list[str]:
    from ..features import registry as R
    return [c for c in R.get(name).fn(R.PERIOD[freq]).meta.root_names() if c not in ("ts_us", "asset", "end_us")]


def real_table(name: str, freq: str, assets=("BTC", "ETH", "SOL", "XRP"), buckets: int = 400) -> pl.DataFrame:
    """The newest `buckets` rows per asset of the feature's real group table (empty without data)."""
    from ..features import registry as R
    f = R.get(name)
    try:
        t = R.table(f.group, freq, None if f.market else list(assets))
    except Exception:          # noqa: BLE001 (a group without its files is checked on synthetic rows)
        return pl.DataFrame()
    if not t.height or "end_us" not in t.columns:
        return pl.DataFrame()
    t = t.filter(pl.col("end_us").is_not_null())
    lo = t["ts_us"].max() - buckets * R.PERIOD[freq]
    return t.filter(pl.col("ts_us") > lo)


def feature(name: str, freq: str, table: pl.DataFrame | None = None, n_cuts: int = 3) -> dict:
    """One feature at one frequency through registry.frame on `table` (default: real rows, else synthetic)."""
    from ..features import registry as R
    f = R.get(name)
    src = "given"
    if table is None:
        table = real_table(name, freq)
        src = "real" if table.height else "synthetic"
        if not table.height:
            table = synthetic_table(feature_columns(name, freq), freq, f.market)
    table = table.with_columns(known_us=pl.col("end_us") + f.delay_us).sort("asset", "ts_us")
    assets = [R.MARKET] if f.market else sorted(set(table["asset"].to_list()))
    times = np.unique(table["known_us"].to_numpy())
    key = (f.group, freq, None if f.market else tuple(sorted(assets)))

    def run(tb: pl.DataFrame) -> pl.DataFrame:
        saved = dict(R._TABLES)
        R._TABLES.clear()
        R._TABLES[key] = tb.drop("known_us").sort("asset", "ts_us")
        try:
            return R.frame([name], ["_"] if f.market else assets, times, freq)
        finally:
            R._TABLES.clear()
            R._TABLES.update(saved)
    res = check(run, table, time="known_us", out_time="ts_us", n_cuts=n_cuts, name=f"{name} {freq}")
    return {**_tag(res, "feature", f"{name} {freq}"), "data": src}


def all_features(n_cuts: int = 3) -> list[dict]:
    from .. import features
    return [feature(n, fq, n_cuts=n_cuts) for n in features.names() for fq in features.get(n).freqs]


def synthetic_bars(freq: str, n: int = 300, seed: int = 0) -> pl.DataFrame:
    """One coin's candle measures as lab.candles.store gives them (open_time_us, close_time_us, open, high, low,
    close, range), a gap of one bar in the middle."""
    from ..features import registry as R
    p = R.PERIOD[freq]
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    op = np.r_[close[0], close[:-1]]
    hi = np.maximum(op, close) * np.exp(np.abs(rng.normal(0, 0.01, n)))
    lo = np.minimum(op, close) * np.exp(-np.abs(rng.normal(0, 0.01, n)))
    ot = START + np.arange(n, dtype=np.int64) * p
    keep = np.arange(n) != n // 3
    return pl.DataFrame({"open_time_us": ot, "close_time_us": ot + p, "open": op, "high": hi, "low": lo,
                         "close": close, "range": np.log(hi / lo)}).filter(pl.Series(keep))


def candles(freq: str, bars: pl.DataFrame | None = None, n_cuts: int = 3) -> dict:
    from ..features import candles as fcd
    bars = (bars if bars is not None else synthetic_bars(freq)).with_columns(known_us=pl.col("close_time_us"))
    new = None

    def run(b: pl.DataFrame) -> pl.DataFrame:
        nonlocal new
        m = fcd.windowed(b.drop("known_us").sort("open_time_us"), freq)
        new = new or [c for c in m.columns if c not in b.columns]
        return m.select(known_us="close_time_us", *new)
    return _tag(check(run, bars, n_cuts=n_cuts, name=f"windowed {freq}"), "candles", f"candles.windowed {freq}")


# ---------------------------------------------------------------- the zoo's feature builders

def synthetic_hourly(bases=("BTC", "ETH", "SOL", "XRP", "ADA"), days: int = 420, seed: int = 0) -> pl.DataFrame:
    """data.hourly's bars for a few coins (ts_us, open, high, low, close, ret, rv, volume_q, taker_buy_q, trades,
    minutes, symbol), BTC first."""
    rng = np.random.default_rng(seed)
    n = days * 24
    ts = START + np.arange(n, dtype=np.int64) * HOUR
    out = []
    for k, b in enumerate(bases):
        r = rng.normal(0, 0.006, n)
        close = 100 * (k + 1) * np.exp(np.cumsum(r))
        rv = r ** 2 * np.exp(rng.normal(0, 0.3, n)) + 1e-7
        out.append(pl.DataFrame({
            "ts_us": ts, "open": close * np.exp(-r), "high": close * (1 + np.sqrt(rv)), "low": close * (1 - np.sqrt(rv)),
            "close": close, "ret": r, "rv": rv, "volume_q": np.exp(rng.normal(14, 0.5, n)),
            "taker_buy_q": np.exp(rng.normal(13, 0.5, n)), "trades": rng.integers(100, 5000, n),
            "minutes": np.full(n, 60), "symbol": [f"{b}USDT"] * n}))
    return pl.concat(out)


def synthetic_perp(hourly: pl.DataFrame, seed: int = 0) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Funding every 8 hours and hourly open interest for the coins of `hourly` (symbol per row)."""
    rng = np.random.default_rng(seed)
    ts = np.unique(hourly["ts_us"].to_numpy())
    fu, oi = [], []
    for s in sorted(set(hourly["symbol"].to_list())):
        ft = ts[(ts % (8 * HOUR)) == 0]
        fu.append(pl.DataFrame({"funding_time_us": ft, "funding_rate": rng.normal(1e-4, 1e-4, len(ft)),
                                "symbol": [s] * len(ft)}))
        oi.append(pl.DataFrame({"ts_us": ts, "oi_usd": np.exp(np.cumsum(rng.normal(0, 0.01, len(ts))) + 20),
                                "symbol": [s] * len(ts)}))
    return pl.concat(fu), pl.concat(oi)


def real_hourly(bases=("BTC", "ETH", "SOL", "XRP", "ADA"), days: int = 420) -> pl.DataFrame:
    """The newest `days` of data.hourly's bars of these coins (empty without the 1-minute history)."""
    from .. import data
    out = []
    for b in bases:
        h = data.hourly(f"{b}USDT")
        if h.height:
            out.append(h.filter(pl.col("ts_us") > h["ts_us"].max() - days * DAY))
    return pl.concat(out, how="vertical_relaxed") if out else pl.DataFrame()


def real_perp(bases) -> tuple[pl.DataFrame, pl.DataFrame]:
    from .. import data
    fu, oi = [], []
    for b in bases:
        f, o = data.funding(b), data.open_interest_hourly(b)
        if f.height:
            fu.append(f.with_columns(symbol=pl.lit(f"{b}USDT")))
        if o.height:
            oi.append(o.with_columns(symbol=pl.lit(f"{b}USDT")))
    return (pl.concat(fu) if fu else pl.DataFrame(), pl.concat(oi) if oi else pl.DataFrame())


def _by_symbol(df: pl.DataFrame, sym: str) -> pl.DataFrame:
    if not df.height or "symbol" not in df.columns:
        return pl.DataFrame()
    return df.filter(pl.col("symbol") == sym).drop("symbol", "known_us", strict=False)


def m8_builder(hourly: pl.DataFrame, features: list[str] | None = None) -> pl.DataFrame:
    """M8's inputs per (day, coin) built from hourly bars, known at the day's end (also fwd7's: the same panel)."""
    from ..experiments import vol_daily
    from ..models import daily, m8_direction as m8
    bases = [s.removesuffix("USDT") for s in dict.fromkeys(hourly["symbol"].to_list())]
    with patched(vol_daily, hourly=lambda s: _by_symbol(hourly, s)):
        p = m8.panel_from(daily.daily_panel(bases, loader=vol_daily.coin_daily))
    return p.select(pl.col("symbol"), known_us=pl.col("ts_us") + DAY, *(features or m8.FEATURES))


def m10_builder(raw: dict[str, pl.DataFrame], features: list[str] | None = None) -> pl.DataFrame:
    """M10's inputs from hourly bars, funding and open interest ({"hourly", "funding", "oi"})."""
    from .. import data
    from ..experiments import vol_daily
    from ..models import daily, m10_vol_regime as m10
    h = raw["hourly"]
    bases = [s.removesuffix("USDT") for s in dict.fromkeys(h["symbol"].to_list())]
    with patched(vol_daily, hourly=lambda s: _by_symbol(h, s)), \
            patched(data, funding=lambda b: _by_symbol(raw["funding"], f"{b}USDT"),
                    open_interest_hourly=lambda b: _by_symbol(raw["oi"], f"{b}USDT")):
        p = m10.panel_from(daily.enrich(daily.coin_frames(bases, m10.coin_with_perp)))
    return p.select(pl.col("symbol"), known_us=pl.col("ts_us") + DAY, *(features or m10.FEATURES))


def m12_builder(raw: dict[str, pl.DataFrame], features: list[str] | None = None) -> pl.DataFrame:
    """M12's inputs from BTC's and SPY's daily closes ({"btc", "spy"}: date, close, known_us)."""
    from ..models import m12_cross_asset as m12
    s = lambda k: (raw[k]["date"].to_numpy().astype("datetime64[D]"), raw[k]["close"].to_numpy())  # noqa: E731
    p = m12.panel_from(s("btc"), s("spy"))
    return p.select(pl.col("symbol"), known_us=pl.col("ts_us") + DAY, *(features or m12.FEATURES))


def closes_frame(series: tuple[np.ndarray, np.ndarray]) -> pl.DataFrame:
    d = series[0].astype("datetime64[D]")
    return pl.DataFrame({"date": d, "close": np.asarray(series[1], dtype=float),
                         "known_us": (d.astype("datetime64[us]").astype(np.int64) + DAY)})


def real_closes() -> dict[str, pl.DataFrame] | None:
    """BTC's and SPY's closes from the zoo's Yahoo cache, never fetched (None without the cache)."""
    from ..data import ROOT
    from ..experiments import etf_trend
    out = {}
    for k, sym in (("btc", "BTC-USD"), ("spy", "SPY")):
        p = ROOT / "models" / "zoo" / "_data" / f"{sym}.csv"
        try:
            out[k] = closes_frame(etf_trend.parse_stooq(p.read_text(encoding="utf-8")))
        except (OSError, etf_trend.DataUnavailable):
            return None
    return out


def zoo(real: bool = True, n_cuts: int = 3) -> list[dict]:
    """The three builders on real rows when there are any (the newest 420 days), else synthetic."""
    from ..models import m12_cross_asset as m12
    out = []
    h = real_hourly() if real else pl.DataFrame()
    src = "real" if h.height else "synthetic"
    h = h if h.height else synthetic_hourly()
    fu, oi = real_perp([s.removesuffix("USDT") for s in dict.fromkeys(h["symbol"].to_list())]) \
        if src == "real" else synthetic_perp(h)
    h = h.with_columns(known_us=pl.col("ts_us") + HOUR)
    fu = fu.with_columns(known_us=pl.col("funding_time_us")) if fu.height else synthetic_perp(h)[0].with_columns(
        known_us=pl.col("funding_time_us"))
    oi = oi.with_columns(known_us=pl.col("ts_us") + HOUR) if oi.height else synthetic_perp(h)[1].with_columns(
        known_us=pl.col("ts_us") + HOUR)
    out.append({**_tag(check(m8_builder, h, n_cuts=n_cuts), "zoo", "M8 (and fwd7)"), "data": src})
    out.append({**_tag(check(m10_builder, {"hourly": h, "funding": fu, "oi": oi}, n_cuts=n_cuts), "zoo", "M10"),
                "data": src})
    raw = real_closes() if real else None
    src12 = "real" if raw else "synthetic"
    if raw is None:
        b, s = m12.synthetic(1400)
        raw = {"btc": closes_frame(b), "spy": closes_frame(s)}
    out.append({**_tag(check(m12_builder, raw, n_cuts=n_cuts), "zoo", "M12"), "data": src12})
    return out


# ---------------------------------------------------------------- G2 specs

def spec_frame(panel: pl.DataFrame, spec: dict) -> pl.DataFrame:
    """The spec's input matrix per panel row (ts_us, symbol, x0..), as the model factory builds it."""
    from ..models import factory as mf
    cols = {f"x{i}": panel[f].fill_null(np.nan).cast(pl.Float64) for i, f in enumerate(spec["features"])}
    for i, tr in enumerate(spec.get("trees") or []):
        cols[f"tree{i}"] = pl.Series(mf.tree_column(panel, tr))
    return pl.DataFrame({"ts_us": panel["ts_us"], "symbol": panel["symbol"], **cols})


def spec(panel: pl.DataFrame, s: dict, bad_inputs=(), n_cuts: int = 3) -> dict:
    """A G2 spec: no input a builder check found leaking, and its trees on the panel (rows known after t
    changed)."""
    from ..models import factory as mf
    name = mf.spec_key(s)
    bad = sorted(set(s["features"]) & set(bad_inputs))
    if bad:
        return {"kind": "spec", "name": name, "ok": False, "runs": 0, "cuts": [], "error": None,
                "leaks": [{"kind": "builder", "cut": None, "first": None, "column": ", ".join(bad)}],
                "first": {"kind": "builder", "cut": None, "first": "the weekly leak check", "column": ", ".join(bad)}}
    keep = [c for c in ("ts_us", "symbol", "close", "high", "low", "qv", "sigma") if c in panel.columns]
    p = panel.select(list(dict.fromkeys(keep + list(s["features"]))))
    return _tag(check(lambda x: spec_frame(x, s), p, time="ts_us", keys=("symbol",), n_cuts=n_cuts, name=name),
                "spec", name)


def bad_inputs(doc: dict | None = None) -> set[str]:
    """The zoo inputs the last weekly report found leaking (reports/leak/latest.json), none without one."""
    if doc is None:
        from .. import report
        root = Path(os.environ.get("PYTHIA_REPORTS", str(report.REPORTS)))
        try:
            doc = json.loads((root / "leak" / "latest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return set()
    return {x["first"]["column"] for x in doc.get("results", []) if x.get("kind") == "zoo" and not x.get("ok")
            and x.get("first") and x["first"].get("column") not in (None, "(error)", "(rows)")}


# ---------------------------------------------------------------- paper books

def book_functions() -> dict:
    """name -> weight function of a fam_common.Panel, every paper book in lab/paper that takes one
    (memes and btc_gated run on W7's panel, see panels())."""
    from ..experiments import alpaca_universe as au, fam_lowvol as flv, smallaccount as s1
    from ..paper import btc_gated, exit_shadow, families, memes, smallaccount, tranches_filtered as tf
    out = {"families": families.targets,
           "families@alpaca": lambda P: families.targets(P, au.alpaca_mask(P))}
    for n in tf.FILTERS:
        out[f"tranches_filtered {n}"] = lambda P, n=n: tf.targets(P, n)[0]
    for n, b in smallaccount.BOOKS.items():
        out[f"smallaccount {n}"] = lambda P, b=b: s1.candidate(P, b["key"], b["n"])
    out["exit_shadow live_books"] = exit_shadow.live_books
    out["perps_neutral lowvol"] = lambda P: flv.weights(P, "vol 60d", 50, "beta-neutral BAB")
    out["memes"] = memes.targets
    out["btc_gated"] = btc_gated.targets
    return out


W7_BOOKS = ("memes", "btc_gated")


def held(out):
    """A book's targets as it holds them: NaN means "leave it" (families.step), so the weight each coin has at
    each close is the last one set, 0 before (smallaccount.ffill); a coin never set and one set to 0 hold the same."""
    from ..experiments import smallaccount as s1
    f = lambda w: s1.ffill(w) if isinstance(w, np.ndarray) and w.ndim == 2 and w.dtype.kind == "f" else w  # noqa: E731
    return {k: f(v) for k, v in out.items()} if isinstance(out, dict) else f(out)


def book(name: str, fn, P, n_cuts: int = 3) -> dict:
    return _tag(check(lambda x: held(fn(x)), P, n_cuts=n_cuts, columns=P.names, name=name), "book", name)


def panel_frame(P, fields=("px", "ret", "alive", "traded", "adv28", "sigma", "eligible", "btc_on")) -> pl.DataFrame:
    """A panel's fields as rows (known_us, symbol, one column each), bools as 0/1."""
    T, N = P.T, P.N
    d = {"known_us": np.repeat(P.days + DAY, N), "symbol": np.tile(np.array(P.names), T)}
    for f in fields:
        x = getattr(P, f)
        x = np.broadcast_to(x[:, None], (T, N)) if x.ndim == 1 else x
        d[f] = x.astype(float).ravel()
    return pl.DataFrame(d)


def panel_builder(long: pl.DataFrame, perp: pl.DataFrame, n_cuts: int = 3) -> dict:
    """fam_common.panel_from on a long frame (day, symbol, close, high, low, rv, qv, n) and the perp days it reads
    (day, base, funding, perp_qv): its fields at or before t with the bars after t changed or cut."""
    from ..experiments import fam_common as fc
    raw = {"bars": long.with_columns(known_us=pl.col("day") + DAY),
           "perp": perp.select("day", "base", "funding", "perp_qv").with_columns(known_us=pl.col("day") + DAY)}

    def run(x: dict) -> pl.DataFrame:
        with patched(fc, perp_daily_for=lambda last: x["perp"].drop("known_us")):
            P = fc.panel_from(x["bars"].drop("known_us"))
        return panel_frame(P, PANEL_FIELDS).filter(pl.col("alive") > 0)   # a coin not listed yet has no cell
    res = check(run, raw, keys=("symbol",), n_cuts=n_cuts, name="fam_common.panel_from")
    return _tag(res, "book", "fam_common.panel_from (the books' panel)")


PANEL_FIELDS = ("px", "ret", "alive", "traded", "adv28", "sigma", "eligible", "perp_ok", "funding", "btc_on")


# ---------------------------------------------------------------- the ladder's other books (T1b)
# results/leak_coverage_prereg.md: EQ1's ETF rules on their closes, S2's rules on their market, and the books on the
# xs_daily panel (funding_carry, m4_perps, m4_hl_small) from its ranked features to their daily choice. The pump.fun
# and onchain_meme books have no such function (event rules on live streams): the ladder names their check instead.

def eq1_targets(book: str):
    """EQ1's targets of one rule at every close (T, the funds), what etf_books_eq1.targets says from the closes up
    to t; when it decides (the calendar) is not part of it."""
    from ..experiments import etf_books_eq1 as eq1

    def fn(C) -> np.ndarray:
        W = np.zeros((C.T, len(C.names)))
        for t in range(C.T):
            for s, x in eq1.targets(book, C, t).items():
                W[t, C.names.index(s)] = x
        return W
    return fn


def eq1_book(book: str, C, n_cuts: int = 3) -> dict:
    """One EQ1 rule on etf_books_eq1's closes (both wallets of a rule, once and plus50, share its targets)."""
    name = f"etf_books {book}"
    return _tag(check(eq1_targets(book), C, n_cuts=n_cuts, columns=list(C.names), name=name), "book", name)


def s2_book(key: str, m, n_cuts: int = 3) -> dict:
    """An S2 rule's targets (smallaccount_s2.candidate) on the market the paper book builds from the panel and the
    ETF closes; the days it may trade are the calendar's."""
    from ..experiments import smallaccount_s2 as s2
    keys = s2.candidate(key, m)[0]
    name = f"smallaccount small40_{key}"
    return _tag(check(lambda x: s2.candidate(key, x)[1], m, n_cuts=n_cuts, columns=keys, name=name), "book", name)


XS_DAYS = 400                           # the xs_daily books on the panel's newest 400 days


def xs_panel(path: Path, days: int = XS_DAYS) -> pl.DataFrame:
    """The xs_daily panel the books read (the lab cache, never rebuilt here), its newest `days`, known at the day's
    end."""
    p = pl.scan_parquet(path)
    last = p.select(pl.col("day").max()).collect().item()
    return p.filter(pl.col("day") > last - days * DAY).collect().with_columns(known_us=pl.col("day") + DAY)


def xs_choice(name: str, booster=None):
    """The book's choice per day from the panel's rows: xs_daily.ranked as m4_ls.live_panel calls it, then
    funding_carry's tranche, or M4's candidates with the book's model and its rank buffer day after day (every
    perp listed and trading: the listing is read at run time, not from the history). Rows (known_us, perp, w)."""
    from ..experiments import perps_common as pc, xs_daily as xs
    from ..paper import funding_carry as fcb, m4_hl_small, m4_ls as m4, m4_perps
    cfg = {"m4_perps": m4_perps.CONFIG, "m4_hl_small": m4_hl_small.CONFIG}.get(name)

    def fn(p: pl.DataFrame) -> pl.DataFrame:
        E = xs.ranked(p.drop("known_us").with_columns(adv28_raw=pl.col("adv28"), fund7_raw=pl.col("fund7")))
        live = set(E["perp"].drop_nulls().to_list())
        listing = {pc.coin_of(s): s for s in live}
        rows, w = [], {}
        for d in np.unique(E["day"].to_numpy()):
            if cfg is None:
                tgt = fcb.new_tranche(fcb.candidates(E, int(d), live, listing))
            else:
                c = m4.candidates(E, booster, int(d), live, cfg=cfg)
                c = (c.with_columns(coin=pl.Series([pc.coin_of(s) for s in c["perp"].to_list()], dtype=pl.Utf8))
                     .sort("perp_adv28", descending=True).unique("coin", keep="first", maintain_order=True)
                     .sort("score", descending=True))
                tgt = w = m4.buffer_target(c, w, cfg=cfg)
            rows += [{"known_us": int(d) + DAY, "perp": s, "w": float(x)} for s, x in tgt.items()]
        return pl.DataFrame(rows, schema={"known_us": pl.Int64, "perp": pl.Utf8, "w": pl.Float64})
    return fn


def model_note(meta: dict) -> tuple[bool, str]:
    """An M4 book's cached model is held as the book holds it: fine when its labels end before its decision day."""
    from datetime import datetime, timezone
    day = datetime.fromtimestamp(int(meta["decision_day"]) / 1e6, timezone.utc).strftime("%Y-%m-%d")
    last = str(meta.get("last_label_day") or "")
    return bool(last) and last < day, f"model trained on labels through {last or '?'}, decided {day}"


def xs_book(name: str, p: pl.DataFrame, booster=None, meta: dict | None = None, n_cuts: int = 3) -> dict:
    res = _tag(check(xs_choice(name, booster), p, n_cuts=n_cuts, name=name), "book", name)
    if meta is not None:
        ok, note = model_note(meta)
        res["model"] = note
        if not ok and res["ok"]:
            res.update(ok=False, error=f"{note}: its labels reach its decision day")
    return res


# ---------------------------------------------------------------- xs_daily's panel builder (xs_daily_pit)
# results/xs_daily_pit_prereg.md: xs_daily.build_panel from its raw rows, each with the time it is known, to the rows
# m4_ls.live_panel decides on (the books' universe, the 51 features, perp and perp_adv28). The builder reads files,
# so every run writes its rows into a scratch copy of hist/ and points xs_daily (and picks' bars) at it.

XS_RAW = {"spot": ("binance_spot", "klines_1h", "open_time_us", HOUR),         # (folder, table, time, known after)
          "perp": ("binance_um", "klines_1d", "open_time_us", DAY),
          "funding": ("binance_um", "funding", "funding_time_us", 0), "metrics": ("binance_um", "metrics", "ts_us", 0)}
XS_RAW_DAYS = 500                       # the newest days of raw rows checked
XS_YOUNG, XS_YOUNG_DAY = 3, 65          # the newest listings and the day of theirs cut at (the 70-day segment rule)
XS_BUILDER = "xs_daily.build_panel (the M4 and carry books' panel)"


def xs_write(raw: dict[str, pl.DataFrame], root: Path) -> None:
    """raw's rows as xs_daily reads them under root/hist (one file a symbol), with both symbol lists."""
    for k, (venue, table, _, _) in XS_RAW.items():
        f = raw.get(k)
        if f is None or not f.height:
            continue
        for (s,), g in f.group_by("symbol"):
            d = root / "hist" / venue / table / f"symbol={s}"
            d.mkdir(parents=True, exist_ok=True)
            g.drop("symbol", "known_us").sort(XS_RAW[k][2]).write_parquet(d / "rows.parquet")
    for k, f in (("spot", "universe.json"), ("perp", "um_universe.json")):
        syms = sorted(raw[k]["symbol"].unique().to_list()) if raw.get(k) is not None else []
        (root / "hist").mkdir(parents=True, exist_ok=True)
        (root / "hist" / f).write_text(json.dumps(syms), encoding="utf-8")


def xs_decisions(raw: dict[str, pl.DataFrame]) -> pl.DataFrame:
    """build_panel on raw, every day decided as m4_ls.live_panel decides its last (eligible without the entry
    price, disp1 over that set): (known_us, coin, perp, features) per eligible coin. A coin is its ticker (an old
    segment is renamed X~0 once a later one exists; at most one is eligible on a day)."""
    import tempfile
    from ..experiments import picks, xs_daily as xs
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        xs_write(raw, root)
        with patched(xs, ROOT=root, CACHE=root / "cache"), patched(picks, ROOT=root):
            P = xs.build_panel(refresh=True)
    base = ((pl.col("age") >= xs.MIN_HISTORY_D) & (pl.col("adv28") >= np.log(xs.MIN_ADV_USD + 1))
            & pl.col("r112").is_not_null()).fill_null(False)
    P = P.with_columns(eligible=base)
    disp = P.filter("eligible").group_by("day").agg(disp1=pl.col("r1").std())
    E = P.drop("disp1").join(disp, on="day", how="left").filter("eligible")
    return E.select(known_us=pl.col("day") + DAY, coin=pl.col("symbol").str.split("~").list.first(), perp="perp",
                    *[c for c in xs.FEATURES + ["perp_adv28"]])


def perp_rows(s: str, lo: int = 0) -> pl.DataFrame | None:
    """A perp's daily bars as the builders read them, the filled days among the archive's (results/perp_bars_switch.md),
    each known at its close like every bar here: the harness asks what a build does with rows after t. That a filled bar
    was really read weeks later is no leak of the builder and is said in the write-up."""
    from ..collect.um_daily_rest import perp_bars_filled
    from ..data import ROOT
    f = perp_bars_filled([s], ROOT).drop("source", "known_us").filter(pl.col("open_time_us") >= lo)
    return f.with_columns(known_us=pl.col("open_time_us") + DAY) if f.height else None


def xs_raw(days: int = XS_RAW_DAYS, young: int = XS_YOUNG) -> dict[str, pl.DataFrame]:
    """The newest `days` of raw rows of BTCUSDT, ETHUSDT and the `young` spot symbols listed last whose XS_YOUNG_DAY-th
    day falls inside them, with their USDT perps' daily bars, funding and metrics; known_us per row (a bar at its
    close, a settlement and a snapshot at their time). Empty without the history."""
    from ..data import ROOT
    from ..experiments import xs_daily as xs
    spot = ROOT / "hist" / "binance_spot" / "klines_1h"

    def first(s: str) -> int | None:
        fs = sorted((spot / f"symbol={s}").glob("*.parquet"))
        return int(pl.read_parquet(fs[0], columns=["open_time_us"])["open_time_us"].min()) if fs else None

    def rows(k: str, s: str, lo: int) -> pl.DataFrame | None:
        venue, table, t, lag = XS_RAW[k]
        if k == "perp":
            return perp_rows(s, lo)
        fs = sorted((ROOT / "hist" / venue / table / f"symbol={s}").glob("*.parquet"))
        if not fs:
            return None
        f = pl.concat([pl.read_parquet(x) for x in fs], how="vertical_relaxed").filter(pl.col(t) >= lo)
        return f.with_columns(symbol=pl.lit(s), known_us=pl.col(t) + lag)
    btc = rows("spot", "BTCUSDT", 0)
    if btc is None:
        return {}
    last = int(btc["open_time_us"].max()) // DAY * DAY
    lo = last - days * DAY
    syms = json.loads((ROOT / "hist" / "universe.json").read_text())
    starts = {s: first(s) for s in syms}
    new = sorted((v, s) for s, v in starts.items() if v is not None and lo <= v and v + (XS_YOUNG_DAY + 1) * DAY <= last)
    pick = ["BTCUSDT", "ETHUSDT"] + [s for _, s in new[-young:]]
    bases = {s[:-4] for s in pick}
    perps = [p for p in json.loads((ROOT / "hist" / "um_universe.json").read_text()) if xs.perp_base(p) in bases]
    out = {"spot": [rows("spot", s, lo) for s in pick]}
    for k in ("perp", "funding", "metrics"):
        out[k] = [rows(k, p, lo) for p in perps]
    return {k: pl.concat([f for f in v if f is not None], how="diagonal_relaxed") for k, v in out.items()
            if any(f is not None for f in v)}


def xs_builder(raw: dict[str, pl.DataFrame] | None = None, n_cuts: int = 3, young_cuts: bool = True,
               kinds=None) -> dict:
    """xs_daily.build_panel through the harness on raw (default: xs_raw's real rows), at the harness's cuts and at the
    end of each young coin's XS_YOUNG_DAY-th day. A coin listed again after t (a gap of over three days or a tenfold
    hour, picks.hourly_segments) is renamed X~0 before it; missing or shuffled bars after t make those breaks, so a
    build that joined on the name (the perp's base, BTC's rows: red to 2026-12-20, results/xs_daily_leak_fix.md)
    shows it."""
    from . import KINDS, _cuts
    raw = xs_raw() if raw is None else raw
    if not raw:
        raise FileNotFoundError("no hist/binance_spot/klines_1h rows")
    ts = [f["known_us"].to_numpy() for f in raw.values() if f.height]
    allt = np.concatenate(ts)
    allt = allt[(allt >= max(x.min() for x in ts)) & (allt <= min(x.max() for x in ts))]
    cuts = set(_cuts(allt, n_cuts))
    if young_cuts:
        sp = raw["spot"].group_by("symbol").agg(pl.col("open_time_us").min())
        lo = int(raw["spot"]["open_time_us"].min())
        cuts |= {int(v) // DAY * DAY + XS_YOUNG_DAY * DAY for v in sp["open_time_us"].to_list() if int(v) > lo + DAY}
    res = check(xs_decisions, raw, keys=("coin", "perp"), cuts=sorted(c for c in cuts if c <= allt.max()),
                kinds=KINDS if kinds is None else kinds, name="xs_daily.build_panel")
    return _tag(res, "book", XS_BUILDER)


# ---------------------------------------------------------------- picks_ls_v2 (results/picks_ls_v2_retro_prereg.md)
# The book's daily choice from the raw rows it reads (Binance spot hourly bars, USD-M daily bars and funding) of
# PLS_BASES' coins over their newest PLS_DAYS: picks.build_raw with the perp features on a scratch copy of hist/,
# rank_cross_section, perp_panel and lab.paper.picks_ls's selection. M2's fit is not in the harness (it is refit on
# every rebalance, as M4's model is held fixed above): fixed weights on the ranked features stand in for its scores.

PLS_BASES = ("BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "LINK", "AVAX", "DOT", "LTC", "TRX", "BCH", "ATOM",
             "NEAR", "UNI", "FIL", "ETC", "APT", "ARB", "OP", "INJ", "SUI", "XLM", "AAVE")    # 20 a day at least
PLS_DAYS = 400
PLS_NAME = "picks_ls_v2"


def pls_raw(bases=PLS_BASES, days: int = PLS_DAYS) -> dict[str, pl.DataFrame]:
    """The newest `days` of raw rows of the coins' USDT spot pairs and USDT perps (XS_RAW's tables but metrics, which
    the book does not read); known_us per row. Empty without the history."""
    from ..data import ROOT

    def rows(k: str, s: str) -> pl.DataFrame | None:
        venue, table, t, lag = XS_RAW[k]
        if k == "perp":
            return perp_rows(s)
        fs = sorted((ROOT / "hist" / venue / table / f"symbol={s}").glob("*.parquet"))
        if not fs:
            return None
        return pl.concat([pl.read_parquet(x) for x in fs], how="vertical_relaxed").with_columns(
            symbol=pl.lit(s), known_us=pl.col(t) + lag)
    out = {k: [f for f in (rows(k, f"{b}USDT") for b in bases) if f is not None] for k in ("spot", "perp", "funding")}
    if not out["spot"]:
        return {}
    last = max(int(f["open_time_us"].max()) for f in out["spot"]) // DAY * DAY
    lo = last - days * DAY
    return {k: pl.concat(v, how="diagonal_relaxed").filter(pl.col(XS_RAW[k][2]) >= lo) for k, v in out.items() if v}


def pls_decisions(raw: dict[str, pl.DataFrame]) -> pl.DataFrame:
    """picks_ls_v2's choice every day from raw: (known_us, perp, w), +0.05 a long and -0.05 a short."""
    import tempfile
    from ..experiments import picks, picks_ls
    from ..paper import picks_ls as book
    feats = picks.FEATURES + picks.PERP_FEATURES
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        xs_write(raw, root)
        with patched(picks, ROOT=root), patched(picks_ls, ROOT=root):
            P = picks.rank_cross_section(picks.build_raw(with_perp=True), feats)
            perps = picks_ls.perp_panel(exact=True)
    w = np.random.default_rng(0).normal(size=len(feats))
    sc = P.select("day", base=picks.ticker_base(),
                  score=pl.Series(np.nan_to_num(P.select(feats).to_numpy().astype(float)) @ w))
    g = (sc.join(perps.select("day", "base", "perp", "adv28", "fund_past"), on=["day", "base"], how="inner")
         .drop_nulls(["adv28"]))
    rows = []
    for (d,), x in g.group_by("day"):
        x = x.sort("adv28", descending=True).head(book.N).sort("score", descending=True)
        sh = x.tail(x.height - book.K).filter(pl.col("fund_past").fill_null(0.0) >= 0).tail(book.K)
        rows += [(int(d) + DAY, p, 0.5 / book.K) for p in x.head(book.K)["perp"].to_list()]
        rows += [(int(d) + DAY, p, -0.5 / book.K) for p in sh["perp"].to_list()]
    return pl.DataFrame(rows, schema={"known_us": pl.Int64, "perp": pl.Utf8, "w": pl.Float64}, orient="row")


def picks_ls_v2(raw: dict[str, pl.DataFrame] | None = None, n_cuts: int = 3, kinds=None) -> dict:
    """The book's choice through the harness on raw (default: pls_raw's real rows). A coin whose bars break after t
    (picks.hourly_segments) is renamed X~0 before it; a build that joined on the name (the perp features, the score's
    perp, BTC's last segment: red to 2026-12-22, results/picks_ls_v2_leak_fix_prereg.md) shows it."""
    from . import KINDS
    raw = pls_raw() if raw is None else raw
    if not raw:
        raise FileNotFoundError("no hist/binance_spot/klines_1h rows")
    res = check(pls_decisions, raw, keys=("perp",), n_cuts=n_cuts, kinds=KINDS if kinds is None else kinds,
                name=PLS_NAME)
    return _tag(res, "book", PLS_NAME)


# ---------------------------------------------------------------- S1's stink bids (results/stinkbid_step2_prereg.md)
# lab.experiments.stinkbid_s1's fills (F1 and C1 run the rule forward) from the three coins' 1 minute rows, each known
# at its minute's end: one row per fill's entry (known at the fill minute's end) and per exit (at the exit minute's
# end); an exit the data's end forces ("end") is where the data stops, not a decision, and is left out.

SB_DAYS = 90
SB_NAME = "stinkbid"
MIN_US = 60_000_000


def sb_raw(days: int = SB_DAYS, root: Path | None = None) -> pl.DataFrame:
    """The newest `days` of BTC's, ETH's and SOL's Binance spot minutes (hist/binance_spot/klines_1m, monthly and
    daily files), rows (symbol, open_time_us, high, low, close, known_us). Empty without the files."""
    from ..data import ROOT
    from ..experiments import stinkbid_s1 as s1
    out = []
    for c in s1.COINS:
        fs = sorted(((root or ROOT) / "hist" / "binance_spot" / "klines_1m" / f"symbol={c}USDT").glob("*.parquet"))
        if not fs:
            continue
        keep = fs[-40:]                          # the last months and the daily files after them hold 90 days
        df = (pl.concat([pl.read_parquet(f, columns=["open_time_us", "high", "low", "close"]) for f in keep],
                        how="vertical_relaxed")
              .unique("open_time_us", keep="first").sort("open_time_us"))
        out.append(df.filter(pl.col("open_time_us") > df["open_time_us"].max() - days * DAY)
                   .with_columns(symbol=pl.lit(c), known_us=pl.col("open_time_us") + MIN_US))
    return pl.concat(out) if out else pl.DataFrame()


def sb_minutes(df: pl.DataFrame, coins) -> dict[str, dict]:
    """The rows as S1's arrays per coin. A minute without a price (the harness's NaN case) is a missing minute, which
    S1 skips (its pre-registration), as its loader never sees one."""
    ms = {}
    for c in coins:
        d = (df.filter(pl.col("symbol") == c).sort("open_time_us").fill_nan(None)
             .drop_nulls(["high", "low", "close"]))
        if d.height:
            ms[c] = {"t": d["open_time_us"].to_numpy().astype(np.int64), "h": d["high"].to_numpy().astype(float),
                     "l": d["low"].to_numpy().astype(float), "c": d["close"].to_numpy().astype(float)}
    return ms


def sb_fills(df: pl.DataFrame) -> pl.DataFrame:
    """S1's fills from the rows as (known_us, coin, level, leg, price)."""
    from ..experiments import stinkbid_s1 as s1
    ms = sb_minutes(df, s1.COINS)
    rows = []
    for f in s1.run_all(ms):
        rows.append((f["fill_t"] + MIN_US, f["coin"], f"{f['level']:.2f}", "entry", f["entry"]))
        if f["how"] != "end":
            rows.append((f["exit_t"] + MIN_US, f["coin"], f"{f['level']:.2f}", f"exit {f['how']}", f["exit"]))
    return pl.DataFrame(rows, schema={"known_us": pl.Int64, "coin": pl.Utf8, "level": pl.Utf8, "leg": pl.Utf8,
                                      "price": pl.Float64}, orient="row")


def stinkbid(raw: pl.DataFrame | None = None, n_cuts: int = 4) -> dict:
    """S1's rule through the harness on raw (default: sb_raw's real minutes)."""
    raw = sb_raw() if raw is None else raw
    if not raw.height:
        raise FileNotFoundError("no hist/binance_spot/klines_1m rows of BTC, ETH, SOL")
    return _tag(check(sb_fills, raw, n_cuts=n_cuts, name=SB_NAME), "book", SB_NAME)


# ---------------------------------------------------------------- the event books (results/event_books_leak_prereg.md)
# F2's and C1's replays from their stored minutes, R3F's Monday, the Upbit book on a made up listing and HLP's daily run.
# They decide on few moments, so the cuts sit at the decisions (a look ahead of one bar shows only right after one). An
# input that is missing or holds no decision raises: a red row with its reason, an empty answer is never a pass.

EB_NEWEST = 6                           # stink bids: the newest times the book decided, beside the harness's quantiles


def event_book(name: str, fn, raw, cuts, keys=()) -> dict:
    """check() of an event book at `cuts`, with how many of its decisions lie at or before the last cut; none: raises."""
    cuts = sorted(set(cuts))
    if not cuts:
        raise ValueError(f"{name}: no moment to cut at in the stored rows, nothing checked")
    seen = []

    def run(x) -> pl.DataFrame:
        out = fn(x)
        if not seen:                    # the first run is the one on the full rows
            seen.append(out.filter(pl.col("known_us") <= cuts[-1]).height)
        return out
    res = check(run, raw, keys=keys, cuts=cuts, name=name)
    if seen == [0]:
        raise ValueError(f"{name}: no decision in the stored rows, nothing checked")
    return {**_tag(res, "book", name), "decisions": seen[0] if seen else 0}


def free_rows(source: str, table: str) -> pl.DataFrame:
    """A stored table of free/ (lab.collect.pit), or FileNotFoundError."""
    from ..collect import pit
    p = pit.path(source, table)
    if not p.exists():
        raise FileNotFoundError(f"no free/{source}/{table}.parquet")
    return pl.read_parquet(p)


def eb_minutes(source: str, coins, days: int = SB_DAYS) -> pl.DataFrame:
    """The newest `days` of a collector's minutes of these coins in sb_raw's columns, each known at its minute's end."""
    df = free_rows(source, "m1").filter(pl.col("coin").is_in(list(coins)))
    if not df.height:
        raise FileNotFoundError(f"no minute of {', '.join(coins)} in free/{source}/m1.parquet")
    return (df.filter(pl.col("ts_us") > df["ts_us"].max() - days * DAY).sort("coin", "ts_us")
            .select(pl.col("coin").alias("symbol"), pl.col("ts_us").alias("open_time_us"), "high", "low", "close",
                    known_us=pl.col("ts_us") + MIN_US))


def eb_rows(fills: list[dict], nets, first: int = 0) -> pl.DataFrame:
    """A replay's fills as decisions (known_us, coin, level, leg, price, nets): the entry at its minute's end, the exit
    at its own; an exit the data's end forced is none. Nothing is decided before `first`."""
    rows = []
    for f in fills:
        k = (f["coin"], f"{f['level']:.2f}")
        rows.append((max(f["fill_t"] + MIN_US, first), *k, "entry", f["entry"], *[None] * len(nets)))
        if not f["open"]:
            rows.append((max(f["exit_t"] + MIN_US, first), *k, f"exit {f['how']}", f["exit"], *[f[n] for n in nets]))
    # two fills of one coin and level can share `first`, so each is numbered in time order
    out = pl.DataFrame(rows, orient="row", schema={"known_us": pl.Int64, "coin": pl.Utf8, "level": pl.Utf8,
                                                   "leg": pl.Utf8, "price": pl.Float64, **{n: pl.Float64 for n in nets}})
    return out.with_columns(n=pl.int_range(pl.len()).over("known_us", "coin", "level", "leg").cast(pl.Utf8))


def full_hour(df: pl.DataFrame) -> int:
    """The first full hour at or after the end of the rows: `hi` of the stink bid books' replays."""
    return -(-int(df["known_us"].max()) // HOUR) * HOUR


def f2_decisions(df: pl.DataFrame) -> pl.DataFrame:
    """F2 from the rows: its start day (known when that day has ended) and its replay from there."""
    from ..paper import stinkbid_f2 as f2
    ms, hi = sb_minutes(df, f2.COINS), full_hour(df)
    start = f2.find_start(ms, hi)
    if start is None:
        return eb_rows([], ("net",))
    out = eb_rows(f2.replay(ms, start, hi)[0], ("net",), start + DAY)
    day = pl.DataFrame({"known_us": [start + DAY], "coin": ["start"], "level": [str(start)], "leg": ["start"],
                        "price": [None], "net": [None], "n": ["0"]}, schema=out.schema)
    return pl.concat([day, out])


def c1_decisions(df: pl.DataFrame) -> pl.DataFrame:
    """C1's replay from the rows, the net of every fee schedule."""
    from ..paper import stinkbid_cb as cb
    return eb_rows(cb.replay(sb_minutes(df, cb.s1.COINS), full_hour(df))[0], [f"net_{s}" for s in cb.SCHEDULES])


def eb_cuts(raw: pl.DataFrame, out: pl.DataFrame, n_cuts: int) -> list[int]:
    """The harness's quantiles of the rows and the EB_NEWEST newest times a fill was entered or left."""
    from . import _cuts
    t = out.filter(pl.col("leg") != "start")["known_us"].unique().sort()
    if not t.len():
        raise ValueError("no fill in the stored minutes, nothing checked")
    return _cuts(raw["known_us"].to_numpy(), n_cuts) + t.tail(EB_NEWEST).to_list()


def stinkbid_f2(raw: pl.DataFrame | None = None, n_cuts: int = 4) -> dict:
    from ..paper import stinkbid_f2 as f2
    raw = eb_minutes("hl_candles", f2.COINS) if raw is None else raw
    return event_book(f2.NAME, f2_decisions, raw, eb_cuts(raw, f2_decisions(raw), n_cuts))


def stinkbid_cb(raw: pl.DataFrame | None = None, n_cuts: int = 4) -> dict:
    from ..paper import stinkbid_cb as cb
    raw = eb_minutes("cb_candles", cb.s1.COINS) if raw is None else raw
    return event_book(cb.NAME, c1_decisions, raw, eb_cuts(raw, c1_decisions(raw), n_cuts))


# R3F: the days it reads are not stored as candles, the hourly record of the same markets is. A day's close is the last
# mark recorded on it, its volume the 24 hours' recorded with that mark; Monday's bars are the hours' marks.

WF_WEEKENDS = 4


def wf_raw() -> pl.DataFrame:
    """The 8 markets' hourly rows of free/hip3/ctx: (symbol, ts_us, mark, day_ntl_vlm, known_us as collected)."""
    from ..paper import weekend_fade as wf
    df = free_rows("hip3", "ctx").filter(pl.col("coin").is_in([f"xyz:{m}" for m in wf.MARKETS]))
    if not df.height:
        raise FileNotFoundError("no row of R3F's 8 markets in free/hip3/ctx.parquet")
    return df.select(pl.col("coin").alias("symbol"), "ts_us", "mark", "day_ntl_vlm", "known_us").sort("symbol", "ts_us")


def wf_saturdays(df: pl.DataFrame) -> list:
    """The Saturdays of the weekends that count, from the first row's to the one after the last."""
    from datetime import timedelta
    from ..paper import weekend_fade as wf
    d, last = wf.day_of(df["ts_us"].min() // 1000), wf.day_of(df["ts_us"].max() // 1000)
    d += timedelta(days=(5 - d.weekday()) % 7)
    out = []
    while d <= last + timedelta(days=7):
        out += [d] if wf.counted(d) else []
        d += timedelta(days=7)
    return out


def wf_decisions(df: pl.DataFrame) -> pl.DataFrame:
    """Per weekend: every market's signal and the positions weekend_fade.enter takes at Monday 00:00 UTC, and the stop
    when an hour of the Monday reaches it. The book of the moment (the fill) is a flat one: no history."""
    from datetime import timedelta
    from ..paper import weekend_fade as wf
    hours: dict[str, list[dict]] = {}
    for r in df.fill_nan(None).drop_nulls(["mark"]).sort("symbol", "ts_us").to_dicts():
        hours.setdefault(r["symbol"], []).append(r)
    days = {s: {r["ts_us"] // DAY: r for r in rs} for s, rs in hours.items()}      # the day's last hour stays
    at = 0

    def ask(body: dict, tries: int = 3):
        if body["type"] == "l2Book":
            side = [{"px": "1", "sz": "1e9"}]
            return {"time": at, "levels": [side, side]}
        q = body["req"]
        if q["interval"] == "1d":
            rows = [(k * DAY // 1000, r) for k, r in days.get(q["coin"], {}).items()]
        else:
            rows = [(r["ts_us"] // 1000, r) for r in hours.get(q["coin"], [])]
        return [{"t": t, **dict.fromkeys("ohlc", str(r["mark"])), "v": str((r["day_ntl_vlm"] or 0) / r["mark"])}
                for t, r in rows if q["startTime"] <= t <= q["endTime"]]
    out = []
    with patched(wf, ask=ask):
        for sat in wf_saturdays(df):
            at = wf.ms_of(sat + timedelta(days=2))
            for m in wf.MARKETS:
                s = wf.signal(m, sat)
                if s:
                    out.append((at * 1000, m, "signal", s["w"], s["sun"]))
            for p in wf.enter(sat, {}):
                out.append((at * 1000, p["m"], f"entry {p['side']:+d}", p["w"], p["sun"]))
                hit = wf.stop_out(p["side"], p["sun"], wf.candles(p["m"], "1h", at, at + wf.DAY_MS), wf.HOUR_MS)
                if hit:
                    out.append((hit[1] * 1000, p["m"], "stop", p["w"], hit[0]))
    return pl.DataFrame(out, orient="row", schema={"known_us": pl.Int64, "market": pl.Utf8, "leg": pl.Utf8,
                                                   "w": pl.Float64, "price": pl.Float64})


def weekend_fade(raw: pl.DataFrame | None = None) -> dict:
    from ..paper import weekend_fade as wf
    raw = wf_raw() if raw is None else raw
    out = wf_decisions(raw).filter(pl.col("known_us") <= raw["known_us"].max())
    mondays = out.filter(pl.col("leg") == "signal")["known_us"].unique().sort().tail(WF_WEEKENDS)
    if not mondays.len():
        raise ValueError("no weekend with a signal in the stored rows, nothing checked")
    stops = out.filter((pl.col("leg") == "stop") & (pl.col("known_us") >= mondays.min()))["known_us"]
    return event_book(wf.NAME, wf_decisions, raw, mondays.to_list() + stops.to_list())


# The Upbit book has no event yet: every coin of a sample is taken as if Upbit had listed it on d. eligible and controls
# run on Hyperliquid's stored days and a scratch copy of the lake's Binance days. Upbit's price equals the mark (no
# ticker clash), nothing else counts as newly listed, a perp is live when it has a candle on d.

UF_DAYS = 150                           # days of rows; a listing reads the 31 to its d
UF_TOP, UF_YOUNG, UF_TOP_DAYS = 40, 5, 30
UF_BACK = (1, 11, 21, 31)               # d, in days before the last stored one: the entry of d is a cut


def uf_raw() -> dict[str, pl.DataFrame]:
    """{"hl": Hyperliquid's days, "binance": the lake's days} of the sample: the UF_TOP perps traded most in USD on
    Hyperliquid over the newest UF_TOP_DAYS that Binance has too, and the UF_YOUNG listed last."""
    from ..data import ROOT
    from ..paper import upbit_fade as uf
    hl = free_rows("hl_perps_1d", "candles").select(pl.col("coin").alias("symbol"), "ts_us", "open", "high", "low",
                                                    "close", "volume", known_us=pl.col("ts_us") + DAY)
    last = int(hl["ts_us"].max())
    if not (ROOT / "hist/binance_um/klines_1d").is_dir():
        raise FileNotFoundError("no hist/binance_um/klines_1d")
    live = set(hl.filter(pl.col("ts_us") == last)["symbol"].to_list()) - {"BTC"}
    perps = {c: uf.binance_symbols(ROOT, uf_coin(c)) for c in sorted(live)}
    size = (hl.filter(pl.col("ts_us") > last - UF_TOP_DAYS * DAY).group_by("symbol")
            .agg(usd=(pl.col("close") * pl.col("volume")).sum()).sort("usd", "symbol", descending=[True, False]))
    top = [c for c in size["symbol"].to_list() if perps.get(c)][:UF_TOP]
    first = hl.group_by("symbol").agg(pl.col("ts_us").min()).sort("ts_us", "symbol", descending=[True, False])
    pick = top + [c for c in first["symbol"].to_list() if c in live and c not in top][:UF_YOUNG]
    lo = last - UF_DAYS * DAY
    syms = sorted({s for c in pick for s in perps[c]})
    months = {month_of(lo + i * DAY) for i in range(UF_DAYS + 2)}
    cols = ("open_time_us", "quote_volume")
    parts = [pl.read_parquet(p, columns=list(cols)).select(pl.lit(s).alias("symbol"), *cols) for s in syms
             for p in sorted((ROOT / "hist/binance_um/klines_1d" / f"symbol={s}").glob("*.parquet")) if p.stem[:7] in months]
    rest = uf.free_root(ROOT) / "um_daily_rest/klines_1d.parquet"
    if rest.exists():
        parts.append(pl.read_parquet(rest, columns=["symbol", *cols]).filter(pl.col("symbol").is_in(syms)))
    if not parts:
        raise FileNotFoundError("no Binance daily bar of the sample's perps in hist/binance_um/klines_1d")
    bn = pl.concat(parts, how="vertical_relaxed").unique(["symbol", "open_time_us"]).filter(pl.col("open_time_us") >= lo)
    return {"hl": hl.filter(pl.col("symbol").is_in(pick) & (pl.col("ts_us") >= lo)).sort("symbol", "ts_us"),
            "binance": bn.with_columns(known_us=pl.col("open_time_us") + DAY).sort("symbol", "open_time_us")}


def month_of(us: int) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m")


def uf_coin(hl: str) -> str:
    """The Upbit ticker of a Hyperliquid perp: PEPE for kPEPE."""
    return hl[1:] if hl[:1] == "k" and hl[1:].isupper() else hl


def uf_entry(d_us: int) -> int:
    """The entry of a listing on the day starting at d_us: 00:30 UTC on d + 1."""
    from ..paper import upbit_fade as uf
    return d_us + DAY + uf.ENTRY_MS * 1000


def uf_decisions(days):
    """The book's answers for listings on `days` (their starts): each coin's verdict and the controls of the first event."""
    def fn(raw: dict[str, pl.DataFrame]) -> pl.DataFrame:
        import tempfile
        from ..paper import upbit_fade as uf
        bars: dict[str, list[dict]] = {}
        for r in raw["hl"].sort("symbol", "ts_us").to_dicts():
            bars.setdefault(r["symbol"], []).append(
                {"t": r["ts_us"] // 1000, "o": r["open"], "h": r["high"], "l": r["low"], "c": r["close"], "v": r["volume"]})

        def ask(body: dict, tries: int = 3):
            q = body["req"]
            return [b for b in bars.get(q["coin"], []) if q["startTime"] <= b["t"] <= q["endTime"]]
        rows = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for (s, m), g in (raw["binance"].with_columns(m=pl.from_epoch("open_time_us", "us").dt.strftime("%Y-%m"))
                              .group_by("symbol", "m")):
                p = root / "hist/binance_um/klines_1d" / f"symbol={s}"
                p.mkdir(parents=True, exist_ok=True)
                g.sort("open_time_us").select("open_time_us", "quote_volume").write_parquet(p / f"{m}.parquet")
            with patched(uf, ask=ask, price_ratio=lambda *a: 1.0, free_root=lambda r: r / "free"):
                for d_us in days:
                    d, at, ev = uf.day_of(d_us // 1000), uf_entry(d_us), None
                    uni = {c: {"max_lev": 3, "mark": 1.0} for c, b in bars.items() if any(x["t"] == d_us // 1000 for x in b)}
                    for c in sorted(uni):
                        info, why = uf.eligible(root, f"KRW-{uf_coin(c)}", d, uni)
                        rows.append((at, c, why or "event", 0.0))
                        if info and ev is None:
                            ev = {**info, "d": str(d), "coin": uf_coin(c)}
                    if ev:
                        got, note = uf.controls(root, {}, ev, uni)
                        rows += [(at, x["hl"], f"control of {ev['hl']}", x["size"]) for x in got]
                        rows += [(at, ev["hl"], f"controls: {note}", 0.0)] if note else []
        return pl.DataFrame(rows, orient="row", schema={"known_us": pl.Int64, "coin": pl.Utf8, "answer": pl.Utf8,
                                                        "size": pl.Float64})
    return fn


def upbit_fade(raw: dict[str, pl.DataFrame] | None = None) -> dict:
    from ..paper import upbit_fade as uf
    raw = uf_raw() if raw is None else raw
    days = [int(raw["hl"]["ts_us"].max()) - k * DAY for k in UF_BACK]
    fn = uf_decisions(days)
    if not (fn(raw)["answer"] == "event").any():
        raise ValueError("no made up listing passes the book's rules on the stored days, nothing checked")
    return event_book(uf.NAME, fn, raw, [uf_entry(d) for d in days])


# HLP: the book's run at 00:40 UTC, day after day with the state it kept.

HLP_DAYS = 90
HLP_RUN = 40 * MIN_US
HLP_COLS = ("ts_us", "value", "pnl_all", "apr", "closed", "allow_deposits", "known_us")


def hlp_decisions(df: pl.DataFrame) -> pl.DataFrame:
    """hlp.step run by run. A snap collected after a run for an hour that run covers was not in its file and is left out;
    the snaps of later hours are handed over, so the book's own cut is what is checked."""
    from ..paper import hlp
    snaps = df.sort("ts_us").fill_nan(None).to_dicts()
    first = min(s["known_us"] for s in snaps)
    now, end = first // DAY * DAY + HLP_RUN, max(s["known_us"] for s in snaps) + DAY
    now += DAY if now < first else 0
    rows, st = [], None
    while now <= end:
        st, r = hlp.step(st, [s for s in snaps if s["known_us"] <= now or s["ts_us"] > now], now, 1.0)
        rows.append((now, r["status"], r["why"], r["index"], r["dd"], r["worst_24h"]))
        now += DAY
    return pl.DataFrame(rows, orient="row", schema={"known_us": pl.Int64, "status": pl.Utf8, "why": pl.Utf8,
                                                    "index": pl.Float64, "dd": pl.Float64, "worst_24h": pl.Float64})


def hlp_book(raw: pl.DataFrame | None = None, n_cuts: int = 4) -> dict:
    from . import _cuts
    from ..paper import hlp
    if raw is None:
        raw = free_rows("hlp", "snap").select(HLP_COLS)
        raw = raw.filter(pl.col("ts_us") > raw["ts_us"].max() - HLP_DAYS * DAY)
    if not raw.height:
        raise FileNotFoundError("no row in free/hlp/snap.parquet")
    runs = hlp_decisions(raw).filter(pl.col("known_us") <= raw["known_us"].max())
    return event_book(hlp.NAME, hlp_decisions, raw, _cuts(runs["known_us"].to_numpy(), n_cuts))


EVENT_BOOKS = {"stinkbid_f2": stinkbid_f2, "stinkbid_cb": stinkbid_cb, "weekend_fade": weekend_fade,
               "upbit_fade": upbit_fade, "hlp": hlp_book}
