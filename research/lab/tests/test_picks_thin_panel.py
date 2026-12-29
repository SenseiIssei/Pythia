"""picks_ls and picks_ls_v2 on a half empty last day (results/picks_thin_panel_prereg.md): the book holds, keeps its due
date and prints why; an ordinary run writes what it wrote before the guard, byte for byte; the study's file times."""

import csv
import hashlib
import json
import os
from datetime import date, datetime, timezone
from types import SimpleNamespace

import numpy as np
import polars as pl
import pytest

from lab.experiments import picks, picks_thin_panel as T
from lab.ops import trial_audit
from lab.paper import picks_ls as book

DAY = picks.DAY_US
LAST = T.day_us(date(2026, 11, 24))
NOW = LAST / 1e6 + 86_400 + 5.5 * 3600      # the 05:30 run of 2026-11-25
N = 60
COINS = [f"C{j:02d}USDT" for j in range(N)]


def panel(last_coins: int, days: int = 30) -> pl.DataFrame:
    """`days` days of N coins, the last one cut to `last_coins`."""
    rng = np.random.default_rng(3)
    d = LAST - DAY * np.arange(days - 1, -1, -1, dtype=np.int64)
    feats = book.FEATURES + book.PERP_FEATURES
    p = pl.DataFrame({"day": np.repeat(d, N), "symbol": COINS * days, "fwd": rng.normal(size=days * N),
                      "label": np.tile(np.arange(N) % 5, days).astype(np.int32),
                      **{f: rng.uniform(size=days * N) for f in feats}})
    return p.filter((pl.col("day") < LAST) | pl.col("symbol").is_in(COINS[-last_coins:]))


