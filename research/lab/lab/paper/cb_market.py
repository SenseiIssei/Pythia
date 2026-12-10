"""What the Coinbase round reads: Coinbase's public prices, order books and candles, and the signal sources of its rules
(results/cb_round20_prereg.md). Public endpoints without a key; nothing here can place an order.

Each thing is asked for at most once a run, when the first book needs it, and shared by all books; a failure is kept too,
so a source that is down costs its retries once. Postpone means: no answer, or a value older than the registration allows.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from ..ops import notify
from .cb_round import DAY_MS, day_ms, ordinal
from .cb_rules import CHAINS, TOKENS, YEAR_BARS, Postpone

API = "https://api.coinbase.com/api/v3/brokerage/market"
LLAMA = "https://api.llama.fi/summary/fees/{}?dataType={}"
GECKO = "https://api.coingecko.com/api/v3/simple/price?ids={}&vs_currencies=usd&include_market_cap=true"
CM = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets={}&metrics={}&frequency=1d&page_size={}"
      "&paging_from=end")
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range=2y&interval=1d"
FNG = "https://api.alternative.me/fng/?limit=1&format=json"
NYFED = "https://markets.newyorkfed.org/api"
DTS = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance"
       "?fields=record_date,account_type,open_today_bal&filter=record_date:gte:{},record_date:lte:{}&page%5Bsize%5D=100")
TGA = "Treasury General Account (TGA) Closing Balance"
SYMBOLS = {"nasdaq": "%5EIXIC", "vix": "%5EVIX", "dollar": "DX-Y.NYB"}
BOOK_AGE_MS = 60_000
# stablecoins, wrapped and renamed coins, T7's lists (lab.experiments.cb_listing_t7): never a new coin
NOT_NEW = {"BUSD", "CBETH", "DAI", "EURC", "GUSD", "GYEN", "JITOSOL", "LSETH", "MSOL", "MUSD", "PAX", "PAXG", "PYUSD", "RAI",
           "USD1", "USDS", "USDT", "UST", "WBTC", "AXL", "CFG", "G", "GLM", "MANTLE", "NOM", "POL", "RENDER", "RONIN", "SKY",
           "SYRUP", "T", "WRON", "ZETA"}
CLOSED = ("is_disabled", "trading_disabled", "view_only", "cancel_only", "limit_only", "post_only", "auction_mode")


def ask(url: str, tries: int = 3):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            if k == tries - 1:
                raise Postpone(f"{urllib.parse.urlsplit(url).netloc}: {type(e).__name__} {e}"[:160]) from e
            time.sleep(1 + 2 * k)


def slim(p: dict) -> dict:
    return {"price": float(p["price"] or 0), "open": p.get("status") == "online" and not any(p.get(k) for k in CLOSED),
            "gone": p.get("status") != "online" or bool(p.get("is_disabled")), "base_increment": p["base_increment"],
            "price_increment": p["price_increment"], "base_min": float(p["base_min_size"] or 0),
            "quote_min": float(p["quote_min_size"] or 0)}


class Live:
    def __init__(self):
        self.kept, self.prods = {}, {}
        self.today = ordinal(self.now)

    @property
    def now(self) -> int:
        return notify.clock_ms()

    def once(self, key, make):
        if key not in self.kept:
            try:
                self.kept[key] = make()
            except Postpone as e:
                self.kept[key] = e
        if isinstance(self.kept[key], Postpone):
            raise self.kept[key]
        return self.kept[key]

    # ------------------------------------------------ Coinbase

    def load_products(self, coins) -> None:
        q = urllib.parse.urlencode([("product_type", "SPOT"), *(("product_ids", f"{c}-USDC") for c in sorted(coins))])
        got = {p["base_currency_id"]: slim(p) for p in ask(f"{API}/products?{q}").get("products") or []}
        if "BTC" in coins and "BTC" not in got:
            raise Postpone("the product list has no BTC")
        self.prods.update({c: got.get(c) for c in coins})

    def product(self, coin: str) -> dict | None:
        if coin not in self.prods:
            self.load_products([coin])
        return self.prods[coin]

    def gone(self, coin: str) -> bool:
        p = self.product(coin)
        return p is None or p["gone"]

    def price(self, coin: str) -> float:
        p = self.product(coin)
        if p is None or p["price"] <= 0:
            raise Postpone(f"{coin}: no price")
        return p["price"]

    def depth(self, coin: str) -> list[list[tuple[float, float]]]:
        """[bids, asks] as (price, size), best first, at most 60 seconds old."""
        def make():
            b = ask(f"{API}/product_book?product_id={coin}-USDC&limit=500")["pricebook"]
            at = datetime.fromisoformat(b["time"][:19] + "+00:00").timestamp() * 1000
            side = [[(float(x["price"]), float(x["size"])) for x in b[k]] for k in ("bids", "asks")]
            if not all(side):
                raise Postpone(f"{coin}: an empty side in the order book")
            return at, side
        at, side = self.once(("depth", coin), make)
        if abs(self.now - at) > BOOK_AGE_MS:                # looked at on each use: a slow run must not trade on it
            self.kept.pop(("depth", coin))
            at, side = self.once(("depth", coin), make)
            if abs(self.now - at) > BOOK_AGE_MS:
                raise Postpone(f"{coin}: the order book is {abs(self.now - at) / 1000:.0f} seconds old")
        return side

    def _candles(self, coin: str, lo: int, hi: int, size: str) -> list[dict]:
        u = f"{API}/products/{coin}-USDC/candles?start={lo // 1000}&end={hi // 1000 - 1}&granularity={size}"
        return sorted((c for c in ask(u).get("candles") or [] if lo <= int(c["start"]) * 1000 < hi),
                      key=lambda c: int(c["start"]))

    def minutes(self, coin: str, lo: int, hi: int) -> list[tuple[int, float, float]]:
        """(start, low, high) of the minutes opening in [lo, hi) that had a trade."""
        return self.once(("min", coin, lo, hi), lambda: [(int(c["start"]) * 1000, float(c["low"]), float(c["high"]))
                                                         for c in self._candles(coin, lo, hi, "ONE_MINUTE")])

    def bars(self, coin: str, stale: bool = False) -> list[tuple]:
        """(day, high, low, close, volume) of the last 350 closed UTC days; the last is yesterday unless stale is fine."""
        hi = day_ms(self.today)
        b = self.once(("day", coin), lambda: [
            (ordinal(int(c["start"]) * 1000), float(c["high"]), float(c["low"]), float(c["close"]), float(c["volume"]))
            for c in self._candles(coin, hi - YEAR_BARS * DAY_MS, hi, "ONE_DAY")])
        if not stale and (not b or b[-1][0] != self.today - 1):
            raise Postpone(f"{coin}: no candle of yesterday")
        return b

    def listings(self) -> list[tuple[str, int]]:
        """(coin, its first day) of the USDC pairs new on Coinbase in the last 120 days."""
        def make():
            out = []
            for p in ask(f"{API}/products?product_type=SPOT&limit=2000").get("products") or []:
                c = p["base_currency_id"]
                if p["quote_currency_id"] != "USDC" or c in NOT_NEW or p.get("fx_stablecoin") or not p.get("new_at"):
                    continue
                first = date.fromisoformat(p["new_at"][:10]).toordinal()
                if self.today - first <= 120:
                    s = slim(p)
                    if s["open"]:
                        self.prods.setdefault(c, s)
                        out.append((c, first))
            return out
        return self.once("listings", make)

    # ------------------------------------------------ the signals

    def age(self, what: str, day: str, limit: int) -> None:
        old = self.today - date.fromisoformat(day[:10]).toordinal()
        if old > limit:
            raise Postpone(f"{what}: the last value is {old} days old")

    def chain(self, metric: str, asset: str, n: int) -> list[float]:
        """The last n daily values of one of CoinMetrics' network figures."""
        def make():
            x = [r for r in ask(CM.format(asset, metric, n)).get("data") or [] if r.get(metric)]
            if len(x) < n:
                raise Postpone(f"{metric} {asset}: {len(x)} of {n} days")
            self.age(f"{metric} {asset}", x[-1]["time"], 3)
            return [float(r[metric]) for r in x]
        return self.once((metric, asset), make)

    def fear_greed(self) -> int:
        def make():
            x = ask(FNG)["data"][0]
            self.age("Fear and Greed", str(date.fromordinal(ordinal(int(x["timestamp"]) * 1000))), 3)
            return int(x["value"])
        return self.once("fng", make)

    def macro(self, name: str, n: int) -> list[float]:
        """The last n closes of the Nasdaq, the VIX or the dollar index; a day counts once it is over in UTC."""
        def make():
            r = ask(YAHOO.format(SYMBOLS[name]))["chart"]["result"][0]
            off = int(r["meta"].get("gmtoffset") or 0)
            x = {ordinal((t + off) * 1000): c for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"])}
            x = sorted((o, c) for o, c in x.items() if c and o < self.today)
            if len(x) < 200:
                raise Postpone(f"{name}: {len(x)} days")
            self.age(name, str(date.fromordinal(x[-1][0])), 5)
            return [c for _, c in x]
        return self.once(name, make)[-n:]

    def _llama(self, slug: str, kind: str) -> list[float]:
        def make():
            x = [(ordinal(int(t) * 1000), float(v or 0)) for t, v in ask(LLAMA.format(slug, kind)).get("totalDataChart") or []]
            x = [r for r in x if r[0] < self.today][-180:]
            if x:
                self.age(f"{kind} of {slug}", str(date.fromordinal(x[-1][0])), 4)
            return [v for _, v in x]
        return self.once((slug, kind), make)

    def fees(self, coin: str) -> list[float]:
        return self._llama(CHAINS[coin], "dailyFees")

    def revenue(self, coin: str) -> list[float]:
        return self._llama(TOKENS[coin][0], "dailyRevenue")

    def market_caps(self) -> dict[str, float]:
        x = self.once("caps", lambda: ask(GECKO.format(",".join(v[1] for v in TOKENS.values()))))
        return {c: float((x.get(v[1]) or {}).get("usd_market_cap") or 0) for c, v in TOKENS.items()}

    def net_liquidity(self) -> tuple[float, float]:
        """The Fed's securities less the Treasury's account less the reverse repos, USD, on the latest Wednesday the New
        York Fed has published and 13 weeks before."""
        def make():
            held = {r["asOfDate"]: float(r["total"]) for r in ask(f"{NYFED}/soma/summary.json")["soma"]["summary"][-60:]}
            last, out = max(held), []
            self.age("the Fed's holdings", last, 10)
            for d in (last, str(date.fromisoformat(last) - timedelta(days=91))):
                if d not in held:
                    raise Postpone(f"the Fed's holdings: none on {d}")
                a, repo = str(date.fromisoformat(d) - timedelta(days=6)), {}
                cash = {r["record_date"]: float(r["open_today_bal"]) * 1e6 for r in ask(DTS.format(a, d))["data"]
                        if r["account_type"] == TGA}
                for r in ask(f"{NYFED}/rp/reverserepo/propositions/search.json?startDate={a}&endDate={d}")["repo"]["operations"]:
                    repo[r["operationDate"]] = repo.get(r["operationDate"], 0.0) + float(r["totalAmtAccepted"] or 0)
                if not cash or not repo:
                    raise Postpone(f"net liquidity: no figures up to {d}")
                out.append(held[d] - cash[max(cash)] - repo[max(repo)])
            return out[0], out[1]
        return self.once("netliq", make)
