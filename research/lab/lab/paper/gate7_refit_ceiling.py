"""Gate 7's ceiling (results/gate7_refit_ceiling_prereg.md): how well two faultless replays of the same M4 rule agree
with each other over the paper days, at the books' own run hours.

lab.paper.review_perps.replay with BookHour and lab.paper.gate7_gap's pricing, both unchanged; this file only changes
what goes in: training rows left out of the paper quarter's fold (m4_bagged's way), signals some days older, the
archived fits' scores. The variants run in batches under the heavy lock, so other jobs get a turn in between; each
keeps its result in <reports>/gate7_refit_ceiling/ (a finished one is not run again).

  export PYTHIA_REPORTS=<scratch> OMP_WAIT_POLICY=PASSIVE
  python -m lab.paper.gate7_refit_ceiling --freeze      today's panel, journals and signals copied once, the archived
                                                        fits' scores
  flock <heavy lock> python -m lab.paper.gate7_refit_ceiling --variant plain        the job's replay, alone
  flock <heavy lock> python -m lab.paper.gate7_refit_ceiling --variant fresh1 older1 ...     the others (--list) in a few
                                                        batches; a batch reads the bars and the carry inputs once
  python -m lab.paper.gate7_refit_ceiling --judge       results/gate7_refit_ceiling.json and the generated part of the .md
  python -m lab.paper.gate7_refit_ceiling_check         the second program, which must agree

Reads only (<data> is never written). Gate 7, the ladder, the books, models and jobs stay as they are. Measurement, no
trial.
"""

from __future__ import annotations

import itertools
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .. import report
from ..data import ROOT
from . import gate7_gap as gg
from . import review_perps as rp

NAME = "gate7_refit_ceiling"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = rp.RESULTS
SEED = 20261228
COPIES = 10
OLDER, FAULT = 1, 3                     # days: the books' own delay, the planted fault
LINE = rp.CORR_MIN                      # gate 7's 0.70
MODEL_BOOKS = ("m4_perps", "m4_hl_small", "perps_neutral")
ALL = (*MODEL_BOOKS, "funding_carry")
FIT_OF = {"m4_perps": "m4_perps", "m4_hl_small": "m4_hl_small", "perps_neutral": "m4_perps"}  # whose fit a book trades
# name: (copy, days older, the archived fits' scores). "plain" is the job's own replay without any of this file's hooks.
VARIANTS: dict[str, tuple[int, int, bool]] = {
    "plain": (0, 0, False), **{f"fresh{p}": (p, 0, False) for p in range(COPIES + 1)},
    **{f"older{p}": (p, OLDER, False) for p in range(COPIES + 1)}, "fault": (0, FAULT, False),
    "stored": (0, 0, True), "stored_older": (0, OLDER, True)}


def folder() -> Path:
    d = report.REPORTS / NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- what a variant changes

def older_rows(M: np.ndarray, k: int) -> np.ndarray:
    """A (days, coins) matrix with every row k days later; the first k are empty."""
    if not k:
        return M
    out = np.full(M.shape, np.nan)
    out[k:] = M[:-k]
    return out


def dropped_scores(P, first_us: int, log, p: int, note: dict):
    """review_perps.quarter_scores with copy p's missing training rows: their labels are emptied after the ranks are
    made, so every other row stays as it is."""
    import polars as pl

    from ..experiments import m4_bagged as mb
    from ..experiments import xs_daily as xs
    ranked = xs.ranked

    def fewer(x):
        E = ranked(x)
        with rp.constants(mb, SEED=SEED):
            out = mb.drop_rows(np.asarray(E["y7n"].to_numpy(), dtype=float), p)
        note.update(labelled=int(E["y7n"].is_finite().sum()), dropped=int(out.sum()))
        return E.with_columns(y7n=pl.when(pl.Series(out)).then(None).otherwise(pl.col("y7n")))
    t = time.time()
    with rp.constants(xs, ranked=fewer):
        S = QUARTER(P, first_us, log)
    note["fit_seconds"] = round(time.time() - t, 1)
    return S


QUARTER = rp.quarter_scores