class Fit:
    def __init__(self, **kw):
        pass

    def fit(self, X, y, group):
        return self

    def predict(self, X):
        return X[:, 0].astype(float)


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """The book's main() at `now` on a panel, its files in tmp_path; the module's name stands in the test, no network."""
    perps = pl.DataFrame({"day": [LAST] * N, "perp": COINS, "base": [c[:-4] for c in COINS],
                          "adv28": np.linspace(1e8, 1e6, N), "fund_past": [0.0, -1e-4, 1e-4] * (N // 3)})
    price = {c: 1.0 + 0.25 * j for j, c in enumerate(COINS)}

    def get(url):
        if "exchangeInfo" in url:
            return {"symbols": [{"symbol": c, "contractType": "PERPETUAL", "status": "TRADING"} for c in COINS]}
        if "ticker/price" in url:
            return [{"symbol": c, "price": str(p)} for c, p in price.items()]
        return [{"fundingTime": int(NOW * 1000) - 60_000, "fundingRate": "0.0001"}]
    monkeypatch.setattr(book, "DIR", tmp_path)
    monkeypatch.setattr(book, "get", get)
    monkeypatch.setattr(book, "perp_panel", lambda exact=False: perps)
    monkeypatch.setattr(book.lgb, "LGBMRanker", Fit)
    monkeypatch.setenv(book.shadow.ENV, "1")
    week = int(NOW * 1000) - 7 * book.DAY_MS
    (tmp_path / "state.json").write_text(json.dumps({
        "variant": "v", "started": "2026-10-07T00:00:00+00:00", "equity": 10_000.0,
        "positions": {"C00USDT": {"side": "long", "qty": 500.0, "price": 0.98},
                      "C01USDT": {"side": "short", "qty": 400.0, "price": 1.27}},
        "last_run_ms": int(NOW * 1000) - book.DAY_MS, "last_rebalance_ms": week}))

    def go(p, now=NOW):
        monkeypatch.setattr(book, "build", lambda with_perp=False: p)
        monkeypatch.setattr(book, "time", SimpleNamespace(time=lambda: now))
        assert book.main() == 0
        return SimpleNamespace(state=json.loads((tmp_path / "state.json").read_text()), io=capsys.readouterr(),
                               rows=list(csv.DictReader((tmp_path / "journal.csv").open())), dir=tmp_path, week=week)
    return go


def test_a_panel_cut_to_half_holds_the_book_and_the_next_run_tries_again(run):
    r = run(panel(N // 2))
    assert {s: (p["side"], p["qty"]) for s, p in r.state["positions"].items()} == {
        "C00USDT": ("long", 500.0), "C01USDT": ("short", 400.0)}
    assert r.state["last_rebalance_ms"] == r.week and r.state["last_run_ms"] == int(NOW * 1000)
    row = r.rows[-1]
    assert row["rebalanced"] == "False" and row["turnover"] == "0.0" and row["longs"] == row["shorts"] == ""
    # Marked and funded as on any other day: 500 x 0.02 up, 400 x 0.02 up on the short, funding on 500 and 500 USD.
    assert float(row["price_pnl"]) == 18.0 and float(row["funding_pnl"]) == 0.0 and r.state["equity"] == pytest.approx(10_018)
    assert "positions kept" in r.io.err and "2026-11-24 has 30 coins" in r.io.err and "60 at the median" in r.io.err
    assert json.loads(r.io.out)["rebalanced"] is False
    assert not (r.dir / "shadow_m2_lowvol.jsonl").exists()      # no ranking of half a day either
    # The next morning, the day complete: due at once, not a week later.
    r = run(panel(N), NOW + 86_400)
    assert r.rows[-1]["rebalanced"] == "True" and len(r.state["positions"]) == 20
    assert r.state["last_rebalance_ms"] == int((NOW + 86_400) * 1000)
    assert list(r.rows[0]) == list(r.rows[1]) == ["date", "equity", "price_pnl", "funding_pnl", "rebalanced", "turnover",
                                                  "longs", "shorts"]


def test_an_ordinary_day_and_a_day_that_is_not_due(run):
    r = run(panel(N - 5))
    assert r.rows[-1]["rebalanced"] == "True" and len(r.state["positions"]) == 20 and not r.io.err
    r = run(panel(N // 2), NOW + 86_400)        # not due: the panel is not even built, nothing to say
    assert r.rows[-1]["rebalanced"] == "False" and not r.io.err


def test_an_ordinary_run_is_the_old_one_byte_for_byte(run):
    r = run(panel(N))
    assert r.io.out == GOLDEN_ROW and not r.io.err
    assert (r.dir / "journal.csv").read_bytes() == GOLDEN_JOURNAL
    st = (r.dir / "state.json").read_bytes()
    assert hashlib.sha256(st).hexdigest() == GOLDEN_STATE


def test_the_line_is_80_percent_of_the_median_of_the_seven_days_before():
    def days(before, last, gap=1):
        return np.concatenate([np.full(n, LAST - DAY * (len(before) - i + gap - 1)) for i, n in enumerate(before)]
                              + [np.full(last, LAST)])
    assert book.thin_day(days([100] * 7, 80)) is None
    assert "79 coins" in book.thin_day(days([100] * 7, 79))
    # Two thin days in a row do not pull the median down, and an eighth day back does not count.
    assert book.thin_day(days([100] * 5 + [50, 50], 60))
    assert book.thin_day(days([1000] + [100] * 7, 90)) is None
    assert book.thin_day(days([], 30)) is None and book.thin_day(days([100], 30, gap=9)) is None
    # The recorded counts of the twelve rebalances' thin three and their nearest neighbours.
    for last, med, held in ((89, 169, True), (95, 174, True), (102, 179, True), (193, 206, False), (175, 179, False)):
        assert bool(book.thin_day(days([med] * 7, last))) is held


def hours(root, sym: str, days: int, late: float | None = None, drop: int = 0) -> None:
    """Day files of `days` days to LAST, each written the night after; the last one at `late`."""
    d = root / "hist" / "binance_spot" / "klines_1h" / f"symbol={sym}"
    d.mkdir(parents=True)
    for k in range(days):
        t0 = LAST - DAY * (days - 1 - k)
        t = t0 + np.arange(24 - (drop if k == days - 1 else 0), dtype=np.int64) * picks.HOUR_US
        px = 1 + 0.01 * np.sin(t / DAY + len(sym))
        f = d / f"{T.utc(t0 / 1e6).date()}.parquet"
        pl.DataFrame({"open_time_us": t, "high": px, "low": px, "close": px, "quote_volume": np.full(len(t), 1e6)}).write_parquet(f)
        at = late if late and k == days - 1 else t0 / 1e6 + 86_400 + 3.5 * 3600
        os.utime(f, (at, at))


def test_as_found_is_the_panel_of_the_files_that_were_there(tmp_path):
    for s, late in (("BTCUSDT", None), ("AAUSDT", None), ("LATEUSDT", NOW + 80_000)):
        hours(tmp_path, s, 75, late)
    (tmp_path / "hist" / "universe.json").write_text(json.dumps(["BTCUSDT", "AAUSDT", "LATEUSDT"]))
    times, root = T.file_times(tmp_path), picks.ROOT
    on = lambda p, d: set(p.filter(pl.col("day") == d)["symbol"])     # noqa: E731
    p = T.as_found(tmp_path, times, NOW)
    assert on(p, LAST) == {"BTCUSDT", "AAUSDT"} and on(p, LAST - DAY) == {"BTCUSDT", "AAUSDT", "LATEUSDT"}
    assert on(T.as_found(tmp_path, times, None), LAST) == {"BTCUSDT", "AAUSDT", "LATEUSDT"}
    assert picks.ROOT == root
    assert T.late(times, date(2026, 11, 24)) == ({"BTCUSDT", "AAUSDT"}, {"LATEUSDT"})
    assert T.share(T.per_day(p), LAST) == (2, 3.0, pytest.approx(2 / 3))


def test_nested_tells_a_publishing_order_from_random_failures():
    a = (set("abcdef"), set("gh"))
    assert T.nested({"x": a, "y": (set("abcd"), set("efgh"))})["outside"] == 0
    r = T.nested({"x": a, "y": (set("abgh"), set("cdef"))})
    assert r["outside"] == 2 and r["pairs"][0]["fewer"] == "x"


def test_growth_takes_the_last_record_of_each_day_and_only_neighbours(tmp_path):
    f = tmp_path / "_ops" / "disk" / "history.jsonl"
    f.parent.mkdir(parents=True)
    f.write_text("".join(json.dumps({"at": at, "sizes": {"history": s}}) + "\n" for at, s in (
        ("2026-11-24T03:07:00Z", 1), ("2026-11-24T06:07:00Z", 10_000_000), ("2026-11-25T06:07:00Z", 18_000_000),
        ("2026-11-27T06:07:00Z", 40_000_000))))
    assert T.growth(tmp_path) == [{"night": "2026-11-25", "mb": 8.0}]


def test_listed_sets_a_mornings_universe_against_the_week_before(tmp_path):
    f = tmp_path / "paper" / "funding_carry" / "journal.csv"
    f.parent.mkdir(parents=True)
    f.write_text("date,listed_universe\n" + "".join(f"2026-11-{17 + i},{n}\n" for i, n in enumerate([70, 76, 75, 74, 77, 75, 75, 64])))
    assert T.listed(tmp_path)["funding_carry"]["2026-11-24"] == [64, 75.0]


def test_the_study_is_declared_with_no_trial():
    row = [d for d in trial_audit.DECLARED if d[0] == T.NAME]
    assert len(row) == 1 and row[0][2] == 0 and row[0][3] == "picks_thin_panel_prereg.md"
    assert datetime.fromtimestamp(NOW, timezone.utc).hour == 5


# Written by the module of 2026-12-29 before the guard (git show 38333a34:research/lab/lab/paper/picks_ls.py), this same run.
GOLDEN_ROW = ('{"date": "2026-11-25", "equity": 10006.98, "price_pnl": 18.0, "funding_pnl": 0.0,'
              ' "rebalanced": true, "turnover": 1.101, "longs": "C37USDT C40USDT C29USDT C27USDT C49USDT C03USDT C19USDT C08USDT C33USDT C17USDT",'
              ' "shorts": "C11USDT C05USDT C30USDT C26USDT C38USDT C06USDT C02USDT C36USDT C14USDT C47USDT"}\n')
GOLDEN_JOURNAL = (b'date,equity,price_pnl,funding_pnl,rebalanced,turnover,longs,shorts\r\n'
                  b'2026-11-25,10006.98,18.0,0.0,True,1.101,C37USDT C40USDT C29USDT C27USDT C49USDT C03USDT C19USDT C08USDT C33USDT C17USDT,'
                  b'C11USDT C05USDT C30USDT C26USDT C38USDT C06USDT C02USDT C36USDT C14USDT C47USDT\r\n')
GOLDEN_STATE = '475a12aad64fbc14834173ad02b8cf7e354d2c869576e91036517719d4955aab'
