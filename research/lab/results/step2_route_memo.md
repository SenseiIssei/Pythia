# Stufe 2: Tagesbücher erreichen sie nicht. Die Wege und die Fehlalarme, die jeder zuließe

Entscheidungsvorlage für den Eigentümer, Stand 2026-12-14. Vorregistriert in `results/step2_route_memo_prereg.md`
(eigener Commit, vor der ersten Zahl). Prüfung: `tests/test_step2_route_memo.py`. Eine Vorlage, keine Regel:
`lab/ops/ladder.py`, `results/readiness_ladder_prereg.md`, alle Bücher und Jobs bleiben, wie sie sind. Kein Trial
(in `lab/ops/trial_audit.py` mit 0 erklärt). Jede Zahl nennt ihre Datei; "gerechnet" heißt: die Prüfung rechnet sie
mit `lab.metrics` aus den genannten Dateien nach.

## Teil 1: das Problem

Stufe 2 verlangt eine DSR von mindestens 0,95 über das ganze Register und über die Familie
(`results/readiness_ladder_prereg.md`). R5s Register zählt heute 7.769 Trials, der Rauschbalken liegt bei 3,35
Sharpe im Jahr (`<data>/reports/ladder/latest.md`). Die DSR fragt, ob der wahre Sharpe über dem besten von N reinen
Rauschversuchen liegt. Liegt der eigene Sharpe unter dem Balken, macht jeder weitere Tag die DSR kleiner; keine Länge
der Historie hilft (`results/perps_neutral_step2b.md`).

Jeder Kandidat mit gespeicherter Validierungsreihe (bis 2026-06-30), gegen den Balken von heute (gerechnet; die DSR
der letzten Spalte steht so in `<data>/reports/ladder/latest.md` und wird nachgerechnet):

| Kandidat | Reihe | Tage | eigener Sharpe im Jahr | nötig über diese Tage | Abstand | DSR heute |
|---|---|---|---|---|---|---|
| m4_perps | `results/m4_step2.json` | 910 | 0,89 | 4,55 | 3,67 | 0,000 |
| m4_hl_small | `results/m4_step2.json` | 910 | 1,43 | 4,45 | 3,03 | 0,001 |
| funding_carry | `results/funding_carry_step2.json` | 910 | 0,73 | 4,41 | 3,68 | 0,000 |
| perps_neutral | `results/perps_neutral_step2b.json` | 910 | 1,10 | 4,45 | 3,34 | 0,000 |
| picks_ls_v2 | `results/picks_ls_v2_step2.json` | 903 | 1,13 | 4,42 | 3,30 | 0,000 |
| stinkbid (je Fill, aufs Jahr gerechnet) | `results/stinkbid_step2.json` | 1.461 | 2,02 | 4,81 | 2,79 | 0,022 |

- Der Abstand ist in jeder Zeile größer als der eigene Sharpe: jeder Kandidat müsste seinen Sharpe mehr als
  verdoppeln. stinkbid zählt 227 effektive Fills (`<data>/reports/ladder/latest.md`).
- Das ist die Untergrenze für die Familie hand (alle außer m4_hl_small): ihr Balken lag schon bei 2.348 Trials bei
  3,95 (`results/perps_neutral_step2b.md`). Für m4_hl_small (Familie small) bindet der Balken über alle.
- EQ1 und die kleinen Bücher haben keine gespeicherte Reihe. Die Leiter verwirft EQ1s DSR als veraltet (0,000 über
  3.139 Trials, heute 7.769) und nimmt R10s Zeilen wie veröffentlicht: 0,000 über alle, über die Familie small
  0,028 (small50_tsmom1), 0,010 (small100_breakout_sol3), 0,004 (small40_spy_trend), 0,002 (small40_vol_target)
  (`<data>/reports/ladder/latest.md`). Ihr Sharpe müsste in jedem Fall über 3,35 liegen, der Grenze bei unendlich
  vielen Tagen. eq1_dual_mom_once scheitert schon an der späten Füllung (-16,6 % im Jahr, ebenda).