class Variant(rp.BookHour):
    """BookHour deciding on signals `older` days old, and with an archived fit's scores on the runs that used it
    ({book: {run day: {coin: score}}})."""

    def __init__(self, log=print, older: int = 0, stored: dict | None = None):
        super().__init__(log)
        self.older, self.stored = older, stored or {}

    def view(self, book: str, X: dict) -> dict:
        S, L = older_rows(X["score"], self.older), older_rows(X["liq"], self.older)
        runs = self.stored.get(book) or {}
        if runs:
            S = S.copy()
            row = {int(d) // rp.DAY_US: t for t, d in enumerate(X["days"])}
            for run, scores in runs.items():
                t = row.get(rp.dnum(run) - 1)
                if t is not None and scores:
                    S[t] = [scores.get(s, np.nan) for s in X["syms"]]
        return {**X, "score": S, "liq": L}

    def m4(self, book, X, t0, t1, listed):
        super().m4(book, self.view(book, X), t0, t1, listed)

    def m4_leg(self, X, t0, t1, listed):
        super().m4_leg(self.view("perps_neutral", X), t0, t1, listed)

    def carry(self, book, F, rows):
        super().carry(book, {**F, "s_F7": older_rows(F["s_F7"], self.older),
                             "perp_adv28": older_rows(F["perp_adv28"], self.older)}, rows)

    def neutral(self, first_decision, last_us):
        k, targets = self.older, rp.lowvol_weights

        def later(P, first, last, log=print):
            Pw, W, t0 = targets(P, rp.dstr(rp.dnum(first) - k), last, log)
            if int(Pw.days[t0 + k]) // rp.DAY_US != rp.dnum(first):
                raise ValueError(f"the sweep panel has no row of {first} {k} days after its own")
            if k:       # a weekly target of a day without perp rows is empty: carried on it would sell the leg, the book keeps
                W = np.where(Pw.perp_ok.any(1)[:, None], W, np.nan)
            return Pw, older_rows(W, k), t0 + k
        with rp.constants(rp, lowvol_weights=later):
            super().neutral(first_decision, last_us)


# ---------------------------------------------------------------- the runs

def freeze(log=print) -> int:
    """A data root of its own: today's panel, the journals, signals and run logs copied, the bars linked."""
    root = folder() / "root"
    if root.exists():
        log(f"{root} is there already, nothing copied")
        return 0
    tmp = folder() / "root.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "lab-cache").mkdir(parents=True)
    shutil.copy2(ROOT / "lab-cache" / "xs_daily_panel.parquet", tmp / "lab-cache")
    shutil.copytree(ROOT / "_ops" / "runs", tmp / "_ops" / "runs")
    for b in ALL:
        shutil.copytree(ROOT / "paper" / b, tmp / "paper" / b)
        if (ROOT / "signals" / b).exists():
            shutil.copytree(ROOT / "signals" / b, tmp / "signals" / b)
    shutil.copytree(ROOT / "models" / "m4", tmp / "models" / "m4")
    (tmp / "hist").symlink_to(ROOT / "hist")
    stored = stored_scores(tmp, log)
    (folder() / "stored_scores.json").write_text(json.dumps(stored), encoding="utf-8")
    tmp.rename(root)
    log(f"frozen to {root}")
    return 0


def stored_runs(root: Path) -> dict[str, dict[str, str]]:
    """{book: {run day: the archived fit's decision day}} for every run whose journal names a fit in models/m4."""
    out = {}
    for b in ("m4_perps", "m4_hl_small"):
        have = {f.name[len(f"{b}_reg7n_"):-len(".json.gz")] for f in (root / "models" / "m4").glob(f"{b}_reg7n_*.json.gz")}
        out[b] = {r["date"]: r["model_trained"] for r in rp.journal(b, root) if r.get("model_trained") in have}
    return out


def stored_scores(root: Path, log=print) -> dict:
    """{book: {run day: {"fit": day, days older: {coin: score}}}}: the archived fits on the panel's features of the
    replay's decision day (the run's less one) and of the day before it."""
    import polars as pl

    from ..experiments import xs_daily as xs
    from .m4_ls import read_archived
    runs = stored_runs(root)
    days = {rp.dnum(d) - 1 - k for r in runs.values() for d in r for k in (0, OLDER)}
    P = pl.read_parquet(root / "lab-cache" / "xs_daily_panel.parquet")
    P = P.filter((pl.col("day") <= rp.last_days(P)["panel"]) & pl.col("day").is_in([d * rp.DAY_US for d in days]))
    E = xs.ranked(P)
    out: dict = {}
    for b, r in runs.items():
        out[b] = {}
        for run, fit in r.items():
            model, meta = read_archived(root / "models" / "m4" / f"{b}_reg7n_{fit}.json.gz")
            if meta["features"] != xs.FEATURES:
                raise ValueError(f"{b}'s fit of {fit} has other features than today's panel")
            x = {}
            for k in (0, OLDER):
                e = E.filter(pl.col("day") == (rp.dnum(run) - 1 - k) * rp.DAY_US)
                if e.height:
                    x[str(k)] = dict(zip(e["symbol"].to_list(),
                                         model.predict(e.select(xs.FEATURES).to_numpy().astype(np.float32)).tolist()))
            out[b][run] = {"fit": fit, **x}
        log(f"{b}: {len(out[b])} runs with an archived fit")
    return out


def sides(W: dict[int, dict[str, float]]) -> dict[str, dict[str, int]]:
    """{return day: {coin: its side}} of a leg's kept weights."""
    return {rp.dstr(d): {c: int(np.sign(x)) for c, x in w.items() if abs(x) > gg.EPS} for d, w in W.items()}


def variant(name: str, log=print) -> int:
    f = folder() / f"{name}.json"
    if f.exists():
        log(f"{name} is there already")
        return 0
    copy, older, stored = VARIANTS[name]
    root, cache = folder() / "root", folder() / f"copy{copy}"
    check = folder() / "check.json"
    note: dict = {}
    hour = rp.BookHour(log)
    if name != "plain":
        s = json.loads((folder() / "stored_scores.json").read_text(encoding="utf-8")) if stored else {}
        hour = Variant(log, older, {b: {d: x.get(str(older), {}) for d, x in s.get(FIT_OF[b], {}).items()}
                                    for b in MODEL_BOOKS} if stored else None)
        if copy == 0:                                       # plain's scores: copy 0 must come from its own fit
            cache = folder() / "copy0_own"

    def scores(P, first_us, log=print):
        return QUARTER(P, first_us, log) if name == "plain" else dropped_scores(P, first_us, log, copy, note)

    def once(log=print):
        if not check.exists():
            check.write_text(json.dumps(CHECK(log)), encoding="utf-8")
        return json.loads(check.read_text(encoding="utf-8"))
    t = time.time()
    with rp.constants(rp, quarter_scores=scores, check=once), rp.constants(report, REPORTS=cache):
        o = rp.replay(log, root, hour, picks=False)
    h = o["book_hour"]
    if o["errors"] or h["errors"]:
        raise RuntimeError(f"{name}: {o['errors']} {h['errors']}")
    first = {b: rp.dnum(o["books"][b]["first_decision"]) + 1 for b in ALL}
    names = {"m4_perps": hour.kept["m4"]["m4_perps"], "m4_hl_small": hour.kept["m4"]["m4_hl_small"],
             "perps_neutral": hour.kept["m4_leg"][first["perps_neutral"]],
             "funding_carry": hour.kept["carry"][first["funding_carry"]]}
    out = {"name": name, "copy": copy, "older": older, "stored": stored, "panel_last": o["panel_last"],
           "last_decision": o["last_decision"], "holes": o["holes"], "fit": note, "seconds": round(time.time() - t),
           "rows": {b: h["books"][b]["rows"] for b in ALL}, "left_out": {b: h["books"][b]["left_out"] for b in ALL},
           "sides": {b: sides(k["W"]) for b, k in names.items()}, "first_line": {b: o["books"][b]["ret"] for b in ALL}}
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(out), encoding="utf-8")
    tmp.replace(f)
    log(f"{name}: done, {note}")
    return 0


