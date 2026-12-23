"""Repair 2 of results/m4_repairs_prereg.md: the dated copy of every M4 model.
Synthetic rows only. Run from research/lab: python -m pytest tests/test_m4_repair_archive.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.experiments import xs_daily as xs
from lab.paper import m4_ls as m4

DAY = xs.DAY_US


BOOKS = {"m4_ls": m4.CONFIG, "m4_perps": {"model": "reg7n"}, "m4_hl_small": {"model": "reg7n"},
         "m4_hl_5x5": {"model": "reg7n"}}


def ranked_rows(days: int = 30, coins: int = 25) -> pl.DataFrame:
    rng = np.random.default_rng(0)
    n = days * coins
    return pl.DataFrame({"day": np.repeat(np.arange(days, dtype=np.int64) * DAY, coins),
                         "symbol": [f"C{j:02d}USDT" for j in range(coins)] * days,
                         "perp": [f"C{j:02d}USDT" for j in range(coins)] * days,
                         "perp_adv28": np.tile(np.linspace(9e7, 1e7, coins), days), "fund7_raw": np.zeros(n),
                         "q3": rng.integers(0, 5, n), "fwd3": rng.normal(size=n), "y7n": rng.uniform(-0.5, 0.5, n),
                         **{c: rng.uniform(size=n) for c in xs.FEATURES}})


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(m4, "CACHE", tmp_path / "lab-cache")
    monkeypatch.setattr(m4, "ARCHIVE", tmp_path / "models" / "m4")
    for k in ("RANK_PARAMS", "REG_PARAMS"):
        monkeypatch.setattr(xs, k, {**getattr(xs, k), "n_estimators": 5, "n_jobs": 1})
    return tmp_path


@pytest.mark.parametrize("book", BOOKS)
def test_every_trained_model_is_kept_under_its_decision_day(cache, book):
    E, d = ranked_rows(), 30 * DAY
    X = E.select(xs.FEATURES).to_numpy().astype(np.float32)
    b, meta = m4.model_for(E, d, cfg=BOOKS[book], name=book)
    m4.model_for(E, d + DAY, cfg=BOOKS[book], name=book)                       # the cached one: nothing new to keep
    b2, meta2 = m4.model_for(E, d + 7 * DAY, cfg=BOOKS[book], name=book)       # a week later: trained again
    kept = sorted((cache / "models" / "m4").iterdir())
    stem = f"{book}_{BOOKS[book]['model']}"
    assert [f.name for f in kept] == [f"{stem}_1970-01-31.json.gz", f"{stem}_1970-02-07.json.gz"]
    for f, bst, m in zip(kept, (b, b2), (meta, meta2)):
        old, om = m4.read_archived(f)
        assert om == m and np.array_equal(old.predict(X), bst.predict(X))


def test_a_model_trained_before_the_archive_existed_is_kept_without_a_new_training(cache, monkeypatch):
    E, d = ranked_rows(), 30 * DAY
    _, meta = m4.model_for(E, d)
    for f in m4.ARCHIVE.iterdir():
        f.unlink()
    monkeypatch.setattr(m4.lgb, "LGBMRanker", lambda **k: pytest.fail("trained again"))
    _, again = m4.model_for(E, d + DAY)
    assert again == meta and len(list(m4.ARCHIVE.iterdir())) == 1


def test_a_model_due_for_a_new_training_is_kept_before_it_is_overwritten(cache):
    E, d = ranked_rows(), 30 * DAY
    m4.model_for(E, d)
    for f in m4.ARCHIVE.iterdir():
        f.unlink()
    m4.model_for(E, d + 8 * DAY)
    assert sorted(f.name for f in m4.ARCHIVE.iterdir()) == ["m4_ls_rank3_1970-01-31.json.gz", "m4_ls_rank3_1970-02-08.json.gz"]


def test_a_failed_copy_does_not_stop_the_book_is_seen_and_is_made_up_for(cache, monkeypatch, capsys):
    E, d = ranked_rows(), 30 * DAY
    (cache / "models").mkdir()
    (cache / "models" / "m4").write_text("a file where the folder should be")
    b, meta = m4.model_for(E, d)
    cached = json.loads((m4.CACHE / "m4_ls_rank3.json").read_text())
    assert b.num_trees() and "Error" in meta["archive_error"] and cached == meta
    assert "not archived" in capsys.readouterr().err
    assert "archive_error" in m4.model_for(E, d + DAY)[1], "still failing, still said, the cached model still used"
    (cache / "models" / "m4").unlink()
    _, ok = m4.model_for(E, d + DAY)
    assert "archive_error" not in ok and "archive_error" not in json.loads((m4.CACHE / "m4_ls_rank3.json").read_text())
    assert len(list(m4.ARCHIVE.iterdir())) == 1 and "archive_error" not in m4.read_archived(next(m4.ARCHIVE.iterdir()))[1]


def test_a_model_not_kept_is_a_red_line_in_the_health_check(tmp_path):
    pytest.importorskip("fcntl")                                              # jobs.py runs on the server only
    from types import SimpleNamespace

    from lab.ops import jobs
    from lab.paper import m4_hl_5x5, m4_hl_small, m4_perps
    names = [f"{m.NAME}_{m.CONFIG['model']}" for m in (m4, m4_perps, m4_hl_small, m4_hl_5x5)]
    assert list(jobs.M4_MODELS) == names
    t = SimpleNamespace(data=Path(tmp_path))
    (tmp_path / "lab-cache").mkdir()
    assert jobs.model_archive_lines(t) == []
    for n in names:
        (tmp_path / "lab-cache" / f"{n}.json").write_text(json.dumps({"decision_day": 1}))
    assert jobs.model_archive_lines(t) == []
    (tmp_path / "lab-cache" / f"{names[1]}.json").write_text(json.dumps({"archive_error": "OSError: no space"}))
    assert jobs.model_archive_lines(t) == [("M4 model archive", False, "m4_perps_reg7n: OSError: no space")]
