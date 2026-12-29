"""T3: the readiness ladder on fake reports, one candidate stopped at each step for the condition named; open
conditions that do not block on step 1 and fail closed from step 2 (the audit of 2026-10-29: no leak record, no PBO,
no T8 report, a stale DSR; shadow days by date); the briefing's card and Lab Live's step; the recorded data of 2026-10-27 and (when
mounted) the lab's own, where nothing stands above step 3. The moved-out-capital case of the readiness drawdown is in
tests/test_readiness.py (test_capital_moved_out_is_not_a_drawdown).

Run from research/lab:  python -m pytest tests/test_ladder.py
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from lab import metrics
from lab.ops import briefing, ladder, lablive, notify
from test_i18n import no_english

NOW = int(datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc).timestamp() * 1000)
SPEC_ID = "abcdef123456"
RECORDED = Path(__file__).parent / "fixtures" / "briefing_2026-10-27"


def ts(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def write(root: Path, rel: str, d) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")


def jsonl(root: Path, rel: str, rows: list[dict]) -> None:
    write(root, rel, "".join(json.dumps(r) + "\n" for r in rows))


def journal(root: Path, rel: str, days: int, head: str = "date,equity", last: int = NOW) -> None:
    """One row a day, the last on the day of `last`: NOW for a book that runs (lab.ops.stopped)."""
    first = last / 1000 - (days - 1) * 86_400
    write(root, rel, head + "\n" + "".join(f"{_day(first + i * 86_400)},1.0\n" for i in range(days)))


def _day(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")


@pytest.fixture()
def env(tmp_path, monkeypatch):
    data, results = tmp_path / "data", tmp_path / "results"
    data.mkdir()
    results.mkdir()
    monkeypatch.setenv("PYTHIA_DATA", str(data))
    monkeypatch.delenv("PYTHIA_REPORTS", raising=False)
    monkeypatch.delenv("PYTHIA_TRIALS_REGISTRY", raising=False)
    jsonl(data, "trials/registry.jsonl", [{"id": "factory:block", "family": "factory", "source": "test", "n": 500,
                                           "sharpe": None, "var": 1e-4}])
    for f in ("smallaccount_s1_prereg.md", "smallaccount_s1.md", "factory_lockbox_r6.md"):
        (results / f).write_text("# x\n", encoding="utf-8")
    return data, results


# Commits: S1's pre-registration before its results; R6 on 2026-10-27.
COMMITS = {"smallaccount_s1_prereg.md": (ts("2026-10-23"), "a1"), "smallaccount_s1.md": (ts("2026-10-24"), "b2"),
           "factory_lockbox_r6.md": (ts("2026-10-27"), "c3")}


def added(commits=None):
    commits = COMMITS if commits is None else commits
    return lambda p: commits.get(p.name)


def run(env, commits=None) -> dict:
    data, results = env
    return {r["id"]: r for r in ladder.build(data, NOW, results=results, added=added(commits))["rows"]}


# ---------------------------------------------------------------- a paper book (S1) up to step 3

def s1_book(data: Path, upto: int, **kw) -> None:
    write(data, "reports/smallaccount/latest.json",
          {"books": {"small50_tsmom1": {"variant": "S1 small account · 50 EUR · 28d momentum", "started": "2026-10-24",
                                        "equity_eur": 49.0}}})
    if upto >= 2:
        late = {"cagr": kw.get("late", 0.12), "dsr": kw.get("dsr", 0.97), "dsr_small": kw.get("dsr_small", 0.96)}
        write(data, "reports/smallaccount_r10/latest.json",
              {"rows": [{"study": "S1", "name": "tsmom1", "crypto": True, "late@40": late, "late@100": late}]})
        write(data, "reports/leak/latest.json",
              {"results": [{"kind": "book", "name": "smallaccount small50_tsmom1", "ok": kw.get("leak_ok", True),
                            "why": "pass"}]})
    if upto >= 3:
        journal(data, "paper/small50_tsmom1/journal.csv", kw.get("days", 30))


def test_no_preregistration_is_step_0(env):
    data, _ = env
    write(data, "reports/forward/latest.json", {"books": [{"kind": "book", "name": "tsmom", "since": "2026-10-06",
                                                          "days": 22}]})
    r = run(env)["book:tsmom"]
    assert r["step"] == 0 and r["missing"] == ["prereg"]
    assert "no pre-registration" in r["next"]


def test_a_preregistration_in_the_same_commit_as_its_results_is_not_one(env):
    s1_book(env[0], 1)
    r = run(env, {**COMMITS, "smallaccount_s1_prereg.md": (ts("2026-10-24"), "b2")})["book:small50_tsmom1"]
    assert r["step"] == 0 and r["missing"] == ["prereg_date"] and "same commit" in r["next"]
    r = run(env, {**COMMITS, "smallaccount_s1_prereg.md": (ts("2026-10-25"), "z9")})["book:small50_tsmom1"]
    assert r["step"] == 0 and r["missing"] == ["prereg_date"]


def test_without_git_the_title_date_or_open(env):
    data, results = env
    s1_book(data, 1)
    r = run(env, {})["book:small50_tsmom1"]
    assert r["step"] == 1 and "prereg_date" in r["open"]          # no date anywhere: open, not blocking
    (results / "smallaccount_s1_prereg.md").write_text("# S1 (pre-registration, 2026-10-30)\n", encoding="utf-8")
    r = run(env, {})["book:small50_tsmom1"]                       # after the book's first day 2026-10-24
    assert r["step"] == 0 and r["missing"] == ["prereg_date"]


def test_pre_registered_but_untested_is_step_1(env):
    s1_book(env[0], 1)
    r = run(env)["book:small50_tsmom1"]
    assert r["step"] == 1 and set(r["missing"]) == {"leak", "late", "era", "dsr_all", "dsr_family", "pbo"}
    assert r["open"] == []                                         # no T1 report, no T2 for a book: they fail
    steps = {x["id"]: x for x in r["steps"]["2"]}
    assert "no T1 report" in steps["leak"]["value"] and "not measured" in steps["pbo"]["value"]


@pytest.mark.parametrize("kw, miss", [({"dsr": 0.5}, "dsr_all"), ({"dsr_small": 0.94}, "dsr_family"),
                                      ({"late": -0.01}, "late"), ({"leak_ok": False}, "leak")])
def test_each_tested_condition_holds_a_book_at_step_1(env, kw, miss):
    s1_book(env[0], 3, **kw)
    r = run(env)["book:small50_tsmom1"]
    assert r["step"] == 1 and set(r["missing"]) == {miss, "pbo"}


def test_a_book_without_a_pbo_stays_at_step_1(env):
    s1_book(env[0], 3)                                             # leak passed, R10 passes, 30 days logged
    r = run(env)["book:small50_tsmom1"]
    assert r["step"] == 1 and r["missing"] == ["pbo"] and "not measured" in r["next"]


def test_a_book_not_in_t1s_list_fails_the_leak_check(env):
    data, _ = env
    s1_book(data, 3)
    write(data, "reports/leak/latest.json", {"results": [{"kind": "book", "name": "tsmom", "ok": True}]})
    r = run(env)["book:small50_tsmom1"]
    assert r["step"] == 1 and set(r["missing"]) == {"leak", "pbo"} and "not in T1's book list" in r["next"]


def test_shadow_days_are_unique_dates(tmp_path):
    p = tmp_path / "journal.csv"
    p.write_text("date,equity\n" + "".join(f"2026-10-{1 + i // 2:02d},1.0\n" for i in range(30)), encoding="utf-8")
    assert ladder._days_in(p) == 15                                # a rerun's second row of a day is not a day
    p.write_text("day,equity\n2026-10-01,1\n2026-10-01T09:00,1\n2026-10-02,1\n\n", encoding="utf-8")
    assert ladder._days_in(p) == 2                                 # no date column: the first; its first 10 chars
    assert ladder._days_in(tmp_path / "none.csv") == 0


def test_r10s_results_table_when_its_report_is_missing(env):
    data, results = env
    s1_book(data, 1)
    shutil.copy(Path(__file__).parents[1] / "results" / "smallaccount_r10.md", results / "smallaccount_r10.md")
    rows = ladder.r10_rows(data, results)
    assert rows["S1 tsmom1"]["late_cagr"] == pytest.approx(14.3) and rows["S1 tsmom1"]["dsr_family"] == 0.028
    assert rows["S2 spy_trend"]["crypto"] is False and rows["F2 f2 07493e8a8adb"]["dsr_all"] == 0.0
    r = run(env)["book:small50_tsmom1"]
    assert r["step"] == 1 and set(r["missing"]) == {"leak", "dsr_all", "dsr_family", "pbo"}


def test_s1s_era_line_names_kraken_s_fee_and_the_rerun_replaces_r10s_s1_rows(env):
    from lab.exec import kraken_fee as kf
    data, results = env
    s1_book(data, 2)
    late = {"cagr": -0.05, "dsr": 0.01, "dsr_small": 0.02}
    write(data, "reports/kraken_fee_s1/latest.json",
          {"rows": [{"study": "S1", "name": "tsmom1", "crypto": True, "late@40": late, "late@100": late},
                    {"study": "S2", "name": "spy_trend", "late@40": late, "late@100": late}]})
    rows = ladder.r10_rows(data, results)
    assert rows["S1 tsmom1"]["late_cagr"] == pytest.approx(-5.0) and "S2 spy_trend" not in rows
    assert rows["S1 tsmom1"]["path"] == "reports/kraken_fee_s1/latest.json"
    era = {x["id"]: x for x in run(env)["book:small50_tsmom1"]["steps"]["2"]}["era"]
    assert era["ok"] and f"Kraken {kf.kraken_fee() * 100:.2f} % taker" in era["value"] and kf.URL in era["value"]


# ---------------------------------------------------------------- a weekly factory genome up to step 6

def today() -> tuple[int, int]:
    """Today's N of all and of the factory family in the test's registry (the seed and 500 factory trials)."""
    p = metrics.trial_pool()
    return p["n_trials"], p["families"]["factory"]["n_trials"]


def holdout(**kw) -> dict:
    n_all, n_fam = today()
    return {"run": "2026-11-01", "date": "2026-10-31", "key": SPEC_ID, "name": "low vol", "behaviour": "beh1",
            "decision": "shadow", "deflated_p": 0.97, "dsr_family": 0.96, "oos_late_sharpe": 0.5,
            "pool_trials": n_all, "family_trials": n_fam,
            "gates": {"stress": {"passed": True, "why": "0.6 at 70 bps"}}, **kw}


def genome(data: Path, upto: int, look: dict | None = None, record: dict | None = None, leak: bool = True,
           t8: bool = True, **kw) -> None:
    pbo = kw.pop("pbo", 0.1)
    jsonl(data, "factory/holdout.jsonl", [holdout(**kw)])
    if pbo is not None:
        write(data, "factory/runs/2026-11-01.json", {"night": {"family": {"pbo": pbo}}})
    jsonl(data, "factory/leak_passed.jsonl", [{"run": "2026-11-01", "date": "2026-10-31", "key": SPEC_ID, "ok": True,
                                               "reason": "no leak (12 runs at 3 cuts)"}] if leak else [])
    if upto >= 3:
        write(data, f"factory/shadow/{SPEC_ID}.json", {"key": SPEC_ID, "name": "low vol", "status": "active",
                                                   "entered_run": "2026-11-01", "entry_day": "2026-10-31"})
        journal(data, f"factory/shadow/{SPEC_ID}.csv", 30)
        if t8:
            write(data, "reports/shadow/latest.json", {"rows": [{"id": f"weekly:{SPEC_ID}", "ok": True,
                                                                 "why": "logged before the outcome"}]})
    if upto >= 4:
        jsonl(data, "factory/lockbox.jsonl", [{"look": 1, "factory": "factory", "date": "2026-11-01", "key": SPEC_ID,
                                               "behaviour": "beh1", "dsr": 0.6, "looks": 1, "benchmark": "btc_eth",
                                               **(look or {})}])
    if upto >= 5:
        swaps = [{"ok": True, "cost_bps": 3.0, "model_bps": 2.0} for _ in range(12)]
        write(data, "reports/execution/latest.json",
              {"books": {f"weekly:{SPEC_ID}": {"start": "2026-08-01", "cap_eur": 50, "topups": [], "swaps": swaps,
                                           "reconcile_mismatches": 0, "drift_pct": 0.4, **(record or {})}}})


def test_a_genome_climbs_to_step_5_and_only_the_owner_goes_further(env):
    genome(env[0], 5)
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["kind"] == "shadow" and r["step"] == 5 and r["step_name"] == "execution", r["next"]
    assert r["missing"] == ["owner"] and "only the owner" in r["next"]
    assert r["open"] == []


@pytest.mark.parametrize("upto, step, miss", [(2, 2, ["days", "before"]), (3, 3, ["look"]), (4, 4, ["record"])])
def test_a_genome_stops_where_its_evidence_ends(env, upto, step, miss):
    genome(env[0], upto)
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == step and r["missing"] == miss, r


def test_without_a_t8_report_a_shadow_stays_at_step_2(env):
    genome(env[0], 5, t8=False)
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 2 and r["missing"] == ["before"] and "no T8 report" in r["next"]


def test_shadow_days_by_date_not_by_row(env):
    data, _ = env
    genome(data, 5)
    write(data, f"factory/shadow/{SPEC_ID}.csv", "date,net_ret\n" + "".join(f"2026-10-{1 + i // 2:02d},0.0\n"
                                                                             for i in range(40)))
    r = run(env)[f"weekly:{SPEC_ID}"]                              # 40 rows, 20 dates
    assert r["step"] == 2 and r["missing"] == ["days"] and "20 of 30" in r["next"]


@pytest.mark.parametrize("kw, miss", [({"deflated_p": 0.9}, "dsr_all"), ({"dsr_family": None}, "dsr_family"),
                                      ({"pbo": 0.25}, "pbo"), ({"pbo": None}, "pbo"), ({"leak": False}, "leak"),
                                      ({"oos_late_sharpe": -0.1}, "late"),
                                      ({"gates": {"stress": {"passed": False, "why": "-0.2 at 70 bps"}}}, "era")])
def test_each_tested_condition_holds_a_genome_at_step_1(env, kw, miss):
    genome(env[0], 5, **kw)
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 1 and r["missing"] == [miss], r


def test_the_leak_harness_rejects_and_a_genome_without_a_clean_record_fails(env):
    data, _ = env
    genome(data, 5)
    jsonl(data, "factory/leaks.jsonl", [{"key": SPEC_ID, "reason": "moved at t"}])
    assert run(env)[f"weekly:{SPEC_ID}"]["missing"] == ["leak"]
    (data / "factory" / "leaks.jsonl").unlink()
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 5 and next(x for x in r["steps"]["2"] if x["id"] == "leak")["value"].startswith("no leak")
    genome(data, 5, leak=False)                                    # held back after T1 but no record: not by date
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 1 and r["missing"] == ["leak"] and "no clean leak record" in r["next"]
    genome(data, 5, leak=False, date="2026-10-20", run="2026-10-21")
    jsonl(data, "factory/runs/2026-10-21.json", [])                # an old run without T2's PBO
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 0 and r["missing"] == ["prereg_date"]       # R6 came after its first number
    r = run(env, {**COMMITS, "factory_lockbox_r6.md": (ts("2026-10-01"), "c3")})[f"weekly:{SPEC_ID}"]
    assert r["step"] == 1 and r["missing"] == ["leak", "pbo"] and r["open"] == []
    assert "held back before T1" in r["next"]


# ---------------------------------------------------------------- the DSR as of today's registry

def test_a_stale_dsr_without_its_series_is_refused(env):
    data, _ = env
    n_all, n_fam = today()
    genome(data, 5, deflated_p=0.99, pool_trials=677, dsr_family=0.99, family_trials=n_fam)
    r = run(env)[f"weekly:{SPEC_ID}"]                              # the weekly row of 2026-10-14: 677 trials
    assert r["step"] == 1 and r["missing"] == ["dsr_all"] and f"677 trials, today {n_all:,}" in r["next"]
    assert "stale" in r["next"]
    genome(data, 5, pool_trials=int(n_all * 0.95))                 # within DSR_STALE of today's: as written
    assert run(env)[f"weekly:{SPEC_ID}"]["step"] == 5
    genome(data, 5, pool_trials=None)
    assert run(env)[f"weekly:{SPEC_ID}"]["missing"] == ["dsr_all"]


def test_the_dsr_is_recomputed_from_the_stored_series(env):
    data, _ = env
    n_all, n_fam = today()
    rng = np.random.default_rng(1)
    strong = list(rng.normal(0.02, 0.01, 900))                     # daily Sharpe 2: passes any N
    noise = list(rng.normal(0.0, 0.01, 900))
    genome(data, 5, deflated_p=0.1, dsr_family=0.1, pool_trials=10, family_trials=1, oos_excess_returns=strong)
    r = run(env)[f"weekly:{SPEC_ID}"]                              # the row's own numbers are ignored
    assert r["step"] == 5
    v = {x["id"]: x["value"] for x in r["steps"]["2"]}
    assert f"recomputed over today's {n_all:,} trials" in v["dsr_all"] and f"{n_fam:,} factory" in v["dsr_family"]
    genome(data, 5, deflated_p=0.99, dsr_family=0.99, oos_excess_returns=noise + [None])
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 1 and r["missing"] == ["dsr_all", "dsr_family"]
    pool = metrics.trial_pool()
    want = metrics.dsr(np.array(noise), {"n_trials": pool["n_trials"], "var": pool["var"]})
    assert v["dsr_all"] != r["steps"]["2"][3]["value"] and f"{want:.3f} recomputed" in r["next"]


def test_without_the_registry_no_dsr_passes(env, monkeypatch):
    genome(env[0], 5)
    monkeypatch.setattr(ladder, "today_pool", lambda: None)
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 1 and r["missing"] == ["dsr_all", "dsr_family"] and "not readable" in r["next"]


def test_a_lockbox_look_against_the_wrong_benchmark_or_below_the_bar_fails(env):
    data, _ = env
    genome(data, 5, look={"benchmark": None})                      # the weekly factory's look is against BTC alone
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 3 and r["missing"] == ["bench"] and "needs BTC and ETH held" in r["next"]
    genome(data, 5, look={"dsr": 0.4})
    assert run(env)[f"weekly:{SPEC_ID}"]["missing"] == ["look_pass"]
    genome(data, 5, look={"key": "other", "behaviour": "beh1"})   # the same behaviour under another key counts
    assert run(env)[f"weekly:{SPEC_ID}"]["step"] == 5


@pytest.mark.parametrize("record, miss", [
    ({"cap_eur": 60}, "cap"), ({"topups": ["2026-09-15"]}, "topup"), ({"reconcile_mismatches": 1}, "reconcile"),
    ({"swaps": [{"ok": True, "cost_bps": 2, "model_bps": 2}] * 10 + [{"ok": False}, {"ok": False}]
      + [{"ok": True, "cost_bps": 2, "model_bps": 2}]}, "failed"),
    ({"swaps": [{"ok": True, "cost_bps": 5, "model_bps": 2}] * 10}, "costs"),
    ({"swaps": [{"ok": True, "cost_bps": 2, "model_bps": 2}] * 9}, "costs"),
    ({"drift_pct": -1.5}, "drift"), ({"start": "2026-09-01"}, "exec_days")])
def test_each_execution_rule_holds_it_at_step_4(env, record, miss):
    genome(env[0], 5, record=record)
    r = run(env)[f"weekly:{SPEC_ID}"]
    assert r["step"] == 4 and r["missing"] == [miss], r


def test_a_top_up_after_90_days_is_allowed(env):
    genome(env[0], 5, record={"topups": ["2026-11-05"]})
    assert run(env)[f"weekly:{SPEC_ID}"]["step"] == 5


def test_the_climb_stops_at_the_first_fail_and_open_blocks_from_step_2():
    c = ladder.cond
    steps = {1: [c("prereg", True), c("prereg_date", None)], 2: [c("late", True)], 3: [c("days", False, "3 of 30")],
             4: [c("look", True)]}
    step, missing, opened = ladder.climb(steps)
    assert step == 2 and [x["id"] for x in missing] == ["days"] and [x["id"] for x in opened] == ["prereg_date"]
    steps[2].append(c("leak", None))                               # open on step 2: fails closed
    step, missing, opened = ladder.climb(steps)
    assert step == 1 and [x["id"] for x in missing] == ["leak"] and [x["id"] for x in opened] == ["prereg_date"]


# ---------------------------------------------------------------- EQ1's ETF books

def eq1_book(data: Path, results: Path, book: str = "dual_mom", **kw) -> None:
    """An EQ1 paper book, its pre-registration, its study row at Trade Republic and (optionally) T1's leak record."""
    for f in ("etf_books_eq1_prereg.md", "etf_books_eq1.md"):
        (results / f).write_text("# x\n", encoding="utf-8")
    write(data, "reports/etf_books/latest.json", {"books": {f"eq1_{book}_plus50": {
        "variant": "EXPERIMENT, paper only · EQ1 ETF book · 50 EUR and 50 EUR a month · x", "started": "2026-10-29",
        "book": book, "topup": "plus50", "equity_eur": 101.0, "paid_eur": 100.0}}})
    n_all = metrics.trial_pool()["n_trials"]
    val = {"cagr": kw.get("cagr", 0.21), "max_dd": 0.18, "under_water_months": 7.0, "vs_bench_cagr": 0.02,
           "months_beat": 0.55}
    (results / "etf_books_eq1.json").write_text(json.dumps({
        "judged": "tr", "pbo": kw.get("pbo", 0.1), "pool_all": {"n_trials": kw.get("n", n_all)},
        "pool_small": {"n_trials": metrics.trial_pool("small")["n_trials"]},
        "rows": [{"book": book, "variant": "plus50", "broker": br, "dsr_all": kw.get("dsr", 0.97),
                  "dsr_small": 0.98, "val": {**val, "cagr": val["cagr"] - (br != "tr")}} for br in ("tr", "ibkr")]}))
    if kw.get("leak", True):
        write(data, "reports/leak/latest.json", {"results": [{"kind": "book", "name": f"etf_books {book}", "ok": True}]})


