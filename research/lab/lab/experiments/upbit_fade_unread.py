"""The Upbit fade on the 53 won markets nobody has read: event table, power and the one look, which waits for a yes.

Pre-registered in results/upbit_fade_unread_prereg.md; events in results/upbit_fade_unread_events.csv, power and the
owner's note in results/upbit_fade_unread.md. The trade, its costs, funding, hold and exclusions are
upbit_listing_fade's, the controls upbit_fade_control's A, the clustered t korea_volume_fade's.

    python -m lab.experiments.upbit_fade_unread --events    the event table: checks up to d only, no return, no ratio
    python -m lab.experiments.upbit_fade_unread --power     the tables of results/upbit_fade_unread.md, from published numbers
    PYTHIA_TRIALS_REGISTRY=<the run's copy> \\
        python -m lab.experiments.upbit_fade_unread --look      THE LOOK, once, only after the owner's yes

Without --look no bar or settlement after 2026-06-30 is loaded for returns: `panel` refuses and the command stops. The
look reads to 2026-12-24, the last exit, and registers its one counted trial before its first number; with fewer than
FLOOR events, a hole in the store or a table that is not the store's it stops before any of that. Stored files only. No account, key, order or book.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl
from scipy import stats

from .. import metrics
from ..collect import pit
from . import director_common as dc
from . import korea_volume_fade as V
from . import upbit_fade_control as C
from . import upbit_listing_fade as U

NAME = "upbit_fade_unread"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
EVENTS = RESULTS / f"{NAME}_events.csv"
LOOK = RESULTS / f"{NAME}.json"
LAST_EXIT = date(2026, 12, 24)                  # KRW-NOT's, the last of the 53
LOOK_CUT_US = pit.us_of(LAST_EXIT) + U.DAY_US + 60_000_000      # the settlement at 24:00, stamped some ms late, is in
FLOOR, T_BAR = 20, 2.0
# By hand, from names and tickers only (the pre-registration's list).
PEGGED = {"RLUSD": "Ripple USD", "USDG": "Global Dollar", "EURC": "the euro", "PYUSD": "PayPal USD", "JPYC": "JPY Coin"}
PERP_NAME = {"MEME2": "MEME", "AI": "AIGENSYN"}
HAND = {**{c: f"stablecoin ({n})" for c, n in PEGGED.items()},
        "MEME2": "Memecoin, its perp is MEMEUSDT", "AI": "Gensyn, its perp is AIGENSYNUSDT; AIUSDT was Sleepless AI's",
        "META2": "MetaDAO; METAUSDT follows the stock of Meta Platforms", "KAIA": "KLAY before its won market, own perp",
        "STABLE": "a chain's token, not pegged", "CAP": "a protocol's token, not pegged"}
AFTER = ("DIA", date(2026, 12, 23))             # opened after the table and before the paper book: in neither
OTHER_PERPS = ("AIUSDT",)                       # an older coin under an event's ticker: no control
# Perps opened after 2026-05-15 that follow a price outside crypto, or may: by hand from the tickers, in doubt out.
OUTSIDE = frozenset((
    "WMT CRWV V RKLB JPM FLNC DRAM BRKB CBRS SPCX WDC BE OPENAI NBIS COHR ARM QNTX BBX SLX NVO NOK LLY EWT ASTS SKHYNIX "
    "SAMSUNG HYUNDAI ANTHROPIC CRM ONDS NOW IREN IBM DELL CRDO CRWD IWM HPE BX AXTI AMAT AAOI URNM NFLX HIMS EBAY COST XLE "
    "ZM RIVN GME EWZ DKNG UVXY STXX GLW BMNR ASML ADBE RE SONY SMCI LRCX KORU KLAC CIEN ALAB TQQQ SQQQ MVLL TXN TTWO TER "
    "STRC KSTR FLEX CAT BSP DATAIP XBI WEN SNXX INTW FWDI BNC BOT VRT SNOW SKHY GEV APP TZA SOXS MUU ZHIPU MINIMAX SOFI "
    "SHAZ PENG PANW TENCENT HK1810 HK0700 POPMART TMF TBT BITO SMH PYPL GS GIGADEV RDDT KO CSOPSAMSUNG2L CSOPSKHYNIX2L "
    "MEITUAN KUAISHOU ZHONGJI SAMSUNGEM NAVER LGELECTRONICS KODEX200 HANMI VST SHOP NET LYTE GDX CXMT UNITREE SKDD SKUU "
    "RAM MRNA DJT TEM PDD MRK MARA IONQ HK0625 ZS TSLL TEAM NVDL MDB GTLB DDOG GPRO HK0992 BYD CYPH PATH HUT ANET APLD AMC "
    "AGPU USDBRL MOONSHOT OURA XOM CVNA TWST RUM OKLO CRML UNH SECZ NKE MP BWET ACN VKTX USDEX MCD AKAM ZCSH SNPS RDW MSTU "
    "IBKR CEG BAC STM EQT EIDO ABBV SMR PFE OXY MELI EWZS AMGN FRHC").split())
COLS = ["market", "day", "status", "reason", "perp", "perp_first", "age_days", "clash_check", "hyperliquid", "by_hand",
        "note"]
TRIALS = [{"id": f"hand:{NAME}:look", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]
# The published means and deviations in bps: results/upbit_listing_fade.md's 95 events and its 49 on Hyperliquid.
SETS = {"all eligible": (631.0, 1988.0), "live on Hyperliquid": (660.0, 1456.0)}
EFFECTS = {"full": 1.0, "half": 0.5, "zero": 0.0}
SIMS, SEED = 100_000, 0


# ---------------------------------------------------------------- the event table (no return)

def no_ratio(note: str) -> str:
    """The study's note on a broken perp without its price ratio."""
    if not note.startswith("opens at "):
        return note
    return f"an open more than {U.BREAK} times from the close before it on {note.rsplit(' ', 1)[1]}"