CHECK = rp.check


def batch(names: list[str], log=print) -> int:
    """Several variants in one process. What no variant changes is read once: the spreads of the hourly bars, the
    funding, the carry inputs and the sweep panel. "plain" runs without this, and copy 0 must equal it to the digit."""
    if names == ["plain"]:
        return variant("plain", log)
    from ..experiments import m4_step2 as s2
    from ..experiments import m4h
    seen: dict = {}

    def once(f, key):
        def g(*a, **kw):
            k = (f.__name__, key(*a, **kw))
            if k not in seen:
                seen[k] = f(*a, **kw)
            return seen[k]
        return g
    last = lambda M: (M["days"].tobytes(), tuple(M["syms"]))                             # noqa: E731
    with rp.constants(m4h, spread_and_late=once(m4h.spread_and_late, lambda M, cols, *a: (last(M), cols.tobytes())),
                      hl_funding=once(m4h.hl_funding, lambda days, perps, coins, cols: (days.tobytes(), tuple(perps),
                                                                                        cols.tobytes()))), \
            rp.constants(s2, carry_matrices=once(s2.carry_matrices, lambda P: (P.height, P["day"].max()))), \
            rp.constants(rp, sweep_panel=once(rp.sweep_panel, lambda *a: a)):
        for n in names:
            if (r := variant(n, log)):
                return r
    return 0


