"""The step 2 route memo (results/step2_route_memo.md, German; results/step2_route_memo_prereg.md): every file it names
exists, every number in it is either found in the file it is quoted from or recomputed here with lab.metrics from the
committed series and the quoted inputs, the table's DSRs are the ladder's, no em dash and no address. The data
folder's reports are checked while they are still the 2026-12-14 snapshot the memo quotes (they are rewritten daily).

Run from research/lab:  python -m pytest tests/test_step2_route_memo.py
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

import numpy as np
import pytest
from scipy import optimize, stats

from lab import metrics
from lab.experiments import perps_neutral_step2b as pns
from lab.experiments import stinkbid_step2 as sb2

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parents[1]
RES = LAB / "results"
MEMO = RES / "step2_route_memo.md"
DATA = Path(os.environ.get("PYTHIA_DATA", "/data"))
FILE = re.compile(r"`([^`\s]+\.(?:md|json|jsonl|csv|py))`")

# The quoted inputs, as of 2026-12-14: the ladder's bar and R5's pool of all (reports/ladder/latest.json
# registry.sr0_annual and r5_trials), R5's pool on 2026-11-23 (results/m4_step2.json pool.all.n_trials).
SR0, N_TODAY, N_THEN, DAYS_BETWEEN = 3.3453502377610143, 7769, 7390, 21
SNAPSHOT = {"<data>/reports/ladder/latest.md": "Readiness ladder, 2026-12-14",
            "<data>/reports/forward/power.md": "2026-12-14 06:15 UTC",
            "<data>/reports/weekly/latest.md": "Woche bis 2026-12-13"}

# Every quoted number, by the file it is quoted from, as the memo writes it (German: decimal comma, thousands dot).
QUOTED = {
    "results/readiness_ladder_prereg.md": ["0,95", "30", "50", "90", "2026-06-30", "2026-07-01"],
    "<data>/reports/ladder/latest.md": ["2026-12-14", "7.769", "3,35", "0,000", "0,001", "0,022", "227", "3.139",
                                        "0,028", "0,010", "0,004", "0,002", "-16,6"],
    "results/perps_neutral_step2b.md": ["910", "1,10", "2.348", "3,95", "823"],
    "results/dsr_bar_r7b.md": ["2,5", "25,0", "5", "16", "19", "10,0", "16,0"],
    "results/search_pause.md": ["2026-11-23"],
    "results/m4_step2.json": ["2026-11-23", "7.390"],
    "<data>/reports/weekly/latest.md": ["30", "95", "-16,27", "196,27", "+5,4", "3.321,15", "180"],
    "results/forward_power_t8_prereg.md": ["5", "20"],
    "results/forward_power_t8.md": ["1,4", "4,7", "3"],
    "results/stinkbid_power.md": ["4,8", "6,0", "1,5", "6,5", "2027-05-14", "801", "2029-02", "2026-12-07", "1.036",
                                  "2029-10", "60"],
    "<data>/reports/forward/power.md": ["41", "69", "20", "7,6", "2.787", "1,20", "7.982"],
    "results/stinkbid_x17.md": ["17", "4261", "55,9"],
    "lab/ops/trial_audit.py": ["0"],
}
BOOKS = [("m4_perps", "m4_perps", "results/m4_step2.json"), ("m4_hl_small", "m4_hl_small", "results/m4_step2.json"),
         ("funding_carry", "funding_carry", "results/funding_carry_step2.json"),
         ("perps_neutral", "perps_neutral", "results/perps_neutral_step2b.json"),
         ("picks_ls_v2", "picks_ls_v2", "results/picks_ls_v2_step2.json")]
STINK = ("stinkbid (je Fill, aufs Jahr gerechnet)", "results/stinkbid_step2.json")
TOKEN = re.compile(r"(?<![\w.,])-?\+?(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)(?![\w])")
DATE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b")
EXP = re.compile(r"\b\d+e-\d+\b")


def text() -> str:
    return MEMO.read_text(encoding="utf-8")


def flat() -> str:
    """The memo on one line: phrases checked across its line breaks."""
    return " ".join(text().split())


def de(x: float, nd: int) -> str:
    """German number: thousands dot, decimal comma."""
    return f"{x:,.{nd}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def pool() -> dict:
    """R5's pool of all as the ladder had it on 2026-12-14: the per-day variance backed out of its bar."""
    var = (SR0 / math.sqrt(365) / metrics.expected_max_sharpe(1.0, N_TODAY)) ** 2
    return {"n_trials": N_TODAY, "var": var}