def missing(b: pl.DataFrame, a: date, z: date, traded: bool = False) -> set[date]:
    """The days from a to z without a stored bar (or, `traded`, without one with volume)."""
    have = set((b.filter(pl.col("volume") > 0) if traded else b)["day"].to_list())
    return {a + timedelta(days=i) for i in range((z - a).days + 1)} - have


def holes(root: Path, rows: list[dict]) -> set[date]:
    """The days the store lacks for BTC's perp, from the first event's d - 30 to the last exit; days only."""
    a = date.fromisoformat(min(r["day"] for r in rows)) - timedelta(days=U.MIN_AGE)
    return missing(U.bars(root, "BTCUSDT", cut=LOOK_CUT_US).select("day", "volume"), a, LAST_EXIT)


def judge(root: Path, market: str, d: date, venues: dict, gone: set[date] = frozenset()) -> dict:
    """One market's row, by upbit_listing_fade.judge with the hand decisions; of the price check only pass or fail. A
    perp whose only dead days are the store's own holes (`gone`) waits until they are filled."""
    coin = market.split("-", 1)[1]
    name = PERP_NAME.get(coin, coin)
    r = {"status": "out", "reason": "pegged"} if coin in PEGGED else U.judge(root, market, d, venues, LAST_EXIT, name)
    if r["reason"] == "perp dead or reused":
        a = d - timedelta(days=U.MIN_AGE)
        dead = missing(U.bars(root, r["perp"], d, LOOK_CUT_US), a, d, traded=True)
        if dead and dead <= gone:
            r |= {"status": "waits", "reason": "undecided, the store lacks days for every perp",
                  "note": "no bar on " + ", ".join(str(x) for x in sorted(dead)) + ", BTC's neither"}
    clash = "" if not r.get("price_ratio") else "fail" if r["reason"] == "ticker clash" else "pass"
    return {**{c: r.get(c, "") for c in COLS}, "market": market, "day": str(d), "clash_check": clash,
            "reason": r["reason"] or "eligible, every check passed", "note": no_ratio(r.get("note", "")),
            "hyperliquid": "yes" if U.live_on(venues["hyperliquid"], name, d) else "no", "by_hand": HAND.get(coin, "")}