EQ1_COMMITS = {**COMMITS, "etf_books_eq1_prereg.md": (ts("2026-10-29"), "e1"), "etf_books_eq1.md": (ts("2026-10-29") + 60, "e2")}


def test_an_eq1_book_climbs_on_its_study_row_at_trade_republic(env):
    data, results = env
    eq1_book(data, results)
    r = run(env, EQ1_COMMITS)["book:eq1_dual_mom_plus50"]
    assert r["study"] == "EQ1" and r["step"] == 2 and set(r["missing"]) == {"days", "before"}
    assert r["benchmark"] == "a UCITS S&P 500 fund in EUR"
    st = {x["id"]: x for x in r["steps"]["2"]}
    assert "21.0 %" in st["late"]["value"] and "tr" in st["late"]["value"] and "0.10" in st["pbo"]["value"]
    assert r["eq1"]["cagr"] == 0.21 and r["eq1"]["under_water_months"] == 7.0 and r["eq1"]["equity_eur"] == 101.0


@pytest.mark.parametrize("kw, miss", [({"dsr": 0.5}, {"dsr_all"}), ({"cagr": -0.01}, {"late"}),
                                      ({"pbo": 0.3}, {"pbo"}), ({"leak": False}, {"leak"}),
                                      ({"n": 100}, {"dsr_all"})])
