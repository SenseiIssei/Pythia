"""V6: Hyperliquid user vaults picked by their record, against HLP (results/user_vaults_v6_prereg.md).

Fetches the stats vault list and every listed vault's `vaultDetails` once (one call a second, resumable through a
cache file), computes each vault's index from its allTime P&L over the value before (flows do not count), and runs the
one pre-registered rule on a 28-day grid: the top 5 by 90-day Sharpe among vaults at least 180 days old with at least
100,000 USD, equal weight, 10 % profit share charged every month, against HLP. Registers its one trial before the
numbers. Writes results/user_vaults_v6.md and .json and the raw histories of every vault that ever held 100,000 USD in
results/user_vaults_v6_raw.json.gz. Reads no key, trades nothing.

  python -m lab.experiments.user_vaults_v6 --cache F       fetch (resumes from F, a jsonl), judge, write
  python -m lab.experiments.user_vaults_v6 --raw F         judge a saved results/user_vaults_v6_raw.json.gz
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
PREREG = "research/lab/results/user_vaults_v6_prereg.md"
API = "https://api.hyperliquid.xyz/info"
LIST_URL = "https://stats-data.hyperliquid.xyz/Mainnet/vaults"
HLP = "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303"
TRIAL = {"id": "hand:user_vaults_v6:top5", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
DAY_MS = 86_400_000

# the pre-registered numbers
STEP_MS = 28 * DAY_MS
GRID_START_MS = 1_685_577_600_000          # 2023-06-01 00:00 UTC
END_MS = 1_796_083_200_000                 # 2026-12-01 00:00 UTC
MIN_AGE_MS = 180 * DAY_MS
MIN_VALUE = 100_000.0
LOOKBACK = 3                               # grid steps: 84 days, the "last 90 days"
TOP = 5
PROFIT_SHARE = 0.10
MIN_ELIGIBLE_START = 10
VALID_MS = 730 * DAY_MS
STEPS_A_YEAR = 13
MIN_EXCESS = 0.05
BLOCK, DRAWS, SEED = 3, 2000, 1
MAX_UNREAD = 0.10


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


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
    raise RuntimeError(f"vaultDetails: no answer ({last})")


def get(url: str):
    with urllib.request.urlopen(urllib.request.Request(url), timeout=60) as r:
        return json.load(r)


def slim(addr: str, d: dict) -> dict:
    """What the study keeps of one vaultDetails answer."""
    w = dict(d.get("portfolio") or []).get("allTime") or {}
    val = [[int(t), float(x)] for t, x in w.get("accountValueHistory") or []]
    pnl = [[int(t), float(x)] for t, x in w.get("pnlHistory") or []]
    rel = d.get("relationship") or {}
    return {"addr": addr, "ok": True, "value": val, "pnl": pnl, "closed": bool(d.get("isClosed")),
            "commission": d.get("leaderCommission"), "rel": rel.get("type"),
            "children": [c.lower() for c in (rel.get("data") or {}).get("childAddresses") or []]}


def fetch(cache: Path, poster=post, lister=get, pause: float = 1.0) -> dict:
    lst = lister(LIST_URL)
    created = {x["summary"]["vaultAddress"].lower(): int(x["summary"].get("createTimeMillis") or 0) for x in lst}
    created.setdefault(HLP, 0)                                   # the benchmark, listed or not
    done = {}
    if cache.exists():
        for line in cache.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["addr"]] = r
    with cache.open("a", encoding="utf-8") as fh:
        for a in created:
            if a in done:
                continue
            try:
                r = slim(a, poster({"type": "vaultDetails", "vaultAddress": a}))
            except Exception as e:  # noqa: BLE001 - an unreadable vault is counted (rule 3) and left out
                r = {"addr": a, "ok": False, "error": str(e)[:200]}
            done[a] = r
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            time.sleep(pause)
    vaults = []
    for a, r in done.items():
        r = dict(r, created=created.get(a, 0))
        if r["ok"] and (a == HLP or max((v for _, v in r["value"]), default=0.0) >= MIN_VALUE):
            vaults.append(r)
        else:
            vaults.append({k: r[k] for k in ("addr", "ok", "created") if k in r})
    return {"fetched_ms": int(time.time() * 1000), "listed": len(created), "vaults": vaults}


def index(v: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Times, index (1 at the first point) and account value at each history point."""
    val = {t: x for t, x in v["value"]}
    pnl = {t: x for t, x in v["pnl"]}
    ts = sorted(set(val) & set(pnl))
    if not ts:
        return np.array([]), np.array([]), np.array([])
    idx = [1.0]
    for a, c in zip(ts, ts[1:]):
        idx.append(idx[-1] * (1 + ((pnl[c] - pnl[a]) / val[a] if val[a] > 0 else 0.0)))
    return np.array(ts, float), np.array(idx), np.array([val[t] for t in ts])


