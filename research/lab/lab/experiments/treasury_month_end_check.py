"""Second program for treasury_month_end: every month again from the raw files, without importing the study.

    python -m lab.experiments.treasury_month_end_check

Takes the calendar another way: the sessions TLT's file has, plus the six days the exchange was meant to open and did not.
Compares days, returns and nets, both blocks, the mean without the best three, IEF's mean and the Welch t with the study's
.json. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import csv
import json
import os
import statistics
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
            out[r["Date"]] = float(r["Close"])
    return out


def months(tlt: dict[str, float], ief: dict[str, float]) -> tuple[list[dict], set[str]]:
    """(one row a month, the sessions held)."""
    by: dict[str, list[str]] = {}
    for d in sorted(set(tlt) | set(SHUT)):
        by.setdefault(d[:7], []).append(d)
    real, out, inside = sorted(tlt), [], set()
    for m, cal in sorted(by.items()):
        if m < "2002-08":
            continue
        buy, sell = (next(x for x in real if x >= d) for d in (cal[-4], cal[-1]))
        inside |= {d for d in real if buy < d <= sell}
        won = {k: 1e4 * (c[sell] - c[buy]) / c[buy] for k, c in (("tlt", tlt), ("ief", ief))}
        out.append({"month": m, "fill": buy, "exit": sell, **won, "net": won["tlt"] - 10.0})
    return out, inside


def check(root: Path, o: dict) -> dict:
    tlt, ief = read(root, "TLT"), read(root, "IEF")
    mine, inside = months(tlt, ief)
    bad, worst = [], 0.0
    if [r["month"] for r in mine] != [r["month"] for r in o["rows"]]:
        bad.append("other months")
    for a, b in zip(mine, o["rows"]):
        off = max(abs(a[k] - b[k]) for k in ("tlt", "ief", "net"))
        worst = max(worst, off)
        if off > SAME or a["fill"] != b["fill"] or a["exit"] != b["exit"]:
            bad.append(a["month"])
    days = sorted(tlt)
    ret = {d: 1e4 * (tlt[d] / tlt[p] - 1) for p, d in zip(days, days[1:]) if d >= "2002-08-01"}
    h, n = [v for d, v in ret.items() if d in inside], [v for d, v in ret.items() if d not in inside]
    t = (statistics.fmean(h) - statistics.fmean(n)) / (statistics.variance(h) / len(h) + statistics.variance(n) / len(n)) ** 0.5
    x, s = [r["net"] for r in mine], o["reading"]
    mean = statistics.fmean(x)
    early, late = (statistics.fmean(r["net"] for r in mine if (r["month"] > "2019-06") == k) for k in (False, True))
    for name, got, want in (("the mean", mean, s["all"]["mean"]), ("the block to 2019-06", early, s["early"]["mean"]),
                            ("the block from 2019-07", late, s["late"]["mean"]),
                            ("without the best three", statistics.fmean(sorted(x)[:-3]), s["without_best"]["mean"]),
                            ("IEF's mean", statistics.fmean(r["ief"] for r in mine) - 10.0, s["ief"]["mean"]),
                            ("the Welch t", t, o["welch"]["t"])):
        if abs(got - want) > SAME:
            bad.append(name)
    return {"months": len(mine), "held": len(h), "bad": bad, "worst": worst, "mean": mean, "late": late, "welch": t, "same": not bad}


def main() -> int:
    c = check(Path(os.environ.get("PYTHIA_DATA", "/data")), json.loads((RESULTS / "treasury_month_end.json").read_text(encoding="utf-8")))
    print(f"{c['months']} months, {c['held']} sessions held, largest difference {c['worst']:.2g} bps; mean {c['mean']:+.2f}, from 2019-07 {c['late']:+.2f}, "
          f"Welch t {c['welch']:.3f}; different: {', '.join(c['bad']) or 'none'}: {'the same' if c['same'] else 'DIFFERENT'}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