def stink_row(p: dict) -> dict:
    """stinkbid per fill (the ladder's fill_dsr) and the Sharpe per fill that reaches 0.95, both on a year."""
    r = json.loads((RES / "stinkbid_step2.json").read_text(encoding="utf-8"))["books"]["stinkbid"]
    span = float(r["span_days"])
    d = sb2.fill_dsr([(str(a), float(b)) for a, b in r["oos_fills"]], p["n_trials"], p["var"], span)
    sk, ku, ne, sr0 = d["skew"], d["kurt"], d["n_eff"], float(d["sr0"])
    den = lambda v: math.sqrt(max(1 - sk * v + (ku - 1) / 4 * v ** 2, 1e-12))       # noqa: E731
    need = optimize.brentq(lambda v: (v - sr0) * math.sqrt(ne - 1) / den(v) - stats.norm.ppf(0.95), sr0, sr0 + 5)
    k = math.sqrt(365 * ne / span)
    return {"days": int(span), "own": d["sharpe"] * k, "need": need * k, "dsr": d["dsr"], "n_eff": ne}


def rows() -> list[tuple[str, str, dict]]:
    p = pool()
    out = []
    for name, book, f in BOOKS:
        x = np.array(record(f)["books"][book]["oos_returns"], dtype=float)
        b = pns.dsr_bar(x, {"all": p})
        out.append((name, f, {"days": b["days"], "own": b["sharpe"], "need": b["all"]["sharpe_needed"],
                              "dsr": metrics.dsr(x, p)}))
    return out + [(STINK[0], STINK[1], stink_row(p))]


def route_numbers() -> dict[str, str]:
    """Part 2's computed numbers as the memo prints them."""
    rate = (N_TODAY - N_THEN) / DAYS_BETWEEN * 365
    sr0 = SR0 / math.sqrt(365)
    den = lambda v: math.sqrt(1 + 0.5 * v ** 2)                                     # noqa: E731 (skew 0, kurt 3)
    v = optimize.brentq(lambda v: (v - sr0) * math.sqrt(909) / den(v) - stats.norm.ppf(0.95), sr0, sr0 + 1)
    p = float(stats.norm.sf(v * math.sqrt(909)))
    mag = lambda x: f"{x:.0e}".replace("e-0", "e-")                                 # noqa: E731
    return {"rate": de(rate, 0), "need_null": de(v * math.sqrt(365), 2), "p_null": mag(p), "fa_a": mag(p * rate),
            "fa_b": de(0.05 * 41, 2), "fa_c_free": de(0.05 * rate, 2), "fa_d": de(100 * 0.05 * 0.05, 2),
            "cap50": de(50 * 0.054, 2), "times": de(3321.15 / 50, 2)}


def memo_tokens(t: str) -> list[str]:
    t = re.sub(r"`[^`]*`", " ", t)
    t = re.sub(r"\b(Stufe|Teil|N =) \d\b", " ", t)
    out = DATE.findall(t) + EXP.findall(t)
    t = EXP.sub(" ", DATE.sub(" ", t))
    return out + [m.group(0) for m in TOKEN.finditer(t)]