def table(root: Path, study: list[dict] | None = None) -> list[dict]:
    """The study's unread rows, in its order; a day that is no longer the market's first in the store stops the run."""
    rows = [r for r in (U.read_events() if study is None else study) if r["status"] == "unread"]
    up = pl.read_parquet(root / "flow/upbit_krw_1d.parquet", columns=["market", "day_us"])
    first = {m: str(pit.day_of(t)) for m, t in up.group_by("market").agg(pl.col("day_us").min()).iter_rows()}
    moved = [r["market"] for r in rows if first.get(r["market"]) != r["day"]]
    if moved:
        raise SystemExit(f"the listing day of {moved} differs from the study's table, the run stops")
    venues, gone = U.venue_days(root), holes(root, rows)
    return [judge(root, r["market"], date.fromisoformat(r["day"]), venues, gone) for r in rows]


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- the power, from published numbers only

def sizes(rows: list[dict]) -> list[int]:
    """Events a listing day."""
    return [n for _, n in sorted(Counter(r["day"] for r in rows).items())]


def chance(mu: float, sd: float, m: list[int], together: bool = True) -> float:
    """The chance of a clustered t above T_BAR: noncentral t, the events of one day one draw or all independent."""
    n = sum(m)
    se = sd * math.sqrt(sum(k * k for k in m) if together else n) / n
    return float(stats.nct.sf(T_BAR, len(m) - 1, mu / se)) if mu else float(stats.t.sf(T_BAR, len(m) - 1))


def clustered(s: np.ndarray, m: list[int]) -> np.ndarray:
    """korea_volume_fade.clustered_t of many samples at once, s their sums by day (samples x days)."""
    g, n = len(m), sum(m)
    mean = s.sum(1) / n
    return mean / (np.sqrt(g / (g - 1) * ((s - np.outer(mean, m)) ** 2).sum(1)) / n)


def simulated(mu: float, sd: float, m: list[int], together: bool = True, pool: np.ndarray | None = None,
              sims: int = SIMS) -> float:
    """The same chance by drawing: from a normal, or from `pool` (published returns) moved to the mean mu."""
    rng = np.random.default_rng(SEED)
    draw = ((lambda k: rng.normal(mu, sd, k)) if pool is None else
            (lambda k: rng.choice(pool - pool.mean() + mu, k)))
    if together:
        s = draw((sims, len(m))) * np.array(m)
    else:
        s = np.add.reduceat(draw((sims, sum(m))), np.cumsum([0, *m[:-1]]), axis=1)
    return float((clustered(s, m) > T_BAR).mean())


def needed(mu: float, sd: float, power: float = 0.8) -> int:
    """Events on days of their own for this chance to pass."""
    return next(n for n in range(5, 2000) if chance(mu, sd, [1] * n) >= power)


def published() -> dict[str, np.ndarray]:
    """The study's stored returns in bps, all and those live on Hyperliquid."""
    hl = {e["market"] for e in U.read_events() if e["status"] == "event" and e["hyperliquid"] == "yes"}
    rows = json.loads(C.STORED.read_text(encoding="utf-8"))["events"]
    return {"all eligible": np.array([r["net"] for r in rows]) * 1e4,
            "live on Hyperliquid": np.array([r["net"] for r in rows if r["market"] in hl]) * 1e4}


