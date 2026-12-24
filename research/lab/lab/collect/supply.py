"""The circulating supply of every coin with a USDT perp on Binance, one value a coin and day. Data only.

    python -m lab.collect.supply              one run: the day's values, the jumps, health.json
    python -m lab.collect.supply --dry-run    read the values, write nothing

results/supply_collector_prereg.md: source, fields, pace, jump rule, health rule. Binance's public open interest
statistics carry CoinMarketCap's circulating supply (CMCCirculatingSupply); no key. No book, bot or engine reads it. Its
terms could not be read from the server, so no raw value goes into the repository, a fixture or a log: this module
prints counts and names only.

A run (job free-supply, 01:45 UTC): the daily rows of each mapped coin that still lacks the day's one, 30 days for a
coin without a stored row (all the source keeps), else the last DAYS, which fills a missed run. A row is stamped 00:00
UTC and holds the value of that minute, up to a day behind CoinMarketCap. Polite: one request every PACE_S (the endpoint
allows 1,000 in 5 minutes); a 429 waits Retry-After, the third one stops the run, a 418 or 403 at once, and so does
RUN_MAX_S. What was read until then is stored; the next run asks for the rest.

Under $PYTHIA_FREE/supply/ (lab.collect.pit, the first value seen stays):
  supply.parquet   ts_us (the day), symbol, coin, unit (coins per unit of the contract: 1000 for 1000PEPE), raw (the
                   source's text), supply (raw as a number, in the contract's unit: times unit gives coins),
                   collected_us, known_us, backfilled (a day before the run's own; then known_us is a day after ts_us)
  jumps.parquet    a stored value more than JUMP away from the coin's previous stored one: ts_us, prev_ts_us, symbol,
                   raw_before, raw_after, ratio, kind (KIND_JUMP, or KIND_TEN near a power of ten: a changed unit).
                   Neither is judged: a real unlock and an error at the source look alike. No supply row changes
  health.json      the feeds row supply: red under MIN_SHARE of the mapped coins on a day, or under MIN_LIQUID of the
                   N_LIQUID coin perps with the most volume

The coin map is COINS below: the coin perps trading on 2026-12-24. health.json's notes name what it lacks and what no
longer trades; it is changed here by hand.
"""

from __future__ import annotations

import http.client
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

import polars as pl

from . import pit

SOURCE = "supply"
BASE = "https://fapi.binance.com"
STATS = "futures/data/openInterestHist"
DAY_US = pit.DAY_US
FIRST_DAYS = 30               # all the source keeps
DAYS = 4                      # days read again for a coin with stored rows, the run's own included
PACE_S = 1.0
WAIT_429_S, WAIT_MAX_S = 30.0, 600.0
HITS_429 = 3
RUN_MAX_S = 25 * 60
MIN_SHARE = 0.80
N_LIQUID, MIN_LIQUID = 100, 60
JUMP = 0.20                   # relative change to the previous stored value
TEN_TOL = 0.02                # relative distance to a power of ten
KIND_JUMP, KIND_TEN = "jump, not judged", "power of ten, not judged"
SCHEMA = {"ts_us": pl.Int64, "symbol": pl.Utf8, "coin": pl.Utf8, "unit": pl.Int64, "raw": pl.Utf8,
          "supply": pl.Float64, "collected_us": pl.Int64, "known_us": pl.Int64, "backfilled": pl.Boolean}
JUMP_SCHEMA = {"ts_us": pl.Int64, "prev_ts_us": pl.Int64, "symbol": pl.Utf8, "raw_before": pl.Utf8,
               "raw_after": pl.Utf8, "ratio": pl.Float64, "kind": pl.Utf8, "collected_us": pl.Int64,
               "known_us": pl.Int64, "backfilled": pl.Boolean}