def found(tok: str, src: str) -> bool:
    """The memo's German token in an English or German source: as written, with dot and comma swapped, or without
    the thousands dot; a sign may be written without it."""
    bare = tok.lstrip("+-")
    swap = bare.replace(".", "_").replace(",", ".").replace("_", ",")
    alts = {tok, bare, swap, "-" + swap, "+" + swap}
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", bare):
        alts.add(bare.replace(".", ""))
    return any(re.search(r"(?<![\d.,])" + re.escape(a) + r"(?![\d]|[.,]\d)", src) for a in alts)


# results/xs_daily_leak_fix_first_prereg.md restated these records on 2026-12-21; the memo quotes them as of 2026-12-14,
# kept in results/xs_daily_leak_fix_old.json.
RESTATED = ("results/m4_step2.json", "results/funding_carry_step2.json", "results/perps_neutral_step2b.json")
OLD = RES / "xs_daily_leak_fix_old.json"
# results/picks_ls_v2_leak_fix_prereg.md restated PLS2 on 2026-12-22; its record as the memo read it is kept whole in
# results/picks_ls_v2_leak_fix_old.json.
OLD_WHOLE = {"results/picks_ls_v2_step2.json": RES / "picks_ls_v2_leak_fix_old.json"}


def record(f: str) -> dict:
    """A results json as the memo read it."""
    if f in RESTATED:
        return json.loads(OLD.read_text(encoding="utf-8"))[f.split("/")[-1][:-5]]
    if f in OLD_WHOLE:
        return json.loads(OLD_WHOLE[f].read_text(encoding="utf-8"))
    return json.loads((LAB / f).read_text(encoding="utf-8"))


def source(name: str) -> Path:
    if name in RESTATED:
        return OLD
    if name in OLD_WHOLE:
        return OLD_WHOLE[name]
    if name.startswith("<data>/"):
        return DATA / name[len("<data>/"):]
    return REPO / name if name.startswith("research/") else LAB / name


def missing(names: set[str]) -> list[str]:
    """The named files that are not there. The data folder's are asked for in the lab's folder only, the one with R5's
    registry (tests write theirs elsewhere): an empty folder has no reports to miss."""
    lab = (DATA / "trials" / "registry.jsonl").exists()
    return sorted(n for n in names if (lab or not n.startswith("<data>/")) and not source(n).exists())


def snapshot_ok(name: str) -> bool:
    p = source(name)
    return p.exists() and (name not in SNAPSHOT or SNAPSHOT[name] in p.read_text(encoding="utf-8"))


def test_the_table_is_recomputed_and_its_dsr_is_the_ladders():
    t = text()
    for name, f, r in rows():
        line = (f"| {name} | `{f}` | {de(r['days'], 0)} | {de(r['own'], 2)} | {de(r['need'], 2)} | "
                f"{de(r['need'] - r['own'], 2)} | " + f"{r['dsr']:.3f}".replace(".", ",") + " |")
        assert line in t, line
        assert r["need"] > SR0 > r["own"]               # every one below the bar, every needed Sharpe above it
    s = rows()[-1][2]
    assert f"{s['n_eff']:.0f} effektive Fills" in t


def test_the_routes_numbers_are_recomputed():
    t = flat()
    n = route_numbers()
    assert f"rund {n['rate']} im Jahr" in t and f"jeder der {n['rate']}" in t
    assert f"Sharpe von {n['need_null']} im Jahr" in t
    assert f"etwa {n['p_null']} je Kandidat" in t and f"Größenordnung {n['fa_a']} Fehlalarme" in t
    assert t.count(f"bis zu {n['fa_b']}") == 2
    assert f"bis zu {n['fa_c_free']} Fehlalarme" in t
    assert t.count(f"{n['fa_d']} %") >= 3
    assert f"50 EUR {n['cap50']} €" in t and f"das {n['times']}-fache" in t


def test_every_number_is_quoted_or_recomputed():
    t = text()
    ok = {x for v in QUOTED.values() for x in v} | set(route_numbers().values())
    for _, _, r in rows():
        ok |= {de(r["days"], 0), de(r["own"], 2), de(r["need"], 2), de(r["need"] - r["own"], 2),
               f"{r['dsr']:.3f}".replace(".", ","), f"{r['n_eff']:.0f}" if "n_eff" in r else "910"}
    loose = sorted({x for x in memo_tokens(t) if x not in ok and x.lstrip("+-") not in ok})
    assert loose == []