def power(events: list[dict]) -> list[dict]:
    """The table's chances: the eligible events, the same with those the store's holes keep waiting, Hyperliquid's."""
    use = [e for e in events if e["status"] == "event"]
    late = use + [e for e in events if e["status"] == "waits"]
    sets = [("all eligible", "all eligible", use), ("live on Hyperliquid", "live on Hyperliquid",
                                                    [e for e in use if e["hyperliquid"] == "yes"])]
    if len(late) > len(use):
        sets.insert(1, ("with those that wait", "all eligible", late))
    pools, out = published(), []
    for k, like, rows in sets:
        (mean, sd), m = SETS[like], sizes(rows)
        if len(m) < 2:
            continue
        for eff, f in EFFECTS.items():
            mu = f * mean
            out.append({"set": k, "events": sum(m), "days": len(m), "effect": eff, "mean": mu,
                        "together": chance(mu, sd, m), "sim": simulated(mu, sd, m), "apart": chance(mu, sd, m, False),
                        "sim_apart": simulated(mu, sd, m, False), "real": simulated(mu, sd, m, pool=pools[like]),
                        "needed": needed(mu, sd) if mu else None})
    return out


# ---------------------------------------------------------------- the look (refused without its switch)

def panel(root: Path, look: bool = False) -> dict[str, dict]:
    """upbit_fade_control.panel to the last exit. The only door to a bar after 2026-06-30 for returns."""
    if not look:
        raise SystemExit("refused: bars after 2026-06-30 are the lockbox. The one look needs the owner's yes and --look")
    return C.panel(root, LOOK_CUT_US)


def near_days(root: Path, study: list[dict]) -> list[tuple[date, set[str]]]:
    """Every won listing day and its coin's perps, with the hand decisions' tickers and the market after the table."""
    out = [(d, s | set(U.symbols_of(root, PERP_NAME[c]) if c in PERP_NAME else ()))
           for (d, s), c in zip(C.listed(root, study), (r["market"].split("-", 1)[1] for r in study))]
    return out + [(AFTER[1], set(U.symbols_of(root, AFTER[0])))]


def candidates(P: dict[str, dict], d: date, near: list[tuple[date, set[str]]]) -> list[str]:
    out = {f"{b}USDT" for b in OUTSIDE} | set(OTHER_PERPS)
    return [s for s in C.candidates(P, d, near) if s not in out]


def reading(s: dict) -> dict:
    ok = (s["t"] or 0) > T_BAR
    return {"verdict": "pass" if ok else "fail", "rules": [{"rule": "t with days clustered above 2", "pass": bool(ok)}]}


