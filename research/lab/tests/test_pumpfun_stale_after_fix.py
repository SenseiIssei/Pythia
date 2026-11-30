"""Stale pool state fills after the fix (results/pumpfun_stale_after_fix_prereg.md): the shadow fills on the read since
its first start with the fix; the readers skip only the fix's keys of rows closed before that start."""

import csv
import math

import pytest

from lab.ops import ladder as L
from lab.pumpfun_rt import curve as C
from lab.pumpfun_rt import realistic as R
from lab.pumpfun_rt import stale_after as S

START = 1794816297514                                     # 2026-11-16 08:04:57 UTC, the first close after the start

# PushCoin, P_pool0, 2026-11-22 (ledger row closed after the start, in the fix's keys): migrated with one pool trade
# in its slot; the collector's read 39 slots and 0.45 s later; the buy landed 2 s after the signal with no pool trade
# between. The old engine would have filled at 6.1e-7 SOL a token unit, the shadow filled at the read's 4.47e-6.
PUSH = {"rule": "P_pool0", "mint": "push", "signal_ms": "1795311611848", "land_ms": "1795311613848",
        "exit_signal_ms": "1795311690218", "exit_ms": "1795311691462", "exit_why": "stop",
        "entry_price": "4.470781950867735e-06", "stake_sol": "0.05", "pnl_sol": "-0.02163105", "ret": "-0.432621",
        "hold_s": "77.614"}
READ = {"t": 1795311612395, "slot": 472359966, "pb": 63168343728767, "pq": 263045003953, "vq": 15830937778}
LAST = {"t": 1795311611948, "slot": 472359927, "buy": True, "base": 36106131625228, "quote": 17967115097,
        "pb": 206900000000000, "pq": 67405853768, "vq": 17584505288, "lpb": 2, "pfb": 93, "cfb": 30}
TRADES = [(1795311611948, 472359927), (1795311622507, 472359982)]


def test_the_real_row_meets_g1s_rule_but_filled_on_the_read():
    from lab.pumpfun_rt import reconcile_g1 as G
    assert G.stale_fill(PUSH, (READ["t"], READ["slot"]), TRADES)
    w = S.where(PUSH, READ, LAST)
    assert w["where"] == S.READ
    assert w["p_read"] == pytest.approx(float(PUSH["entry_price"]), rel=1e-9)
    assert w["p_trade"] == pytest.approx(6.106e-7, rel=1e-3)
    assert S.classify([PUSH], {"push": READ}, {"push": TRADES}, {"push": LAST})[0]["where"] == S.READ


def test_a_fill_on_the_trades_state_and_a_tie():
    sl = int(0.05 * C.LAMPORTS)
    pt = S.price(sl, S.after_trade(LAST), S.fee_of(LAST))
    assert S.where(PUSH | {"entry_price": str(pt)}, READ, LAST)["where"] == S.TRADE
    same = READ | {"pb": LAST["pb"] - LAST["base"], "pq": LAST["pq"] + LAST["quote"], "vq": LAST["vq"]}
    assert S.where(PUSH, same, LAST)["where"] == S.UNDECIDED
    assert S.where(PUSH, READ, None)["where"] == S.UNDECIDED and S.where(PUSH | {"stake_sol": ""}, READ, LAST)[
        "where"] == S.UNDECIDED


def test_a_row_closed_after_the_fixs_start_is_not_stale(monkeypatch):
    # red before: realistic.stale skipped every key of the fix's file, the 755 rows closed after the start included
    monkeypatch.setattr(R, "STALE_KEYS", frozenset({R.stale_key(PUSH)}))
    assert not R.stale(PUSH)
    assert R.FRESH_FROM_MS == START
    before = PUSH | {"exit_ms": str(START - 1)}
    assert R.stale(before)                                # the same key closed before the start: still skipped
    assert R.stale_by_book([PUSH, before]) == {"P_pool0": (1, pytest.approx(-0.02163105))}
    es, bad, old = L.pf_entries([PUSH, before], [], 0)
    assert len(es) == 1 and old == 1 and es[0][1] == pytest.approx(-0.432621)


def test_starts_and_the_window_from_the_ledger(tmp_path):
    p = tmp_path / "ledger.csv"
    cols = list(S.COLS)
    t = S.FROM_MS + 3_600_000
    rows = [PUSH | {"signal_ms": t, "exit_ms": t + 1, "land_ms": t},
            {"rule": "P_pool0", "exit_why": "restart", "signal_ms": t},
            {"rule": "P_cmig_model_ideal", "signal_ms": t + 5, "exit_ms": t + 10, "ret": "0.1"},
            PUSH | {"signal_ms": t + 20, "exit_ms": t + 30, "land_ms": t + 21},
            PUSH | {"signal_ms": S.FROM_MS - 1, "exit_ms": t + 40}]
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    got, starts = S.read_rows(p, ["P_pool0"], t + 3_600_000)
    assert starts == [t + 10] and [int(r["signal_ms"]) for r in got] == [t, t + 20]
    assert S.first_start([S.FIX_MS - 5, S.FIX_MS + 7, S.FIX_MS + 9]) == S.FIX_MS + 7 and S.first_start([]) is None
    hits = [dict(got[0], where=S.TRADE), dict(got[1], where=S.READ)]
    tb = S.tables(got, hits, t + 10)
    assert tb["book"][("P_pool0", "before")] == {"rows": 1, "g1": 1, "trade": 1, "read": 0, "undecided": 0,
                                                 "sol": pytest.approx(-0.02163105)}
    assert tb["book"][("P_pool0", "after")]["read"] == 1 and tb["book"][("P_pool0", "after")]["sol"] == 0.0
    day = S._day(t)
    assert tb["day"][day]["rows"] == 2 and tb["day"][day]["g1"] == 2
    assert S.late_reads(got, {"push": {"t": t + 2_010}}) == 1 and S.late_reads(got, {}) == 0


def test_the_report_names_the_cause_and_no_coin():
    hits = [PUSH | {"where": S.READ, "p_trade": 6.1e-7, "p_read": 4.47e-6}]
    res = {"rows": 10, "start": START, "starts": [START], "late": 0, "hits": hits,
           "tables": S.tables([PUSH], hits, START), "keys": {"P_pool0": {"before": (2, 0.5), "after": (1, -0.02)}},
           "pool0": {k: {"entries": 5, "mean": 0.01, "lo": -0.01, "hi": 0.03, "days_traded": 3, "stale": 1,
                         "to_power": 62.0}
                     for k in ("today", "fixed", "all in")}}
    md = S.markdown(res)
    assert "push" not in md and "\u2014" not in md
    assert "| 2026-11-22 | 1 | 1 | 0 | 1 | 0 | +0.0000 |" in md and "2026-11-16 08:04 UTC" in md
    assert not math.isnan(res["pool0"]["fixed"]["mean"])
