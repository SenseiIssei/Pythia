"""The two perps panels on the filled daily bars (results/perp_bars_switch_prereg.md): without a filled file each equals
the build straight from the files, a filled day gives what the archive's bar would have given, the archive's bar wins, the
fresher bars and another folder's filled ones are not read, and the comparison finds a cell outside the registered
windows. Synthetic rows only. Run from research/lab: python -m pytest tests/test_perp_bars_switch.py
"""

from __future__ import annotations

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from lab.collect import pit, um_daily_rest as U
from lab.experiments import perp_bars_switch as S, picks, picks_ls, xs_daily as xs
from lab.leak import checks
from test_leak import xs_raw_fixture

DAY = xs.DAY_US


def raw() -> dict[str, pl.DataFrame]:
    """The leak test's coins, the rates on a grid of 2^-30: their sums are exact in any order."""
    r = xs_raw_fixture(days=130)
    return {**r, "funding": r["funding"].with_columns((pl.col("funding_rate") * 2.0 ** 30).round(0) / 2.0 ** 30)}


def bars(df: pl.DataFrame, known: int) -> pl.DataFrame:
    """Perp rows as a table of um_daily_rest."""
    o = df["open_time_us"]
    return pl.DataFrame({"ts_us": o, "symbol": df["symbol"], "open_time_us": o, "close_time_us": o + DAY - 1,
                         **{c: df["close"] for c in ("open", "high", "low", "close")}, "volume": 1.0,
                         "quote_volume": df["quote_volume"], "taker_buy_volume": 1.0, "taker_buy_quote_volume": 1.0,
                         "trades": 1, "collected_us": known, "known_us": known, "backfilled": True}).select(
        pl.col(c).cast(t) for c, t in U.SCHEMA.items())


def put(root, table: str, df: pl.DataFrame) -> None:
    (root / "free" / U.SOURCE).mkdir(parents=True, exist_ok=True)
    df.write_parquet(root / "free" / U.SOURCE / f"{table}.parquet")


def build(root, monkeypatch) -> dict[str, pl.DataFrame]:
    for m in (xs, picks, picks_ls):
        monkeypatch.setattr(m, "ROOT", root)
    monkeypatch.setattr(xs, "CACHE", root / "cache")
    return {"xs": xs.build_panel(refresh=True).sort("symbol", "day"),
            "perp_daily": xs.perp_daily().sort("base", "day"),
            **{k: picks_ls.perp_panel(exact=e).sort("perp", "day") for k, e in (("sweep", False), ("exact", True))}}


def same(a: dict, b: dict) -> None:
    for k in a:
        assert_frame_equal(a[k], b[k], check_exact=True)


def from_the_files(symbols, root, columns):
    """The builders' reading before the switch: a symbol's files, one row a day."""
    out = []
    for s in symbols:
        fs = sorted((root / "hist" / "binance_um" / "klines_1d" / f"symbol={s}").glob("*.parquet"))
        if fs:
            out.append(pl.concat([pl.read_parquet(f) for f in fs], how="vertical_relaxed").unique("open_time_us")
                       .sort("open_time_us").select("open_time_us", *columns, symbol=pl.lit(s)))
    return pl.concat(out)


@pytest.fixture
def lake(tmp_path, monkeypatch):
    """raw() on disk, BBB's perp and the first 60 days of AAA's in files of their own; the lab's own folder is elsewhere."""
    monkeypatch.setattr(U, "ROOT", tmp_path / "lab")
    monkeypatch.setattr(pit, "FREE", tmp_path / "lab" / "free")
    return tmp_path / "x"


def test_without_a_filled_file_both_panels_are_the_ones_from_the_files_bit_for_bit(lake, monkeypatch):
    r = raw()
    checks.xs_write(r, lake)
    d = lake / "hist/binance_um/klines_1d/symbol=AAAUSDT"            # two files with a day in both, as a glued month leaves
    f = pl.read_parquet(d / "rows.parquet")
    f.head(60).write_parquet(d / "2023-11.parquet")
    f.tail(f.height - 59).write_parquet(d / "rows.parquet")
    new = build(lake, monkeypatch)
    for m in (xs, picks_ls):
        monkeypatch.setattr(m, "perp_bars_filled", from_the_files)
    same(build(lake, monkeypatch), new)
    put(lake, "holes_1d", pl.DataFrame(schema=U.SCHEMA))                                    # an empty one is none
    monkeypatch.undo()
    monkeypatch.setattr(U, "ROOT", lake.parent / "lab")
    same(build(lake, monkeypatch), new)
    assert new["xs"]["perp"].is_not_null().any() and new["sweep"].height == 260


def test_a_filled_day_is_the_archives_day_and_the_archives_bar_wins(lake, monkeypatch):
    r = raw()
    t0 = int(r["perp"]["open_time_us"].min())
    lost = pl.col("open_time_us").is_in([t0 + 100 * DAY, t0 + 103 * DAY])
    checks.xs_write(r, lake / "full")
    checks.xs_write({**r, "perp": r["perp"].filter(~lost)}, lake / "lost")
    full, hole = build(lake / "full", monkeypatch), build(lake / "lost", monkeypatch)
    at = pl.col("day").is_in([t0 + 100 * DAY, t0 + 103 * DAY])
    assert hole["xs"].filter(at)["perp"].null_count() == hole["xs"].filter(at).height
    put(lake / "lost", "holes_1d", bars(r["perp"].filter(lost), t0 + 400 * DAY))
    same(build(lake / "lost", monkeypatch), full)
    # the archive has every day: filled bars of other values change nothing
    put(lake / "full", "holes_1d", bars(r["perp"].with_columns(pl.col("close") * 9, pl.col("quote_volume") * 9),
                                        t0 + 400 * DAY))
    same(build(lake / "full", monkeypatch), full)