def grid() -> np.ndarray:
    return np.arange(GRID_START_MS, END_MS + 1, STEP_MS, dtype=np.int64)       # the last step ends by END_MS


def at(series, t: float) -> tuple[float | None, float | None]:
    """Index and value at t (interpolated; after the last point the last one; before the first: none)."""
    ts, idx, val = series
    if not len(ts) or t < ts[0]:
        return None, None
    return float(np.interp(t, ts, idx)), float(np.interp(t, ts, val))


def simulate(raw: dict) -> dict:
    g = grid()
    hlp = next(v for v in raw["vaults"] if v["addr"] == HLP)
    skip = {HLP, *hlp.get("children", [])}
    ser = {v["addr"]: index(v) for v in raw["vaults"] if v.get("ok") and "value" in v and v["addr"] not in skip}
    created = {v["addr"]: v.get("created", 0) for v in raw["vaults"]}
    hser = index(hlp)
    steps, ever = [], set()
    for k in range(LOOKBACK, len(g) - 1):
        t, t1 = int(g[k]), int(g[k + 1])
        cands = []
        for a, s in ser.items():
            if not created.get(a) or t - created[a] < MIN_AGE_MS:
                continue
            i0, v0 = at(s, t)
            if i0 is None or v0 < MIN_VALUE:
                continue
            past = [at(s, int(g[k - j]))[0] for j in range(LOOKBACK, -1, -1)]
            if any(p is None or p <= 0 for p in past):
                continue
            r = np.diff(past) / np.array(past[:-1])
            sd = float(np.std(r, ddof=1))
            if sd <= 0:
                continue
            cands.append((float(np.mean(r)) / sd, a))
        ever.update(a for _, a in cands)
        picks = [a for _, a in sorted(cands, reverse=True)[:TOP]]
        h0, h1 = at(hser, t)[0], at(hser, t1)[0]
        hr = h1 / h0 - 1
        rets, closed = [], 0
        for a in picks:
            (i0, v0), (i1, v1) = at(ser[a], t), at(ser[a], t1)
            r = i1 / i0 - 1
            rets.append(r - PROFIT_SHARE * max(r, 0.0))
            if v1 <= 0.01 * v0:                                          # emptied: closed inside the month
                closed += 1
        pr = float(np.mean(rets)) if rets else hr
        steps.append({"t": t, "day": _day(t), "eligible": len(cands), "picks": picks, "ret": pr, "hlp": hr,
                      "excess": pr - hr, "closed": closed})
    first = next((i for i, s in enumerate(steps) if s["eligible"] >= MIN_ELIGIBLE_START), None)
    steps = steps[first:] if first is not None else []
    return {"steps": steps, "ever_eligible": len(ever)}


def boot_p5(x: np.ndarray) -> float:
    rng = np.random.default_rng(SEED)
    n = len(x)
    if n < BLOCK:
        return math.nan
    starts = np.arange(n - BLOCK + 1)
    out = []
    for _ in range(DRAWS):
        b = rng.choice(starts, size=math.ceil(n / BLOCK))
        s = np.concatenate([x[i:i + BLOCK] for i in b])[:n]
        out.append(s.mean() * STEPS_A_YEAR)
    return float(np.percentile(out, 5))


def summary(steps: list[dict]) -> dict:
    if not steps:
        return {"steps": 0}
    p = np.array([s["ret"] for s in steps])
    h = np.array([s["hlp"] for s in steps])
    ann = lambda r: float(np.prod(1 + r) ** (STEPS_A_YEAR / len(r)) - 1)  # noqa: E731
    return {"steps": len(steps), "from": steps[0]["day"], "to": _day(steps[-1]["t"] + STEP_MS),
            "picks_ann": ann(p), "hlp_ann": ann(h), "excess_ann_mean": float((p - h).mean() * STEPS_A_YEAR),
            "worst_28d": float(p.min()), "hlp_worst_28d": float(h.min()),
            "closed_picks": int(sum(s["closed"] for s in steps)), "picks_held": int(sum(len(s["picks"]) for s in steps)),
            "eligible_min": int(min(s["eligible"] for s in steps)), "eligible_max": int(max(s["eligible"] for s in steps))}


