"""Second program for month_end_rebalance: every month again from the raw files, without importing the study.

    python -m lab.experiments.month_end_rebalance_check

Takes the calendar another way: the sessions SPY's file has, plus the six days the exchange was meant to open and did not.
Compares days, sides, gaps and nets of the rule and the placebo, the means and the t with the study's .json. Prints, writes
nothing, no trial.
"""

from __future__ import annotations

import csv
import json
import os
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "results"
SHUT = ["2004-06-11", "2007-01-02", "2012-10-29", "2012-10-30", "2018-12-05", "2025-01-09"]
SAME = 1e-6                                               # bps


def read(root: Path, sym: str) -> dict[str, float]:
    out = {}
    with (root / "etf" / "daily" / f"{sym}.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["Date"] >= "2026-07-01":
                break
            if r["Date"] >= "2002-07-30":
                out[r["Date"]] = float(r["Close"])
    return out


def months(spy: dict[str, float], ief: dict[str, float], mid: bool) -> list[dict]:
    real = sorted(spy)
    cal = sorted(set(real) | {d for d in SHUT if real[0] <= d <= real[-1]})
    traded = lambda d: next(x for x in real if x >= d)  # noqa: E731
    ends = {}                                             # the month's last session, or the last up to the 15th
    for d in cal:
        if not mid or int(d[8:]) <= 15:
            ends[d[:7]] = d
    names, out = sorted(ends), []
    for before, m in zip(names, names[1:]):
        if m < "2002-09":
            continue
        k = cal.index(ends[m])
        base, sig, fill, leave = (traded(d) for d in (ends[before], cal[k - 5], cal[k - 4], cal[k]))
        gap = 1e4 * (spy[sig] / spy[base] - ief[sig] / ief[base])
        short, long = (spy, ief) if gap > 0 else (ief, spy)
        won = 1e4 * (long[leave] / long[fill] - short[leave] / short[fill])
        nights = (date.fromisoformat(leave) - date.fromisoformat(fill)).days
        out.append({"month": m, "signal": sig, "fill": fill, "exit": leave, "gap": gap, "side": 1.0 if gap > 0 else -1.0,
                    "net": won - 20.0 - 50.0 * nights / 365} if gap else
                   {"month": m, "signal": sig, "fill": fill, "exit": leave, "gap": 0.0, "side": 0.0, "net": 0.0})
    return out


def mean_t(x: list[float]) -> tuple[float, float]:
    m = statistics.fmean(x)
    return m, m / (statistics.stdev(x) / len(x) ** 0.5)


def check(root: Path, o: dict) -> dict:
    spy, ief = read(root, "SPY"), read(root, "IEF")
    bad, worst, nets = [], 0.0, defaultdict(list)
    for key, mid in (("rows", False), ("placebo", True)):
        mine = months(spy, ief, mid)
        if [r["month"] for r in mine] != [r["month"] for r in o[key]]:
            bad.append(f"{key}: other months")
        for a, b in zip(mine, o[key]):
            off = max(abs(a[k] - b[k]) for k in ("gap", "net"))
            worst = max(worst, off)
            if off > SAME or any(a[k] != b[k] for k in ("signal", "fill", "exit", "side")):
                bad.append(f"{key} {a['month']}")
        nets[key] = [r["net"] for r in mine]
    s = o["reading"]
    rule, diff = mean_t(nets["rows"]), mean_t([a - b for a, b in zip(nets["rows"], nets["placebo"])])
    for name, got, want in (("the mean or t", rule, s["all"]), ("the mean or t less placebo", diff, s["less_placebo"])):
        if abs(got[0] - want["mean"]) > SAME or abs(got[1] - want["t"]) > SAME:
            bad.append(name)
    return {"months": len(nets["rows"]), "bad": bad, "worst": worst, "mean": rule[0], "t": rule[1], "diff": diff[0], "diff_t": diff[1], "same": not bad}


def main() -> int:
    c = check(Path(os.environ.get("PYTHIA_DATA", "/data")), json.loads((RESULTS / "month_end_rebalance.json").read_text(encoding="utf-8")))
    print(f"{c['months']} months and as many placebos, largest difference {c['worst']:.2g} bps; mean {c['mean']:+.2f}, t {c['t']:.3f}, less placebo "
          f"{c['diff']:+.2f}, t {c['diff_t']:.3f}; different: {', '.join(c['bad']) or 'none'}: {'the same' if c['same'] else 'DIFFERENT'}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
