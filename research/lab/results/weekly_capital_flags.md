# W2F: flags next to each capital number on the weekly page, result

Pre-registration: `results/weekly_capital_flags_prereg.md` (2026-12-14, committed before this code and run). Code:
`lab.ops.weekly.flags`, called for every capital number W2 makes. No trial, R5's registry unchanged, family none.

## Run

The page built twice on the server's reports of 2026-12-14 (`weekly.build`, clock 2026-12-14 12:00 UTC, printed into a
scratch folder, nothing written under reports/): once with the code before this change, once after. Of
70 lines 4 differ: the capital rule's line and the three capital lines. No other line changes.

The three numbers are not the ones of the 2026-12-13 page (3,321.15, 17,563.37 and 19,240.31 EUR): the forward books
have one more day since. Before and after on the same reports they are identical.

### Before

```
Kapital-Regel: eine Zahl nur ab 30 Tagen Aufzeichnung, aus der unteren Grenze des 95-%-Bands; pump.fun je Trade (untere Grenze je Einstieg minus P2s Lücke +8,8 Punkte, mal Trades im Monat beim Live-Einsatz von höchstens 0,05 SOL), nie aus Wallet-Wachstum; eine gemessene Fill-Lücke wird abgezogen (`research/lab/results/weekly_capital_line_prereg.md`)
Kapital für 180 EUR im Monat, m4_perps: 2.954,21 € (Papier, untere Grenze +6,1 % im Monat, 50 Tage) (`reports/forward/latest.json`)
Kapital für 180 EUR im Monat, picks_ls_v2: 15.288,07 € (Papier, untere Grenze +1,2 % im Monat, 68 Tage) (`reports/forward/latest.json`)
Kapital für 180 EUR im Monat, funding_carry: 28.281,41 € (Papier, untere Grenze +0,6 % im Monat, 50 Tage) (`reports/forward/latest.json`)
```

### After

```
Kapital-Regel: 3 von 3 Kapitalzahlen nicht belastbar (Tor 7, Leck oder Stufe unter 2, nur angezeigt); eine Zahl nur ab 30 Tagen Aufzeichnung, aus der unteren Grenze des 95-%-Bands; pump.fun je Trade (untere Grenze je Einstieg minus P2s Lücke +8,8 Punkte, mal Trades im Monat beim Live-Einsatz von höchstens 0,05 SOL), nie aus Wallet-Wachstum; eine gemessene Fill-Lücke wird abgezogen (`research/lab/results/weekly_capital_line_prereg.md`, `research/lab/results/weekly_capital_flags_prereg.md`)
Kapital für 180 EUR im Monat, m4_perps: 2.954,21 € (Papier, untere Grenze +6,1 % im Monat, 50 Tage) (`reports/forward/latest.json`), nicht belastbar: Tor 7 fail, Stufe 1; mit C2-Kosten 3.336,90 € (`reports/ladder/latest.json`, `reports/paper_review/latest.json`)
Kapital für 180 EUR im Monat, picks_ls_v2: 15.288,07 € (Papier, untere Grenze +1,2 % im Monat, 68 Tage) (`reports/forward/latest.json`), nicht belastbar: Tor 7 ohne Zeile, Leck rot, Stufe 1 (`reports/ladder/latest.json`, `reports/paper_review/latest.json`, `reports/leak/latest.json`)
Kapital für 180 EUR im Monat, funding_carry: 28.281,41 € (Papier, untere Grenze +0,6 % im Monat, 50 Tage) (`reports/forward/latest.json`), nicht belastbar: Tor 7 fail, Stufe 1; mit C2-Kosten 43.194,06 € (`reports/ladder/latest.json`, `reports/paper_review/latest.json`)
```

## Check

| candidate | capital before | capital after | flags | sources |
|---|---|---|---|---|
| m4_perps | 2,954.21 EUR | 2,954.21 EUR | gate 7 fail, step 1; C2 3,336.90 EUR | ladder, paper_review |
| picks_ls_v2 | 15,288.07 EUR | 15,288.07 EUR | gate 7 no row, red leak, step 1 | ladder, paper_review, leak |
| funding_carry | 28,281.41 EUR | 28,281.41 EUR | gate 7 fail, step 1; C2 43,194.06 EUR | ladder, paper_review |

Every capital number identical, no candidate dropped or moved to another count, each flagged line names its reasons
and the files they came from; 3 of 3 capital numbers carry "nicht belastbar". Each capital line stays under 300
characters, so the progress page (`lab.ops.progress.weekly`, first 12 lines cut at 300) shows the flag text unchanged;
the count sits at the start of the capital rule's line for the same reason.

## Seen, not decided

`reports/leak/latest.json` also has a red line for `xs_daily.build_panel (the M4 and carry books' panel)`. As
pre-registered a leak is matched by the candidate's name only, so m4_perps and funding_carry carry no leak flag from
it (the ladder does not count it against them either). Whether a gate 7 fail blocks a capital number and whether W2
counts C2's costs stay the owner's choice (lane 12078); the page only shows them.
