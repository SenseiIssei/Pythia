"""results/m4_empty_day_prereg.md: m4_perps, m4_hl_small and m4_hl_5x5 keep what they hold on a day without candidates.
Synthetic rows only. Run from research/lab: python -m pytest tests/test_m4_empty_day.py
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.experiments import xs_daily as xs
from lab.paper import hl_live, m4_hl_5x5, m4_hl_small as hs, m4_ls as m4, m4_perps as mp

DAY = xs.DAY_US
NOW = 100 * DAY + 6 * 3_600_000_000                     # 06:00 UTC: yesterday is day 99
SYMS = [f"C{j:02d}USDT" for j in range(30)]
HEALTH = Path(__file__).resolve().parents[2] / "ops" / "system_health.sh"


class Flat:
    """A model that scores a coin by its first feature."""
    def predict(self, X):
        return np.asarray(X)[:, 0].astype(float)


@pytest.fixture
def lab(monkeypatch, tmp_path):
    """lab(book, through, listed): the book's main as its job finds it, perp rows through day `through` and `listed`
    coins on its exchange; returns (run, folder, signals written)."""
    keep = {k: getattr(hs, k) for k in ("NAME", "CONFIG", "START_USD", "DIR", "VARIANT")}
    signals: list[dict] = []

    def make(book: str, through: int, listed: int = 30):
        rng = np.random.default_rng(0)
        n = 100 * len(SYMS)
        there = pl.col("day") <= through * DAY
        E = pl.DataFrame({"day": np.repeat(np.arange(100, dtype=np.int64) * DAY, len(SYMS)), "symbol": SYMS * 100,
                          "perp": SYMS * 100, "perp_adv28": np.tile(np.linspace(9e7, 1e7, len(SYMS)), 100),
                          "fund7_raw": np.zeros(n), **{c: rng.uniform(size=n) for c in xs.FEATURES}}
                         ).with_columns(perp=pl.when(there).then(pl.col("perp")),
                                        perp_adv28=pl.when(there).then(pl.col("perp_adv28")))
        net = {"exchangeInfo": {"symbols": [{"symbol": s, "contractType": "PERPETUAL", "status": "TRADING",
                                             "quoteAsset": "USDT"} for s in SYMS]},
               "ticker/bookTicker": [{"symbol": s, "bidPrice": "99.99", "askPrice": "100.01"} for s in SYMS],
               "premiumIndex": [{"symbol": s, "lastFundingRate": "0.0001"} for s in SYMS],
               "fundingInfo": [{"symbol": s, "fundingIntervalHours": 8} for s in SYMS]}
        monkeypatch.setattr(m4, "get", lambda url: net[url.split("/v1/")[1]] if "fundingRate" not in url else [])
        monkeypatch.setattr(m4, "live_panel", lambda d: (E, {"funding_fresh": True, "perp_day": None}))
        monkeypatch.setattr(m4, "model_for", lambda E, d, cfg=None, name="": (Flat(), {"decision_day": 98 * DAY}))
        monkeypatch.setattr(m4.time, "time_ns", lambda: NOW * 1000)
        coins = [s[:-4] for s in SYMS[:listed]]
        ctx = [{"universe": [{"name": c, "szDecimals": 3} for c in coins]},
               [{"midPx": "100", "funding": "0", "impactPxs": ["99.99", "100.01"]} for _ in coins]]
        monkeypatch.setattr(hs, "post", lambda body: ctx if body["type"] == "metaAndAssetCtxs" else [])
        monkeypatch.setattr(hs, "l2_book", lambda coin: None)
        monkeypatch.setattr(mp, "fetch_listing", lambda: {c: f"PF_{c}USD" for c in coins})
        monkeypatch.setattr(mp, "listing_for", lambda cached, now_ms: ({c: f"PF_{c}USD" for c in coins}, {}, "live"))
        monkeypatch.setattr(mp, "save_signal", lambda name, sig, now_us: signals.append(sig))
        folder = tmp_path / book
        if book == "m4_perps":
            monkeypatch.setattr(mp, "DIR", folder)
            return (lambda: mp.main([])), folder, signals
        for k, v in keep.items():
            monkeypatch.setattr(hs, k, v)
        monkeypatch.setattr(m4_hl_5x5, "DIR", folder)
        monkeypatch.setattr(hs, "DIR", folder)
        return (lambda: (m4_hl_5x5 if book == "m4_hl_5x5" else hs).main([])), folder, signals

    return make


def files(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


BOOKS = {"m4_perps": 20, "m4_hl_small": 20, "m4_hl_5x5": 10}


@pytest.mark.parametrize("book", BOOKS)
@pytest.mark.parametrize("through,listed,why", [(96, 30, "only 0 perps scoreable"), (99, 9, "only 9 of 30 scoreable")])
def test_a_day_without_candidates_changes_nothing_and_does_not_fail(lab, capsys, book, through, listed, why):
    run, folder, signals = lab(book, 99)
    assert run() == 0
    st = json.loads((folder / "state.json").read_text())
    assert len(st["weights"] if book == "m4_perps" else st["units"]) == BOOKS[book]
    before, n = files(folder), len(signals)
    run, folder, signals = lab(book, through, listed)
    for _ in range(4):                                  # the care script counts failures from 3
        assert run() == 0
    assert files(folder) == before and len(signals) == n
    assert why in capsys.readouterr().err


@pytest.mark.parametrize("book", ["m4_hl_small", "m4_hl_5x5"])
def test_a_wanted_close_still_runs_without_candidates(lab, book):
    run, folder, _ = lab(book, 99)
    assert run() == 0
    (folder / "GO_FLAT").write_text("")
    run, folder, _ = lab(book, 96)
    assert run() == 0
    st = json.loads((folder / "state.json").read_text())
    assert st["units"] == {} and (folder / "journal.csv").read_text().count("\n") == 3


def test_a_stopped_book_still_ends_flat(lab):
    run, folder, _ = lab("m4_hl_small", 99)
    assert run() == 0
    f = folder / "state.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "stopped": True}))
    run, folder, _ = lab("m4_hl_small", 96)
    assert run() == 0 and json.loads(f.read_text())["units"] == {}


@pytest.mark.parametrize("book", BOOKS)
@pytest.mark.parametrize("through", [99, 98, 97])
def test_a_day_in_reach_is_traded_as_before(lab, book, through):
    run, folder, _ = lab(book, through)
    assert run() == 0
    st = json.loads((folder / "state.json").read_text())
    assert len(st["weights"] if book == "m4_perps" else st["units"]) == BOOKS[book]
    if book != "m4_perps":
        o = json.loads(next((folder / "orders").iterdir()).read_text())
        assert o["decision_day"] == f"1970-04-{through - 89:02d}"


def test_the_limit_is_where_buffer_target_stops_choosing():
    c = pl.DataFrame({"perp": SYMS, "score": [float(-j) for j in range(30)]})
    for k in (5, 10):
        for n in (2 * k - 1, 2 * k):
            stops = m4.buffer_target(c.head(n), {}, cfg={"k": k, "exit_frac": 0.5}) == {}
            assert (m4.too_few(c, c.head(n), k, "X") is not None) is stops
    assert m4.too_few(c.head(19), c.head(19), 5, "X") and m4.too_few(c.head(20), c.head(20), 5, "X") is None


def test_hl_live_sends_nothing_new_on_a_book_that_kept_still():
    now_ms = NOW // 1000
    why = hl_live.book_problem({"last_run_ms": now_ms - 86_400_000, "units": {"C00": 1.0}}, now_ms)
    assert why and "nothing new sent" in why
    assert why.startswith(hl_live.SOFT_REASONS) and not why.startswith(hl_live.CLOSE_REASONS), "it starts no close"


@pytest.mark.skipif(os.name == "nt", reason="needs a POSIX bash")
def test_the_health_check_names_the_three_books_and_their_hour():
    text = HEALTH.read_text(encoding="utf-8")
    books = next(x for x in text.splitlines() if x.strip().startswith("for b in tsmom "))
    assert all(f" {b} " in books for b in BOOKS)
    case = next(x.strip() for x in text.splitlines() if x.strip().startswith("case $b in"))
    due = {b: subprocess.run(["bash", "-c", f"b={b}; due=4\n{case}\necho $due"], capture_output=True, text=True).stdout.strip()
           for b in ("m4_ls", "tsmom", "tsmom_top20", "picks_ls_v2", *BOOKS)}
    assert due == {"m4_ls": "6", "tsmom": "4", "tsmom_top20": "5", "picks_ls_v2": "6", "m4_perps": "6",
                   "m4_hl_small": "7", "m4_hl_5x5": "7"}