# ---------------------------------------------------------------- the measures (pure)

def pairs_within(M: np.ndarray) -> np.ndarray:
    """The correlation of every pair of rows of M (replays x journal rows)."""
    C = np.corrcoef(M)
    return np.array([C[i, j] for i, j in itertools.combinations(range(len(M)), 2)])


def pairs_across(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """The correlation of row i of A with row j of B, i not j."""
    return np.array([np.corrcoef(A[i], B[j])[0, 1] for i in range(len(A)) for j in range(len(B)) if i != j])


def spread(x) -> dict:
    x = np.asarray(x, float)
    return {"n": len(x), "p5": float(np.percentile(x, 5)), "median": float(np.median(x)),
            "p95": float(np.percentile(x, 95)), "min": float(x.min()), "max": float(x.max())}


def reading(p5: float, median: float) -> str:
    """The registered sentence; 0.70 is not rounded."""
    if median < LINE:
        return "cannot be met"
    return "reachable" if p5 >= LINE else "weak evidence"


def total(x: np.ndarray) -> float:
    return float(np.prod(1 + np.asarray(x, float)) - 1)


def shared_names(S: list[dict[str, dict[str, int]]], days: list[str]) -> dict:
    """The coins two replays hold on the same side a day, over every pair and day; held: the coins one holds."""
    n = [gg.shared(a.get(d, {}), b.get(d, {})) for a, b in itertools.combinations(S, 2) for d in days]
    held = [len(s.get(d, {})) for s in S for d in days]
    return {"median": float(np.median(n)), "mean": float(np.mean(n)), "p10": float(np.percentile(n, 10)),
            "held": float(np.median(held))}


def closing(paper, own, other) -> dict:
    """How far the paper is from the replay with its own fit and with another input: sums over the rows, in points."""
    p, a, b = (np.asarray(x, float) for x in (paper, own, other))
    ga, gb = float(np.abs(p - a).sum() * 100), float(np.abs(p - b).sum() * 100)
    return {"rows": len(p), "abs_own": ga, "abs": gb, "closes": 1 - gb / ga if ga > 0 else None,
            "signed_own": float((p - a).sum() * 100), "signed": float((p - b).sum() * 100)}


def fault_check(fault: np.ndarray, copies: np.ndarray, clean: np.ndarray, line: float) -> dict:
    """The faulty replay against the copies (the median decides) and against the clean one with the same fit."""
    c = [float(np.corrcoef(fault, x)[0, 1]) for x in copies]
    return {"copies": spread(c), "same_fit": float(np.corrcoef(fault, clean)[0, 1]), "line": line,
            "caught": bool(np.median(c) < line), "caught_at_gate": bool(np.median(c) < LINE),
            "copies_catching": [sum(x < line for x in c), sum(x < LINE for x in c)]}       # added after the result


# ---------------------------------------------------------------- the judgement

def paper_returns(rows: list[dict]) -> dict[tuple[str, str], float]:
    return {(a["date"], b["date"]): rp._f(b, "equity") / rp._f(a, "equity") - 1 for a, b in zip(rows, rows[1:])}


def judge(V: dict[str, dict], root: Path, runs: dict[str, dict[str, str]]) -> dict:
    """V: the finished variants by name. Every book on the journal rows all of its replays price."""
    out: dict = {}
    copies = sorted(v["copy"] for n, v in V.items() if n.startswith("fresh") and v["copy"])
    for b in ALL:
        R = {n: {(x["prev"], x["date"]): x["ret"] for x in v["rows"][b]} for n, v in V.items()}
        keys = sorted(set.intersection(*(set(r) for r in R.values())), key=lambda k: k[1])
        every = {k for r in R.values() for k in r} | {("", x["date"]) for v in V.values() for x in v["left_out"][b]}
        x = {n: np.array([r[k] for k in keys]) for n, r in R.items()}
        paper = paper_returns(rp.journal(b, root))
        p = np.array([paper[k] for k in keys])
        o = {"rows": len(keys), "from": keys[0][0], "to": keys[-1][1],
             "left_out": sorted({k[1] for k in every} - {k[1] for k in keys}),
             "copy0_equals_plain": float(np.abs(x["fresh0"] - x["plain"]).max()),
             "older": float(np.corrcoef(x["fresh0"], x["older0"])[0, 1]),
             "total": {n: total(x[n]) * 100 for n in ("fresh0", "older0", "fault")}, "paper_total": total(p) * 100,
             "paper_corr": {n: gg.corr(p, x[n]) for n in ("fresh0", "older0")},
             "fault_same_fit": float(np.corrcoef(x["fresh0"], x["fault"])[0, 1])}
        if b in MODEL_BOOKS:
            A, B = np.array([x[f"fresh{c}"] for c in copies]), np.array([x[f"older{c}"] for c in copies])
            days = sorted(set.intersection(*(set(V[f"fresh{c}"]["sides"][b]) for c in copies)))
            within, across = pairs_within(A), pairs_across(A, B)
            w = spread(within)
            o.update(refit=w, pairs=[round(float(c), 6) for c in within], reading=reading(w["p5"], w["median"]),
                     both=spread(across), same_fit_older=spread([np.corrcoef(a, c)[0, 1] for a, c in zip(A, B)]),
                     names=shared_names([V[f"fresh{c}"]["sides"][b] for c in copies], days),
                     totals=spread([total(a) * 100 for a in A]), paper_vs_copies=spread([np.corrcoef(p, a)[0, 1] for a in A]),
                     paper_vs_older_copies=spread([np.corrcoef(p, a)[0, 1] for a in B]),
                     fault=fault_check(x["fault"], A, x["fresh0"], spread(across)["p5"]),
                     returns={"dates": [k[1] for k in keys], "copies": np.round(A, 8).tolist()})
            o["both_below_paper"] = float(np.mean(across < o["paper_vs_copies"]["median"]))  # added after the result
            cover = [i for i, k in enumerate(keys) if k[0] in runs[FIT_OF[b]]]
            if cover:
                o["stored"] = {"dates": [keys[i][1] for i in cover],
                               "older_own_fit": closing(p[cover], x["fresh0"][cover], x["older0"][cover]),
                               "fit": closing(p[cover], x["fresh0"][cover], x["stored"][cover]),
                               "fit_older": closing(p[cover], x["fresh0"][cover], x["stored_older"][cover])}
        out[b] = o
    return out


def run_judge(log=print, results: Path | None = None) -> int:
    d = folder()
    V = {n: json.loads((d / f"{n}.json").read_text(encoding="utf-8")) for n in VARIANTS}
    books = judge(V, d / "root", stored_runs(d / "root"))
    worst = max(o["copy0_equals_plain"] for o in books.values())
    if worst > 0:
        raise RuntimeError(f"copy 0 is not the unchanged replay: {worst}, no number is given")
    v = V["fresh1"]
    res = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "seed": SEED,
           "copies": COPIES, "panel_last": v["panel_last"], "last_decision": v["last_decision"], "holes": v["holes"],
           "check": json.loads((d / "check.json").read_text(encoding="utf-8")),
           "fits": {n: V[n]["fit"] for n in VARIANTS if V[n]["fit"]}, "seconds": {n: x["seconds"] for n, x in V.items()},
           "books": books}
    out = results or RESULTS
    (out / f"{NAME}.json").write_text(json.dumps(gg._js(res), indent=1), encoding="utf-8")
    write_results(res, out)
    for b, o in books.items():
        log(f"{b}: {o.get('refit')} {o.get('reading', '')}, one day older {o['older']:.3f}")
    return 0


