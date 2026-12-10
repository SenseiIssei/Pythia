"""The Coinbase round's one backward run (results/cb_round20_prereg.md): the same rules and the same engine as the paper
books (lab.paper.cb_round), fed with the past. It gives the forward report its bands and sorts nobody out.

    python -m lab.experiments.cb_round20 fetch CACHE [--hist DIR]   download the history into CACHE (about 15 minutes)
    python -m lab.experiments.cb_round20 run CACHE                  one pass, writes results/cb_round20.md and
                                                                    results/cb_round20_band.json

Daily candles: Coinbase Exchange, coin against USD, every product it lists today; gold and the hourly lows and highs of
BTC and ETH from the lake's Binance candles (--hist, klines_1h). Nothing after 2026-06-30 is fetched or kept.
"""

from __future__ import annotations

import argparse
import json
import math
import time
import urllib.error
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ..paper import cb_market as mk
from ..paper import cb_round as R
from ..paper.cb_rules import ALL, CHAINS, COINS, HELD, RULES, YEAR_BARS, Postpone

NAME = "cb_round20"
LO, FIRST, HI = date(2018, 12, 1), date(2020, 1, 1), date(2026, 7, 1)         # HI itself is closed
EXCHANGE = "https://api.exchange.coinbase.com/products"
PAGE, PERIOD, BLOCK = 300, 7, 28
NO_PAST = {"price_fees": "no free history of the tokens' market values"}


def o(d: date) -> int:
    return d.toordinal()


# ---------------------------------------------------------------- the download

def keep(cache: Path, name: str, make):
    p = cache / f"{name}.json"
    if not p.exists():
        doc = make()
        p.write_text(json.dumps(doc), encoding="utf-8")
        print(name, len(doc), flush=True)
    return json.loads(p.read_text(encoding="utf-8"))


def exchange_days(coin: str) -> list[list]:
    """[day, high, low, close, volume] of one product, from the newest page back to the first empty one."""
    out, hi = {}, HI
    while hi > LO:
        lo = max(LO, hi - timedelta(days=PAGE))
        q = urllib.parse.urlencode({"granularity": 86400, "start": f"{lo}T00:00:00Z", "end": f"{hi - timedelta(days=1)}T00:00:00Z"})
        rows = mk.ask(f"{EXCHANGE}/{coin}-USD/candles?{q}")
        time.sleep(0.15)
        if not rows:
            break
        for t, low, high, _, close, vol in rows:
            d = R.ordinal(int(t) * 1000)
            if o(lo) <= d < o(hi):
                out[d] = [d, float(high), float(low), float(close), float(vol)]
        hi = lo
    return [out[d] for d in sorted(out)]