def run(look: bool = False, root: Path | None = None, events: list[dict] | None = None, study: list[dict] | None = None,
        stored: list[dict] | None = None, done: Path = LOOK) -> dict:
    """The one look. Every stop comes before the trial and the first number."""
    if not look:
        panel(Path(), look)                                             # refuses
    if done.exists():
        raise SystemExit(f"{done.name} exists: the one look was made, there is no second")
    root = root or U.data_root()
    events = U.read_events(EVENTS) if events is None else events
    study = U.read_events() if study is None else study
    use = [e for e in events if e["status"] == "event"]
    gone = holes(root, events)
    if gone or any(e["status"] == "waits" for e in events):
        raise SystemExit(f"the store lacks {sorted(map(str, gone))}, the run stops: fill it, then --events and a commit")
    if [{k: str(v) for k, v in e.items()} for e in table(root, study)] != [{k: str(v) for k, v in e.items()} for e in events]:
        raise SystemExit("the committed event table is not the store's, the run stops: --events and a commit first")
    if len(use) < FLOOR:
        raise SystemExit(f"not judged, too few: {len(use)} eligible events, {FLOOR} needed. No bar loaded for returns, "
                         "no trial")
    old = [e for e in study if e["status"] == "event"]
    btc = (U.bars(root, "BTCUSDT"), U.funding(root, "BTCUSDT"))
    stored = json.loads(C.STORED.read_text(encoding="utf-8"))["events"] if stored is None else stored
    worst = C.reproduce([U.trade(e, (U.bars(root, e["perp"]), U.funding(root, e["perp"])), btc) for e in old], stored)
    U.log(f"{len(old)} events reproduce the stored returns (largest difference {worst:.1g})")
    P = panel(root, look)
    B, near = P["BTCUSDT"], near_days(root, study)
    if B["last"] < LAST_EXIT or LAST_EXIT not in B["paid"]:
        raise SystemExit(f"the store does not reach {LAST_EXIT}, the run stops")
    short = sorted({e["perp"] for e in use if not P[e["perp"]]["funding"]})
    if short:
        raise SystemExit(f"no funding for {short}, the run stops")
    for e in use:                                                       # a delisted perp ends, a hole has bars after it
        d, x = date.fromisoformat(e["day"]), P[e["perp"]]
        if missing(x["bars"], d, min(d + timedelta(days=U.HOLD), x["last"])):
            raise SystemExit(f"the store lacks days inside {e['market']}'s hold, the run stops")
    cands = {e["market"]: candidates(P, date.fromisoformat(e["day"]), near) for e in use}
    few = [k for k, c in cands.items() if len(c) < C.K]
    if few:
        raise SystemExit(f"{few} have under {C.K} candidates, the run stops")
    metrics.register(TRIALS)                                            # before any number; the look always counts
    rows = []
    for e in use:
        d, x = date.fromisoformat(e["day"]), P[e["perp"]]
        t = U.trade({**e, "kraken": ""}, (x["bars"], x["funding"]), (B["bars"], B["funding"]), last=LAST_EXIT)
        held = (date.fromisoformat(t["exit"]) - d).days
        a = [C.control(P, c, d, LAST_EXIT) for c in C.match(P, e["perp"], d, cands[e["market"]])["a"]]
        rows.append({"event": t, "perp": e["perp"], "a": a, "candidates": len(cands[e["market"]]),
                     "unpaid": sum(d + timedelta(days=i) not in x["paid"] for i in range(1, held + 1))})
    mine = [r["event"] for r in rows]
    ctl = [{**r["event"], **{q: float(np.mean([c[q] for c in r["a"]])) for q in ("net", *C.PARTS)}} for r in rows]
    s = V.summary(mine)
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
         "trials": [t["id"] for t in TRIALS], "pool": metrics.trial_pool(None)["n_trials"], "reproduced": worst,
         "summary": s, "reading": reading(s), "stress": V.brief([{**r, "net": r["net"] + U.COST - U.STRESS} for r in mine]),
         "control": V.summary(ctl), "diff": V.summary([C.minus(r["event"], r["a"]) for r in rows]),
         "unpaid": sum(r["unpaid"] for r in rows), "rows": rows}
    U.log(f"{s['events']} events, mean {s['mean'] * 1e4:+.0f} bps, clustered t {s['t'] or 0:.2f}: {o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# The Upbit fade on the 53 unread markets: ready for the one look

Pre-registered in `{PREREG}` (committed first), the events in `results/{NAME}_events.csv`. Code: `lab.experiments.{NAME}`,
tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def markdown(events: list[dict], pw: list[dict], o: dict | None = None) -> str:
    use = [e for e in events if e["status"] == "event"]
    out = Counter(e["reason"] for e in events if e["status"] == "out")
    pc = lambda v: f"{v * 100:.1f} %"  # noqa: E731
    md = [f"## Events\n\n{len(events)} markets, {len(use)} eligible on {len(sizes(use))} days, "
          f"{sum(e['hyperliquid'] == 'yes' for e in use)} of them live on Hyperliquid on day d. Left out: "
          + ", ".join(f"{n} {r}" for r, n in sorted(out.items()))
          + f". {sum(e['status'] == 'waits' for e in events)} wait for days the store lacks.\n",
          dc.table(events, ["market", "day", "status", "reason", "perp", "age_days", "clash_check", "hyperliquid",
                            "by_hand", "note"]),
          "\n## Power: the chance of a clustered t above 2\n\nFrom the published means and deviations only (95 events 631 and "
          "1,988 bps; 49 on Hyperliquid 660 and 1,456). At effect zero it is the chance of a false pass. One day one draw: "
          "the events of a day move as one. Simulated: "
          f"{SIMS:,} samples, seed {SEED}. Published returns: drawn from the stored returns of those events, moved to the "
          "mean. Needed: events for an 80 % chance. Judged is all that is eligible, never Hyperliquid's part.\n",
          dc.table([{"set": r["set"], "events": r["events"], "days": r["days"], "effect": r["effect"],
                     "true mean": f"{r['mean']:.0f}", "one day one draw": pc(r["together"]), "simulated": pc(r["sim"]),
                     "independent": pc(r["apart"]), "independent, simulated": pc(r["sim_apart"]), "published returns": pc(r["real"]),
                     "needed": r["needed"] or ""} for r in pw],
                   ["set", "events", "days", "effect", "true mean", "one day one draw", "simulated", "independent",
                    "independent, simulated", "published returns", "needed"])]
    if o is None:
        return "\n".join([*md, "\n## The look\n\nNot made. It needs the owner's yes; no return of these events exists."])
    s, c, x, cols = o["summary"], o["control"], o["diff"], ["set", "events", "mean", "median", "won", "t"]
    h = [U._row(f"{n} half ({y['from']} to {y['to']})", y) for n, y in zip(("first", "second"), s["halves"])]
    ev = [{"market": r["event"]["market"], "day": r["event"]["day"], "net": U._b(r["event"]["net"]),
           "peak": f"{r['event']['peak'] * 100:+.0f} %", "minus A": U._b(C.minus(r["event"], r["a"])["net"]),
           "controls A": " ".join(k["perp"][:-4] for k in r["a"])} for r in o["rows"]]
    return "\n".join([
        *md, f"\n## The look: {o['reading']['verdict']}\n\nGenerated {o['generated']}. Nothing after {LAST_EXIT} read. bps of N, "
        f"{U.COST * 1e4:.0f} bps a round trip of the pair, every t with the events of one day as one cluster. Trials: "
        f"{', '.join(o['trials'])}; pool {o['pool']:,}. Judged: the t of all events, above 2.\n",
        dc.table([U._row("all events (judged)", s), U._row("at 80 bps", o["stress"]), *h,
                  U._row("without the best three", s["without_best3"]), U._row("live on Hyperliquid", s["reachable"]),
                  U._row("control A", c), U._row("event minus control A", x)], cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(s['boot5'])} bps, of event minus control {U._b(x['boot5'])}. "
        f"{s['stopped']} perps stopped trading inside, {o['unpaid']} days held without a stored settlement. Worst event: "
        f"{s['worst']['market']}, {U._b(s['worst']['net'])} bps; highest price against a short: {s['peak']['market']}, "
        f"{s['peak']['peak'] * 100:+.0f} %.\n",
        dc.table([C._split("events", s), C._split("control A", c), C._split("event minus A", x)],
                 ["", "net", "coin", "BTC", "coin's funding", "BTC's funding", "costs"]),
        "\n### Every event\n", dc.table(ev, ["market", "day", "net", "peak", "minus A", "controls A"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--events" in argv:
        rows = table(U.data_root())
        write_events(rows)
        U.log(f"{len(rows)} markets, {sum(r['status'] == 'event' for r in rows)} eligible")
        return 0
    if "--power" not in argv:
        LOOK.write_text(json.dumps(run("--look" in argv), indent=1), encoding="utf-8")
    events = U.read_events(EVENTS)
    o = json.loads(LOOK.read_text(encoding="utf-8")) if LOOK.exists() else None
    dc.write_results(NAME, markdown(events, power(events), o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
