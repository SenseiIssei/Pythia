# Entscheidungsvorlage: das erste Live-Buch (Stand 2026-12-07)

Neu geschrieben am 2026-12-07 auf den Belegen von heute. Die erste Fassung (Lane 12073 vom 2026-12-01) ging mit einem
Merge-Konflikt verloren und war nie auf main. Hier ist nichts entschieden: der Eigentümer entscheidet. Jede Zahl nennt
ihre Datei. `<data>` ist der Datenordner des Labors; Pfade ohne `research/` sind relativ zu `research/lab/`.

## Empfehlung

1. **Noch kein Handelsbuch mit echtem Geld (Vertrauen hoch).** Kein Kandidat steht über Stufe 1 der Leiter, die
   Freigabeliste ist leer, und kein Papierbuch passt zu 50 oder 100 USD auf Hyperliquid
   (`<data>/reports/ladder/latest.md`, `<data>/promotions/live_ready.json`, `results/hl_small_capital.md`).
2. **Wenn Geld auf Hyperliquid soll, dann zuerst HLP als Parkplatz, und nur wenn H2 am 2026-12-16 hält (Vertrauen
   mittel bis niedrig).** HLP ist keine Strategie der Leiter; H2 prüft nur, ob der Weg trägt
   (`results/hlp_h2_prereg.md`).
3. **Die Stink Bids (S1, F1, C1) bleiben auf Papier.** S1 ist an Stufe 2 gescheitert; F1 und C1 werden erst
   2027-12-01 und 2027-12-03 beurteilt (`results/stinkbid_step2.md`, `results/stinkbid_f1_prereg.md`,
   `results/stinkbid_c1_prereg.md`).

## Die Leiter

- 72 Kandidaten, die höchste Stufe ist 1 (Idee), 46 stehen dort, 26 auf 0; nichts ist scharf geschaltet
  (`<data>/reports/ladder/latest.md`).
- Das Register zählt 8.915 Trials, davon 7.682 in R5 (`<data>/reports/ladder/latest.md`).
- m4_hl_small: DSR 0,001 über alle 7.682 Trials, 0,139 über die 1.942 der Familie small; Schwelle 0,95
  (`<data>/reports/ladder/latest.md`).
- Die Freigabeliste nach dem Lockbox-Blick ist leer, also finanziert der Allokator nichts: Budget 50 EUR, genutzt 0
  (`<data>/promotions/live_ready.json`, `<data>/reports/capital/latest.md`).

## Forward gegen Band (Papier, Stand 2026-12-07 06:15 UTC)

- m4_hl_small: +5,89 % nach 36 Tagen, Band -10,79 bis +17,87 %, im Band; Funding gezahlt 33,4 % im Jahr über 7 Tage,
  36,3 % seit dem Start (`<data>/reports/forward/latest.md`).
- m4_perps: +23,97 % nach 43 Tagen, über dem Band (-16,35 bis +22,37 %), was Glück sein kann
  (`<data>/reports/forward/latest.md`).
- funding_carry +14,04 % (im Band), perps_neutral +16,00 % (über dem Band), picks_ls_v2 +17,51 % nach 62 Tagen (im
  Band) (`<data>/reports/forward/latest.md`).
- Gate 7: funding_carry fällt durch (Korrelation 0,41), perps_neutral fällt durch (0,59); m4_perps noch nicht (27 von
  30 Rebalances, 0,36); m4_hl_small noch nicht (21 von 30, Korrelation 0,75, Kosten 1,45x gebucht, 0,70x zu C2)
  (`results/gate7_perps.md`).
- Bis eine Kante gegen Null steht, bräuchte m4_hl_small 2.787 Tage (7,6 Jahre) bei seinem Sharpe 1,20
  (`<data>/reports/forward/latest.md`).

## Kleinkapital auf Hyperliquid (hl_small_capital, neu gelaufen am 2026-12-07)

- Kein Papierbuch passt zu 50 oder 100 USD. Bei 50 USD erreicht keine Position die 10 USD Mindestorder, auch nicht
  mit 2x (`results/hl_small_capital.md`).
- funding_carry, perps_neutral, m4_perps und picks_ls_v2 passen nie: Hyperliquid listet 12,7, 16,2, 16,5 und 4,9 %
  ihres Bruttogewichts nicht (CFG, MUBARAK, PORTAL, QNT) (`results/hl_small_capital.md`).
- m4_hl_small hält alle 20 Positionen ab 170 USD bei 2x (340 USD bei 1x, K1-Formel 262 USD) und passt zu 200 USD;
  hochgerechnet aus 36 Papiertagen kostet das bei 2x 15,9 % im Jahr an Gebühren, Spread und Impact und 76,7 % im Jahr
  an Funding (`results/hl_small_capital.md`).
- Der verlorene erste Lauf vom 2026-12-01 nannte 118 USD bei 2x, etwa 12 % Kosten und 79 % Funding; der Bedarf hängt
  am kleinsten Gewicht des Tages und wandert mit dem Buch
  (`<data>/reports/lanes/12064-hl-small-capital-feasibility.json`, `results/hl_small_capital_prereg.md`).