- Als einzelner vorregistrierter Test (N = 1) bräuchte perps_neutral etwa 823 Tage Papier
  (`results/perps_neutral_step2b.md`). Ein faireres Maß für pump.fun ist an seiner Simulation gescheitert: falsche
  Treffer 2,5 bis 25,0 %, über 5 % in 16 der 19 Formen (`results/dsr_bar_r7b.md`). Die Fabriken pausieren seit
  2026-11-23 (`results/search_pause.md`).

## Teil 2: die Wege

Trialrate: R5 zählte am 2026-11-23 7.390 Trials (`results/m4_step2.json`), heute 7.769
(`<data>/reports/ladder/latest.md`), also rund 6.587 im Jahr (gerechnet). Stufe 3 verlangt außerdem 30 Tage
Aufzeichnung und T8s "vorher"-Bericht; ohne diesen Bericht scheitert Stufe 3 auf jedem Weg, und es gibt ihn heute
nicht (`results/readiness_ladder_prereg.md`). Stufe 5 erlaubt höchstens 50 EUR für 90 Tage (ebenda). Die
Kapital-Regel der Wochenseite: eine Zahl erst ab 30 Tagen Aufzeichnung, aus der unteren Grenze des 95-%-Bands
(`<data>/reports/weekly/latest.md`).

### (a) Die Leiter bleibt, wie sie ist

- **Fehlalarme:** Ein Kandidat ohne Vorteil mit normalen Tagen bräuchte über 910 Tage einen Sharpe von 4,40 im Jahr.
  Die Chance, dass sein Sharpe das zufällig schafft, liegt bei etwa 2e-12 je Kandidat; selbst wenn jeder der 6.587
  Trials eines Jahres beurteilt würde, in der Größenordnung 1e-8 Fehlalarme im Jahr (gerechnet). Bei schiefen Tagen
  und Auswahl des besten Trials liegt die echte Rate höher (beim alten Balken 10,0 bis 16,0 % auf pump.fun-artigen
  Familien, `results/dsr_bar_r7b.md`), am Ergebnis ändert das nichts.
- **Frühestens Stufe 3:** nie für einen heutigen Kandidaten. Der höchste eigene Sharpe (2,02, stinkbid) liegt unter
  3,35 (Teil 1, `<data>/reports/ladder/latest.md`).
- **180 EUR:** kein Euro echtes Geld über die Leiter. Das Papier nach der Kapital-Regel steht bei -16,27 € im Monat,
  zum Ziel fehlen 196,27 € (`<data>/reports/weekly/latest.md`).

### (b) Ein vorregistrierter Vorwärts-Record als ein Test (T8s e-Wert bei 20)

- **Fehlalarme:** höchstens 5 % je Record über seine ganze Laufzeit (`results/forward_power_t8_prereg.md`).
  Gemessen: 1,4 bis 4,7 % über 3 Jahre tägliches Hinsehen (`results/forward_power_t8.md`), für F1, F2 und C1 4,8,
  6,0 und 1,5 % unter der Schranke von 6,5 % (`results/stinkbid_power.md`). `<data>/reports/forward/power.md`
  führt 41 Records, alle in den letzten 69 Tagen begonnen. Zählt jeder als eigener Test, sind das bis zu 2,05
  falsche "Vorteil gezeigt" im Jahr (gerechnet). Die Vielzahl wandert nur vom Register in die Zahl der Records.
- **Frühestens Stufe 3:** der schnellste Tages-Record braucht 7,6 Jahre (m4_hl_small, 2.787 Tage beim validierten
  Sharpe 1,20; `<data>/reports/forward/power.md`); m4_perps 7.982 Tage. F1 könnte bis 2027-05-14 einen Vorteil
  zeigen, aber nur, wenn die Fills weiter etwa fünfmal so schnell kommen wie validiert; beim validierten Tempo 801
  Tage, bis etwa 2029-02 (`results/stinkbid_power.md`).
- **180 EUR:** echtes Geld (Stufe 5, 50 EUR) frühestens nach 2027-05-14 und dem Schließfach. Beim besten
  Papierbuch nach der Kapital-Regel (m4_perps, untere Grenze +5,4 % im Monat) brächten 50 EUR 2,70 € im Monat (gerechnet); für 180 EUR braucht es
  3.321,15 € (`<data>/reports/weekly/latest.md`), das 66,42-fache der Grenze (gerechnet).

