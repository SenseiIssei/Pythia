"""A daily fingerprint of the xs_daily panel: which rows of its past changed since the last one
(results/panel_fingerprint_prereg.md).

    python -m lab.collect.panel_fingerprint      one run: <write root>/panel_fingerprint/<day>.parquet and health.json,
                                                 reports/panel_fingerprint

The panel is rebuilt several times a day and no old build is kept, so a change in its history showed only weeks later as
another replay (results/gate7_replay_fix.md). Per coin segment and month: rows, eligible rows, training rows of reg7n's
current fold, and a hash per column group (GROUPS). The day-level columns (BTC's and the dispersion) are one value a day
for every coin and are one line of their own, MARKET, else one changed coin would mark all of them.

Floats are rounded to a fixed step per column first. A value on a rounding edge flips with a residue of 1e-15 all the
same, so every group is hashed twice, the second time with the edges moved by SHIFT of a step, and has changed only when
both differ. blake2b over the values' bytes: polars' own hash may change with its version.

Compared with the newest fingerprint of an earlier UTC day. A month that ended more than OLD_D days ago should not
change: red in the feeds row `panel-fingerprint` that day. Newer months change by design (new rows, labels that fill in)
and are only counted. A fresh listing enters the panel after 70 days of bars with all of them, none eligible yet: named,
not red. The prune job keeps 60 days (research/ops/jobs.yaml). Data only: no book, bot or engine reads it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import report
from ..cv import walk_forward
from ..data import WRITE_ROOT
from ..experiments import xs_daily as xs
from .panel_perps import DAY_US, day_str, panel_path

NAME = "panel_fingerprint"
OLD_D = 10                  # a month that ended longer ago should not change
FRESH_D = 90                # a listing enters after 70 days of bars; 20 days of slack
NET_H = 7                   # reg7n's label
MARKET = "(market)"
USD, PRICE, FUND, REST = 0, 8, 12, 9       # decimals: volumes, prices (the exchange's most), funding (as built), all others
PERP_FEATURES = ("fund1", "fund7", "basis", "perp_share", "oi_chg1", "oi_chg7", "ls_top")
# {group: {column: decimals, None for text}}
GROUPS: dict[str, dict[str, int | None]] = {
    "prices": {"P": PRICE, "close": PRICE, "qv": USD, "ret": REST, "rv": REST},
    "perp": {"perp": None, "base": None, "perp_qv": USD, "perp_adv28": USD,
             **{c: FUND if c.startswith("fund") else REST for c in PERP_FEATURES}},
    "features": {c: REST for c in xs.RANKED if c not in PERP_FEATURES},
    "labels": {"R1": REST, "fwd1": REST, "fwd3": REST, "fund_hold": FUND},
    "eligibility": {"eligible": 0},
}
MARKET_COLS = {c: REST for c in ("btc_ret", *xs.MARKET)}
KEYS = ["symbol", "month"]
COLUMNS = ["day", "symbol", *(c for g in GROUPS.values() for c in g), *MARKET_COLS]
SHIFT = 0.2371              # the second grid's shift: neither whole nor half steps, where real values lie, are on its edges
NULL = -1.7e308             # a missing value's stand-in, NaN is another
RECIPE = hashlib.blake2b(json.dumps([SHIFT, GROUPS, MARKET_COLS]).encode(), digest_size=8).hexdigest()
LISTED = 5000               # changed coin-months kept in the json; the report shows SHOWN
SHOWN = 40


def root() -> Path:
    return Path(os.environ.get("PYTHIA_PANEL_FINGERPRINT") or WRITE_ROOT / NAME)


def month_end(month: str) -> int:
    """The first microsecond after a month YYYY-MM."""
    y, m = map(int, month.split("-"))
    return int(datetime(y + m // 12, m % 12 + 1, 1, tzinfo=timezone.utc).timestamp() * 1e6)


# ---------------------------------------------------------------- the fingerprint

def _steps(s: pl.Series, decimals: int | None) -> tuple[np.ndarray, np.ndarray]:
    """A column as whole steps, rounded on both grids, one float64 a row; a text is its own hash in both."""
    if decimals is None:
        ids = {t: np.frombuffer(hashlib.blake2b(t.encode(), digest_size=6).digest() + b"\0\0", "<i8")[0]
               for t in s.unique().to_list() if t is not None}
        a = np.array([NULL if t is None else float(ids[t]) for t in s.to_list()], dtype="<f8")
        return a, a
    v = s.cast(pl.Float64).to_numpy().astype("<f8") * 10.0 ** decimals
    miss, nan = s.is_null().to_numpy(), np.isnan(v)
    out = []
    for shift in (0.0, SHIFT):
        x = np.rint(v + shift) + 0.0        # -0.0 is 0.0
        x[nan] = np.nan                     # one NaN
        x[miss] = NULL
        out.append(x)
    return out[0], out[1]


def _hashes(df: pl.DataFrame, cols: dict[str, int | None], at: np.ndarray) -> tuple[list[int], list[int]]:
    """Both hashes of `cols` (and the day) over each block of rows at[i]:at[i+1]."""
    day = df["day"].to_numpy().astype("<f8")
    pair = [_steps(df[c], d) for c, d in cols.items()]
    out = []
    for k in (0, 1):
        m = np.column_stack([day, *(p[k] for p in pair)])
        out.append([int.from_bytes(hashlib.blake2b(m[a:b].tobytes(), digest_size=8).digest(), "little", signed=True)
                    for a, b in zip(at[:-1], at[1:])])
    return out[0], out[1]


def training_rows(P: pl.DataFrame) -> tuple[pl.DataFrame, str | None]:
    """(day, symbol) of the rows reg7n's current walk-forward fold trains on, and the fold's name: xs.ranked's rows
    (eligible, 20 or more that day) with a net label, up to the embargo before the newest quarter."""
    n, _ = xs.add_net_labels(P.select("day", "symbol", "P", "perp", "fund_hold", "eligible", "fwd3"))
    e = n.filter("eligible").filter(pl.len().over("day") >= 20)
    if e.is_empty():
        return e.select("day", "symbol"), None
    folds = walk_forward(e["day"].to_numpy(), xs.FIRST_TEST, embargo_h=(NET_H + 1) * 24)
    if not folds:
        return e.clear().select("day", "symbol"), None
    labelled = np.isfinite(e[f"net{NET_H}"].cast(pl.Float64).fill_null(np.nan).to_numpy())
    return e.filter(pl.Series(folds[-1].train & labelled)).select("day", "symbol"), folds[-1].name


def _blocks(df: pl.DataFrame) -> np.ndarray:
    """Where each (symbol, month) of a sorted frame starts, and its end."""
    new = df.select(((pl.col("symbol") != pl.col("symbol").shift(1)) | (pl.col("month") != pl.col("month").shift(1)))
                    .fill_null(True)).to_series().to_numpy()
    return np.append(np.flatnonzero(new), df.height)


def fingerprint(P: pl.DataFrame) -> pl.DataFrame:
    """One row per coin segment and month, and per month one of the day-level columns (MARKET)."""
    tr, fold = training_rows(P)
    P = P.select(COLUMNS).join(tr.with_columns(train=pl.lit(True)), on=["day", "symbol"], how="left").with_columns(
        month=pl.from_epoch("day", time_unit="us").dt.strftime("%Y-%m"))
    twice = P.select("symbol", "day").is_duplicated().any()
    P = P.sort(["symbol", "day", *(COLUMNS[2:] if twice else [])])
    out = (P.group_by(KEYS, maintain_order=True)
           .agg(rows=pl.len(), first=pl.col("day").min(), eligible=pl.col("eligible").sum(),
                train=pl.col("train").sum()))
    at = _blocks(P)
    cols = {}
    for g, c in GROUPS.items():
        cols[g], cols[f"{g}_2"] = _hashes(P, c, at)
    out = out.with_columns(**{k: pl.Series(v, dtype=pl.Int64) for k, v in cols.items()})
    m = P.unique("day", keep="first", maintain_order=True).sort("day").with_columns(symbol=pl.lit(MARKET))
    a, b = _hashes(m, MARKET_COLS, _blocks(m))
    mk = (m.group_by(KEYS, maintain_order=True).agg(rows=pl.len(), first=pl.col("day").min())
          .with_columns(features=pl.Series(a, dtype=pl.Int64), features_2=pl.Series(b, dtype=pl.Int64)))
    return (pl.concat([out, mk], how="diagonal_relaxed").sort(KEYS)
            .with_columns(pl.col("eligible", "train").fill_null(0), fold=pl.lit(fold, pl.String), recipe=pl.lit(RECIPE)))


# ---------------------------------------------------------------- the comparison

def compare(old: pl.DataFrame, new: pl.DataFrame, now_us: int) -> dict:
    """What changed from one fingerprint to the next: `changed`, one row per coin-month of an old month, with `kind`
    changed, new, gone, renamed (same values under another segment name) or fresh (a listing the builder only now takes
    in, expected), and per group the count of newer coin-months that moved."""
    a = old.drop("recipe", "fold").with_columns(_a=pl.lit(True))
    b = new.drop("recipe", "fold").with_columns(_b=pl.lit(True))
    j = a.join(b, on=KEYS, how="full", coalesce=True, suffix="_new")
    both = pl.col("_a").is_not_null() & pl.col("_b").is_not_null()
    moved = {g: both & pl.col(g).ne_missing(pl.col(f"{g}_new")) & pl.col(f"{g}_2").ne_missing(pl.col(f"{g}_2_new"))
             for g in GROUPS}
    ends = {m: month_end(m) for m in j["month"].unique().to_list()}
    j = j.with_columns(**{f"_{g}": e for g, e in moved.items()},
                       old=pl.col("month").replace_strict(ends, return_dtype=pl.Int64) + OLD_D * DAY_US < now_us)
    j = j.filter(~both | pl.any_horizontal(f"_{g}" for g in GROUPS) | pl.col("rows").ne_missing(pl.col("rows_new")))
    newer = j.filter(~pl.col("old"))
    j = j.filter("old").with_columns(
        kind=pl.when(pl.col("_a").is_null()).then(pl.lit("new")).when(pl.col("_b").is_null()).then(pl.lit("gone"))
        .otherwise(pl.lit("changed")))
    segs_old, segs_new = set(old["symbol"].unique()) - {MARKET}, set(new["symbol"].unique()) - {MARKET}
    came, went = segs_new - segs_old, segs_old - segs_new

    # A segment that is new, young and without an eligible row in any old month: a listing past its 70 days.
    olds = [m for m, e in ends.items() if e + OLD_D * DAY_US < now_us]
    fresh = set(new.filter(pl.col("symbol").is_in(sorted(came))).group_by("symbol")
                .agg(first=pl.col("first").min(), e=pl.col("eligible").filter(pl.col("month").is_in(olds)).sum())
                .filter((pl.col("first") >= now_us - FRESH_D * DAY_US) & (pl.col("e") == 0))["symbol"].to_list())
    # A name gone and a name new with the same ticker and values: the builder renamed X to X~0.
    ticker = pl.col("symbol").str.split("~").list.first()
    vals = ["month", "_t", "rows", *GROUPS]
    gone = j.filter(pl.col("kind") == "gone").select(pl.col("symbol").alias("was"), "month", "rows", *GROUPS, _t=ticker)
    here = j.filter(pl.col("kind") == "new").select("symbol", "month", _t=ticker, rows="rows_new",
                                                    **{g: f"{g}_new" for g in GROUPS})
    same = here.join(gone, on=vals, how="inner").unique(KEYS) if gone.height and here.height else None
    names = {} if same is None else {(s, m): w for s, m, w in same.select("symbol", "month", "was").iter_rows()}
    taken = {(w, m) for (_s, m), w in names.items()}
    rows = []
    for r in j.iter_rows(named=True):
        k = (r["symbol"], r["month"])
        if k in taken:
            continue
        rows.append({"coin": r["symbol"], "month": r["month"],
                     "kind": "renamed" if k in names else "fresh" if r["kind"] == "new" and r["symbol"] in fresh
                     else r["kind"],
                     "groups": [g for g in GROUPS if r[f"_{g}"]], "was": names.get(k),
                     "rows_before": r["rows"] or 0, "rows_after": r["rows_new"] or 0,
                     "train_before": r["train"] or 0, "train_after": r["train_new"] or 0})
    rows.sort(key=lambda r: (r["kind"] == "fresh", -max(r["train_before"], r["train_after"]), r["month"], r["coin"]))
    return {"changed": [r for r in rows if r["kind"] != "fresh"], "fresh": [r for r in rows if r["kind"] == "fresh"],
            "new_segments": sorted(came - fresh), "fresh_segments": sorted(fresh), "gone_segments": sorted(went),
            "newer": {"coin_months": newer.height, "from": min(newer["month"].to_list(), default=None),
                      **{g: int(newer[f"_{g}"].sum()) for g in GROUPS}}}


def what(r: dict) -> str:
    """A changed coin-month in words."""
    if r["kind"] == "changed":
        return ", ".join(r["groups"]) or "rows"
    return {"new": "new", "gone": "gone", "renamed": f"renamed from {r['was']}, same values", "fresh": "fresh listing"}[
        r["kind"]]


def reason(c: dict, since: str) -> str:
    """The feeds row's one line (cut there at 120 characters): how many, the one with the most training rows, how many
    training rows in all."""
    r, n = c["changed"][0], len(c["changed"])
    tr = sum(max(x["train_before"], x["train_after"]) for x in c["changed"])
    return f"{n} coin-months since {since}, {tr} training rows; {r['coin']} {r['month']}: {what(r)}"


# ---------------------------------------------------------------- one run

def previous(day: str) -> tuple[str | None, pl.DataFrame | None, str | None]:
    """(day, fingerprint, what is wrong with it) of the newest fingerprint before `day`."""
    days = sorted(p.stem for p in root().glob("*.parquet") if re.fullmatch(r"\d{4}-\d\d-\d\d", p.stem) and p.stem < day)
    if not days:
        return None, None, None
    try:
        return days[-1], pl.read_parquet(root() / f"{days[-1]}.parquet"), None
    except (OSError, pl.exceptions.PolarsError) as e:
        return days[-1], None, f"{days[-1]} unreadable: {e}"


def _replace(p: Path, write) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    write(tmp)
    os.replace(tmp, p)


def run(now_us: int | None = None, path: Path | None = None) -> dict:
    """One fingerprint, compared with the last one; writes it, health.json and the report, returns the report's data."""
    now_us = now_us or int(time.time() * 1e6)
    path, today = path or panel_path(), day_str(now_us)
    errors: dict[str, str] = {}
    d: dict = {"day": today, "since": None, "note": None, "not_covered": []}
    P = newest = None
    try:
        have = pl.scan_parquet(path).collect_schema().names()
        lack = [c for c in COLUMNS if c not in have]
        d["not_covered"] = [c for c in have if c not in COLUMNS]
        if lack:
            errors["panel"] = f"without {', '.join(lack)}"
        else:
            P = pl.read_parquet(path, columns=COLUMNS)
    except (OSError, pl.exceptions.PolarsError) as e:
        errors["panel"] = f"{path.name} unreadable: {e}"[:200]
    if P is not None:
        # A dead coin is carried 10 days past its last close: the newest day is the newest with a close.
        newest = P.filter(pl.col("close").is_not_null())["day"].max()
        fp = fingerprint(P)
        f = fp.filter(pl.col("symbol") != MARKET)
        d |= {"rows": int(f["rows"].sum()), "segments": f["symbol"].n_unique(), "coin_months": f.height,
              "fold": fp["fold"][0], "train": int(f["train"].sum())}
        since, prev, bad = previous(today)
        d["since"] = since
        if bad:
            errors["last fingerprint"] = bad[:200]
        elif prev is None:
            d["note"] = "The first fingerprint: nothing to compare with yet."
        elif prev["recipe"][0] != RECIPE:
            d["note"] = f"The recipe (columns or rounding) is new since {since}: nothing compared this time."
        else:
            c = compare(prev, fp, now_us)
            d |= c | {"fold_before": prev["fold"][0], "train_before": int(prev["train"].sum()),
                      "changed_n": len(c["changed"]), "changed": c["changed"][:LISTED]}
            if c["changed"]:
                errors["old months"] = reason(c, since)
        _replace(root() / f"{today}.parquet", lambda t: fp.write_parquet(t, compression="zstd"))
        d["bytes"] = (root() / f"{today}.parquet").stat().st_size
    d["errors"] = errors
    health = {"at": datetime.fromtimestamp(now_us / 1e6, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "source": NAME,
              "tables": {"xs_daily": {"rows": d.get("rows", 0), "last_ts_us": newest, "gaps": 0, "missing": [],
                                      "schema_ok": True}}, "errors": errors}
    _replace(root() / "health.json", lambda t: t.write_text(json.dumps(health, indent=1, sort_keys=True), encoding="utf-8"))
    write_report(d, now_us)
    return d


def write_report(d: dict, now_us: int) -> None:
    err, ch = d["errors"], d.get("changed") or []
    n = d.get("changed_n", 0)
    head = ("; ".join(f"{k}: {v}" for k, v in err.items()) if err else d["note"]
            or f"No month that ended more than {OLD_D} days ago changed since {d['since']}.")
    md = ["# The xs_daily panel's past, day by day", "", f"{d['day']}, compared with {d['since'] or 'nothing'}. "
          "Counts and names only, no price or return. Rule: `results/panel_fingerprint_prereg.md`.", "",
          f"**{'RED' if err else 'Green'}.** {head}", ""]
    if "rows" in d:
        md += [f"- Panel: {d['rows']:,} rows, {d['segments']} coin segments, {d['coin_months']:,} coin-months, "
               f"fingerprint {d['bytes'] / 1e6:.2f} MB."]
    if "changed" in d:
        tb, ta = (sum(r[k] for r in ch) for k in ("train_before", "train_after"))
        md += [f"- Training rows of reg7n's current fold: {d['train']:,} ({d['fold']}), before {d['train_before']:,} "
               f"({d['fold_before']}); in the changed coin-months {ta:,}, before {tb:,}"
               f"{f' (the first {LISTED:,} of {n:,})' if n > LISTED else ''}.",
               f"- New segments: {', '.join(d['new_segments']) or 'none'}. Vanished: "
               f"{', '.join(d['gone_segments']) or 'none'}.",
               f"- Fresh listings (in the panel after 70 days of bars, no eligible row in an old month, not red): "
               f"{', '.join(d['fresh_segments']) or 'none'}."]
        w = d["newer"]
        md += [f"- Newer months, expected: {w['coin_months']:,} coin-months"
               + (f" from {w['from']} moved, labels filled in or changed in {w['labels']:,}, "
                  + ", ".join(f"{g} in {w[g]:,}" for g in GROUPS if g != "labels") if w["coin_months"] else "") + "."]
    if d["not_covered"]:
        md += [f"- Panel columns in no group, not watched: {', '.join(d['not_covered'])}."]
    if ch:
        by = Counter(what(r) if r["kind"] == "changed" else r["kind"] for r in ch)
        md += ["", "## Old months that changed", "",
               "By kind: " + "; ".join(f"{k} {v:,}" for k, v in by.most_common()) + ".", "",
               "| coin | month | what | rows before | rows after | training rows before | after |",
               "|---|---|---|---|---|---|---|"]
        md += [f"| {r['coin']} | {r['month']} | {what(r)} | {r['rows_before']} | {r['rows_after']} | "
               f"{r['train_before']} | {r['train_after']} |" for r in ch[:SHOWN]]
        if n > SHOWN:
            md += ["", f"{SHOWN} of {n:,}, most training rows first; the first {min(n, LISTED):,} are in `latest.json`."]
    items = [{"label": "Old coin-months changed", "value": str(n), "status": "bad" if n else "ok"},
             {"label": "Training rows", "value": str(d.get("train", "unknown"))}]
    report.write(NAME, "\n".join(md) + "\n", {
        **report.feed_header("The xs_daily panel's past", "bad" if err else "ok", head, items, now_us // 1000), **d})


def main(argv: list[str] | None = None) -> int:
    return 1 if "panel" in run()["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
