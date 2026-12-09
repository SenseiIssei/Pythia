"""The first live book memo (results/first_live_book_memo.md, German): every block with a number names its file, every
repository file it names exists, its hl_small_capital numbers are the ones in results/hl_small_capital.json, lane
12070 is marked as not landed, the owner's list is there and nothing in it is done, no em dash and no address.

Run from research/lab:  python -m pytest tests/test_first_live_book_memo.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parents[1]
MEMO = LAB / "results" / "first_live_book_memo.md"
FILE = re.compile(r"`([^`\s]+\.(?:md|json|jsonl|csv|py))`")


def text() -> str:
    return MEMO.read_text(encoding="utf-8")


def blocks(t: str) -> list[str]:
    """Paragraphs and list items, continuation lines joined; headings dropped."""
    out, cur = [], []
    for line in t.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or re.match(r"^(- |\d+\. )", s):
            if cur:
                out.append(" ".join(cur))
            cur = [] if not s or s.startswith("#") else [s]
        else:
            cur.append(s)
    if cur:
        out.append(" ".join(cur))
    return out


def test_every_block_with_a_number_names_its_file():
    bs = blocks(text())
    assert len(bs) > 20
    bad = [b for b in bs[1:] if re.search(r"\d", b) and not FILE.search(b)]     # the first: the memo's own dates
    assert bad == []


def test_every_repository_file_named_exists():
    names = set(FILE.findall(text()))
    assert "results/hl_small_capital.md" in names and "results/hlp_h2_prereg.md" in names
    for n in names:
        if n.startswith("<data>") or n.startswith("/"):
            continue
        p = REPO / n if n.startswith("research/") else LAB / n
        assert p.exists(), n


def test_hl_small_capital_numbers_are_the_results_file():
    t = text()
    j = json.loads((LAB / "results" / "hl_small_capital.json").read_text(encoding="utf-8"))
    b = j["books"]
    h = b["m4_hl_small"]
    assert f"ab {h['need']['2x']:.0f} USD bei 2x" in t and f"({h['need']['1x']:.0f} USD bei 1x" in t
    assert f"K1-Formel {h['k1_min_capital']:.0f} USD" in t
    at = h["at_need"]
    for x in (at["cost_year"], at["funding_year"]):
        assert f"{x * 100:.1f} %".replace(".", ",") in t
    shares = ", ".join(f"{b[k]['unlisted_share'] * 100:.1f}".replace(".", ",")
                       for k in ("funding_carry", "perps_neutral", "m4_perps", "picks_ls_v2"))
    assert shares.rsplit(", ", 1)[0] + " und " + shares.rsplit(", ", 1)[1] + " %" in t
    assert all(b[k]["verdict"] == "never: unlisted" for k in ("funding_carry", "perps_neutral", "m4_perps",
                                                                "picks_ls_v2"))


def test_the_memo_says_what_the_task_asks():
    t = text()
    assert t.startswith("# Entscheidungsvorlage")
    assert "Noch kein Handelsbuch" in t and "2026-12-16" in t
    assert re.search(r"Lane 12070, nicht gelandet", t) and "**Nicht gelandet:**" in t
    assert "-6,8 bps je Fill" in t and "F1" in t and "C1" in t and "H2" in t
    owner = t.split("## Was nur der Eigentümer tun kann")[1].split("\n## ")[0]
    assert "nichts getan" in t.split("## Was nur der Eigentümer tun kann")[1].splitlines()[0]
    assert owner.count("\n- ") >= 4


def test_no_dash_no_address():
    t = text()
    assert "\u2014" not in t and "\u2013" not in t
    assert not re.search(r"0x[0-9a-fA-F]{8,}", t)
    assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", t)
    assert not re.search(r"[\w.]+@[\w-]+\.\w+", t)