def hourly(hist: Path, symbol: str) -> list[list]:
    """[start ms, low, high, close] of the lake's hourly Binance candles."""
    import polars as pl
    f = [p for p in sorted((hist / f"symbol={symbol}").glob("*.parquet")) if p.stem[:7] < f"{HI}"[:7]]
    d = pl.concat([pl.read_parquet(p, columns=["open_time_us", "low", "high", "close", "volume"]) for p in f])
    d = d.unique("open_time_us").sort("open_time_us")
    return [[t // 1000, a, b, c, v] for t, a, b, c, v in d.iter_rows()]


def chart(slug: str) -> list[list]:
    x = mk.ask(mk.LLAMA.format(slug, "dailyFees")).get("totalDataChart") or []
    return [[R.ordinal(int(t) * 1000), float(v or 0)] for t, v in x if R.ordinal(int(t) * 1000) < o(HI)]


def fed() -> dict:
    """Day -> USD of the Fed's holdings, the Treasury's account and the reverse repos."""
    soma = {r["asOfDate"]: float(r["total"]) for r in mk.ask(f"{mk.NYFED}/soma/summary.json")["soma"]["summary"]
            if "2019-06" < r["asOfDate"] < str(HI)}
    cash, repo = {}, {}
    for y in range(2019, 2027):
        u = mk.DTS.replace("&page%5Bsize%5D=100", "&page%5Bsize%5D=10000").replace("open_today_bal&", "open_today_bal,close_today_bal&")
        for r in mk.ask(u.format(f"{y}-01-01", min(f"{y}-12-31", "2026-06-30")))["data"]:
            if r["account_type"] == mk.TGA:
                cash[r["record_date"]] = float(r["open_today_bal"]) * 1e6
            elif r["account_type"] == "Federal Reserve Account":
                cash[r["record_date"]] = float(r["close_today_bal"]) * 1e6
        for a, b in (("01-01", "06-30"), ("07-01", "12-31")):
            if f"{y}-{a}" < str(HI):
                for r in mk.ask(f"{mk.NYFED}/rp/reverserepo/propositions/search.json?startDate={y}-{a}&endDate={y}-{b}")["repo"]["operations"]:
                    repo[r["operationDate"]] = repo.get(r["operationDate"], 0.0) + float(r["totalAmtAccepted"] or 0)
    return {"soma": soma, "cash": cash, "repo": repo}


def yahoo(name: str) -> list[list]:
    a, b = (int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()) for d in (LO, HI))
    r = mk.ask(mk.YAHOO.format(mk.SYMBOLS[name]).split("?")[0] + f"?period1={a}&period2={b}&interval=1d")["chart"]["result"][0]
    off = int(r["meta"].get("gmtoffset") or 0)
    x = {R.ordinal((t + off) * 1000): c for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c}
    return [[d, x[d]] for d in sorted(x) if d < o(HI)]


def coinmetrics(asset: str, metric: str) -> list[list]:
    u = mk.CM.format(asset, metric, 10000).replace("&paging_from=end", f"&start_time={LO}&end_time={HI - timedelta(days=1)}")
    return [[o(date.fromisoformat(r["time"][:10])), float(r[metric])] for r in mk.ask(u)["data"] if r.get(metric)]


def fetch(cache: Path, hist: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    keep(cache, "fng", lambda: [[R.ordinal(int(x["timestamp"]) * 1000), int(x["value"])]
                                for x in mk.ask(mk.FNG.replace("limit=1", "limit=0"))["data"]])
    for m in mk.SYMBOLS:
        keep(cache, f"macro_{m}", lambda: yahoo(m))
    for a, m in (("btc", "CapMVRVCur"), ("btc", "HashRate"), ("btc", "AdrActCnt"), ("eth", "AdrActCnt")):
        keep(cache, f"cm_{m}_{a}", lambda: coinmetrics(a, m))
    for c, slug in CHAINS.items():
        keep(cache, f"fees_{c}", lambda: chart(slug))
    keep(cache, "fed", fed)
    for s in ("BTC", "ETH", "PAXG"):
        keep(cache, f"hour_{s}", lambda: hourly(hist, f"{s}USDT"))
    coins = keep(cache, "products", lambda: sorted({p["base_currency"] for p in mk.ask(EXCHANGE) if p.get("quote_currency") == "USD"}))
    days = cache / "days"
    days.mkdir(exist_ok=True)
    failed = []
    for c in coins:
        if c != "PAXG" and (c in COINS or c not in mk.NOT_NEW):
            try:
                keep(days, c, lambda: exchange_days(c))
            except Postpone as e:
                failed.append(c)
                print(c, e, flush=True)
    print("failed", failed)


# ---------------------------------------------------------------- the past as a market

class Past:
    """lab.paper.cb_market.Live's face over the cached history, as of `at` (ms, a full hour)."""

    def __init__(self, cache: Path):
        def read(n):
            return json.loads((cache / f"{n}.json").read_text(encoding="utf-8"))
        self.days = {}
        for p in sorted((cache / "days").glob("*.json")):
            x = json.loads(p.read_text(encoding="utf-8"))
            if x:
                self.days[p.stem] = x
        self.hours = {}
        for s in ("BTC", "ETH", "PAXG"):
            self.hours[s] = read(f"hour_{s}")
        gold: dict[int, list] = {}
        for t, low, high, close, vol in self.hours.pop("PAXG"):
            g = gold.setdefault(R.ordinal(t), [R.ordinal(t), high, low, close, 0.0])
            g[1], g[2], g[3], g[4] = max(g[1], high), min(g[2], low), close, g[4] + vol
        self.days["PAXG"] = [gold[d] for d in sorted(gold)]
        self.hstart = {s: x[0][0] for s, x in self.hours.items()}
        self.hindex = {s: {r[0]: r for r in x} for s, x in self.hours.items()}
        self.at_day = {c: {r[0]: i for i, r in enumerate(x)} for c, x in self.days.items()}
        self.series = {n: read(n) for n in ("fng", "macro_nasdaq", "macro_vix", "macro_dollar", "cm_CapMVRVCur_btc",
                                            "cm_HashRate_btc", "cm_AdrActCnt_btc", "cm_AdrActCnt_eth",
                                            *(f"fees_{c}" for c in CHAINS))}
        self.by = {n: {r[0]: i for i, r in enumerate(sorted(x))} for n, x in self.series.items()}
        self.series = {n: sorted(x) for n, x in self.series.items()}
        self.fed = read("fed")
        # a coin counts as listed only when its first candle lies well inside the download
        self.first = sorted((x[0][0], c) for c, x in self.days.items() if x[0][0] > o(LO) + 30 and c not in mk.NOT_NEW)
        self.hour_px = False

    def move(self, at: int) -> None:
        self.now, self.today, self._bars = at, R.ordinal(at), {}

    def load_products(self, coins) -> None:
        pass

    def gone(self, c: str) -> bool:
        return self.today - 1 not in self.at_day.get(c, {})

    def product(self, c: str) -> dict | None:
        if c not in self.days or self.days[c][0][0] >= self.today:
            return None
        return {"open": not self.gone(c), "gone": self.gone(c), "base_increment": "0.00000001",
                "price_increment": "0.00000001", "base_min": 0.0, "quote_min": 1.0}

    def price(self, c: str) -> float:
        if self.hour_px and c in self.hindex:
            for k in range(1, 49):
                r = self.hindex[c].get(self.now - k * R.HOUR_MS)
                if r:
                    return r[3]
        b = self.bars(c, stale=True)
        if not b:
            raise Postpone(f"{c}: no price")
        return b[-1][3]

    def depth(self, c: str):
        p, s = self.price(c), R.SLIP.get(c, R.SLIP_OTHER)
        return [(p * (1 - s), 1e15)], [(p * (1 + s), 1e15)]

    def minutes(self, c: str, lo: int, hi: int) -> list[tuple]:
        t = -(-lo // R.HOUR_MS) * R.HOUR_MS
        return [(r[0], r[1], r[2]) for r in (self.hindex[c].get(x) for x in range(t, hi, R.HOUR_MS)) if r]

    def bars(self, c: str, stale: bool = False) -> list[tuple]:
        if c not in self._bars:
            x, i = self.days.get(c, []), self.at_day.get(c, {})
            j = next((i[d] + 1 for d in range(self.today - 1, self.today - 30, -1) if d in i), 0)
            self._bars[c] = [r for r in x[max(0, j - YEAR_BARS):j] if r[0] >= self.today - YEAR_BARS]
        b = self._bars[c]
        if not stale and (not b or b[-1][0] != self.today - 1):
            raise Postpone(f"{c}: no candle of yesterday")
        return b

    def listings(self) -> list[tuple[str, int]]:
        return [(c, d) for d, c in self.first if self.today - 120 <= d < self.today and not self.gone(c)]

    def upto(self, name: str, lag: int, n: int, limit: int) -> list[float]:
        """The last n values known `lag` days after their day, the newest at most `limit` days old."""
        i = self.by[name]
        j = next((i[d] + 1 for d in range(self.today - lag, self.today - limit - 1, -1) if d in i), 0)
        if j < n:
            raise Postpone(f"{name}: {j} of {n} values")
        return [v for _, v in self.series[name][j - n:j]]

    def chain(self, metric: str, asset: str, n: int) -> list[float]:
        return self.upto(f"cm_{metric}_{asset}", 2, n, 3)

    def fear_greed(self) -> int:
        return int(self.upto("fng", 0, 1, 3)[-1])

    def macro(self, name: str, n: int) -> list[float]:
        return self.upto(f"macro_{name}", 1, n, 5)

    def fees(self, c: str) -> list[float]:
        try:
            return self.upto(f"fees_{c}", 2, 180, 4)
        except Postpone:
            return []

    def net_liquidity(self) -> tuple[float, float]:
        f = self.fed
        known = str(date.fromordinal(self.today - 2))
        last = max(d for d in f["soma"] if d <= known)
        out = []
        for d in (last, str(date.fromisoformat(last) - timedelta(days=91))):
            a = str(date.fromisoformat(d) - timedelta(days=6))
            c, r = ([k for k in f[x] if a <= k <= d] for x in ("cash", "repo"))
            if d not in f["soma"] or not c or not r:
                raise Postpone(f"net liquidity: no figures up to {d}")
            out.append(f["soma"][d] - f["cash"][max(c)] - f["repo"][max(r)])
        return out[0], out[1]


# ---------------------------------------------------------------- the pass

def walk(M: Past, name: str) -> tuple[list[float], dict]:
    """(equity at the end of each day from the book's first decision on, the book's state)."""
    hours = range(0, 24) if name in ("dip_ladder", "btc_grid") else (0,)
    M.hour_px, b, eq = len(hours) > 1, None, []
    for d in range(o(FIRST), o(HI)):
        for h in hours:
            M.move(R.day_ms(d) + h * R.HOUR_MS)
            b = b or R.fresh(name, M.now)
            if b["last"] is None:                           # the data may begin later than the run: the start waits
                b["start_ms"] = b["seen"] = M.now
            b = R.step(b, M, name)
        if b["last"] is not None:
            eq.append(b["equity"])                          # priced at the close before this day: shifted alike for all
            b.setdefault("from", str(date.fromordinal(d)))
    return eq, b


def stats(eq: list[float], b: dict) -> dict:
    top, dd, stopped = R.CASH, 0.0, None
    first = date.fromisoformat(b["from"])
    for i, v in enumerate(eq):
        top = max(top, v)
        dd = max(dd, 1 - v / top)
        if stopped is None and v <= R.STOP_AT:
            stopped = str(first + timedelta(days=i))
    years: dict[int, float] = {}
    prev = R.CASH
    for i, v in enumerate(eq):
        y = (first + timedelta(days=i)).year
        years[y] = years.get(y, 1.0) * v / prev
        prev = v
    n = len(eq) / 365.25
    return {"from": b["from"], "days": len(eq), "end": eq[-1], "cagr": (eq[-1] / R.CASH) ** (1 / n) - 1, "max_dd": dd,
            "stopped": stopped, "trades_month": len(b["trades"]) / (n * 12), "fees": b["fees"], "missed": b["missed"],
            "years": {str(k): v - 1 for k, v in years.items()}}


def weekly(eq: list[float]) -> list[float]:
    x = [R.CASH, *eq][::PERIOD]
    return [round(b / a - 1, 6) for a, b in zip(x, x[1:])]


def over(series: list[float], start: str, first: str) -> float:
    """A held book's return from `first` on."""
    i = (date.fromisoformat(first) - date.fromisoformat(start)).days
    return series[-1] / series[i] - 1


def run(cache: Path) -> dict:
    stop, R.STOP_AT = R.STOP_AT, -1.0                       # the registration: no loss stop in the backward run
    try:
        M, res, all_eq = Past(cache), {}, {}
        for name in [*HELD, *RULES]:
            if name in NO_PAST:
                continue
            all_eq[name], b = walk(M, name)
            res[name] = (all_eq[name], b)
            print(name, b["from"], round(b["equity"], 1), len(b["trades"]), flush=True)
    finally:
        R.STOP_AT = stop
    out = {}
    for name, (eq, b) in res.items():
        out[name] = stats(eq, b)
        c = ALL[name][2]
        if c:
            base = all_eq[c]
            n = len(eq) / 365.25
            out[name]["against"] = c
            out[name]["base_cagr"] = (1 + over(base, res[c][1]["from"], b["from"])) ** (1 / n) - 1
            part = base[(date.fromisoformat(b["from"]) - date.fromisoformat(res[c][1]["from"])).days:]
            top = dd = 0.0
            for v in part:
                top = max(top, v)
                dd = max(dd, 1 - v / top)
            out[name]["base_dd"] = dd
    bands = {R.PREFIX + n: {"returns": weekly(eq), "period_days": PERIOD, "block_days": BLOCK,
                            "max_dd_pct": round(out[n]["max_dd"] * 100, 2),
                            "source": f"the round's one backward run from {out[n]['from']} to 2026-06-30, without the loss stop"}
             for n, (eq, _) in res.items() if n != "hold_usdc"}
    return {"books": out, "bands": bands}


def looks(s: dict) -> str:
    """One word for the reading: against the comparison over the same days."""
    if s["cagr"] < 0:
        return "bad: lost money"
    if s["cagr"] < s["base_cagr"] and s["max_dd"] >= 0.75 * s["base_dd"]:
        return "bad: less than holding, no calmer"
    if s["cagr"] < s["base_cagr"]:
        return "mixed: less than holding, calmer"
    return "good: more than holding" if s["max_dd"] < s["base_dd"] else "mixed: more than holding, deeper falls"


def markdown(res: dict) -> str:
    b, p = res["books"], lambda v: f"{v * 100:+.1f} %"
    L = ["## The backward run", "", "Calculated once, to 2026-06-30, costs as registered, no loss stop. `holding` is the book's registered "
         "comparison over the same days. No trial and no judgement: the books run whatever stands here.", "",
         "| Book | from | a year | holding | deepest fall | holding | trades a month | 30 % lost first on | looked |",
         "|---|---|---|---|---|---|---|---|---|"]
    for n in RULES:
        if n in NO_PAST:
            L.append(f"| `{n}` | | | | | | | | not calculated: {NO_PAST[n]} |")
            continue
        s = b[n]
        L.append(f"| `{n}` | {s['from']} | {p(s['cagr'])} | {p(s['base_cagr'])} | {s['max_dd'] * 100:.0f} % | {s['base_dd'] * 100:.0f} % "
                 f"| {s['trades_month']:.1f} | {s['stopped'] or 'never'} | {looks(s)} |")
    years = sorted({y for n in b for y in b[n]["years"]})
    L += ["", "By year (the first one from the book's start, 2026 to June):", "", "| Book | " + " | ".join(years) + " |",
          "|---|" + "---|" * len(years)]
    for n in [*HELD, *RULES]:
        if n in b and n != "hold_usdc":
            L.append(f"| `{n}` | " + " | ".join(p(b[n]["years"][y]) if y in b[n]["years"] else "" for y in years) + " |")
    return "\n".join(L)


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["fetch", "run"])
    a.add_argument("cache", type=Path)
    a.add_argument("--hist", type=Path, default=Path("/data/hist/binance_spot/klines_1h"))
    a = a.parse_args()
    if a.what == "fetch":
        fetch(a.cache, a.hist)
        return 0
    from . import director_common as dc
    res = run(a.cache)
    if any(not math.isfinite(s["end"]) for s in res["books"].values()):
        raise RuntimeError("a book without a finite value")
    (dc.RESULTS / "cb_round20_band.json").write_text(json.dumps(res, separators=(",", ":")), encoding="utf-8")
    print(dc.write_results(NAME, markdown(res), f"# {NAME}: 20 Coinbase rules looked at backwards once\n"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
