"""D2: the same underlying on two HIP-3 dexes, collecting the funding gap (results/hip3_spread_d2_prereg.md).

Finds the pairs (exactly equal names after the `dex:` prefix, listed on two dexes), fetches every market's
`fundingHistory` and hourly `candleSnapshot` once (one request a second, cached), and replays the one pre-registered
rule on history: short the higher funding, long the lower, 10 USD each, when the 168-hour mean gap is above 30 % a
year; out below 5 % over 24 hours or after 14 days; at most 2 trades open; four taker orders at the HIP-3 fee
(growth mode cut by 90 %) plus 3 bps half spread. History is reported, not judged (judged 2027-02-01 with the
forward months). Registers its one trial before the numbers. Writes results/hip3_spread_d2.md and .json and the raw
series in results/hip3_spread_d2_raw.json.gz. Reads no key, trades nothing.

  python -m lab.experiments.hip3_spread_d2 [--cache F]   fetch (resumes from F), replay, write
  python -m lab.experiments.hip3_spread_d2 --raw F       replay a saved raw file
"""

from __future__ import annotations

import gzip
import json
import math
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/hip3_spread_d2_prereg.md"
API = "https://api.hyperliquid.xyz/info"
TRIAL = {"id": "hand:hip3_spread_d2:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
H = 3_600_000
END_MS = 1_796_083_200_000                 # 2026-12-01 00:00 UTC

# the pre-registered numbers
YEAR_H = 8760
ENTRY_HOURS, ENTRY_GAP = 168, 0.30
EXIT_HOURS, EXIT_GAP = 24, 0.05
MAX_HOLD_H = 336
MAX_OPEN = 2
LEG_USD = 10.0
BASE_TAKER_BPS = 4.5
HIP3_MULT = 2.0
GROWTH_CUT = 0.90
HALF_SPREAD_BPS = 3.0
MIN_TRADES, MIN_NET_BPS, MIN_T, WORST = 20, 30.0, 2.0, -0.03


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:00")


def post(body: dict, tries: int = 5):
    last = None
    for k in range(tries):
        req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except (urllib.error.URLError, OSError, ValueError) as e:
            last = e
            time.sleep(min(30.0, 2.0 ** (k + 1)))
    raise RuntimeError(f"no answer for {body.get('type')} ({last})")


def pairs_of(metas: dict[str, list[dict]]) -> list[tuple[str, str, str]]:
    """(base, market a, market b), a and b in dex order, from each dex's universe (delisted left out)."""
    by: dict[str, list[str]] = {}
    for dex, uni in metas.items():
        for u in uni:
            if u.get("isDelisted") or ":" not in str(u.get("name")):
                continue
            by.setdefault(u["name"].split(":", 1)[1], []).append(u["name"])
    out = []
    for base, cs in sorted(by.items()):
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                out.append((base, cs[i], cs[j]))
    return out


def fee_bps(u: dict) -> float:
    scale = float(u.get("deployerFeeScale") or 1.0)
    cut = GROWTH_CUT if u.get("growthMode") == "enabled" else 0.0
    return BASE_TAKER_BPS * HIP3_MULT * scale * (1 - cut)


def fetch(cache: Path, poster=post, pause: float = 1.0) -> dict:
    done = json.loads(gzip.decompress(cache.read_bytes())) if cache.exists() else {}

    def save() -> None:
        cache.write_bytes(gzip.compress(json.dumps(done).encode()))

    if "metas" not in done:
        dexes = [d["name"] for d in poster({"type": "perpDexs"}) if d]
        metas = {}
        for d in dexes:
            time.sleep(pause)
            metas[d] = poster({"type": "meta", "dex": d})["universe"]
        done.update(metas=metas, fetched_ms=int(time.time() * 1000), markets={})
        save()
    info = {u["name"]: u for uni in done["metas"].values() for u in uni}
    for _, a, b in pairs_of(done["metas"]):
        for c in (a, b):
            if c in done["markets"]:
                continue
            rows, start = [], 0
            while True:
                time.sleep(pause)
                page = poster({"type": "fundingHistory", "coin": c, "startTime": start, "endTime": END_MS})
                rows += [[int(r["time"]), float(r["fundingRate"])] for r in page]
                if len(page) < 500:
                    break
                start = int(page[-1]["time"]) + 1
            first = rows[0][0] if rows else END_MS
            candles, lo = [], first - first % H - H
            while lo < END_MS:
                time.sleep(pause)
                got = poster({"type": "candleSnapshot", "req": {"coin": c, "interval": "1h", "startTime": lo,
                                                                 "endTime": END_MS}})
                candles += [[int(k["t"]), float(k["c"])] for k in got]
                if len(got) < 5000:
                    break
                lo = int(got[-1]["t"]) + H
            done["markets"][c] = {"funding": rows, "closes": candles, "fee_bps": fee_bps(info.get(c, {})),
                                  "growth": info.get(c, {}).get("growthMode"),
                                  "scale": info.get(c, {}).get("deployerFeeScale")}
            save()
    return done


def series(m: dict) -> tuple[dict[int, float], dict[int, float]]:
    """Funding by settlement hour, close by the hour it closes at (a candle opening at t closes at t + 1 h)."""
    rate = {int(t) - int(t) % H: float(r) for t, r in m["funding"] if int(t) < END_MS + H}
    close = {int(t) + H: float(c) for t, c in m["closes"] if int(t) + H <= END_MS}
    return rate, close


def mean_gap(ra: dict, rb: dict, t: int, hours: int, sign: int = 1) -> float | None:
    """Mean of sign x (rate a - rate b) over the `hours` settlements up to t, annualized; None if any is missing."""
    hs = [t - k * H for k in range(hours)]
    if not all(h in ra and h in rb for h in hs):
        return None
    return sign * float(np.mean([ra[h] - rb[h] for h in hs])) * YEAR_H


def replay(raw: dict, end_ms: int = END_MS, half_spread_bps: float = HALF_SPREAD_BPS, fee_override: float | None = None
           ) -> dict:
    prs = pairs_of(raw["metas"])
    data = {c: series(m) for c, m in raw["markets"].items()}
    fee = {c: (fee_override if fee_override is not None else m["fee_bps"]) for c, m in raw["markets"].items()}
    lens = []
    starts = {}
    for base, a, b in prs:
        if a not in data or b not in data or not data[a][0] or not data[b][0]:
            continue
        s = max(min(data[a][0]), min(data[b][0]))
        starts[(base, a, b)] = s
        lens.append({"pair": base, "a": a, "b": b, "from": _day(s), "hours": int((end_ms - s) // H)})
    if not starts:
        return {"trades": [], "pairs": lens}
    last_close: dict[str, float] = {}
    open_: dict[tuple, dict] = {}
    trades = []
    t = min(starts.values()) - min(starts.values()) % H
    while t <= end_ms:
        for c, (_, cl) in data.items():
            if t in cl:
                last_close[c] = cl[t]
        # funding for open trades, then exits
        for key, tr in list(open_.items()):
            rs, rl = data[tr["short"]][0].get(t), data[tr["long"]][0].get(t)
            if rs is not None:
                tr["funding"] += rs * tr["u_short"] * last_close.get(tr["short"], tr["e_short"])
            if rl is not None:
                tr["funding"] -= rl * tr["u_long"] * last_close.get(tr["long"], tr["e_long"])
            g = mean_gap(data[tr["short"]][0], data[tr["long"]][0], t, EXIT_HOURS)
            why = "gap" if g is not None and g < EXIT_GAP else "time" if t - tr["t_in"] >= MAX_HOLD_H * H else \
                "end" if t >= end_ms else None
            if why:
                trades.append(close_trade(tr, t, last_close, why, fee, half_spread_bps))
                del open_[key]
        # entries
        if t < end_ms:
            cands = []
            for key, s in starts.items():
                if key in open_ or t < s:
                    continue
                _, a, b = key
                g = mean_gap(data[a][0], data[b][0], t, ENTRY_HOURS)
                if g is not None and abs(g) > ENTRY_GAP and a in last_close and b in last_close \
                        and t in data[a][1] and t in data[b][1]:
                    cands.append((abs(g), key, g))
            for _, key, g in sorted(cands, reverse=True):
                if len(open_) >= MAX_OPEN:
                    break
                _, a, b = key
                sh, lo = (a, b) if g > 0 else (b, a)
                open_[key] = {"pair": key[0], "short": sh, "long": lo, "t_in": t, "gap_in": abs(g),
                              "e_short": last_close[sh], "e_long": last_close[lo],
                              "u_short": LEG_USD / last_close[sh], "u_long": LEG_USD / last_close[lo], "funding": 0.0}
        t += H
    return {"trades": trades, "pairs": lens}


def close_trade(tr: dict, t: int, px: dict, why: str, fee: dict, half: float) -> dict:
    xs, xl = px.get(tr["short"], tr["e_short"]), px.get(tr["long"], tr["e_long"])
    price = tr["u_short"] * (tr["e_short"] - xs) + tr["u_long"] * (xl - tr["e_long"])
    cost = 2 * LEG_USD * (fee[tr["short"]] + half) / 1e4 + 2 * LEG_USD * (fee[tr["long"]] + half) / 1e4
    net = tr["funding"] + price - cost
    return {"pair": tr["pair"], "short": tr["short"], "long": tr["long"], "in": _day(tr["t_in"]), "out": _day(t),
            "t_in": tr["t_in"], "hours": int((t - tr["t_in"]) // H), "why": why, "gap_in": tr["gap_in"],
            "funding_usd": tr["funding"], "price_usd": price, "cost_usd": cost, "net_usd": net,
            "ret": net / (2 * LEG_USD)}


def stats(trades: list[dict]) -> dict:
    n = len(trades)
    if not n:
        return {"trades": 0}
    r = np.array([x["ret"] for x in trades])
    sd = float(r.std(ddof=1)) if n > 1 else math.nan
    half = n // 2
    by_t = sorted(trades, key=lambda x: x["t_in"])
    h1 = [x["ret"] for x in by_t[:half]]
    h2 = [x["ret"] for x in by_t[half:]]
    return {"trades": n, "net_bps": float(r.mean() * 1e4), "t": float(r.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0
            else None, "half1_bps": float(np.mean(h1) * 1e4) if h1 else None,
            "half2_bps": float(np.mean(h2) * 1e4) if h2 else None, "worst": float(r.min()),
            "funding_bps": float(np.mean([x["funding_usd"] for x in trades]) / (2 * LEG_USD) * 1e4),
            "price_bps": float(np.mean([x["price_usd"] for x in trades]) / (2 * LEG_USD) * 1e4),
            "cost_bps": float(np.mean([x["cost_usd"] for x in trades]) / (2 * LEG_USD) * 1e4),
            "hours_mean": float(np.mean([x["hours"] for x in trades])),
            "exits": {w: sum(x["why"] == w for x in trades) for w in ("gap", "time", "end")}}


def rules(s: dict) -> list[dict]:
    n = s.get("trades", 0)
    return [{"rule": f"at least {MIN_TRADES} trades", "value": n, "pass": n >= MIN_TRADES},
            {"rule": f"mean net above {MIN_NET_BPS:.0f} bps", "value": s.get("net_bps"),
             "pass": bool(n) and s["net_bps"] > MIN_NET_BPS},
            {"rule": f"t above {MIN_T:g}", "value": s.get("t"), "pass": s.get("t") is not None and s["t"] > MIN_T},
            {"rule": "both halves positive", "value": [s.get("half1_bps"), s.get("half2_bps")],
             "pass": bool(n > 1) and (s["half1_bps"] or 0) > 0 and (s["half2_bps"] or 0) > 0},
            {"rule": f"no trade below {WORST:.0%}", "value": s.get("worst"),
             "pass": bool(n) and s["worst"] > WORST}]


def judge(raw: dict) -> dict:
    main = replay(raw)
    full = replay(raw, fee_override=BASE_TAKER_BPS * HIP3_MULT)
    s = stats(main["trades"])
    return {"history_only": True, "would_pass_now": all(r["pass"] for r in rules(s)), "rules": rules(s),
            "stats": s, "full_fee": stats(full["trades"]), "pairs": main["pairs"], "trades": main["trades"],
            "fetched": _day(raw.get("fetched_ms") or END_MS)}


def _n(x, f="{:+.1f}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(j: dict) -> str:
    s, ff = j["stats"], j["full_fee"]
    hrs = sorted(p["hours"] for p in j["pairs"])
    out = ["# D2: the same underlying on two HIP-3 dexes, the funding gap (history, reported, not judged)", "",
           f"Pre-registration: `{PREREG}`. Fetched {j['fetched']}. {len(j['pairs'])} pairs with data, overlap "
           f"{hrs[0] if hrs else 0} to {hrs[-1] if hrs else 0} hours (median {int(np.median(hrs)) if hrs else 0}). "
           f"One trial, `{TRIAL['id']}`. Judged 2027-02-01 with the forward months; history alone has no spread or "
           "open interest filter.", "",
           f"History against the rules (not a verdict): {'all would hold' if j['would_pass_now'] else 'not all hold'}.",
           "", "| rule | value | holds |", "|---|---|---|"]
    for r in j["rules"]:
        v = r["value"]
        v = " / ".join(_n(x) for x in v) if isinstance(v, list) else _n(v * 100, "{:+.2f} %") if "below" in r["rule"] \
            and "%" in r["rule"] else _n(v, "{:.2f}") if isinstance(v, float) else str(v)
        out.append(f"| {r['rule']} | {v} | {'yes' if r['pass'] else 'no'} |")
    if s.get("trades"):
        out += ["", f"Per trade (bps of the 20 USD gross): net {_n(s['net_bps'])}, funding {_n(s['funding_bps'])}, "
                f"price {_n(s['price_bps'])}, costs {_n(-s['cost_bps'])}; mean {s['hours_mean']:.0f} hours held; "
                f"exits {s['exits']}. At the full 9 bps fee: {ff.get('trades', 0)} trades, net "
                f"{_n(ff.get('net_bps'))} bps.", "", "| pair | short | long | in | out | why | gap in | net bps |",
                "|---|---|---|---|---|---|---|---|"]
        for x in j["trades"]:
            out.append(f"| {x['pair']} | {x['short']} | {x['long']} | {x['in']} | {x['out']} | {x['why']} | "
                       f"{x['gap_in']:.0%} | {_n(x['ret'] * 1e4)} |")
    out += ["", "| pair | markets | from | hours |", "|---|---|---|---|"]
    for p in j["pairs"]:
        out.append(f"| {p['pair']} | {p['a']}, {p['b']} | {p['from']} | {p['hours']} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import metrics
    metrics.register([TRIAL])                                   # before any number
    if "--raw" in argv:
        raw = json.loads(gzip.decompress(Path(argv[argv.index("--raw") + 1]).read_bytes()))
    else:
        cache = Path(argv[argv.index("--cache") + 1]) if "--cache" in argv else RESULTS / "hip3_spread_d2_raw.json.gz"
        raw = fetch(cache)
        if cache != RESULTS / "hip3_spread_d2_raw.json.gz":
            (RESULTS / "hip3_spread_d2_raw.json.gz").write_bytes(cache.read_bytes())
    j = judge(raw)
    (RESULTS / "hip3_spread_d2.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "hip3_spread_d2.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
