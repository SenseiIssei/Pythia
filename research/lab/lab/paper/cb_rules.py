"""The 20 rules of the Coinbase round (results/cb_round20_prereg.md) and its three held books. Signals only: no order, no
money, no clock. No rule may change; a change is a new registration.

A rule takes the book's memory `m` (a dict it may write), the coins held, and the data `d` as of the last closed UTC
day, and returns what the book should be:
    ("hold", [coins], slots)   these coins, what is not named is sold, a new one gets equity / slots
    ("share", coin, w)         this share of the book in one coin
    ("value", coin, usd)       a position worth this much
    ("ladder", {coin: high})   the resting bids under these highs
    None                       no change
`d` raises Postpone when a source does not answer or is too old; the engine then tries again the next hour. Both the live
engine (lab.paper.cb_round) and the backward run (lab.experiments.cb_round20) call these same functions.
"""

from __future__ import annotations

import math
import statistics


class Postpone(Exception):
    """No fresh data: the decision waits for the next run."""


LARGE = ("BTC", "ETH", "ZEC", "XRP", "SOL", "NEAR", "SUI", "ADA", "LINK", "UNI", "DOGE", "LTC", "XLM", "QNT", "VVV", "TAO",
         "PUMP", "HBAR", "AERO", "AVAX")
ALTS = LARGE[2:]
# native coin -> its chain's name at DefiLlama
CHAINS = {"ETH": "ethereum", "SOL": "solana", "AVAX": "avalanche", "SUI": "sui", "NEAR": "near", "APT": "aptos",
          "ARB": "arbitrum", "OP": "op-mainnet", "POL": "polygon", "HYPE": "hyperliquid-l1", "STRK": "starknet",
          "INJ": "injective", "SEI": "sei", "ADA": "cardano", "TON": "ton"}
# token -> (its protocol at DefiLlama, its id at CoinGecko)
TOKENS = {"AAVE": ("aave", "aave"), "UNI": ("uniswap", "uniswap"), "HYPE": ("hyperliquid", "hyperliquid"),
          "PUMP": ("pump", "pump-fun"), "SKY": ("sky", "sky"), "AERO": ("aerodrome", "aerodrome-finance"),
          "CAKE": ("pancakeswap", "pancakeswap-token"), "JTO": ("jito", "jito-governance-token"),
          "CRV": ("curve-finance", "curve-dao-token"), "COMP": ("compound-finance", "compound-governance-token"),
          "PENDLE": ("pendle", "pendle"), "LIGHTER": ("lighter", "lighter"), "LINK": ("chainlink", "chainlink"),
          "ENA": ("ethena", "ethena")}
YEAR_BARS = 350                             # one request's worth of days: the "year" of mom12 and high52


def mean(xs) -> float:
    return sum(xs) / len(xs)


def closes(d, coin: str, n: int) -> list[float]:
    b = d.bars(coin)
    if len(b) < n:
        raise Postpone(f"{coin}: {len(b)} days, {n} needed")
    return [x[3] for x in b[-n:]]


def side(m: dict, ratio: float, band: float) -> bool:
    """Above its average with a band: changes only outside it, the plain side of the average at the start."""
    was = m.get("up")
    m["up"] = ratio > 1 if was is None else (True if ratio > 1 + band else False if ratio < 1 - band else was)
    return m["up"]


# ---------------------------------------------------------------- relative strength

def ethbtc_trend(m, held, d):
    r = [e / b for e, b in zip(closes(d, "ETH", 200), closes(d, "BTC", 200))]
    return "hold", ["ETH" if side(m, r[-1] / mean(r), 0.02) else "BTC"], 1


def btc_gold(m, held, d):
    b, g = closes(d, "BTC", 91), closes(d, "PAXG", 91)
    return "hold", ["BTC" if b[-1] / b[0] >= g[-1] / g[0] else "PAXG"], 1