WORDS = {"reachable": "0.70 is reachable, a fail is the book's", "weak evidence": "a fail is weak evidence",
         "cannot be met": "the line cannot be met by this model"}
HEAD = f"""# Gate 7: the correlation two faultless replays reach

Pre-registered in `{PREREG}` (committed first). Code: `lab.paper.{NAME}`."""
MARKER = f"<!-- generated below by lab.paper.{NAME}; edit above this line only -->"


def markdown(res: dict) -> str:
    B = res["books"]

    def three(s: dict, f: str = "{:.2f}") -> str:
        return " / ".join(f.format(s[k]) for k in ("p5", "median", "p95"))
    fit = [x for x in res["fits"].values() if x.get("fit_seconds")]
    L = [f"Generated {res['generated']}. Panel to {res['panel_last']}, last decision day {res['last_decision']}; decision "
         f"days without perp rows: {', '.join(res['holes']) or 'none'}. {res['copies']} copies, seed {res['seed']}, "
         f"{max(x['dropped'] for x in fit):,} of {fit[0]['labelled']:,} labelled rows missing in each. Slowest fit with its "
         f"features {max(x['fit_seconds'] for x in fit):.0f} s. Copy 0 equals the unchanged replay to the digit.", "",
         "## 1. Refit alone, at the book's hour", "",
         "| book | rows | pairs | 5 % / median / 95 % | lowest | reading | shared names, median (mean) of held |",
         "|---|---|---|---|---|---|---|"]
    for b in MODEL_BOOKS:
        o = B[b]
        L.append(f"| {b} | {o['rows']} ({o['from']} to {o['to']}) | {o['refit']['n']} | {three(o['refit'])} | "
                 f"{o['refit']['min']:.2f} | {WORDS[o['reading']]} | {o['names']['median']:.0f} ({o['names']['mean']:.1f}) of "
                 f"{o['names']['held']:.0f} |")
    L += ["", "| book | total return of the copies: lowest / median / highest | paper, same rows | paper against each copy: lowest / "
          "median / highest |", "|---|---|---|---|"]
    for b in MODEL_BOOKS:
        o, t, c = B[b], B[b]["totals"], B[b]["paper_vs_copies"]
        L.append(f"| {b} | {t['min']:+.1f} % / {t['median']:+.1f} % / {t['max']:+.1f} % | {o['paper_total']:+.1f} % | "
                 f"{c['min']:.2f} / {c['median']:.2f} / {c['max']:.2f} |")
    L += ["", "## 2. One day older", "",
          "| book | rows | copy 0 against itself one day older | the ten copies, each against itself one day older | refit and one "
          "day older, 90 pairs: 5 % / median / 95 % |", "|---|---|---|---|---|"]
    for b in ALL:
        o = B[b]
        L.append(f"| {b} | {o['rows']} | {o['older']:.2f} | "
                 + (f"{three(o['same_fit_older'])} | {three(o['both'])} |" if b in MODEL_BOOKS else "no model | no model |"))
    L += ["", "## 3. The archived fits", "",
          "| book | rows | paper less replay, sum of sizes: own fit | archived fit | closes | archived fit, one day older | "
          "closes | own fit, one day older | signed: own, archived, archived and older |", "|---|---|---|---|---|---|---|---|---|"]
    for b in MODEL_BOOKS:
        s = B[b].get("stored")
        if s:
            a, c, z = s["fit"], s["fit_older"], s["older_own_fit"]
            L.append(f"| {b} | {a['rows']} ({s['dates'][0]} to {s['dates'][-1]}) | {a['abs_own']:.2f} | {a['abs']:.2f} | "
                     f"{a['closes']:+.0%} | {c['abs']:.2f} | {c['closes']:+.0%} | {z['abs']:.2f} | {a['signed_own']:+.2f}, "
                     f"{a['signed']:+.2f}, {c['signed']:+.2f} |")
    L += ["", "Points of equity. Too few rows for a correlation (11 needed).", "",
          f"## 4. The planted fault, signals {FAULT} days old", "",
          "| book | against the ten copies: 5 % / median / 95 % | against copy 0, same fit | candidate line | caught by it (copies "
          "that do) | caught at 0.70 (copies that do) |", "|---|---|---|---|---|---|"]
    for b in ALL:
        o = B[b]
        f = o.get("fault")
        L.append(f"| {b} | {three(f['copies'])} | {f['same_fit']:.2f} | {f['line']:.2f} | {'yes' if f['caught'] else 'no'} "
                 f"({f['copies_catching'][0]} of {f['copies']['n']}) | {'yes' if f['caught_at_gate'] else 'no'} "
                 f"({f['copies_catching'][1]} of {f['copies']['n']}) |" if f else
                 f"| {b} | no model | {o['fault_same_fit']:.2f} | none | | {'yes' if o['fault_same_fit'] < LINE else 'no'} |")
    left = {b: B[b]["left_out"] for b in ALL if B[b]["left_out"]}
    L += ["", "Rows left out for all replays: " + ("; ".join(f"{b} {', '.join(d)}" for b, d in left.items()) or "none") + "."]
    return "\n".join(L)


def write_results(res: dict, results: Path) -> Path:
    path, above = results / f"{NAME}.md", HEAD
    if path.exists() and MARKER in (text := path.read_text(encoding="utf-8")):
        above = text.split(MARKER)[0]
    path.write_text(above.rstrip() + "\n\n" + MARKER + "\n\n" + markdown(res).rstrip() + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    if "--list" in argv:
        print("\n".join(VARIANTS))
        return 0
    if "--freeze" in argv:
        return freeze(log)
    if "--variant" in argv:
        return batch(argv[argv.index("--variant") + 1:], log)
    if "--judge" in argv:
        return run_judge(log)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