def test_each_eq1_condition_holds_it_at_step_1(env, kw, miss):
    data, results = env
    eq1_book(data, results, **kw)
    r = run(env, EQ1_COMMITS)["book:eq1_dual_mom_plus50"]
    assert r["step"] == 1 and set(r["missing"]) == miss
    if "n" in kw:
        assert "stale" in r["next"]


def test_the_eq1_benchmark_book_has_no_excess_and_without_its_study_nothing_passes(env):
    data, results = env
    eq1_book(data, results, book="hold_sp500")
    r = run(env, EQ1_COMMITS)["book:eq1_hold_sp500_plus50"]
    assert r["step"] == 1 and set(r["missing"]) == {"dsr_all", "dsr_family"} and "benchmark itself" in r["next"]
    md = ladder.markdown(ladder.build(data, NOW, results=results, added=added(EQ1_COMMITS)))
    assert "EQ1's ETF books" in md and "| eq1_hold_sp500_plus50 | tr | 21.0 % | 18.0 % | 7 | benchmark |" in md
    (results / "etf_books_eq1.json").unlink()
    r = run(env, EQ1_COMMITS)["book:eq1_hold_sp500_plus50"]
    assert r["step"] == 1 and set(r["missing"]) == {"late", "era", "dsr_all", "dsr_family", "pbo"}


# ---------------------------------------------------------------- the report, the briefing, Lab Live

def test_the_report_is_written_sorted_by_step(env, monkeypatch):
    data, results = env
    s1_book(data, 3)
    genome(data, 4)
    write(data, "reports/forward/latest.json", {"books": [{"kind": "book", "name": "tsmom", "since": "2026-10-06"}]})
    d = ladder.build(data, NOW, results=results, added=added())
    assert [r["step"] for r in d["rows"]] == [4, 1, 0]
    assert d["counts"]["4"] == 1 and d["title"] == "Readiness ladder" and d["items"]
    ladder.publish(d)
    out = json.loads((data / "reports" / "ladder" / "latest.json").read_text())
    md = (data / "reports" / "ladder" / "latest.md").read_text()
    assert out["rows"][0]["id"] == f"weekly:{SPEC_ID}" and "| small50_tsmom1 | book | 1 idea |" in md
    assert "higher is better" in md and "\u2014" not in md


def test_the_briefing_card_shows_the_top_5_in_german():
    rows = [{"step": k % 4, "name": f"book_{k}", "short": f"b{k}", "next": "lockbox look", "next_de":
             "R6-Lockbox-Blick gemacht"} for k in range(8)]
    lines = briefing.ladder_section({"rows": rows}, "de")
    assert len(lines) == 5 and [ln.lead for ln in lines[:2]] == ["Stufe 3 Schatten", "Stufe 3 Schatten"]
    assert lines[0].text == "b3: R6-Lockbox-Blick gemacht"
    card = notify.Card("🪜", "Stufenleiter", None, lines)
    no_english(notify.render_post([card], "telegram", 4000, "de"))
    assert briefing.ladder_section({"rows": []}, "en") == [] and briefing.ladder_section(None, "en") == []
    assert briefing.ladder_section({"rows": rows}, "en")[0].lead == "Step 3 shadow"


def test_lablive_shows_the_step_in_each_books_node(env):
    data, results = env
    write(data, "reports/forward/latest.json",
          {"generated_ms": NOW, "books": [{"kind": "book", "name": "tsmom", "since": "2026-10-06", "days": 22}]})
    lad = ladder.build(data, NOW, results=results, added=added())
    g = lablive.build(data, NOW, ladder=lad)
    n = next(x for x in g["nodes"] if x["id"] == "book:tsmom")
    nums = {x["label"]: x["value"] for x in n["numbers"]}
    assert nums["Stufe"] == "0 keine" and nums["Es fehlt"] == "vorregistriert"
    assert n["ladder"]["step"] == 0


# ---------------------------------------------------------------- today's data: nothing above step 3

def test_the_recorded_data_of_2026_10_27_has_no_candidate_above_step_3(tmp_path):
    shutil.copytree(RECORDED, tmp_path, dirs_exist_ok=True)
    d = ladder.build(tmp_path, int(datetime(2026, 10, 28, 8, tzinfo=timezone.utc).timestamp() * 1000))
    assert d["rows"] and max(r["step"] for r in d["rows"]) <= 3


@pytest.mark.skipif(not Path("/data/reports/forward/latest.json").exists(), reason="the lab's data folder is not mounted")
def test_the_labs_data_has_no_candidate_above_step_3():
    d = ladder.build(Path("/data"))
    assert d["rows"] and max(r["step"] for r in d["rows"]) <= 3


# ---------------------------------------------------------------- the pump.fun rules per trade

PF_HEAD = "rule,mint,signal_ms,land_ms,exit_signal_ms,exit_ms,exit_why,ret,hold_s,stake_sol"
PF_COMMITS = {**COMMITS, "pumpfun_exits_y8_prereg.md": (ts("2026-10-23"), "y1"),
              "pumpfun_exits_y8.md": (ts("2026-10-23") + 600, "y2"), "pumpfun_pool0_prereg.md": (ts("2026-10-22"), "y3"),
              "pumpfun_realtime_plan.md": (ts("2026-10-20"), "x1"), "pumpfun_realtime.md": (ts("2026-10-20") + 60, "x2")}


def pf_rows(rule: str, first: str, days: int, mean: float, per_day: int = 30, seed: int = 1, sd: float = 0.3,
            tainted: float | None = None) -> list[str]:
    """per_day closed trades a day from `first` on, returns N(mean, sd); with `tainted` one more row a day with that
    return which landed before its signal (P1)."""
    rng = np.random.default_rng(seed)
    t0 = ts(first) * 1000 + 3_600_000
    out = []
    for d in range(days):
        for k in range(per_day + (tainted is not None)):
            s = t0 + d * 86_400_000 + k * 60_000
            bad = k == per_day
            land = s - 1_000 if bad else s + 5_000
            ret = tainted if bad else float(rng.normal(mean, sd))
            out.append(f"{rule},m{d}_{k},{s},{land},{land + 60_000},{land + 60_500},take,{ret},60,0.1")
    return out


def pf_data(data: Path, results: Path, rows: list[str], ten: bool = False, selection: dict | None = None,
            lat: float = 0.02, running: bool = True) -> None:
    """`running`: the collector still writes, another rule's row closed an hour before NOW (lab.ops.stopped); without it
    the record ended with `rows`."""
    if running:
        t = NOW - 3_600_000
        rows = [*rows, f"P_other,mx,{t - 60_000},{t - 55_000},{t - 500},{t},take,0.0,60,0.1"]
    for f in PF_COMMITS:
        (results / f).write_text("# x\n", encoding="utf-8")
    write(data, "paper/pumpfun_rt/ledger.csv", PF_HEAD + "\n" + "".join(r + "\n" for r in rows))
    write(data, "paper/pumpfun_rt/failed.csv", "rule,mint,signal_ms,land_ms,why,pnl_sol\n"
          f"P_pool0_wait,mf,{ts('2026-10-26') * 1000},{ts('2026-10-26') * 1000 + 900},not landed,-0.0002\n")
    rng = np.random.default_rng(7)                            # F3's trials: per-entry Sharpes of no skill
    jsonl(data, "pumpfun_rt/factory/ledger.jsonl", [{"kind": "trial", "id": f"F3_{i:05d}", "entries": 200,
                                                     "sharpe": float(rng.normal(0, 0.05))} for i in range(60)])
    write(data, "reports/pumpfun_rt/latest.json", {"results": [
        {"rule": r, "stress": {"lat2x": {"mean": lat}}} for r in ladder.PF_RULES]})
    rj = {"selection": selection} if selection is not None else {}
    if ten:
        rj["ten"] = [{"book": "P_pool0_wait_10eur", "strategy": "P_pool0_wait", "days": 31.0, "trades": 40,
                      "mean": 0.05, "band": [0.01, 0.09], "tainted": 0, "gap_pts": 1.0, "pass": True,
                      "gate": {"days": True, "mean": True, "band": True, "gap": True, "taint": True}}]
    write(data, "reports/pumpfun_rt/realistic.json", rj)