def alt_rotation(m, held, d):
    btc = {x[0]: x[3] for x in d.bars("BTC")[-100:]}
    days = sorted(btc)
    if len(days) < 100:
        raise Postpone("BTC: 100 days needed")
    alts = {c: {x[0]: x[3] for x in d.bars(c)[-100:]} for c in ALTS if not d.gone(c)}
    level, idx = 0.0, [1.0]
    for a, b in zip(days, days[1:]):
        rs = [math.log(v[b] / v[a]) for v in alts.values() if a in v and b in v]
        level += (mean(rs) if rs else 0.0) - math.log(btc[b] / btc[a])
        idx.append(math.exp(level))
    was = m.get("up")
    if not side(m, idx[-1] / mean(idx), 0.02):
        return "hold", ["BTC"], 1
    if was and held:
        return None                         # the five were chosen at the switch
    vol = {c: statistics.median(x[3] * x[4] for x in d.bars(c)[-90:]) for c in alts if len(d.bars(c)) >= 90}
    return "hold", sorted(vol, key=vol.get, reverse=True)[:5], 5


# ---------------------------------------------------------------- long trend

def mom12(m, held, d):
    out = []
    for c in ("BTC", "ETH"):
        x = closes(d, c, YEAR_BARS)
        if x[-1] > x[0]:
            out.append(c)
    return "hold", out, 2


def high52(m, held, d):
    near = {}
    for c in LARGE:
        if d.gone(c) or len(d.bars(c)) < 300:
            continue
        x = [b[3] for b in d.bars(c)[-YEAR_BARS:]]
        near[c] = x[-1] / max(x)
    return "hold", [c for c in sorted(near, key=near.get, reverse=True) if near[c] >= 0.80][:5], 5


# ---------------------------------------------------------------- sentiment, value, network

def fear_greed(m, held, d):
    v = d.fear_greed()
    if v <= 24:
        return "hold", ["BTC"], 1
    return ("hold", [], 1) if v >= 75 else None


def mvrv(m, held, d):
    return "share", "BTC", min(1.0, max(0.0, (3 - d.chain("CapMVRVCur", "btc", 1)[-1]) / 2))


def hash_ribbons(m, held, d):
    h = d.chain("HashRate", "btc", 60)
    if mean(h[-30:]) < mean(h):
        return "hold", [], 1
    x = closes(d, "BTC", 20)
    return ("hold", ["BTC"], 1) if mean(x[-10:]) > mean(x) else None


def active_users(m, held, d):
    out = []
    for c in ("BTC", "ETH"):
        a = d.chain("AdrActCnt", c.lower(), 365)
        r = mean(a[-30:]) / mean(a)
        on = True if r > 1 else False if r < 0.97 else bool(m.get(c))
        m[c] = on
        if on:
            out.append(c)
    return "hold", out, 2


# ---------------------------------------------------------------- fundamentals

def fee_growth(m, held, d):
    g = {}
    for c in CHAINS:
        if d.gone(c):
            continue
        x = d.fees(c)
        if len(x) < 180:
            continue
        new, old = sum(x[-90:]), sum(x[-180:-90])
        if new >= 100_000 and old > 0 and new > old:
            g[c] = new / old
    return "hold", sorted(g, key=g.get, reverse=True)[:3], 3


def price_fees(m, held, d):
    ps, cap = {}, d.market_caps()
    for c in TOKENS:
        if d.gone(c):
            continue
        x = d.revenue(c)
        rev = sum(x[-90:]) * 365 / 90 if len(x) >= 90 else 0.0
        if rev >= 1e6:
            if not cap.get(c):
                raise Postpone(f"{c}: no market value")
            ps[c] = cap[c] / rev
    rank = sorted(ps, key=ps.get)
    keep = [c for c in rank[:6] if c in held][:4]
    return "hold", keep + [c for c in rank if c not in keep][:4 - len(keep)], 4


# ---------------------------------------------------------------- macro

def nasdaq(m, held, d):
    x = d.macro("nasdaq", 200)
    return "hold", ["BTC"] if x[-1] > mean(x) else [], 1


def dollar(m, held, d):
    x = d.macro("dollar", 200)
    return "hold", ["BTC"] if x[-1] < mean(x) else [], 1


def net_liquidity(m, held, d):
    now, then = d.net_liquidity()
    return "hold", ["BTC"] if now > then else [], 1


# ---------------------------------------------------------------- after stress

def panic_day(m, held, d):
    b = d.bars("BTC")[-92:]
    if len(b) < 92:
        raise Postpone("BTC: 92 days needed")
    r = [y[3] / x[3] - 1 for x, y in zip(b, b[1:])]
    if r[-1] < -2.5 * statistics.stdev(r[:-1]) and b[-1][4] >= 2 * mean([x[4] for x in b[-31:-1]]):
        m["until"] = d.today + 10
    return "hold", ["BTC"] if d.today < m.get("until", 0) else [], 1


