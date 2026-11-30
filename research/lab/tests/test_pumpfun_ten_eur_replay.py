"""The P3 and R2 pump.fun books replayed from their kept ledger rows (results/ten_eur_replay_prereg.md): the stale,
tainted and restart rows dropped before sizing, every stake recomputed from the replayed wallet, a P3 book that
cannot pay stops, R2's top-up, never below 0; and the weekly paper line, where a 10 EUR book whose lower end per entry
minus P2's gap is not above 0, or whose wallet cannot pay, adds nothing. No network, no wallet.

Run from research/lab:  python -m pytest tests/test_pumpfun_ten_eur_replay.py
"""

from __future__ import annotations

import pytest

from lab.ops import weekly
from lab.pumpfun_rt import curve as C
from lab.pumpfun_rt import realistic as R
from test_pumpfun_rt import T0
from test_weekly import page_text, paper_line, root, ten_book, write  # noqa: F401 - the fixture

DAY = 86_400_000
TEN = (("P_pool0_10eur", "P_pool0"),)
SMALL = (("P_pool5_top30t_sw10o2n", "P_pool5_top30t", 0.10, 2, False),)


def led(i, ret, stake, rule="P_pool0_10eur", **kw):
    t = T0 + DAY + i * 60_000
    return {"rule": rule, "mint": f"m{i}", "signal_ms": str(t), "land_ms": str(t + 5_000),
            "exit_signal_ms": str(t + 9_000), "exit_ms": str(t + 10_000), "hold_s": "5.0", "ret": str(ret),
            "stake_sol": str(stake), "pnl_sol": str(ret * stake), "exit_why": "take", **kw}


def keys(monkeypatch, rows):
    monkeypatch.setattr(R, "STALE_KEYS", frozenset(R.stale_key(r) for r in rows))


def state(name, w):
    return {"paper_wallets": {name: w.to_json()}}


# ---------------------------------------------------------------- P3

def test_a_stale_winner_in_the_middle_is_replayed_out_not_subtracted(monkeypatch):
    # as the collector ran it: 0.109 SOL, +10 % at 0.05, the stale +200 % at 0.05 (0.214 SOL), -50 % at half of it
    # 0.10 (0.164), +10 % at 0.05 (the brake halves it at 23 % down): 0.169 SOL; less the stale +0.10 after the fact
    # 0.069 SOL
    rows = [led(0, 0.10, 0.05), led(1, 2.0, 0.05), led(2, -0.5, 0.10), led(3, 0.10, 0.05)]
    keys(monkeypatch, rows[1:2])
    st = state("P_pool0_10eur", R.TenWallet(pnl_l=int(0.060 * C.LAMPORTS), since_ms=T0, n=4))
    r = R.ten_status(st, rows, [], 90.0, {"pass": True}, T0 + 2 * DAY, ten=TEN)[0]
    # replayed: +10 % at 0.05 (0.114), -50 % at 0.05 (0.089, half of 0.114 floored is still 0.05), +10 % at 0.05
    assert r["sol"] == pytest.approx(0.094) and r["pnl_sol"] == pytest.approx(-0.015)
    assert r["trades"] == 3 and r["stale"] == 1 and r["stale_sol"] == pytest.approx(0.10) and r["unpaid"] == 0
    assert r["eur"] == pytest.approx(0.094 * 90.0) and r["can_pay"]
    # the same replay with every row kept is the collector's wallet
    w = R.ten_status(st, rows, [], 90.0, {"pass": True}, T0 + 2 * DAY, ten=TEN, skip_stale=False)[0]
    assert w["sol"] == pytest.approx(0.169) and w["trades"] == 4
    md = "\n".join(R.ten_md([r], 90.0))
    assert "0.0940" in md and "ten_eur_replay_prereg.md" in md


def test_a_book_that_cannot_pay_stops_and_never_goes_below_0():
    # -90 % at 0.05 leaves 0.064 SOL, under what one trade needs (0.05 with 30 % room, the reserve, the rent):
    # the winners after it are not paid; a loss beyond the stake (-300 %) is cut to what the wallet holds
    rows = [led(0, -0.9, 0.05), led(1, 3.0, 0.05), led(2, 1.0, 0.05)]
    st = state("P_pool0_10eur", R.TenWallet(pnl_l=int(0.155 * C.LAMPORTS), since_ms=T0, n=3))
    r = R.ten_status(st, rows, [], 90.0, {"pass": True}, T0 + 2 * DAY, ten=TEN)[0]
    assert r["sol"] == pytest.approx(0.064) and r["trades"] == 1 and r["unpaid"] == 2 and not r["can_pay"]
    deep = R.ten_status(st, [led(0, -3.0, 0.05)], [], 90.0, {"pass": True}, T0 + 2 * DAY, ten=TEN)[0]
    assert deep["sol"] == pytest.approx(0.0) and deep["sol"] >= 0


def test_a_failed_buy_costs_its_fee_only_while_the_book_can_pay():
    rows = [led(0, -0.9, 0.05)]
    t = T0 + DAY
    fails = [{"rule": "P_pool0_10eur", "mint": "f0", "signal_ms": str(t - 1_000), "land_ms": str(t - 500),
              "why": "simulation failed", "pnl_sol": "-0.001"},
             {"rule": "P_pool0_10eur", "mint": "f1", "signal_ms": str(t + DAY), "land_ms": str(t + DAY),
              "why": "simulation failed", "pnl_sol": "-0.001"}]
    st = state("P_pool0_10eur", R.TenWallet(since_ms=T0))
    r = R.ten_status(st, rows, fails, 90.0, {"pass": True}, T0 + 3 * DAY, ten=TEN)[0]
    assert r["sol"] == pytest.approx(0.109 - 0.001 - 0.045) and r["failed"] == 1