def pf_run(env) -> dict:
    return run(env, PF_COMMITS)


def test_a_planted_edge_per_trade_reaches_step_2_and_noise_does_not(env):
    data, results = env
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 10, 0.25)
            + pf_rows("P_pool0", "2026-10-25", 10, 0.0, seed=2) + pf_rows("E_d0_x1", "2026-10-25", 10, 0.25, seed=3))
    rows = pf_run(env)
    edge, noise, old = rows["pumpfun:P_pool0_wait"], rows["pumpfun:P_pool0"], rows["pumpfun:E_d0_x1"]
    assert edge["step"] == 2 and edge["missing"] == ["pf_edge"] and "11 days" in edge["next"], edge["next"]
    st = {x["id"]: x for x in edge["steps"]["2"]}
    assert all(x["ok"] for x in st.values()) and "pumpfun trials" in st["dsr_family"]["value"]
    x = edge["pumpfun"]
    assert x["entries"] == 301 and x["days_traded"] == 10 and x["dsr_all"] > 0.99 and x["to_bar"] == 0
    assert x["to_power"] >= 1 and x["mean"] > 0.2 and edge["benchmark"] == "0"
    assert noise["step"] == 1 and {"dsr_all", "dsr_family"} <= set(noise["missing"])
    assert noise["pumpfun"]["dsr_all"] < 0.95
    assert old["step"] == 1 and "pf_era" in old["missing"] and "old paper model" in old["next"]
    for r in ("P_cmig_model", "P_pool0_wait_norug_half"):          # listed, with no record
        assert rows[f"pumpfun:{r}"]["step"] <= 1 and rows[f"pumpfun:{r}"]["pumpfun"]["entries"] == 0
    md = ladder.markdown(ladder.build(data, NOW, results=results, added=added(PF_COMMITS)))
    assert "pump.fun rules per trade" in md and "| P_pool0_wait | 2 tested |" in md and "\u2014" not in md


def test_too_few_days_or_a_late_loss_hold_a_planted_edge_at_step_1(env):
    data, results = env
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 6, 0.25), lat=-0.01)
    r = pf_run(env)["pumpfun:P_pool0_wait"]
    assert r["step"] == 1 and set(r["missing"]) == {"pf_scored", "pf_late"} and "6 of 10 days" in r["next"]
    assert r["pumpfun"]["to_bar"] == 4


def test_tainted_rows_are_ignored(env):
    data, results = env
    pf_data(data, results, pf_rows("P_pool0", "2026-10-25", 10, 0.0, seed=2, tainted=5.0)
            + pf_rows("P_pool0_wait", "2026-10-25", 10, 0.25, tainted=-1.0))
    rows = pf_run(env)
    noise, edge = rows["pumpfun:P_pool0"], rows["pumpfun:P_pool0_wait"]
    assert noise["step"] == 1 and noise["pumpfun"]["entries"] == 300 and noise["tainted"] == 10
    assert "10 tainted rows left out" in noise["steps"]["2"][0]["value"]
    assert edge["step"] == 2 and edge["pumpfun"]["entries"] == 301 and edge["pumpfun"]["mean"] > 0.2


def test_a_missing_ten_section_stays_open_and_blocks_step_5(env):
    data, results = env
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 22, 0.25))
    r = pf_run(env)["pumpfun:P_pool0_wait"]
    assert r["step"] == 4 and r["missing"] == ["p3_gap", "p3_book"]
    assert all(x["ok"] is None for x in r["steps"]["5"]) and "open: no 10 EUR paper book" in r["next"]
    assert r["pumpfun"]["e"] >= 20 and r["pumpfun"]["e_fresh"] >= 20
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 22, 0.25), ten=True,
            selection={"pts": 18.9, "pass": False})
    r = pf_run(env)["pumpfun:P_pool0_wait"]
    assert r["step"] == 4 and r["missing"] == ["p3_gap"] and "+18.9 points" in r["next"]
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 22, 0.25), ten=True,
            selection={"pts": 1.0, "pass": True})
    assert pf_run(env)["pumpfun:P_pool0_wait"]["step"] == 5


def test_p2r2_is_shown_next_to_p2_and_the_gate_reads_p2():
    # results/pumpfun_selection_gap_p2r2_prereg.md: the realistic-era line beside P2's, P3's gate unchanged
    r2 = {"pts": 0.5, "band": [-1.9, 18.0], "n_live": 37, "days_live": 2, "judged": False}
    txt = ladder.r2_text(r2)
    assert "realistic era only +0.5 (P2R2, band -1.9 to +18.0, 37 live trades on 2 days, too few to judge" in txt
    assert "the gate reads P2's" in txt and ladder.r2_text(None) == "" and ladder.r2_text({"pts": None}) == ""
    assert "too few" not in ladder.r2_text({**r2, "judged": True})
    ctx = {"pf": {"selection": {"pts": 8.8, "pass": False}, "selection_r2": r2, "ten": {}}}
    gap = ladder.pf_execution({"name": "P_pool0"}, ctx)[0]
    assert gap["ok"] is False and gap["value"].startswith("+8.8 points (P2); realistic era only +0.5 (P2R2")
    ctx["pf"]["selection"] = {"pts": 1.0, "pass": True}
    ctx["pf"]["selection_r2"] = {**r2, "pts": 9.0}
    assert ladder.pf_execution({"name": "P_pool0"}, ctx)[0]["ok"] is True


def test_the_fresh_days_alone_judge_step_4():
    # an edge before the pre-registration, noise after it: step 3's e-process crosses, step 4's on the fresh days not
    rng = np.random.default_rng(3)
    t0 = ts("2026-10-08") * 1000
    es = [(t0 + d * 86_400_000 + k * 60_000, float(rng.normal(0.25 if d < 22 else 0.0, 0.3)))
          for d in range(34) for k in range(30)]
    sharpes = list(np.random.default_rng(7).normal(0, 0.05, 60))
    x = ladder.pf_record(es, NOW, 1000, 100, sharpes)
    assert x["days_traded"] == 34 and x["edge_day"] and x["edge_day"] < ladder.PF_FRESH_FROM
    assert x["e_fresh"] is not None and x["e_fresh"] < 20 and x["fresh_day"] is None
    assert ladder.pf_record([], NOW, 1000, 100, sharpes)["mean"] is None


def test_the_report_registers_the_five_trials_once(env):
    data, results = env
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 3, 0.0))
    d = ladder.build(data, NOW, results=results, added=added(PF_COMMITS))
    ladder.publish(d)
    ladder.publish(d)
    ids = [r["id"] for r in metrics.read_registry() if r["id"].startswith("pumpfun:ladder:")]
    assert sorted(ids) == sorted(f"pumpfun:ladder:{r}" for r in ladder.PF_RULES)
    assert metrics.trial_pool("pumpfun")["n_trials"] == 5


def test_without_pumpfun_data_no_rule_is_listed(env):
    s1_book(env[0], 1)
    assert not [r for r in run(env).values() if r["kind"] == "rule"]


def test_m4_books_map_to_their_preregistrations(env):
    # M4L's addendum: m4_hl_small to M4H as amended by M4H2, m4_perps to m4_residual; step 1, next is step 2's record
    data, results = env
    commits = {**COMMITS, "m4h2_prereg.md": (ts("2026-10-30"), "d4"), "m4h.md": (ts("2026-10-30") + 3600, "e5"),
               "m4_residual_prereg.md": (ts("2026-10-21"), "f6"), "m4_residual.md": (ts("2026-10-21") + 3600, "g7")}
    for f in ("m4h2_prereg.md", "m4h.md", "m4_residual_prereg.md", "m4_residual.md"):
        (results / f).write_text("# x\n", encoding="utf-8")
    write(data, "reports/forward/latest.json", {"books": [
        {"kind": "book", "name": "m4_hl_small", "since": "2026-10-30", "days": 4},
        {"kind": "book", "name": "m4_perps", "since": "2026-10-21", "days": 15}]})
    rows = run(env, commits)
    for n, pre in (("m4_hl_small", "m4h2_prereg.md"), ("m4_perps", "m4_residual_prereg.md")):
        r = rows[f"book:{n}"]
        assert r["step"] == 1 and "prereg" not in r["missing"] and "late" in r["missing"]
        assert any(x["id"] == "prereg" and x["value"] == pre for x in r["steps"]["1"])
        assert "no tested record" in r["next"]
    r = run(env, {**commits, "m4h2_prereg.md": (ts("2026-10-31"), "h8")})["book:m4_hl_small"]
    assert r["step"] == 0 and r["missing"] == ["prereg_date"]                 # after its results: not one


def test_the_m4_preregistrations_were_committed_before_their_results():
    res = Path(__file__).resolve().parents[1] / "results"
    for key in ("m4_hl_small", "m4_perps"):
        pre, first = ladder.PREREG[key]
        a, b = ladder.git_added(res / pre), ladder.git_added(res / first)
        if a is None or b is None:
            pytest.skip("no git history")
        assert a[1] != b[1] and a[0] <= b[0]


M4_COMMITS = {**COMMITS, "m4h2_prereg.md": (ts("2026-10-30"), "d4"), "m4h.md": (ts("2026-10-30") + 3600, "e5"),
              "m4_residual_prereg.md": (ts("2026-10-21"), "f6"), "m4_residual.md": (ts("2026-10-21") + 3600, "g7"),
              "perps_neutral_portfolio_prereg.md": (ts("2026-10-21"), "h8"),
              "perps_neutral_portfolio.md": (ts("2026-10-21") + 3600, "i9")}