# Binance's base assets; the perp is <base>USDT.
COINS = """
0G 1000000MOG 1000BONK 1000CAT 1000CHEEMS 1000FLOKI 1000LUNC 1000PEPE 1000RATS 1000SATS 1000SHIB 1000XEC 1INCH
1MBABYDOGE 2Z 4 A AAVE ACE ACH ACT ACU ADA AERO AEVO AGLD AGT AIA AIGENSYN AIN AIO AIOT AIXBT AKE AKT ALCH ALGO
ALICE ALLO ALPINE ALT ANIME ANKR APE API3 APR APT AR ARB ARC ARIA ARK ARKM ARPA ARX ASR ASTER ASTR AT ATH ATOM
AUCTION AVA AVAAI AVAX AVNT AWE AXL AXS AZTEC B B2 BABY BAN BANANA BANANAS31 BAND BANK BARD BAS BASED BAT BB BCH
BEAMX BEAT BEL BERA BICO BIGTIME BILL BIO BIRB BLESS BLUAI BLUR BMT BNB BNT BOME BR BRETT BREV BROCCOLI714
BROCCOLIF3B BSB BSV BTC BTR BTW BULLA C C98 CAKE CAP CARV CATI CC CELO CELR CETUS CFG CFX CGPT CHILLGUY CHIP CHR CHZ
CKB CLANKER CLO COAI COLLECT COMP COOKIE COTI COW CROSS CRV CT CTK CTR CTSI CVC CVX CYBER CYS DASH DATAIP DEEP DEXE
DIA DODOX DOGE DOGS DOLO DOOD DOS DOT DRIFT DUSK DYDX DYM EDEN EDGE EDU EGLD EIGEN ELSA ENA ENJ ENS ENSO ERA ESP
ESPORTS ETC ETH ETHFI ETHW EUL EVAA F FARTCOIN FET FF FHE FIDA FIGHT FIL FLOCK FLOW FLUID FLUX FOGO FOLKS FORM FRAX
G GALA GAS GENIUS GIGGLE GLM GMT GMX GOAT GPS GRAM GRASS GRIFFAIN GRT GRVT GTC GUN GWEI H HAEDAL HANA HBAR HEMI HIVE
HMSTR HOLO HOME HOT HUMA HYPE HYPER ICNT ICP ID IDOL ILV IMX IN INIT INJ INX IO IOST IOTA IOTX IRYS JASMY JCT
JELLYJELLY JOE JST JTO JUP KAIA KAITO KAS KAT KAVA KERNEL KGEN KITE KMNO KNC KOMA KSM LA LAB LAYER LDO LIGHT LINEA
LINK LISTA LIT LPT LQTY LSK LTC LUMIA LUNA2 M MAGIC MAGMA MANA MANTA MANTRA MARSCOIN MASK MAV MAVIA ME MEGA MELANIA
MEME MERL MET METIS MEW MINA MIRA MMT MOCA MON MOODENG MORPHO MOVE MTL MUBARAK MYX NAORIS NEAR NEIRO NEO NEWT NIGHT
NIL NMR NOM NOT NXPC O OG OGN ON ONDO ONE ONG ONT OP OPEN OPG OPN ORCA ORDER ORDI PARTI PAXG PENDLE PENGU PEOPLE PHA
PHAROS PIEVERSE PIPPIN PIXEL PLAY PLUME POL POLYX PONS POPCAT PORTAL POWER POWR PREDICT PRL PROM PROVE PUMP PUNDIX
PYTH Q QNT QTUM RARE RAVE RAYSOL RE RECALL RED RENDER RESOLV REZ RIF RIVER RLC ROBO RONIN ROSE RPL RSR RUNE RVN S
SAFE SAGA SAHARA SAND SANTOS SAPIEN SCR SEI SENT SFP SHELL SIGN SIREN SKL SKR SKY SKYAI SLP SLX SNX SOL SOLV SOMI
SONIC SOON SOPH SPACE SPELL SPK SPORTFUN SPX SQD SSV STABLE STAR STBL STEEM STO STRK STX SUI SUN SUPER SUSHI SWARMS
SXT SYN SYRUP T TA TAC TAG TAIKO TAKE TAO THE THETA TIA TLM TNSR TOSHI TOWNS TRADOOR TRB TREE TRIA TRUMP TRUST TRUTH
TRX TST TURBO TURTLE TUT TWT UAI UB UMA UNI US USDC USELESS USTC USUAL VANA VELVET VET VIRTUAL VTHO VVV W WAL WAXP
WCT WET WIF WLD WLFI WOO XAI XAN XAUT XLM XMR XNY XPIN XPL XRP XTZ XVG XVS YB YFI YGG ZAMA ZBT ZEC ZEN ZEREBRO ZEST
ZETA ZIL ZK ZKC ZKP ZORA ZRO ZRX 哈基米 币安人生 我踏马来了 牛来 龙虾
""".split()
UNITS = (("1000000", 1_000_000), ("1000", 1_000), ("1M", 1_000_000))     # 1MBABYDOGE: a million