def test_the_replay_follows_from_the_kept_rows():
    rows = [led(i, 0.3 if i % 3 else -0.4, 0.05) for i in range(40)]
    res = R.replay(rows, [], R.TenWallet(), R.small_cfg(R.TEN_SHARE, R.TEN_OPEN, R.TEN_BRAKE))
    w = res["wallet"]
    assert w.start_l + w.pnl_l == pytest.approx(R.TEN_SOL * C.LAMPORTS + sum(
        float(p["pnl_sol"]) * C.LAMPORTS for p in res["paid"]), abs=len(rows))
    assert any(float(p["stake_sol"]) > 0.05 for p in res["paid"])          # the stakes grew with the wallet
    for p in res["paid"]:
        assert float(p["pnl_sol"]) == pytest.approx(float(p["ret"]) * float(p["stake_sol"]), abs=1e-9)


# ---------------------------------------------------------------- R2

def test_r2_replays_without_the_stale_rows_and_tops_up_as_the_collector(monkeypatch):
    rule = SMALL[0][0]
    rows = [led(0, 1.0, 0.05, rule=rule), led(1, 5.0, 0.10, rule=rule), led(2, -1.0, 0.15, rule=rule)]
    keys(monkeypatch, rows[1:2])
    st = {"paper_wallets": {rule: {"start_l": int(0.55 * C.LAMPORTS), "pnl_l": int(0.4 * C.LAMPORTS), "n": 3,
                                   "refills": 0}}}
    old = R.small_status(st, 90.0, small=SMALL, stale_=R.stale_by_book(rows))[0]
    assert old["sol"] == pytest.approx(0.45)                               # 0.95 less the stale 0.50 after the fact
    r = R.small_status(st, 90.0, small=SMALL, ledger=rows, failed=[])[0]
    # 0.55: +100 % at 10 % (0.05, 0.60), -100 % at 10 % of 0.60 (0.06, 0.54)
    assert r["sol"] == pytest.approx(0.54) and r["trades"] == 2 and r["stale"] == 1 and r["refills"] == 0
    poor = [led(100 + i, -0.9, 0.05, rule=rule) for i in range(12)]
    p = R.small_status(st, 90.0, small=SMALL, ledger=poor, failed=[])[0]
    assert p["sol"] >= 0 and p["refills"] >= 1 and p["trades"] == 12


# ---------------------------------------------------------------- the weekly paper line

def test_a_band_below_0_after_p2s_gap_adds_0_eur(root):  # noqa: F811 - the fixture
    # lower end -1.0 % a trade, P2's gap +8.8 points: "keins", 0 EUR, named
    ten_book(root, 0.2, lo=-0.010, gap=8.8)
    t = page_text(root)
    line = paper_line(t)
    assert "+0,00 € im Monat aus 0 Büchern" in line and "P_grow_10eur" not in line
    assert "1 keins nach P2s Lücke oder ohne zahlbares Wallet (P_grow_10eur)" in t
    # positive but not past the gap: 0.0074 - 0.088 < 0
    ten_book(root, 5.9, lo=0.0074, gap=8.8)
    assert "+0,00 € im Monat aus 0 Büchern" in paper_line(page_text(root))


def test_a_negative_or_unpayable_wallet_never_adds_money(root):  # noqa: F811 - the fixture
    pf = {"gap": 8.8, "cap": 0.05, "share": 0.25, "sol_eur": 65.0}
    for sol, lo, pay in ((-3.468, -0.0097, False), (-3.468, 0.2, None), (0.0, 0.2, None), (0.06, 0.2, False)):
        p3 = {"book": "P_pool0_10eur", "sol": sol, "trades": 3246, "band": [lo, 0.02], "days": 31.3}
        if pay is not None:
            p3["can_pay"] = pay
        c = weekly.paper_month({"name": "P_pool0_10eur", "value": sol, "currency": "SOL", "p3": p3}, pf, {}, None)
        assert c["kind"] == "none" and c.get("eur", 0.0) == 0.0, (sol, lo, c)
    ten_book(root, -3.468, lo=0.2, gap=8.8)
    line = paper_line(page_text(root))
    assert "+0,00 € im Monat aus 0 Büchern" in line and "zum Ziel fehlen 180,00 €" in line


def test_a_stake_cut_to_the_coins_depth_stays_cut():
    # the sizing rounds down to 0.01 SOL: 0.0337 was cut to MAX_IMPACT of the depth, whatever the replayed wallet;
    # a whole 0.06 was the sizing's and follows the replayed wallet (0.17585 SOL, half of it floored: 0.08)
    rows = [led(0, 1.0, 0.05), led(1, 0.5, 0.0337), led(2, 0.5, 0.06)]
    res = R.replay(rows, [], R.TenWallet(), R.small_cfg(R.TEN_SHARE, R.TEN_OPEN, R.TEN_BRAKE))
    assert [round(float(p["stake_sol"]), 4) for p in res["paid"]] == [0.05, 0.0337, 0.08]
