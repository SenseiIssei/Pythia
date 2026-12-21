# Weg (d) als Schattenspalte der Leiter: wer heute am nächsten wäre, und wann

Stand 2026-12-21, aus `<data>/reports/forward/power.json` und `<data>/reports/forward/latest.json` dieses Tages, so
wie die Spalte `route_d` in `lab.ops.ladder` sie rechnet. Vorregistriert in `results/ladder_route_d_prereg.md`
(eigener Commit, vor dem Code). **Ein Vorschlag, nicht entschieden: keine Stufe, kein Tor, keine Beförderung (A4) und
nicht live_ready.json lesen die Spalte; sie gilt erst, wenn der Eigentümer ja schreibt.** Kein Trial (0, in
`lab.ops.trial_audit` erklärt).

## Die Spalte für alle 76 Kandidaten

- würde bestehen: 0
- noch nicht: 6 (F1 `stinkbid`, m4_perps, vier Schatten der Wochenfabrik)
- scheitert: 70, jeder mit Grund: 33 nicht ungesehen (22 ohne bekannte Vorregistrierung, 11 mit einem Record, der am Tag der
  Vorregistrierung oder davor beginnt),
  32 ohne Vorwärts-Record in `power.json` (EQ1, P3, die pump.fun-Regeln, hlp, weekend_fade, Genome ohne Schatten),
  5 ohne validierten Sharpe über 0 (keine Stichprobengröße festlegbar, darunter C1 `stinkbid_cb`)

## Am nächsten

| Kandidat | Einzeltest bei | bisher | noch nötig beim heutigen Tempo | Einzeltest etwa | danach T8s e-Wert bei 20 |
|---|---|---|---|---|---|
| F1 `stinkbid` | 121 Fills (T8s 474 Tage bei 0,25 validierten Fills am Tag) | 15 Fills in 19 Tagen seit 2026-12-02 | 134 Tage | 2027-05-04 | etwa 258 Tage beim heutigen Tempo, also frühestens um 2028-01-17 |
| m4_perps | 4.458 Tage (T8s feste Stichprobe) | 57 Tage, 39 Umschichtungen seit 2026-10-21 | 4.401 Tage | 2039-01-08 | etwa 7.982 Tage beim validierten Sharpe |
| Wochenfabrik e0805d34fe2a | 7.737 Tage | 30 Tage seit 2026-11-01, keine Tradezahl im Vorwärtsbericht | 7.707 Tage | 2048-01-06 | nicht in power.json |
| Wochenfabrik 1aa46b2042a8, 2c3a478e84c9, f816878de7f6 | 8.327 bis 9.199 Tage | 8 bis 30 Tage | 8.297 bis 9.169 Tage | 2049 bis 2052 | nicht in power.json |

- F1 ist nur so nah, weil seine Fills bisher etwa dreimal so schnell kommen wie validiert (15 in 19 Tagen gegen 0,25
  am Tag). Beim validierten Tempo wären die 474 Tage am 2028-03-20 erreicht (T8s eigene Zahl, gerechnet ab dem Start).
  Alle 15 Fills fielen auf 3 Tage (`power.json`); ein ruhiger Markt schiebt das Datum nach hinten.
- Den e-Wert nach dem Einzeltest schreibt `lab.paper.power` heute nicht (Feld `e_edge_after`). Ein bestandener
  Einzeltest zeigt deshalb "noch nicht", bis der Eigentümer den Weg wählt und eine eigene Aufgabe das Feld ergänzt.
- Die Schatten der Wochenfabrik haben im Vorwärtsbericht keine Tradezahl; erreichen sie ihre Tage ohne sie,
  scheitern sie geschlossen.

## Was knapp nicht zählt (Regel R1: nur Tage nach der Vorregistrierung)

- m4_hl_small wäre der schnellste Tages-Record (T8: 1.560 Tage), sein Record beginnt aber am 2026-10-30, dem Tag, an
  dem M4H2 committet wurde. perps_neutral und funding_carry ebenso (beide 2026-10-21 am Tag ihrer Vorregistrierung).
  Die Regel verlangt "später als", ein Tag gleich zählt nicht.
- F2 `stinkbid_f2`: der Record beginnt am 2026-12-07, die Vorregistrierung wurde am 2026-12-09 committet.
- picks_ls_v2: nachträglich registriert (2026-12-01), der Record beginnt 2026-10-07.
- Ein neuer Record nach der Vorregistrierung würde für diese Bücher zählen; das ist eine Entscheidung des Eigentümers,
  keine dieser Spalte.

## Technik

Die Tage der Vorregistrierungen kommen aus git; der Lab-Server hat kein git, dort liest die Leiter dieselben Tage aus
`ROUTE_D_COMMITTED` (aus git am 2026-12-21, ein Test vergleicht jeden mit git). Mit und ohne git gibt die Spalte auf
den Daten von 2026-12-21 dieselben 76 Urteile. Stufe, nächste fehlende Bedingung, A4 und live_ready sind auf der
Prüf-Fixture Byte für Byte wie vorher (`tests/fixtures/ladder_route_d_before.json`, `tests/test_ladder.py`).
