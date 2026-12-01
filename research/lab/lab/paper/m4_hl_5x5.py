"""EXPERIMENTAL paper twin of the owner's real-money pilot (2026-12-01): M4 reg7n with 5 long and 5 short on
Hyperliquid at a 100 EUR account (108 USD). No real money; lab.paper.hl_live follows this book only when the owner
selects it (HL_LIVE_BOOK=m4_hl_5x5 in /etc/pythia/hl-live.env) and gives it money (/etc/pythia/hl-pilot.ack).

The variant is not new: the small-account study (results/m4h.md and the 2026-12-01 pilot plan) judged 5/5 at about
100 EUR, Sharpe 1.71 out of sample with a 27.6 % maximum drawdown, which fails the lab's 25 % line. The owner chose it
anyway (way 1: past the capital allocator K1, on his own ack). Everything else is m4_hl_small's machinery
(lab.paper.m4_hl_small), run with this book's name, folder, k and account.

  python -m lab.paper.m4_hl_5x5             one step
  python -m lab.paper.m4_hl_5x5 --dry-run   prints the decision and the orders; writes nothing but the lab cache

State: <data>/paper/m4_hl_5x5/state.json   Journal: journal.csv   Orders: orders/<date>.json   Switch: GO_FLAT
"""

from __future__ import annotations

import sys

from ..data import WRITE_ROOT
from . import m4_hl_small as base
from .experimental import LABEL

NAME = "m4_hl_5x5"
CONFIG = {**base.CONFIG, "k": 5}
START_USD = 108.0
DIR = WRITE_ROOT / "paper" / NAME
VARIANT = (f"{LABEL} · M4 reg7n · 5/5 of the 100 most liquid perps listed on Hyperliquid · rank buffer 50 % · "
           "108 USD account (the owner's 100 EUR pilot), dry-run orders")


def use() -> None:
    """Point m4_hl_small's module constants at this book. Each job runs in its own process, so this changes nothing
    for m4_hl_small's own run."""
    base.NAME, base.CONFIG, base.START_USD, base.DIR, base.VARIANT = NAME, CONFIG, START_USD, DIR, VARIANT


def main(argv: list[str] | None = None) -> int:
    use()
    return base.main(argv)


if __name__ == "__main__":
    sys.exit(main())
