# W2F: flags next to each capital number on the weekly page, pre-registration

Pre-registered 2026-12-14, before the code that shows the flags and before its first run. From the review
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder (`lab.ops.ladder`)
and W2's capital line (`results/weekly_capital_line_prereg.md`).

## Why

On 2026-12-13 the weekly page (`reports/weekly/latest.md`) printed "Kapital für 180 EUR im Monat" for m4_perps
(3,321 EUR), funding_carry (17,563 EUR) and picks_ls_v2 (19,240 EUR). In the same week `reports/paper_review/latest.md`
says gate 7 fails for m4_perps and funding_carry, `reports/leak/latest.md` has a red leak line for picks_ls_v2, and the
ladder puts all three on step 1 (idea). A reader of the capital line alone sees none of that. Lane 12078 left to the
owner whether a gate 7 fail blocks a capital number and whether W2 counts C2's costs; this display decides neither.

## What is shown

Every capital line W2 prints (pump.fun or paper, the cheapest five) carries in the same sentence, after its own
source:

1. **Ladder step** of the candidate, the row of the same name in `reports/ladder/latest.json` (`step`). A step below 2
   (not tested) is a reason.
2. **Gate 7**, the row of the same name (`book`) in `reports/paper_review/latest.json`, its `gate7` text: starting with
   "fail" a reason ("Tor 7 fail"), starting with "not yet" a reason ("Tor 7 noch nicht"), "pass" none. No row for the
   candidate is a reason ("Tor 7 ohne Zeile"), a missing report too ("Tor 7 fehlt").
3. **The C2-cost figure**, that row's `capital_c2` (W2's capital at C2's measured costs as the review computed it):
   "mit C2-Kosten <EUR>", or "mit C2-Kosten keins" when its kind is not "cap". Shown only, never a reason, since
   whether W2 counts C2's costs is the owner's choice.
4. **A red leak line**, a row of `reports/leak/latest.json` with `ok` false, a kind the health check makes red
   (`feature`, `candles`, `zoo`, `book`) and `name` equal to the candidate's: a reason ("Leck rot"). A leak named by
   anything else (a shared panel, a function) is not matched by guess.

Wording: with a reason "nicht belastbar: " and the reasons in the order gate 7, leak, step, e.g. "nicht belastbar:
Tor 7 fail, Stufe 1; mit C2-Kosten 3.336,90 €"; without one "Stufe 3, Tor 7 bestanden". Then the files the flags came
from: always the ladder, the review where gate 7 or C2 was read, the leak report where a leak is named.

The capital rule's summary line ("Kapital-Regel: ...", under "Ziel") adds how many of all capital numbers (not only
the five printed) carry "nicht belastbar". The Lab and progress pages read the page's lines as they are; they show the
flag text unchanged, no app change.

## What does not change

No capital number changes, no candidate or book is dropped, sorted differently or moved to another count; the paper
line (W3) and every other line of the page stay as they are. A flag only reads what three reports already say.

## Trials

None. Nothing is tested, picked or fitted, no new number is made: the step, gate 7, the C2 figure and the leak line
are copied from their reports. R5's registry (`trials/registry.jsonl`) does not change; family none.

## Checks

Tests on synthetic reports in `tests/test_weekly.py`: a candidate with gate 7 fail, one with "not yet", one with a red
leak line, one clean (step 2 or more, gate 7 pass, no leak); the capital numbers the same with and without the flag
reports. Then the page is rerun on the server's reports of 2026-12-14 into a scratch folder; before and after in
`results/weekly_capital_flags.md`: every capital number identical, each flagged line naming its reasons and sources.