def unit_of(base: str) -> tuple[str, int]:
    """(coin, coins per unit of the contract) of a base asset: 1000PEPE is PEPE by the thousand."""
    for prefix, n in UNITS:
        if base.startswith(prefix) and len(base) > len(prefix):
            return base[len(prefix):], n
    return base, 1


MAP = {f"{b}USDT": unit_of(b) for b in COINS}


class Stopped(Exception):
    """The run ends here (rate limit, ban or its time is up); the next run continues."""


# ---------------------------------------------------------------- the API

class Api:
    """GET of the public futures API: one request every PACE_S, 429, 403 and 418 as above, 5xx and network errors tried
    3 times. Once stopped it asks nothing more."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        self.opener, self.sleep, self.clock = opener or urllib.request.urlopen, sleep, clock
        self.last, self.hits, self.calls, self.stopped = -1e18, 0, 0, ""
        self.end = clock() + RUN_MAX_S

    def _stop(self, why: str) -> Stopped:
        self.stopped = why
        return Stopped(why)

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise self._stop(f"the run's {RUN_MAX_S // 60} minutes are up")
        if s > 0:
            self.sleep(s)

    def get(self, path: str, **params) -> object:
        if self.stopped:
            raise Stopped(self.stopped)
        url = f"{BASE}/{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
        tries = 0
        while True:
            self._wait(max(0.0, self.last + PACE_S - self.clock()))
            self.last = self.clock()
            self.calls += 1
            try:
                req = urllib.request.Request(url, headers={"User-Agent": pit.UA, "Accept": "application/json"})
                with self.opener(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (403, 418):
                    raise self._stop(f"HTTP {e.code} from Binance (blocked for now)") from e
                if e.code == 429:
                    self.hits += 1
                    wait = max(WAIT_429_S, _seconds((e.headers or {}).get("Retry-After")))
                    if self.hits >= HITS_429 or wait > WAIT_MAX_S:
                        raise self._stop(f"HTTP 429 from Binance (its rate limit), number {self.hits}, "
                                         f"wait {wait:.0f} s") from e
                    self._wait(wait)
                    continue
                if e.code < 500 or tries >= 2:
                    raise
            except (OSError, http.client.HTTPException, json.JSONDecodeError):
                if tries >= 2:
                    raise
            tries += 1
            self._wait(2.0 ** tries)


def _seconds(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def day_rows(answer: object, symbol: str, day: int, got: int) -> list[dict]:
    """The rows of one coin's answer up to `day`. A supply of 0 means the source has none: no row."""
    if not isinstance(answer, list):
        raise ValueError(f"not a list of days: {str(answer)[:80]}")
    coin, unit = MAP[symbol]
    out = []
    for r in answer:
        ts, raw = int(r["timestamp"]) * 1000, str(r["CMCCirculatingSupply"])
        if r["symbol"] != symbol or ts % DAY_US:
            raise ValueError(f"not a daily row of {symbol}")
        v = float(raw)
        if ts > day or not (math.isfinite(v) and v > 0):
            continue
        out.append({"ts_us": ts, "symbol": symbol, "coin": coin, "unit": unit, "raw": raw, "supply": v,
                    "collected_us": got, "known_us": got if ts == day else ts + DAY_US, "backfilled": ts != day})
    return out