def test_every_quoted_number_is_in_its_source():
    t = re.sub(r"`[^`]*`", " ", text())
    checked = 0
    for name, toks in QUOTED.items():
        assert f"`{name}`" in text(), name
        for tok in toks:
            assert tok in t, (name, tok)
        if not snapshot_ok(name):
            assert name.startswith("<data>/"), name       # only the daily reports may have moved on
            continue
        src = source(name).read_text(encoding="utf-8")
        for tok in toks:
            assert found(tok, src), (name, tok)
        checked += 1
    assert checked >= len([n for n in QUOTED if not n.startswith("<data>/")])


def test_the_quoted_inputs_are_the_ladders_and_m4s2s():
    j = record("results/m4_step2.json")
    assert j["pool"]["all"]["n_trials"] == N_THEN and j["generated"].startswith("2026-11-23")
    p = DATA / "reports" / "ladder" / "latest.json"
    if not p.exists() or json.loads(p.read_text(encoding="utf-8")).get("generated") != "2026-12-14":
        pytest.skip("the ladder's report is not the 2026-12-14 snapshot")
    reg = json.loads(p.read_text(encoding="utf-8"))["registry"]
    assert reg["r5_trials"] == N_TODAY and reg["sr0_annual"] == SR0


def test_every_file_named_exists_and_every_block_with_a_number_names_one():
    t = text()
    names = set(FILE.findall(t))
    assert set(QUOTED) <= names and "results/step2_route_memo_prereg.md" in names
    assert missing(names) == []
    blocks, cur = [], []
    for line in t.splitlines()[2:] + [""]:
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("- ") or s.startswith("|"):
            if cur:
                blocks.append(" ".join(cur))
            cur = [s] if s.startswith("- ") else []
            if s.startswith("|") and memo_tokens(s) and not s.startswith("| Kandidat"):
                assert FILE.search(s), s                 # a table row names its series
        else:
            cur.append(s)
    bad = [b for b in blocks if memo_tokens(b) and not FILE.search(b) and "(gerechnet" not in b]
    assert bad == []


def test_a_missing_file_is_found(tmp_path, monkeypatch):
    names = set(FILE.findall(text()))
    reports = sorted(n for n in names if n.startswith("<data>/"))
    monkeypatch.setitem(globals(), "DATA", tmp_path)
    assert reports and missing(names) == []                                          # an empty folder
    assert missing(names | {"results/no_such.md"}) == ["results/no_such.md"]         # the repo's always
    (tmp_path / "trials").mkdir()
    (tmp_path / "trials" / "registry.jsonl").touch()
    assert missing(names) == reports                                                 # the lab's folder without them
    for n in reports[1:]:
        source(n).parent.mkdir(parents=True, exist_ok=True)
        source(n).touch()
    assert missing(names) == reports[:1]


def test_german_plain_and_a_proposal_only():
    t = text()
    assert "\u2014" not in t and "\u2013" not in t
    assert not re.search(r"0x[0-9a-fA-F]{8,}", t)
    assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", t)
    assert not re.search(r"[\w.]+@[\w-]+\.\w+", t)
    for h in ("## Teil 1: das Problem", "## Teil 2: die Wege", "### (a)", "### (b)", "### (c)", "### (d)",
              "## Teil 3: Vorschlag (nur ein Vorschlag"):
        assert h in t, h
    assert "Konfidenz: mittel" in t and "beim Eigentümer" in t
    for r in ("(a)", "(b)", "(c)", "(d)"):
        part = t.split(f"### {r}")[1].split("\n### ")[0].split("\n## ")[0]
        assert "**Fehlalarme:**" in part and "**Frühestens Stufe 3:**" in part and "**180 EUR:**" in part, r