def m4s2_books(data: Path, results: Path, series=None, **kw) -> None:
    """The three M4 paper books, their pre-registrations, T1's passing rows and M4S2's results/m4_step2.json."""
    for f in M4_COMMITS:
        (results / f).write_text("# x\n", encoding="utf-8")
    names = ("m4_perps", "perps_neutral", "m4_hl_small")
    write(data, "reports/forward/latest.json", {"books": [{"kind": "book", "name": n, "since": "2026-10-30", "days": 9}
                                                          for n in names]})
    write(data, "reports/leak/latest.json", {"results": [{"kind": "book", "name": ladder.LEAK_NAMES[n], "ok": True}
                                                         for n in names]})
    x = list(np.random.default_rng(1).normal(0.02, 0.01, 910)) if series is None else series
    row = {"first": "2024-01-01", "last": "2026-06-28", "late": {"cagr": kw.get("late", 0.3), "sharpe": 1.1},
           "era": {"cagr": kw.get("era", 0.4), "sharpe": 1.3, "proxy": "Kraken's 5 bps taker for the whole window"},
           "pbo": {"value": kw.get("pbo", 0.1), "families": {"fa": {"pbo": kw.get("pbo", 0.1), "n": 18,
                                                                   "label": "reg7n's family"}}},
           "dsr_all": 0.99, "pool_all": 10, "oos_returns": x}
    (results / "m4_step2.json").write_text(json.dumps({"books": {
        n: {**row, "family": "small" if n == "m4_hl_small" else "hand"} for n in names}}), encoding="utf-8")


def test_the_m4_books_climb_on_m4s2s_record_with_the_dsr_recomputed(env):
    # results/m4_step2_prereg.md: M4S2's five rows per book; the DSRs from the stored series over today's registry
    data, results = env
    m4s2_books(data, results)
    rows = run(env, M4_COMMITS)
    pool = metrics.trial_pool()
    for n in ("m4_perps", "perps_neutral", "m4_hl_small"):
        r = rows[f"book:{n}"]
        assert r["step"] == 2 and set(r["missing"]) == {"days", "before"}, (n, r["next"])
        v = {x["id"]: x["value"] for x in r["steps"]["2"]}
        assert "30.0 %" in v["late"] and "40.0 %" in v["era"] and "Kraken's 5 bps" in v["era"]
        assert f"recomputed over today's {pool['n_trials']:,} trials" in v["dsr_all"]
        fam = "small" if n == "m4_hl_small" else "hand"
        assert f"{pool['families'][fam]['n_trials']:,} {fam} trials" in v["dsr_family"]
        assert "0.10, the highest of its families (reg7n's family 0.10)" in v["pbo"]
        assert ladder.NO_RECORD not in r["next"]
    noise = list(np.random.default_rng(2).normal(0.0, 0.01, 910))
    m4s2_books(data, results, series=noise)
    r = run(env, M4_COMMITS)["book:m4_perps"]
    want = metrics.dsr(np.array(noise), {"n_trials": pool["n_trials"], "var": pool["var"]})
    assert r["step"] == 1 and r["missing"] == ["dsr_all", "dsr_family"] and f"{want:.3f} recomputed" in r["next"]



@pytest.mark.parametrize("kw, miss", [({"late": -0.01}, ["late"]), ({"era": -0.02}, ["era"]),
                                      ({"pbo": 0.55}, ["pbo"]), ({"pbo": None}, ["pbo"])])
def test_each_m4s2_row_holds_an_m4_book_at_step_1(env, kw, miss):
    data, results = env
    m4s2_books(data, results, **kw)
    r = run(env, M4_COMMITS)["book:perps_neutral"]
    assert r["step"] == 1 and r["missing"] == miss
    if kw.get("pbo", 0) is None:
        assert "not measured" in r["next"]


def test_an_m4s2_row_without_its_series_has_no_tested_dsr(env, monkeypatch):
    data, results = env
    m4s2_books(data, results, series=[])
    r = run(env, M4_COMMITS)["book:m4_hl_small"]
    assert r["missing"] == ["dsr_all", "dsr_family"] and "no tested record" in r["next"]
    m4s2_books(data, results)
    monkeypatch.setattr(ladder, "today_pool", lambda: None)
    r = run(env, M4_COMMITS)["book:m4_hl_small"]
    assert r["missing"] == ["dsr_all", "dsr_family"] and "not readable" in r["next"]


def fcs2_book(data: Path, results: Path, series=None, **kw) -> None:
    """funding_carry, its pre-registration, T1's passing row and FCS2's results/funding_carry_step2.json."""
    for f in ("funding_carry_prereg.md", "funding_carry.md"):
        (results / f).write_text("# x\n", encoding="utf-8")
    write(data, "reports/forward/latest.json", {"books": [{"kind": "book", "name": "funding_carry",
                                                           "since": "2026-10-21", "days": 36}]})
    write(data, "reports/leak/latest.json", {"results": [{"kind": "book", "name": "funding_carry", "ok": True}]})
    x = list(np.random.default_rng(3).normal(0.02, 0.01, 910)) if series is None else series
    row = {"study": "FCS2", "family": "hand", "first": "2024-01-01", "last": "2026-06-28",
           "late": {"cagr": kw.get("late", 0.142), "sharpe": 0.73},
           "era": {"cagr": kw.get("era", 0.148), "sharpe": 0.75, "proxy": "Kraken's own funding on 3.3 % of the held gross"},
           "pbo": {"value": kw.get("pbo", 0.1), "families": {"fc": {"pbo": kw.get("pbo", 0.1), "n": 12,
                                                                   "label": "funding_carry's 12 books"}}},
           "oos_returns": x}
    (results / "funding_carry_step2.json").write_text(json.dumps({"books": {"funding_carry": row},
                                                                  "band": {"returns": [0.0] * 910}}), encoding="utf-8")


FC_COMMITS = {**COMMITS, "funding_carry_prereg.md": (ts("2026-10-21"), "j1"),
              "funding_carry.md": (ts("2026-10-21") + 3600, "k2")}


def test_funding_carry_climbs_on_fcs2s_record_with_the_dsr_recomputed(env):
    # results/funding_carry_step2_prereg.md: step 2's rows from FCS2's json, the DSRs over today's registry
    data, results = env
    fcs2_book(data, results)
    (results / "funding_carry_step2.json").unlink()
    r = run(env, FC_COMMITS)["book:funding_carry"]
    assert r["step"] == 1 and ladder.NO_RECORD in r["next"]
    fcs2_book(data, results)
    r = run(env, FC_COMMITS)["book:funding_carry"]
    pool = metrics.trial_pool()
    assert r["step"] == 2 and r["missing"] == ["before"], r["next"]          # 36 days logged, no T8 report
    v = {x["id"]: x for x in r["steps"]["2"]}
    assert "14.2 %" in v["late"]["value"] and "FCS2, 2024-01-01 to 2026-06-28" in v["late"]["value"]
    assert "Kraken's own funding" in v["era"]["value"]
    assert f"recomputed over today's {pool['n_trials']:,} trials" in v["dsr_all"]["value"]
    assert "0.10, the highest of its families (funding_carry's 12 books 0.10)" in v["pbo"]["value"]
    assert v["pbo"]["path"] == "research/lab/results/funding_carry_step2.json"
    fcs2_book(data, results, series=list(np.random.default_rng(4).normal(0.0, 0.01, 910)), pbo=0.24)
    r = run(env, FC_COMMITS)["book:funding_carry"]
    assert r["step"] == 1 and r["missing"] == ["dsr_all", "dsr_family", "pbo"] and "0.24" in r["next"]
    assert ladder.NO_RECORD not in r["next"]


def test_one_total_for_the_header_and_the_pumpfun_dsrs(env):
    # results/trial_audit_prereg.md: the header, the pump.fun DSRs and the weekly page count R5 plus F3's ledger
    data, results = env
    pf_data(data, results, pf_rows("P_pool0", "2026-10-25", 10, 0.0))
    d = ladder.build(data, NOW, results=results, added=added(PF_COMMITS))
    reg = d["registry"]
    r5 = metrics.trial_pool(extra=ladder.pf_trials())["n_trials"]
    assert reg["r5_trials"] == r5 and reg["f3_trials"] == 60 and reg["n_trials"] == r5 + 60
    assert reg["families"]["pumpfun"] == 5 and reg["families"]["factory"] == 500
    st = {x["id"]: x for x in d["rows"][[r["id"] for r in d["rows"]].index("pumpfun:P_pool0")]["steps"]["2"]}
    assert f"over {reg['n_trials']:,} trials" in st["dsr_all"]["value"]
    assert f"over {5 + 60:,} pumpfun trials" in st["dsr_family"]["value"]
    assert reg["sums"].startswith(f"{reg['n_trials']:,} trials = R5's registry") and "plus F3's ledger" in reg["sums"]
    assert reg["sums"] in ladder.markdown(d)


def test_the_total_without_f3_is_r5_alone(env):
    data, _ = env
    reg = ladder.register_total(data)
    assert reg["f3_trials"] == 0 and reg["n_trials"] == reg["r5_trials"] == metrics.trial_pool(
        extra=ladder.pf_trials())["n_trials"]


def test_t1b_the_books_t1_now_checks_and_the_ones_it_does_not_apply_to():
    """results/leak_coverage_prereg.md: EQ1's books read their rule's check, pump.fun and onchain_meme books a
    decision with the check that applies instead, never "not checked"."""
    rep = [{"kind": "book", "name": "etf_books dual_mom", "ok": True},
           {"kind": "book", "name": "m4_perps", "ok": False, "why": "leak: x"}]
    ctx = {"leak_report": rep, "pf": {"rules": {}}}
    eq1 = {"kind": "book", "name": "eq1_dual_mom_plus50", "family": "small", "leak_name": "etf_books dual_mom"}
    assert ladder.leak_cond(eq1, ctx)["ok"]
    m4 = {"kind": "book", "name": "m4_perps", "family": "hand", "leak_name": ladder.LEAK_NAMES["m4_perps"]}
    assert not ladder.leak_cond(m4, ctx)["ok"] and ladder.leak_cond(m4, ctx)["value"] == "leak: x"
    for n, fam in (("P_pool0_10eur", "pumpfun"), ("P_pool5_top30t_sw10o1n", "pumpfun"),
                   ("onchain_meme_trend_top", "hand")):
        c = ladder.leak_cond({"kind": "book", "name": n, "family": fam, "leak_name": None}, ctx)
        assert c["ok"] and c["value"].startswith("not applicable: ") and "not checked" not in c["value"]
    c = ladder.leak_cond({"kind": "book", "name": "P_pool0_10eur", "family": "pumpfun"}, {**ctx, "pf": None})
    assert not c["ok"] and c["value"].endswith("no paper ledger read") and c["path"] == ladder.PF_LEDGER
    small = {"kind": "book", "name": "small40_vol_target", "family": "small",
             "leak_name": "smallaccount small40_vol_target"}
    assert "not in T1's book list" in ladder.leak_cond(small, ctx)["value"]