def coin_perps(info: dict) -> set[str]:
    """The USDT perpetuals on coins trading now (no stock, metal, currency or index: they have no supply)."""
    return {s["symbol"] for s in info["symbols"] if s.get("status") == "TRADING" and s.get("quoteAsset") == "USDT"
            and s.get("contractType") == "PERPETUAL" and s.get("underlyingType") == "COIN"}


def most_liquid(ticker: list[dict], among: set[str]) -> list[str]:
    """The N_LIQUID of them with the most volume in the 24 hour ticker."""
    vol = {r["symbol"]: float(r["quoteVolume"]) for r in ticker if r["symbol"] in among}
    return sorted(vol, key=lambda s: (-vol[s], s))[:N_LIQUID]


# ---------------------------------------------------------------- jumps

def kind_of(ratio: float) -> str | None:
    """What a change to `ratio` times the previous value is called; None up to JUMP."""
    if abs(ratio - 1) <= JUMP:
        return None
    k = round(math.log10(ratio))
    return KIND_TEN if k and abs(ratio / 10.0 ** k - 1) <= TEN_TOL else KIND_JUMP


def jumps(df: pl.DataFrame) -> pl.DataFrame:
    """Every stored value more than JUMP away from its coin's previous stored one (prev_ts_us shows a gap between)."""
    d = df.sort("symbol", "ts_us").with_columns(
        prev_ts_us=pl.col("ts_us").shift(1).over("symbol"), raw_before=pl.col("raw").shift(1).over("symbol"),
        prev=pl.col("supply").shift(1).over("symbol"), prev_known=pl.col("known_us").shift(1).over("symbol"),
    ).filter(pl.col("prev").is_not_null()).with_columns(ratio=pl.col("supply") / pl.col("prev"))
    rows = [{**r, "raw_after": r["raw"], "kind": kind, "known_us": max(r["known_us"], r["prev_known"])}
            for r in d.iter_rows(named=True) if (kind := kind_of(r["ratio"]))]
    return pl.DataFrame([{c: r[c] for c in JUMP_SCHEMA} for r in rows], schema=JUMP_SCHEMA)


# ---------------------------------------------------------------- one run

def stored() -> pl.DataFrame:
    df = pit.read(SOURCE, "supply")
    return pl.DataFrame(schema=SCHEMA) if df is None else df


def collect(api: Api, day: int, notes: dict[str, str], dry: bool = False) -> pl.DataFrame:
    """Read and store the coins without the day's row; the whole table with them."""
    old = stored()
    raw = {(s, t): v for s, t, v in old.select("symbol", "ts_us", "raw").iter_rows()}
    known = {s for s, _ in raw}
    todo = [s for s in MAP if (s, day) not in raw]
    rows, failed, rewritten = [], {}, set()
    for i, s in enumerate(todo):
        try:
            answer = api.get(STATS, symbol=s, period="1d", limit=DAYS if s in known else FIRST_DAYS)
            got = day_rows(answer, s, day, int(api.clock() * 1e6))
        except Stopped as e:
            notes["stopped"] = f"{e}; {len(todo) - i} of {len(todo)} coins not asked"
            break
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError) as e:
            failed[s] = f"{type(e).__name__}: {e}"[:120]
            continue
        rewritten |= {s for r in got if raw.get((s, r["ts_us"]), r["raw"]) != r["raw"]}
        rows += [r for r in got if (s, r["ts_us"]) not in raw]
    if failed:
        notes["failed"] = f"{len(failed)} coins, " + "; ".join(f"{s} {e}" for s, e in list(failed.items())[:5])
    if rewritten:
        notes["rewritten"] = (f"the source now gives another value for a stored day of {len(rewritten)} coins, the "
                              f"stored one stays: {_names(rewritten)}")
    new = pl.DataFrame(rows, schema=SCHEMA)
    df = pl.concat([old.select(list(SCHEMA)), new])
    flagged = jumps(df)
    pit.append(SOURCE, "supply", new, ["symbol", "ts_us"], dry)
    pit.append(SOURCE, "jumps", flagged, ["symbol", "ts_us"], dry)
    for kind, key in ((KIND_JUMP, "jumps"), (KIND_TEN, "powers_of_ten")):
        hit = flagged.filter((pl.col("ts_us") == day) & (pl.col("kind") == kind))["symbol"].to_list()
        if hit:
            notes[key] = f"{kind}: {len(hit)} coins today, {_names(hit)}"
    print(f"  {pit.day_of(day)}: {len(todo)} coins asked, {api.calls} requests", flush=True)
    return df