def judge(raw: dict) -> dict:
    sim = simulate(raw)
    steps = sim["steps"]
    cut = END_MS - VALID_MS
    val = [s for s in steps if s["t"] >= cut]
    pre = [s for s in steps if s["t"] < cut]
    last12 = [s for s in steps if s["t"] >= END_MS - 365 * DAY_MS]
    ex = np.array([s["excess"] for s in val])
    sv = summary(val)
    p5 = boot_p5(ex) if len(ex) else math.nan
    unread = sum(1 for v in raw["vaults"] if not v.get("ok"))
    share = unread / (sim["ever_eligible"] + unread) if (sim["ever_eligible"] + unread) else math.nan
    rules = [
        {"rule": f"mean excess over HLP above {MIN_EXCESS:.0%} a year", "value": sv.get("excess_ann_mean"),
         "pass": bool(len(ex)) and sv["excess_ann_mean"] > MIN_EXCESS},
        {"rule": "bootstrap 5th percentile of the excess above 0", "value": p5, "pass": bool(p5 > 0)},
        {"rule": f"unreadable vaults below {MAX_UNREAD:.0%} (every unreadable one counted as eligible)",
         "value": share, "pass": bool(share < MAX_UNREAD)}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "validation": sv, "before": summary(pre),
            "last_12m": summary(last12), "listed": raw.get("listed"), "unreadable": unread,
            "ever_eligible": sim["ever_eligible"], "fetched": _day(raw.get("fetched_ms") or END_MS),
            "steps": [{k: s[k] for k in ("day", "eligible", "ret", "hlp", "excess", "closed")} | {"picks": s["picks"]}
                      for s in steps]}


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(j: dict) -> str:
    v, b, l12 = j["validation"], j["before"], j["last_12m"]
    out = ["# V6: Hyperliquid user vaults picked by their record, against HLP", "",
           f"Pre-registration: `{PREREG}`. Fetched {j['fetched']}: {j['listed']} listed vaults, {j['unreadable']} "
           f"unreadable, {j['ever_eligible']} ever eligible. One trial, `{TRIAL['id']}`.", "",
           f"**Verdict: {'pass' if j['pass'] else 'fail'}**", "", "| rule | value | pass |", "|---|---|---|"]
    for r in j["rules"]:
        f = "{:.1%}" if "unreadable" in r["rule"] else "{:+.1%}"
        out.append(f"| {r['rule']} | {_p(r['value'], f)} | {'yes' if r['pass'] else 'no'} |")
    out += ["", "| period | steps | picks a year | HLP a year | mean excess a year | worst 28 d (picks / HLP) | "
            "picks closed inside a month | eligible |", "|---|---|---|---|---|---|---|---|"]
    for name, s in (("validation", v), ("last 12 months", l12), ("before (not judged)", b)):
        if s.get("steps"):
            out.append(f"| {name} {s['from']} to {s['to']} | {s['steps']} | {_p(s['picks_ann'])} | {_p(s['hlp_ann'])} "
                       f"| {_p(s['excess_ann_mean'])} | {_p(s['worst_28d'])} / {_p(s['hlp_worst_28d'])} | "
                       f"{s['closed_picks']} of {s['picks_held']} | {s['eligible_min']} to {s['eligible_max']} |")
    out += ["", "Returns from allTime history points about 7 to 13 days apart, interpolated to the 28-day grid: a loss "
            "inside a step is smoothed, a vault's worst days are not visible. The profit share is charged every month "
            "without a high water mark (conservative). Vaults deleted from the list cannot be seen; closed vaults are "
            "in it.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import metrics
    metrics.register([TRIAL])                                   # before any number
    if "--raw" in argv:
        raw = json.loads(gzip.decompress(Path(argv[argv.index("--raw") + 1]).read_bytes()))
    else:
        cache = Path(argv[argv.index("--cache") + 1]) if "--cache" in argv else RESULTS / "user_vaults_v6_cache.jsonl"
        raw = fetch(cache)
        (RESULTS / "user_vaults_v6_raw.json.gz").write_bytes(gzip.compress(json.dumps(raw).encode()))
    j = judge(raw)
    (RESULTS / "user_vaults_v6.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "user_vaults_v6.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