def test_perps_neutral_takes_pns2bs_record_in_place_of_m4s2s(env):
    # results/perps_neutral_step2b_prereg.md: the ladder reads PNS2B's json for perps_neutral, M4S2's for the others
    data, results = env
    m4s2_books(data, results)
    r = run(env, M4_COMMITS)["book:perps_neutral"]
    assert r["steps"]["2"][1]["path"] == "research/lab/results/m4_step2.json"
    x = list(np.random.default_rng(5).normal(0.0, 0.01, 910))
    row = {"study": "PNS2B", "family": "hand", "first": "2024-01-02", "last": "2026-06-29",
           "late": {"cagr": 0.251, "sharpe": 1.31}, "era": {"cagr": 0.2, "sharpe": 1.1, "proxy": "carry's held gross"},
           "pbo": {"value": 0.61, "families": {"fa": {"pbo": 0.55, "n": 18, "label": "reg7n's family"},
                                              "pn": {"pbo": 0.61, "n": 6, "label": "perps_neutral's pick"}}},
           "oos_returns": x}
    (results / "perps_neutral_step2b.json").write_text(json.dumps({"books": {"perps_neutral": row},
                                                                   "band": {"returns": [0.0] * 910}}), encoding="utf-8")
    rows = run(env, M4_COMMITS)
    r, m = rows["book:perps_neutral"], rows["book:m4_perps"]
    v = {x["id"]: x for x in r["steps"]["2"]}
    assert r["step"] == 1 and r["missing"] == ["dsr_all", "dsr_family", "pbo"]
    assert "25.1 %" in v["late"]["value"] and "PNS2B, 2024-01-02 to 2026-06-29" in v["late"]["value"]
    assert v["late"]["path"] == "research/lab/results/perps_neutral_step2b.json"
    pool = metrics.trial_pool()
    want = metrics.dsr(np.array(x), {"n_trials": pool["n_trials"], "var": pool["var"]})
    assert f"{want:.3f} recomputed over today's {pool['n_trials']:,} trials" in v["dsr_all"]["value"]
    assert "0.61, the highest of its families (reg7n's family 0.55; perps_neutral's pick 0.61)" in v["pbo"]["value"]
    assert {x["id"]: x for x in m["steps"]["2"]}["late"]["path"] == "research/lab/results/m4_step2.json"


def pls2_book(data: Path, results: Path, marked: bool = True, series=None, **kw) -> None:
    """picks_ls_v2, its registration after the fact (results/picks_ls_v2_retro_prereg.md), T1's row and PLS2's
    results/picks_ls_v2_step2.json."""
    (results / "picks_ls_v2_retro_prereg.md").write_text(
        "# PLS2: picks_ls_v2, registered after the fact " + ("(nachträglich) " if marked else "") + "on 2026-12-01\n",
        encoding="utf-8")
    (results / "picks_ls_v2_step2.md").write_text("# x\n", encoding="utf-8")
    write(data, "reports/forward/latest.json", {"books": [{"kind": "book", "name": "picks_ls_v2",
                                                           "since": "2026-10-07", "days": 56}]})
    write(data, "reports/leak/latest.json", {"results": [{"kind": "book", "name": "picks_ls_v2",
                                                          "ok": kw.get("leak", True), "why": "leak: (rows)"}]})
    x = list(np.random.default_rng(3).normal(0.02, 0.01, 903)) if series is None else series
    row = {"study": "PLS2", "retro": "nachträglich", "family": "hand", "first": "2024-01-07", "last": "2026-06-27",
           "late": {"cagr": 0.328, "sharpe": 1.13}, "era": {"cagr": 0.26, "sharpe": 0.94, "proxy": "Binance USD-M's"},
           "pbo": {"value": kw.get("pbo", 0.1), "families": {"pls": {"pbo": kw.get("pbo", 0.1), "n": 16,
                                                                    "label": "picks_ls's 16 variants"}}},
           "oos_returns": x}
    (results / "picks_ls_v2_step2.json").write_text(json.dumps({"books": {"picks_ls_v2": row},
                                                                "band": {"returns": [0.0] * 903}}), encoding="utf-8")


PL_COMMITS = {**COMMITS, "picks_ls_v2_retro_prereg.md": (ts("2026-12-01"), "p1"),
              "picks_ls_v2_step2.md": (ts("2026-12-01") + 3600, "p2")}


def test_picks_ls_v2s_registration_after_the_fact_passes_step_1_marked_never_as_a_preregistration(env):
    # results/picks_ls_v2_retro_prereg.md: the retro row in place of "before its first number", the mark everywhere
    data, results = env
    pls2_book(data, results, series=list(np.random.default_rng(4).normal(0.0, 0.01, 903)), pbo=0.61)
    d = ladder.build(data, NOW, results=results, added=added(PL_COMMITS))
    r = {x["id"]: x for x in d["rows"]}["book:picks_ls_v2"]
    s1 = {x["id"]: x for x in r["steps"]["1"]}
    assert r["step"] == 1 and r["retro"] == "nachträglich" and set(s1) == {"prereg", "retro"}
    assert s1["prereg"]["value"] == "picks_ls_v2_retro_prereg.md (nachträglich)"
    assert s1["retro"]["ok"] and s1["retro"]["value"].startswith("nachträglich: committed 2026-12-01")
    assert "after its first number 2026-10-07" in s1["retro"]["value"] and "not a pre-registration" in \
        s1["retro"]["value"]
    assert s1["retro"]["label"] == "registered after the fact (nachträglich), not before its first number"
    assert "| picks_ls_v2 (nachträglich) | book | 1 idea |" in ladder.markdown(d)
    # Step 2 from PLS2's json, its study marked; it fails on the DSRs and PBO.
    v = {x["id"]: x for x in r["steps"]["2"]}
    assert v["leak"]["ok"] and "PLS2 nachträglich, 2024-01-07 to 2026-06-27" in v["late"]["value"]
    assert r["missing"] == ["dsr_all", "dsr_family", "pbo"] and "0.61" in r["next"]
    assert v["pbo"]["path"] == "research/lab/results/picks_ls_v2_step2.json"
    # T1's red row fails it there too.
    pls2_book(data, results, leak=False)
    r = run(env, PL_COMMITS)["book:picks_ls_v2"]
    assert "leak" in r["missing"] and r["step"] == 1


def test_a_retro_registration_without_the_mark_or_after_its_record_fails(env):
    data, results = env
    pls2_book(data, results, marked=False)
    r = run(env, PL_COMMITS)["book:picks_ls_v2"]
    assert r["step"] == 0 and r["missing"] == ["retro"] and "does not say nachträglich" in r["next"]
    pls2_book(data, results)
    r = run(env, {**PL_COMMITS, "picks_ls_v2_retro_prereg.md": (ts("2026-12-01"), "p2")})["book:picks_ls_v2"]
    assert r["step"] == 0 and r["missing"] == ["retro"] and "in the same commit" in r["next"]
    # Without git: the title's day must be the day registered.
    r = run(env, {})["book:picks_ls_v2"]
    assert r["step"] >= 1 and "nachträglich: registered 2026-12-01" in r["steps"]["1"][1]["value"]
    (results / "picks_ls_v2_retro_prereg.md").write_text("# PLS2 (nachträglich) on 2026-12-05\n", encoding="utf-8")
    assert run(env, {})["book:picks_ls_v2"]["missing"] == ["retro"]


# ---------------------------------------------------------------- the forward books F1, C1, H2

FORWARD = {"stinkbid": ("stinkbid_f1_prereg.md", "2026-12-02"), "stinkbid_cb": ("stinkbid_c1_prereg.md", "2026-12-03"),
           "hlp": ("hlp_h2_prereg.md", "2026-12-02")}


def forward_books(env) -> dict:
    data, results = env
    write(data, "reports/forward/latest.json", {"books": [{"kind": "book", "name": n, "since": d, "days": 5}
                                                          for n, (_, d) in FORWARD.items()]})
    for n, (f, _) in FORWARD.items():
        (results / f).write_text("# x (pre-registration)\n", encoding="utf-8")
        journal(data, f"paper/{n}/journal.csv", 5, head="day,equity_usd")
    (results / "stinkbid_s1.md").write_text("# S1\n", encoding="utf-8")
    return {**COMMITS, "stinkbid_f1_prereg.md": (ts("2026-12-01"), "f1"), "hlp_h2_prereg.md": (ts("2026-12-01"), "h2"),
            "stinkbid_c1_prereg.md": (ts("2026-12-02"), "c1"), "stinkbid_s1.md": (ts("2026-12-01"), "s1")}


def test_forward_books_stand_on_step_1_with_their_preregistrations(env):
    rows = run(env, forward_books(env))
    for n, (f, _) in FORWARD.items():
        r = rows[f"book:{n}"]
        assert r["step"] == 1 and r["prereg_file"] == f"research/lab/results/{f}" and r["open"] == []
        s1 = {x["id"]: x for x in r["steps"]["1"]}
        assert s1["prereg_date"]["ok"] is True and s1["prereg"]["path"].endswith(f)
        s2 = {x["id"]: x for x in r["steps"]["2"]}
        assert s2["late"]["value"] == ladder.NO_RECORD and s2["dsr_all"]["value"] == ladder.NO_RECORD
    sb = rows["book:stinkbid"]
    assert sb["history"] == "research/lab/results/stinkbid_s1.md" and "history" not in rows["book:hlp"]
    assert {x["id"]: x for x in sb["steps"]["2"]}["late"]["path"] == sb["history"]
    md = ladder.markdown(ladder.build(env[0], NOW, results=env[1], added=added(forward_books(env))))
    line = next(ln for ln in md.splitlines() if ln.startswith("| stinkbid |"))
    assert "stinkbid_f1_prereg.md" in line and "stinkbid_s1.md" in line
    assert "hlp_h2_prereg.md" in next(ln for ln in md.splitlines() if ln.startswith("| hlp |"))


def test_forward_books_without_git_leave_the_date_open(env):
    forward_books(env)
    rows = run(env, {})
    for n in FORWARD:
        r = rows[f"book:{n}"]
        assert r["step"] == 1 and r["open"] == ["prereg_date"]