def _names(symbols, n: int = 20) -> str:
    s = sorted(symbols)
    return ", ".join(s[:n]) + (f" and {len(s) - n} more" if len(s) > n else "")


def good_days(df: pl.DataFrame) -> list[int]:
    """The days with a row for MIN_SHARE of the mapped coins."""
    n = df.filter(pl.col("symbol").is_in(list(MAP))).group_by("ts_us").len()
    return sorted(n.filter(pl.col("len") >= MIN_SHARE * len(MAP))["ts_us"].to_list())


def coverage(api: Api, df: pl.DataFrame, day: int, errors: dict[str, str], notes: dict[str, str]) -> dict:
    """The health rule on the day's rows: {mapped, have, liquid, liquid_have}, errors for what is red."""
    have = set(df.filter(pl.col("ts_us") == day)["symbol"].to_list()) & set(MAP)
    out = {"mapped": len(MAP), "have": len(have), "liquid": None, "liquid_have": None}
    lack = [s for s in MAP if s not in have]
    if len(have) < MIN_SHARE * len(MAP):
        why = f"; {notes['stopped']}" if "stopped" in notes else ""
        errors["coins"] = f"{pit.day_of(day)} {len(have)} of {len(MAP)} coins (under {MIN_SHARE * 100:.0f} %){why}"
    if lack:
        notes["missing"] = f"{len(lack)} coins without a value today: {_names(lack)}"

    def liquid() -> None:
        trading = coin_perps(api.get("fapi/v1/exchangeInfo"))
        top = most_liquid(api.get("fapi/v1/ticker/24hr"), trading)
        if len(top) < N_LIQUID:
            raise ValueError(f"only {len(top)} coin perps in Binance's lists")
        out.update(liquid=len(top), liquid_have=len(have & set(top)))
        notes["coverage"] = (f"{out['have']} of {out['mapped']} mapped coins, {out['liquid_have']} of the {len(top)} "
                             f"most liquid coin perps")
        if out["liquid_have"] < MIN_LIQUID:
            errors["liquid"] = (f"{pit.day_of(day)} {out['liquid_have']} of the {len(top)} most liquid coin perps "
                                f"(under {MIN_LIQUID})")
        if new := trading - set(MAP):
            notes["unmapped"] = f"{len(new)} trading coin perps not in the map: {_names(new)}"
        if gone := set(MAP) - trading:
            notes["not_trading"] = f"{len(gone)} mapped coins no longer trade: {_names(gone)}"

    pit.step(errors, "liquid", liquid)
    return out


def main(argv: list[str], api: Api | None = None) -> int:
    dry = "--dry-run" in argv
    api = api or Api()
    now = int(api.clock() * 1e6)
    day = now // DAY_US * DAY_US
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    df = collect(api, day, notes, dry)
    cover = coverage(api, df, day, errors, notes)
    good = good_days(df)
    h = pit.table_health(SOURCE, "supply", ["symbol", "coin", "unit", "raw", "supply"], DAY_US, now)
    h.update(cover, last_ts_us=good[-1] if good else None, gaps=pit.gaps(good, DAY_US, now))
    pit.write_health(SOURCE, {"supply": h}, errors, dry, notes)
    for k, v in {**errors, **notes}.items():
        print(f"{k}: {v}")
    return 0 if cover["have"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