- Die 20 Trials `hand:hl_small_capital:*` stehen seit 2026-12-01 einmal im Register; der Lauf fügte keine Zeile hinzu
  (`<data>/trials/registry.jsonl`, `results/hl_small_capital_prereg.md`).

## HL-Schatten-Orders (Lane 12070, nicht gelandet)

- **Nicht gelandet:** der Code (`lab.paper.hl_shadow_orders`) und seine Ergebnisdatei hl_shadow_orders sind nicht auf main;
  die Zahlen stehen nur im Lane-Bericht (`<data>/reports/lanes/12070-hl-order-shadow-m4-hl-small.json`).
- Laut Bericht kam in 8 Tagen mit C2-Daten bei 50 und 100 USD keine einzige m4_hl_small-Order über 10 USD (Legs 1,2
  bis 8,1 USD); das Schattenkonto blieb flach und lag 2,13 Punkte hinter dem Papierbuch, perps_neutral ebenso
  (`<data>/reports/lanes/12070-hl-order-shadow-m4-hl-small.json`).
- Das passt zu hl_small_capital: unter 170 USD bei 2x fallen Positionen von m4_hl_small unter die Mindestorder
  (`results/hl_small_capital.md`).

## Neue Wege: S1 und seine Forward-Bücher F1 und C1

- S1 bestand seine Regeln (346 Fills, +84,7 bps netto je Fill, Drawdown 3,2 %), aber Y4 (2025-12 bis 2026-11) brachte
  nur +14,2 bps je Fill (`results/stinkbid_s1.md`).
- Stufe 2 gescheitert: eine Kerze zu spät +83,3 bps je Fill, DSR je Fill 0,022 über 7.682 Trials, PBO nicht messbar
  (`results/stinkbid_step2.md`).
- F1 (Hyperliquid, 9 bps): 15 geschlossene Fills, +127,7 bps netto je Fill, 91,92 USD von 90, Drawdown 2,2 %; die
  Binance-Zwillingsreihe 13 Fills, +126,2 bps (`<data>/paper/stinkbid/journal.csv`).
- C1 (Coinbase, Standard-Gebührenplan intro): 13 geschlossene Fills, brutto +136,3 bps, netto **-6,8 bps je Fill**
  auf intro, +48,6 auf mid und +76,6 auf eu_entry; 89,91 USD von 90 (`<data>/paper/stinkbid_cb/journal.csv`,
  `<data>/paper/stinkbid_cb/latest.json`).
- F1 wird am 2027-12-01 beurteilt, C1 am 2027-12-03 (`results/stinkbid_f1_prereg.md`,
  `results/stinkbid_c1_prereg.md`).

## HLP: H1 und die ersten Tage von H2

- H1 bestanden: über 24 Monate +15,2 % im Jahr (Band +5,9 bis +26,1 %), schlechteste 30 Tage -0,7 %, BTC-Korrelation
  -0,38, die letzten 12 Monate +10,1 % (`results/hlp_history.md`).
- H2 läuft seit 2026-12-02 mit 54,47 USD (50 EUR); am 2026-12-07 54,49 USD, Drawdown -0,04 %, schlechteste 24 Stunden
  -0,09 %, Status in, kein blinder Tag (`<data>/paper/hlp/journal.csv`, `<data>/paper/hlp/latest.json`).
- Beurteilt am 2026-12-16 über 14 volle Tage: bereit nur, wenn das Buch noch drin ist, höchstens 6 Stunden fehlen und
  kein Tag blind ist; bereit heißt nur ein Vorschlag an den Eigentümer (`results/hlp_h2_prereg.md`).
- Der Forward-Bericht zeigt hlp, stinkbid und stinkbid_cb noch als nicht gestartet, obwohl ihre Journale Zeilen haben
  (`<data>/reports/forward/latest.md`, `<data>/paper/hlp/journal.csv`).

## Was nur der Eigentümer tun kann (hier ist davon nichts getan)

- Entscheiden, ob überhaupt echtes Geld eingesetzt wird, und wie viel (`research/lab/lab/ops/capital.py`).
- Ein Hyperliquid-Konto eröffnen und Geld einzahlen.
- Eine API-Wallet anlegen und ihren Schlüssel nur in der eigenen Sitzung als Umgebungsvariable setzen.
- Die Ack-Dateien selbst schreiben (`/etc/pythia/capital.ack`, für ein Budget über 50 EUR
  `/etc/pythia/capital-raise.ack`) (`research/lab/lab/ops/capital.py`).
- Nach H2 entscheiden, wie Geld in HLP kommt und ob HLP in die Allokator-Regel aufgenommen wird
  (`results/hlp_h2_prereg.md`).

## Was die Antwort ändern würde

- H2 hält am 2026-12-16: dann liegt ein HLP-Vorschlag vor, sonst bleibt alles auf Papier (`results/hlp_h2_prereg.md`).
- m4_hl_small besteht Gate 7 nach 30 Rebalances und erreicht über die Beförderung Stufe 4: erst dann käme es mit
  mindestens 170 USD bei 2x in Frage (`results/gate7_perps.md`, `results/hl_small_capital.md`).
- Die HL-Schatten-Orders landen auf main und bestätigen den Bericht von Lane 12070
  (`<data>/reports/lanes/12070-hl-order-shadow-m4-hl-small.json`).