### (c) Ein vorregistrierter Bestätigungstest auf Daten, die kein Trial gesehen hat, als N = 1

Bedingung: Liste der Werte und Regel stehen fest, bevor ein Preis gelesen wird.

- **Fehlalarme:** 5 % je Test (DSR 0,95 bei N = 1 ist ein einseitiger Test zu 5 %). Mit der Bedingung gab es bisher
  einen solchen Test: X17, S1s Stink Bids auf 17 Coins, die S1 nie sah, PASS mit 4261 Fills und 55,9 bps je Fill
  (`results/stinkbid_x17.md`). Je Jahr also 5 % mal die Zahl solcher Tests. Ohne die Bedingung könnte jeder Trial
  des Jahres so heißen: bis zu 329,37 Fehlalarme im Jahr (gerechnet). Der Weg steht und fällt mit der Bedingung.
  X17 wurde nach seiner eigenen Regel beurteilt, nicht nach einer DSR bei N = 1; ob das zählt, entscheidet der
  Eigentümer. Das Schließfach ab 2026-07-01 (R6) ist ebenfalls ungesehen, gehört aber zu Stufe 4.
- **Frühestens Stufe 3:** nur F2 (`stinkbid_f2`, seit 2026-12-07) hat einen solchen Test. Die übrigen Zeilen von
  Stufe 2 fehlen ihm noch: kein geprüfter Record, kein Leck-Check, keine PBO (`<data>/reports/ladder/latest.md`).
  Danach frühestens 30 Tage nach dem Start und erst mit T8s Bericht.
- **180 EUR:** F2 hat noch keine Kapitalzahl (unter 30 Tagen Aufzeichnung, `<data>/reports/weekly/latest.md`);
  echtes Geld erst nach Schließfach und 90 Tagen mit 50 EUR.

### (d) Gemischt: (c) bis Stufe 2, (b) als Stufe 3

- **Fehlalarme:** ein Kandidat ohne Vorteil muss beide Tests auf getrennten Tagen bestehen: höchstens 0,25 % je
  Kandidat (gerechnet), je Jahr 0,25 % mal die Zahl der Bestätigungstests.
- **Frühestens Stufe 3:** F2s e-Wert braucht beim Fill-Tempo von X17 1.036 Tage (bis etwa 2029-10), beim heutigen
  Tempo etwa 60 Jahre (`results/stinkbid_power.md`).
- **180 EUR:** echtes Geld nicht vor Stufe 3, danach 50 EUR wie bei (b) (`results/readiness_ladder_prereg.md`).

## Teil 3: Vorschlag (nur ein Vorschlag; die Wahl und jede Änderung der Leiter liegen beim Eigentümer)

Weg (d), in strenger Form: (c) nur für Tests, deren Liste und Regel vor dem ersten Preis committet sind, jeder Test
ein erklärter Trial in R5; (b) als Stufe 3 mit dem e-Wert bei 20 je Record, jeder Record ein erklärter Trial (wie
trial_audit es für F1, F2 und C1 schon tut). Die Gründe, mit den Zahlen von oben (`results/stinkbid_power.md`,
`<data>/reports/forward/power.md`, `<data>/reports/weekly/latest.md`): (a) hat praktisch keine Fehlalarme, aber auch
keine Trennschärfe; kein heutiger Kandidat kommt je durch. (b) allein dauert Jahre und ließe bei 41 Records bis zu
2,05 Fehlalarme im Jahr zu. (c) allein hängt nur an der Disziplin. (d) lässt höchstens 0,25 % je Kandidat zu.
Konfidenz: mittel. Unsicher sind, wie oft es wirklich ungesehene Daten gibt, und die schiefen Fills (F2s 6,0 % liegen
schon über 5 %). Für das Ziel von 180 EUR ändert kein Weg bald etwas: selbst das beste Papierbuch bräuchte 3.321,15 €
Kapital, die Stufe 5 erlaubt 50 EUR. Wählt der Eigentümer (b), (c) oder (d), braucht die Leiter eine eigene
Vorregistrierung vor jeder Codeänderung.