def test_neither_the_fresher_bars_nor_another_folders_filled_ones_are_read(lake, monkeypatch):
    r = raw()
    checks.xs_write(r, lake)
    before = build(lake, monkeypatch)
    late = r["perp"].with_columns(pl.col("open_time_us") + 60 * DAY)
    put(lake, "klines_1d", bars(late, 1))                                       # um-daily-rest's, its verdict is open
    put(lake.parent / "lab", "holes_1d", bars(late, 1))                         # the lab's, a scratch copy is built
    same(build(lake, monkeypatch), before)
    monkeypatch.setattr(U, "ROOT", lake)                                        # the lab's own folder reads pit.FREE
    assert U.perp_bars_filled(["AAAUSDT"], lake, ["close"]).filter(pl.col("source") == "filled").height == 60


def test_the_leak_harness_takes_the_filled_days_as_the_builders_do(lake, monkeypatch):
    r = raw()
    t = int(r["perp"]["open_time_us"].min()) + 100 * DAY
    full = bars(r["perp"], t + 90 * DAY)
    checks.xs_write({**r, "perp": full.filter(pl.col("open_time_us") != t).select("symbol", *U.BARS, "known_us")}, lake)
    put(lake, "holes_1d", full.filter(pl.col("open_time_us") == t))
    monkeypatch.setattr("lab.data.ROOT", lake)
    f = checks.perp_rows("AAAUSDT", t)
    assert f.height == 30 and f["open_time_us"][0] == t and f["known_us"][0] == t + DAY
    assert checks.perp_rows("NOUSDT") is None


def test_the_loader_gives_the_asked_columns(lake):
    checks.xs_write(raw(), lake)
    df = U.perp_bars_filled(["AAAUSDT", "NOUSDT"], lake, ["close", "quote_volume"])
    assert df.columns == ["symbol", "open_time_us", "close", "quote_volume", "source", "known_us"] and df.height == 130


# ---------------------------------------------------------------- the comparison

def panel(days, value=1.0, perp="AAAUSDT") -> pl.DataFrame:
    return pl.DataFrame({"day": days, "perp": [perp] * len(days), "close": [value] * len(days),
                         "adv28": [value] * len(days), "fund_past": [0.0] * len(days)})


def test_changes_inside_the_windows_pass_and_one_outside_stops():
    days = [S.d(11, 25), S.d(11, 26), S.d(11, 27), S.d(11, 28)]
    a = panel(days)
    to = lambda c, t, v: a.with_columns(pl.when(pl.col("day") == t).then(v).otherwise(pl.col(c)).alias(c))  # noqa: E731
    run = lambda b, coin="perp": S.changes(a, b, ["day", "perp"], S.SWEEP, coin, S.GRT)                    # noqa: E731
    ok = run(to("adv28", S.d(11, 27), 2.0))
    assert ok["cells"] == [{"column": "adv28", "day": S.d(11, 27), "n": 1, "outside": 0}] and not S.bad({"sweep": ok})
    assert "adv28 2026-11-28: 1 cells outside" in S.bad({"sweep": run(to("adv28", S.d(11, 28), 2.0))})[0]
    assert "close 2026-11-27" in S.bad({"sweep": run(to("close", S.d(11, 27), None))})[0]        # a value lost
    small = run(to("adv28", S.d(11, 28), 1 + 1e-13))
    assert not small["cells"] and small["residue"] == {"adv28": 1} and not S.bad({"sweep": small})
    assert run(to("fund_past", S.d(11, 28), -7e-18))["residue"] == {"fund_past": 1}
    assert S.bad({"sweep": run(to("fund_past", S.d(11, 28), 1e-9))})


def test_grts_own_window_is_only_grts_and_rows_come_only_on_the_filled_days():
    day = [S.d(10, 6)]
    for perp, red in ((S.GRT, False), ("AAAUSDT", True)):
        r = S.changes(panel(day, perp=perp), panel(day, 2.0, perp).with_columns(close=pl.lit(1.0)), ["day", "perp"],
                      S.SWEEP, "perp", S.GRT)
        assert bool(S.bad({"sweep": r})) is red
    a = panel([S.d(10, 27)])
    grow = lambda t: S.changes(a, panel([S.d(10, 27), t]), ["day", "perp"], S.SWEEP, "perp", S.GRT)         # noqa: E731
    assert not S.bad({"sweep": grow(S.d(10, 28))}) and S.bad({"sweep": grow(S.d(10, 29))})
    assert S.bad({"xs_daily": grow(S.d(10, 28))}), "the xs_daily panel may not gain a row"
    gone = S.changes(panel([S.d(10, 27), S.d(10, 28)]), a, ["day", "perp"], S.SWEEP, "perp", S.GRT)
    assert "1 rows gone" in " ".join(S.bad({"sweep": gone}))


def test_the_share_of_perp_rows_and_the_ranges():
    p = pl.DataFrame([{"day": S.d(10, t), "perp": f"{k}USDT" if t != 31 or k < 18 else None}
                      for t in (27, 28, 30, 31) for k in range(20)])
    s = S.perp_share(p)
    assert s == {S.HOLES[0]: 1.0, S.HOLES[1]: 0.9}
    empty = {"rows": (0, 0), "added": {}, "gone": {}, "cells": [], "residue": {}, "share": s}
    assert S.bad({"xs_daily": empty}) == ["xs_daily 2026-10-31: perp rows for 90.0% of the day before"]
    assert S.spans([S.d(10, 5), S.d(10, 28), S.d(10, 29), S.d(10, 30)]) == "10-05, 10-28 to 10-30"