def vix_calm(m, held, d):
    x = d.macro("vix", 20)
    if max(x) >= 30 and x[-1] <= 0.8 * max(x):
        m["until"] = d.today + 30
    return "hold", ["BTC"] if d.today < m.get("until", 0) else [], 1


# ---------------------------------------------------------------- resting orders, accumulation, new coins

def dip_ladder(m, held, d):
    out = {}
    for c in ("BTC", "ETH"):
        b = d.bars(c)[-30:]
        if len(b) < 30:
            raise Postpone(f"{c}: 30 days needed")
        out[c] = max(x[1] for x in b)
    return "ladder", out


def btc_grid(m, held, d):
    return None if "grid" in m else ("grid", "BTC")


def value_avg(m, held, d):
    m.setdefault("first", d.today)
    return "value", "BTC", 2.0 * ((d.today - m["first"]) // 7 + 1)


def listing_breakout(m, held, d):
    own = m.setdefault("own", {})
    for c in [c for c in own if c not in held]:
        del own[c]
    keep = []
    for c in held:
        o = own.setdefault(c, {"day": d.today, "peak": 0.0})
        if d.gone(c):
            keep.append(c)
            continue
        since = [x[3] for x in d.bars(c, stale=True) if x[0] >= o["day"]]
        o["peak"] = max([o["peak"], *since])
        if not since or (since[-1] > 0.8 * o["peak"] and d.today - o["day"] < 60):
            keep.append(c)
    new = {}
    if len(keep) < 5:
        for c, first in d.listings():
            if c in held or not 31 <= d.today - first <= 120:
                continue
            b = [x for x in d.bars(c, stale=True) if x[0] >= first]
            if len(b) > 30 and b[-1][0] == d.today - 1 and b[-1][3] * b[-1][4] >= 250_000 \
                    and b[-1][3] > max(x[3] for x in b[:-1]):
                new[c] = b[-1][3] * b[-1][4]
    buy = sorted(new, key=new.get, reverse=True)[:5 - len(keep)]
    for c in buy:
        own[c] = {"day": d.today, "peak": 0.0}
    return "hold", keep + buy, 5


# ---------------------------------------------------------------- the books

def held_coins(*coins):
    return lambda m, held, d: None if m.setdefault("done", 0) else (m.update(done=1), ("hold", list(coins), len(coins)))[1]


# book -> (rule, schedule, comparison); the order of the registration
RULES = {
    "ethbtc_trend": (ethbtc_trend, "week", "hold_5050"), "btc_gold": (btc_gold, "month", "hold_btc"),
    "alt_rotation": (alt_rotation, "week", "hold_btc"), "mom12": (mom12, "month", "hold_5050"),
    "high52": (high52, "month", "hold_btc"), "fear_greed": (fear_greed, "day", "hold_btc"),
    "mvrv": (mvrv, "week", "hold_btc"), "hash_ribbons": (hash_ribbons, "day", "hold_btc"),
    "active_users": (active_users, "week", "hold_5050"), "fee_growth": (fee_growth, "month", "hold_5050"),
    "price_fees": (price_fees, "month", "hold_5050"), "nasdaq": (nasdaq, "week", "hold_btc"),
    "dollar": (dollar, "week", "hold_btc"), "net_liquidity": (net_liquidity, "saturday", "hold_btc"),
    "panic_day": (panic_day, "day", "hold_btc"), "vix_calm": (vix_calm, "day", "hold_btc"),
    "dip_ladder": (dip_ladder, "day", "hold_5050"), "btc_grid": (btc_grid, "day", "hold_btc"),
    "value_avg": (value_avg, "week", "hold_btc"), "listing_breakout": (listing_breakout, "day", "hold_5050"),
}
HELD = {"hold_btc": (held_coins("BTC"), None, None), "hold_5050": (held_coins("BTC", "ETH"), None, None),
        "hold_usdc": (held_coins(), None, None)}
ALL = {**RULES, **HELD}
COINS = sorted({*LARGE, *CHAINS, *TOKENS, "PAXG"})          # every coin a rule may name, new listings aside