def test_stinkbid_reads_its_step_2_record_when_it_exists(env):
    commits = forward_books(env)
    write(env[1], "stinkbid_step2.json", {"books": {"stinkbid": {
        "study": "SB2", "first": "2023-01-01", "last": "2026-06-30", "late": {"cagr": 0.08, "sharpe": 1.1},
        "era": {"cagr": 0.09}, "oos_returns": [0.001, -0.0005] * 50, "family": "hand", "pbo": {"value": 0.1}}}})
    r = run(env, commits)["book:stinkbid"]
    s2 = {x["id"]: x for x in r["steps"]["2"]}
    assert s2["late"]["ok"] is True and s2["late"]["path"] == "research/lab/results/stinkbid_step2.json"
    assert "SB2" in s2["late"]["value"]


def test_stinkbid_deflates_its_stored_fills_per_fill_and_says_why_no_pbo(env):
    # results/stinkbid_step2_prereg.md: the DSR per fill clustered by UTC day over today's pool, the PBO's reason
    from lab.experiments import stinkbid_step2 as sb
    commits = forward_books(env)
    fills = [[f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}", 0.008 if i % 3 else -0.01] for i in range(150)]
    write(env[1], "stinkbid_step2.json", {"books": {"stinkbid": {
        "study": "SB2", "first": "2022-12-01", "last": "2026-11-30", "late": {"cagr": 0.07, "sharpe": 2.1},
        "era": {"cagr": 0.07, "proxy": "fees"}, "oos_fills": fills, "span_days": 1461.0, "family": "hand",
        "pbo": {"value": None, "why": sb.PBO_WHY}}}})
    r = run(env, commits)["book:stinkbid"]
    s2 = {x["id"]: x for x in r["steps"]["2"]}
    pool = ladder.today_pool()
    want = sb.fill_dsr(fills, pool["n_trials"], pool["var"], 1461.0)
    assert s2["dsr_all"]["value"].startswith(f"{want['dsr']:.3f} per fill recomputed over today's")
    assert s2["dsr_all"]["ok"] is (want["dsr"] >= 0.95) and "effective fills" in s2["dsr_family"]["value"]
    assert s2["pbo"]["ok"] is False and s2["pbo"]["value"] == sb.PBO_WHY and r["step"] == 1


# ---------------------------------------------------------------- step 2 route (d), a shadow (ladder_route_d_prereg.md)

BEFORE = Path(__file__).parent / "fixtures" / "ladder_route_d_before.json"


def route_d_scene(env) -> dict:
    """Every kind of candidate at once: S1's book on step 3, a genome on step 4 promoted by A4, the pump.fun rules,
    the M4 books on M4S2's record, F1, C1 and H2; the commits of all their files."""
    data, results = env
    commits = {**forward_books(env), **M4_COMMITS, **PF_COMMITS}
    s1_book(data, 3)
    genome(data, 4)
    m4s2_books(data, results)
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 12, 0.25) + pf_rows("P_pool0", "2026-10-25", 12, 0.0))
    write(data, "reports/forward/latest.json", {"books": [
        {"kind": "book", "name": n, "since": d, "days": 5, "gate7": {"trades": 3}} for n, (_, d) in FORWARD.items()] + [
        {"kind": "book", "name": n, "since": "2026-10-30", "days": 9, "gate7": {"trades": 9}}
        for n in ("m4_perps", "perps_neutral", "m4_hl_small")]})
    write(data, "promotions/shadows.json", {"shadows": {f"weekly:{SPEC_ID}": {
        "name": "low vol", "kind": "shadow", "status": "active", "start_day": "2026-11-02"}}})
    write(data, "promotions/live_ready.json", {"candidates": []})
    return commits


def rows_without_route_d(d: dict) -> str:
    out = {k: v for k, v in d.items() if k != "rows"}
    out["rows"] = [{k: v for k, v in r.items() if k != "route_d"} for r in d["rows"]]
    return json.dumps(out, sort_keys=True, default=str)


POWER_ROWS = {
    # F1 as on 2026-12-21: 15 fills in 19 days, T8's fixed sample 474 days at 0.254 validated fills a day
    "stinkbid": {"name": "stinkbid", "kind": "fills", "since": "2026-12-02", "last": "2026-12-20", "days": 19,
                 "fills": 15, "sharpe_fwd": 5.83, "fixed_days": 474.2366, "seq_days_at_rate": 257.5,
                 "validated": {"sharpe": 2.18, "fills_a_day": 0.25382}},
    "stinkbid_cb": {"name": "stinkbid_cb", "kind": "fills", "since": "2026-12-03", "days": 18, "fills": 13,
                    "fixed_days": "never", "validated": {"sharpe": -1.28, "fills_a_day": 0.25}},
    "m4_perps": {"name": "m4_perps", "kind": "book", "since": "2026-10-31", "last": "2026-11-20", "days": 20,
                 "sharpe_fwd": 8.0, "fixed_days": 4457.3, "seq_days": 7982.0, "validated": {"sharpe": 0.71}},
    "perps_neutral": {"name": "perps_neutral", "kind": "book", "since": "2026-10-21", "days": 30, "fixed_days": 2215.0,
                      "validated": {"sharpe": 1.01}},
    SPEC_ID: {"name": SPEC_ID, "kind": "factory", "since": "2026-11-01", "days": 19, "fixed_days": 3015.0,
              "validated": {"sharpe": 0.87}},
}


def test_route_d_leaves_every_step_promotion_and_live_ready_byte_identical(env):
    # results/ladder_route_d_prereg.md: the rows as the code before route (d) wrote them (tests/fixtures/
    # ladder_route_d_before.json), every field but route_d, the header, counts, items and A4's promotions
    data, results = env
    commits = route_d_scene(env)
    write(data, "reports/forward/power.json", {"rows": list(POWER_ROWS.values())})
    d = ladder.build(data, NOW, results=results, added=added(commits))
    assert rows_without_route_d(d) == BEFORE.read_text(encoding="utf-8").strip()
    assert all(r["route_d"]["status"] in ("would pass", "not yet", "fails") and r["route_d"]["why"] for r in d["rows"])
    rd = {r["id"]: r["route_d"] for r in d["rows"]}
    assert rd["book:stinkbid"]["status"] == "not yet" and rd["book:m4_perps"]["status"] == "not yet"
    assert rd["book:perps_neutral"]["why"].startswith("not unseen") and "no forward record" in rd["pumpfun:P_pool0"]["why"]
    md = ladder.markdown(d)
    table = [ln for ln in md.splitlines() if ln.startswith("| ") and "| candidate |" not in ln][:len(d["rows"])]
    assert "route (d), Schatten, nicht entschieden |" in md and len(table) == len(d["rows"])
    assert all(ln.count(" | ") == 6 and ln.rstrip(" |").rsplit(" | ", 1)[1].split(" ", 1)[0].rstrip(":") in ("would", "not", "fails")
               for ln in table)
    assert "\u2014" not in md


def test_the_upbit_book_is_a_candidate_on_step_1_and_no_other_row_moves(env):
    # results/event_books_leak_prereg.md: every other row the same with and without it, on every kind of candidate
    data, results = env
    commits = {**route_d_scene(env), "upbit_fade_prereg.md": (ts("2026-12-24"), "u1"),
               "upbit_listing_fade.md": (ts("2026-12-23"), "u0")}
    for f in ("upbit_fade_prereg.md", "upbit_listing_fade.md"):
        (results / f).write_text("# x (pre-registration)\n", encoding="utf-8")
    write(data, "reports/forward/power.json", {"rows": list(POWER_ROWS.values())})
    write(data, "reports/leak/latest.json", {"results": [{"kind": "book", "name": "smallaccount small50_tsmom1", "ok": True},
                                                         {"kind": "book", "name": "upbit_fade", "ok": True}]})
    before = {r["id"]: r for r in ladder.build(data, NOW, results=results, added=added(commits))["rows"]}
    fw = json.loads((data / "reports/forward/latest.json").read_text(encoding="utf-8"))
    fw["books"].append({"kind": "book", "name": "upbit_fade", "label": "Upbit listing fade", "days": 0, "status": "early",
                        "events": {"seen": 0, "entered": 0}, "gate7": {"trades": 0, "trades_needed": 40}})
    write(data, "reports/forward/latest.json", fw)
    after = {r["id"]: r for r in ladder.build(data, NOW, results=results, added=added(commits))["rows"]}
    r = after.pop("book:upbit_fade")
    assert after == before and len(before) > 10
    assert r["step"] == 1 and r["prereg_file"].endswith("/upbit_fade_prereg.md") and r["benchmark"] == "0"
    assert r["history"] == "research/lab/results/upbit_listing_fade.md" and r["open"] == ["prereg_date"]
    two = {x["id"]: x for x in r["steps"]["2"]}
    assert two["leak"]["ok"] and two["late"]["value"] == ladder.NO_RECORD                 # its own check, no record yet
    assert {x["id"]: x["value"] for x in r["steps"]["3"]}["days"] == "0 of 30 days"
    assert r["route_d"]["status"] == "fails" and "no forward record" in r["route_d"]["why"]
    # after its first event the date of its registration is checked against it
    fw["books"][-1]["since"] = "2027-01-05"
    write(data, "reports/forward/latest.json", fw)
    r = {x["id"]: x for x in ladder.build(data, NOW, results=results, added=added(commits))["rows"]}["book:upbit_fade"]
    assert r["open"] == [] and r["step"] == 1


def test_the_event_books_leak_checks_carry_the_names_the_ladder_asks_for():
    from lab.leak import checks
    for n in checks.EVENT_BOOKS:
        rep = {"leak_report": [{"kind": "book", "name": n, "ok": False, "why": "leak: x"}], "pf": None}
        c = {"kind": "book", "name": n, "family": "hand", "leak_name": ladder.LEAK_NAMES.get(n)}
        assert n in ladder.PREREG and ladder.leak_cond(c, rep)["value"] == "leak: x"


def rd(env, name: str, row: dict | None = None, fwd: dict | None = None, kind: str = "book", **c) -> dict:
    data, results = env
    commits = forward_books(env)
    for f in M4_COMMITS:
        (results / f).write_text("# x\n", encoding="utf-8")
    ctx = {"power": {name: row} if row is not None else {}, "fwd": fwd or {}, "results": results,
           "added": added({**commits, **M4_COMMITS}), "now": NOW}
    return ladder.route_d({"name": name, "kind": kind, "prereg": c.pop("prereg", name), "source": "book", **c}, ctx)


