"""lab.paper.m4_hl_5x5, the paper twin of the owner's 100 EUR pilot: m4_hl_small's machinery with 5/5 at 108 USD,
in its own folder, and only when it runs."""

from __future__ import annotations

from lab.paper import m4_hl_5x5 as five
from lab.paper import m4_hl_small as base


def test_the_twin_is_m4_hl_small_with_5_5_at_108_usd(monkeypatch):
    for k in ("NAME", "CONFIG", "START_USD", "DIR", "VARIANT"):
        monkeypatch.setattr(base, k, getattr(base, k))
    assert base.NAME == "m4_hl_small" and base.CONFIG["k"] == 10            # untouched by the import
    five.use()
    assert base.NAME == "m4_hl_5x5" and base.CONFIG["k"] == 5 and base.START_USD == 108.0
    assert base.DIR.name == "m4_hl_5x5" and base.DIR.parent.name == "paper"
    assert {k: v for k, v in base.CONFIG.items() if k != "k"} == {k: v for k, v in five.CONFIG.items() if k != "k"}
    assert 10.0 <= base.START_USD / 2 / five.CONFIG["k"] * 2 <= base.START_USD   # positions above the 10 USD minimum