def test_route_d_f1_needs_its_fixed_sample_in_fills_at_the_current_rate(env):
    x = rd(env, "stinkbid", POWER_ROWS["stinkbid"])
    # 474.2366 days at 0.25382 fills a day: 121 fills; 106 more at 15 / 19 a day = 134.3 days after 2026-12-20
    assert x["status"] == "not yet" and x["text"] == "not yet (needs 134 days at the current rate)"
    assert abs(x["days_left"] - 106 / (15 / 19)) < 1e-9 and x["by"] == "2027-05-04"
    assert "121 fills" in x["why"] and "about 258 days" in x["why"]
    x = rd(env, "stinkbid", {**POWER_ROWS["stinkbid"], "fills": 0})
    assert x["status"] == "not yet" and "no rate" in x["text"] and x["days_left"] is None


def test_route_d_fails_without_an_unseen_record_or_a_sample_size(env, monkeypatch):
    assert rd(env, "stinkbid", None)["status"] == "fails"
    x = rd(env, "stinkbid", {**POWER_ROWS["stinkbid"], "since": "2026-12-01"})     # its pre-registration's day
    assert x["status"] == "fails" and x["why"] == "not unseen: the record starts 2026-12-01, its pre-registration 2026-12-01"
    monkeypatch.setitem(ladder.ROUTE_D_CHANGES, "stinkbid", "2026-12-05")
    assert "last parameter change 2026-12-05" in rd(env, "stinkbid", POWER_ROWS["stinkbid"])["why"]
    monkeypatch.delitem(ladder.ROUTE_D_CHANGES, "stinkbid")
    x = rd(env, "stinkbid_cb", POWER_ROWS["stinkbid_cb"])
    assert x["status"] == "fails" and x["why"].startswith("no validated Sharpe above 0")
    assert "no pre-registration known" in rd(env, "tsmom", {**POWER_ROWS["m4_perps"], "name": "tsmom"})["why"]
    data, results = env
    ctx = {"power": None, "fwd": {}, "results": results, "added": added(), "now": NOW}
    assert ladder.route_d({"name": "x", "kind": "book"}, ctx)["why"] == "no reports/forward/power.json"


def test_route_d_judges_one_test_at_the_sample_size_then_waits_for_the_e_value_after_it(env):
    full = {**POWER_ROWS["m4_perps"], "days": 4458, "sharpe_fwd": 0.5}
    g7 = {"m4_perps": {"gate7": {"trades": 3000}}}
    x = rd(env, "m4_perps", POWER_ROWS["m4_perps"], {"m4_perps": {"gate7": {"trades": 12}}})
    assert x["status"] == "not yet" and x["days_left"] == 4458 - 20 and "about 7,982 days" in x["why"]
    assert rd(env, "m4_perps", {**full, "days": 4457}, g7)["days_left"] == 1
    # t = 0.5 sqrt(4458 / 365) = 1.747 at least 1.645; 0.45 gives 1.573
    x = rd(env, "m4_perps", full, g7)
    assert x["status"] == "not yet" and x["text"] == "not yet" and "single test passed (t 1.75" in x["why"]
    assert "not in reports/forward/power.json yet" in x["why"]
    x = rd(env, "m4_perps", {**full, "sharpe_fwd": 0.45}, g7)
    assert x["status"] == "fails" and x["why"].startswith("single test failed: t 1.57 below 1.645")
    assert rd(env, "m4_perps", {**full, "e_edge_after": 12.0}, g7)["status"] == "not yet"
    x = rd(env, "m4_perps", {**full, "e_edge_after": 25.0}, g7)
    assert x["status"] == "would pass" and x["text"] == "would pass"
    x = rd(env, "m4_perps", full, {"m4_perps": {"gate7": {"trades": 20}}})        # 20 of 30 trades: 10 more at 20 / 4458
    assert x["status"] == "not yet" and round(x["days_left"]) == 2229
    assert "no trade count" in rd(env, "m4_perps", full)["why"]                     # fails closed at its days


def test_route_d_reads_a_factory_shadow_by_its_key(env):
    data, results = env
    ctx = {"power": {SPEC_ID: POWER_ROWS[SPEC_ID]}, "fwd": {}, "results": results, "added": added(), "now": NOW}
    x = ladder.route_d({"name": f"weekly {SPEC_ID} low vol", "kind": "shadow", "prereg": "weekly", "source": "weekly",
                        "key": SPEC_ID}, ctx)
    assert x["status"] == "not yet" and x["days_left"] == 3015 - 19 and "no trade count" in x["why"]


@pytest.mark.skipif(not Path("/data/reports/forward/power.json").exists(), reason="the lab's data folder is not mounted")
def test_the_labs_data_shows_route_d_with_a_reason_for_every_candidate():
    d = ladder.build(Path("/data"))
    assert d["rows"] and all(r["route_d"]["status"] in ("would pass", "not yet", "fails") and r["route_d"]["why"]
                             for r in d["rows"])


def test_route_d_stored_commit_days_match_git_and_cover_every_preregistration():
    # the lab server has no git: route (d) reads ROUTE_D_COMMITTED there, each the file's first commit day
    assert {f for f, _ in ladder.PREREG.values()} <= set(ladder.ROUTE_D_COMMITTED)
    got = {f: ladder.git_added(ladder.RESULTS / f) for f in ladder.ROUTE_D_COMMITTED}
    if not any(got.values()):
        pytest.skip("no git in this checkout")
    assert {f: ladder._day(a[0] * 1000) for f, a in got.items()} == ladder.ROUTE_D_COMMITTED


def test_route_d_without_git_reads_the_stored_commit_day(env):
    data, results = env
    (results / "stinkbid_f1_prereg.md").write_text("# F1 (pre-registration)\n", encoding="utf-8")
    ctx = {"power": {"stinkbid": POWER_ROWS["stinkbid"]}, "fwd": {}, "results": results, "added": lambda p: None,
           "now": NOW}
    c = {"name": "stinkbid", "kind": "book", "prereg": "stinkbid", "source": "book"}
    assert ladder.prereg_day(c, ctx) == "2026-12-01" and ladder.route_d(c, ctx)["status"] == "not yet"


# ---------------------------------------------------------------- stopped records (results/stopped_records_prereg.md)

def test_a_stopped_collector_ends_the_record_at_its_last_trade_and_no_number_moves(env):
    data, results = env
    rows = pf_rows("P_pool0_wait", "2026-10-25", 14, 0.02) + pf_rows("P_pool0", "2026-10-25", 14, 0.25, seed=2)
    pf_data(data, results, rows)
    on = pf_run(env)
    assert ladder.markdown(ladder.build(data, NOW, results=results, added=added(PF_COMMITS))).count("stopped since") == 0
    pf_data(data, results, rows, running=False)
    off = pf_run(env)
    for rule in ("P_pool0_wait", "P_pool0"):
        a, b = on[f"pumpfun:{rule}"], off[f"pumpfun:{rule}"]
        x, y = a["pumpfun"], b["pumpfun"]
        assert x["days_record"] > 25 and 13 < y["days_record"] < 14.1               # to 11-07, not to NOW
        assert "stopped" not in x and y["stopped"] == b["stopped"] == "2026-11-07"
        assert x["to_power"] is not None and y["to_bar"] is None and y["to_power"] is None
        moved = {"days_record", "to_bar", "to_power", "stopped"}
        assert {k: v for k, v in x.items() if k not in moved} == {k: v for k, v in y.items() if k not in moved}
        assert a["steps"] == b["steps"] and (a["step"], a["next"], a["missing"]) == (b["step"], b["next"], b["missing"])
    md = ladder.markdown(ladder.build(data, NOW, results=results, added=added(PF_COMMITS)))
    assert [ln for ln in md.splitlines() if ln.startswith("| P_pool0 |")][-1].endswith("| stopped since 2026-11-07 |")
    assert off["pumpfun:E_d0_x1"]["pumpfun"].get("stopped") is None                 # no realistic entry: nothing to stop


def test_the_job_switched_off_stops_the_rules_at_once_and_a_quiet_rule_goes_on(env):
    data, results = env
    pf_data(data, results, pf_rows("P_pool0_wait", "2026-10-25", 14, 0.02))         # no trade since 11-07, others have
    x = pf_run(env)["pumpfun:P_pool0_wait"]["pumpfun"]
    assert "stopped" not in x and x["days_record"] > 25 and x["to_power"] is not None
    write(data, "_health/jobs.json", {"jobs": [{"name": "pumpfun-rt-realistic", "enabled": False, "state": "disabled"}]})
    assert pf_run(env)["pumpfun:P_pool0_wait"]["pumpfun"]["stopped"] == _day(NOW / 1000 - 3600)


def test_a_stopped_book_and_shadow_need_no_days_and_keep_their_status(env):
    data, results = env
    commits = {**forward_books(env), **M4_COMMITS}
    m4s2_books(data, results)
    write(data, "reports/forward/power.json", {"rows": [POWER_ROWS["m4_perps"]]})
    row = {"kind": "book", "name": "m4_perps", "since": "2026-10-31", "days": 20, "gate7": {"trades": 9}}
    write(data, "reports/forward/latest.json", {"books": [row]})
    journal(data, "paper/m4_perps/journal.csv", 20)
    a = run(env, commits)["book:m4_perps"]
    assert "days at the current rate" in a["route_d"]["text"] and "stopped" not in a
    write(data, "reports/forward/latest.json", {"books": [{**row, "paused": "2026-11-15"}]})   # paused, its rows go on
    b = run(env, commits)["book:m4_perps"]
    assert b["stopped"] == "2026-11-15" and b["steps"]["3"][0]["value"] == "15 of 30 days, stopped since 2026-11-15"
    assert b["route_d"]["status"] == a["route_d"]["status"] == "not yet" and b["route_d"]["days_left"] is None
    assert b["route_d"]["text"] == "not yet (stopped since 2026-11-15)" and b["route_d"]["by"] is None
    assert "current rate" not in b["route_d"]["why"] and "about" not in b["route_d"]["why"]
    assert (b["step"], b["missing"], b["steps"]["2"]) == (a["step"], a["missing"], a["steps"]["2"])


def test_the_labs_data_shows_the_stopped_pumpfun_record():
    root = notify.data_root()
    if not (root / ladder.PF_LEDGER).exists():
        pytest.skip("no lab data here")
    from lab.ops import stopped
    if not stopped.pumpfun(stopped.read(root, notify.clock_ms())):
        pytest.skip("the collector runs again")
    x = ladder.pf_context(root, notify.clock_ms())["rules"]["P_pool0"]
    assert x["days_record"] < 60 and x["to_power"] is None and x["stopped"] >= "2026-12-01"
