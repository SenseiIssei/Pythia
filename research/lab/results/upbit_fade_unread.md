# The Upbit fade on the 53 unread markets: ready for the one look

Pre-registered in `results/upbit_fade_unread_prereg.md` (committed first), the events in `results/upbit_fade_unread_events.csv`.
Code: `lab.experiments.upbit_fade_unread`, tests `tests/test_upbit_fade_unread.py`. The tables below the marker are generated.

## Für den Besitzer: jetzt hinsehen oder warten?

**Empfehlung: warten.** Entscheiden musst nur du. Bis zu deinem Ja wertet niemand die Kurse nach diesen Listings aus.

**Worum es geht.** Fällt eine Coin in der Woche nach ihrem Won-Listing auf Upbit gegen BTC? Bei 95 alten Ereignissen ja
(+631 bps je Ereignis, t 3,10), an der Börse Bithumb nein (109 Ereignisse, -57 bps). 53 neuere Upbit-Märkte sind noch
ungelesen und taugen genau einmal als ehrlicher Test. Davon zählen **25** (12 auf Hyperliquid handelbar), 25 fallen weg, 3
warten, weil dem Datenspeicher der 28. und der 31.10. fehlen.

**Bestanden** (t über 2) hieße: Vorschlag für einen kleinen Echtgeldtest, mehr nicht. **Nicht bestanden** hieße: kein
Vorschlag, keine Variante, aber auch kein Beweis dagegen. Das Papierbuch läuft in beiden Fällen unverändert weiter.

| wahrer Effekt | Chance zu bestehen (25) | mit den 3 wartenden (28) | mit den echten Ausreißern der 95 (25) |
|---|---|---|---|
| voll (+631 bps) | 32 % | 35 % | 48 % |
| halb (+316 bps) | 12 % | 13 % | 26 % |
| null (falsch bestanden) | 3 % | 3 % | 8 % |

**Warum warten.** Selbst ein voller Effekt fällt eher durch, als dass er besteht. Ein Durchfallen würde wenig sagen, und
die unberührten Daten wären weg; für 80 % Chance bräuchte es etwa 81 Ereignisse. Warten macht den Test nicht stärker,
kostet aber nichts. Am meisten nützt der Blick nach dem Urteil des Papierbuchs (40 Ereignisse, etwa 18 Monate): Besteht
es, sind die 53 eine zweite, unabhängige Prüfung, bevor Geld fließt.

**Falls doch jetzt:** Erst die zwei fehlenden Tage nachladen (Binances Archiv hat sie), dann die Tabelle neu erzeugen und
einchecken, dann einmal `--look`. Solange die Lücke da ist, bricht das Programm ab.

<!-- generated below by lab.experiments.upbit_fade_unread; edit above this line only -->

## Events

53 markets, 25 eligible on 23 days, 12 of them live on Hyperliquid on day d. Left out: 15 no perp, 5 pegged, 1 perp dead or reused, 4 perp under 30 days old. 3 wait for days the store lacks.

| market | day | status | reason | perp | age_days | clash_check | hyperliquid | by_hand | note |
|---|---|---|---|---|---|---|---|---|---|
| KRW-AI | 2026-06-30 | event | eligible, every check passed | AIGENSYNUSDT | 62 | pass | no | Gensyn, its perp is AIGENSYNUSDT; AIUSDT was Sleepless AI's |  |
| KRW-OPG | 2026-07-07 | event | eligible, every check passed | OPGUSDT | 76 | pass | no |  |  |
| KRW-DRV | 2026-07-14 | out | no perp |  |  |  | no |  |  |
| KRW-O | 2026-07-23 | out | perp under 30 days old | OUSDT | 29 |  | no |  |  |
| KRW-MORPHO | 2026-07-25 | event | eligible, every check passed | MORPHOUSDT | 605 | pass | yes |  |  |
| KRW-EUL | 2026-07-26 | event | eligible, every check passed | EULUSDT | 286 | pass | no |  |  |
| KRW-GEOD | 2026-07-27 | out | no perp |  |  |  | no |  |  |
| KRW-RLUSD | 2026-07-28 | out | pegged |  |  |  | no | stablecoin (Ripple USD) |  |
| KRW-META2 | 2026-07-29 | out | no perp |  |  |  | no | MetaDAO; METAUSDT follows the stock of Meta Platforms |  |
| KRW-USDG | 2026-07-30 | out | pegged |  |  |  | no | stablecoin (Global Dollar) |  |
| KRW-CFX | 2026-07-31 | event | eligible, every check passed | CFXUSDT | 1257 | pass | yes |  |  |
| KRW-HOME | 2026-08-04 | event | eligible, every check passed | HOMEUSDT | 420 | pass | no |  |  |
| KRW-QUID | 2026-08-04 | out | no perp |  |  |  | no |  |  |
| KRW-GRVT | 2026-08-05 | out | perp under 30 days old | GRVTUSDT | 5 |  | no |  |  |
| KRW-CAP | 2026-08-06 | event | eligible, every check passed | CAPUSDT | 40 | pass | no | a protocol's token, not pegged |  |
| KRW-BSB | 2026-08-07 | event | eligible, every check passed | BSBUSDT | 135 | pass | no |  |  |
| KRW-KMNO | 2026-08-07 | event | eligible, every check passed | KMNOUSDT | 595 | pass | no |  |  |
| KRW-DOS | 2026-08-11 | out | perp under 30 days old | DOSUSDT | 0 |  | no |  |  |
| KRW-PROM | 2026-08-12 | event | eligible, every check passed | PROMUSDT | 574 | pass | no |  |  |
| KRW-CRV | 2026-08-21 | event | eligible, every check passed | CRVUSDT | 2180 | pass | yes |  |  |
| KRW-FOLD | 2026-08-23 | out | no perp |  |  |  | no |  |  |
| KRW-LIT | 2026-08-24 | event | eligible, every check passed | LITUSDT | 2013 | pass | yes |  | ticker broken before, last on 2025-12-23 |
| KRW-NCT | 2026-08-26 | out | no perp |  |  |  | no |  |  |
| KRW-EURC | 2026-08-28 | out | pegged |  |  |  | no | stablecoin (the euro) |  |
| KRW-CP | 2026-09-08 | out | no perp |  |  |  | no |  |  |
| KRW-BFC | 2026-09-10 | out | no perp |  |  |  | no |  |  |
| KRW-JPYC | 2026-09-17 | out | pegged |  |  |  | no | stablecoin (JPY Coin) |  |
| KRW-PYUSD | 2026-09-17 | out | pegged |  |  |  | no | stablecoin (PayPal USD) |  |
| KRW-CASHCAT | 2026-09-28 | out | no perp |  |  |  | yes |  |  |
| KRW-POD | 2026-10-02 | out | no perp |  |  |  | no |  |  |
| KRW-NMR | 2026-10-06 | event | eligible, every check passed | NMRUSDT | 1202 | pass | no |  |  |
| KRW-PONS | 2026-10-08 | event | eligible, every check passed | PONSUSDT | 32 | pass | yes |  |  |
| KRW-KAIA | 2026-10-09 | event | eligible, every check passed | KAIAUSDT | 674 | pass | no | KLAY before its won market, own perp |  |
| KRW-GTC | 2026-10-12 | event | eligible, every check passed | GTCUSDT | 1949 | pass | no |  |  |
| KRW-RSR | 2026-10-12 | event | eligible, every check passed | RSRUSDT | 2184 | pass | yes |  |  |
| KRW-PUFFER | 2026-10-15 | out | perp dead or reused | PUFFERUSDT | 498 |  | no |  | 31 of 31 days without a bar or volume |
| KRW-CT | 2026-10-19 | out | perp under 30 days old | CTUSDT | 18 |  | no |  |  |
| KRW-MPLX | 2026-10-20 | out | no perp |  |  |  | no |  |  |
| KRW-AXIS | 2026-10-21 | out | no perp |  |  |  | no |  |  |
| KRW-BMT | 2026-10-24 | event | eligible, every check passed | BMTUSDT | 586 | pass | no |  |  |
| KRW-NIL | 2026-10-27 | event | eligible, every check passed | NILUSDT | 582 | pass | yes |  |  |
| KRW-CARDS | 2026-11-05 | out | no perp |  |  |  | no |  |  |
| KRW-HYPE | 2026-11-10 | waits | undecided, the store lacks days for every perp | HYPEUSDT | 529 |  | yes |  | no bar on 2026-10-28, 2026-10-31, BTC's neither |
| KRW-SANC | 2026-11-13 | out | no perp |  |  |  | no |  |  |
| KRW-ON | 2026-11-24 | waits | undecided, the store lacks days for every perp | ONUSDT | 396 |  | no |  | no bar on 2026-10-28, 2026-10-31, BTC's neither |
| KRW-HAEDAL | 2026-11-27 | waits | undecided, the store lacks days for every perp | HAEDALUSDT | 575 |  | no |  | no bar on 2026-10-28, 2026-10-31, BTC's neither |
| KRW-MEME2 | 2026-12-02 | event | eligible, every check passed | MEMEUSDT | 1125 | pass | yes | Memecoin, its perp is MEMEUSDT |  |
| KRW-RITUAL | 2026-12-02 | out | no perp |  |  |  | no |  |  |
| KRW-STABLE | 2026-12-04 | event | eligible, every check passed | STABLEUSDT | 393 | pass | yes | a chain's token, not pegged |  |
| KRW-STRK | 2026-12-07 | event | eligible, every check passed | STRKUSDT | 1021 | pass | yes |  |  |
| KRW-IOTX | 2026-12-09 | event | eligible, every check passed | IOTXUSDT | 1945 | pass | no |  |  |
| KRW-BNB | 2026-12-15 | event | eligible, every check passed | BNBUSDT | 2500 | pass | yes |  |  |
| KRW-NOT | 2026-12-17 | event | eligible, every check passed | NOTUSDT | 945 | pass | yes |  |  |

## Power: the chance of a clustered t above 2

From the published means and deviations only (95 events 631 and 1,988 bps; 49 on Hyperliquid 660 and 1,456). At effect zero it is the chance of a false pass. One day one draw: the events of a day move as one. Simulated: 100,000 samples, seed 0. Published returns: drawn from the stored returns of those events, moved to the mean. Needed: events for an 80 % chance. Judged is all that is eligible, never Hyperliquid's part.

| set | events | days | effect | true mean | one day one draw | simulated | independent | independent, simulated | published returns | needed |
|---|---|---|---|---|---|---|---|---|---|---|
| all eligible | 25 | 23 | full | 631 | 31.5 % | 32.6 % | 35.4 % | 35.7 % | 47.6 % | 81 |
| all eligible | 25 | 23 | half | 316 | 11.7 % | 12.4 % | 12.8 % | 13.1 % | 26.3 % | 321 |
| all eligible | 25 | 23 | zero | 0 | 2.9 % | 3.0 % | 2.9 % | 3.0 % | 7.7 % |  |
| with those that wait | 28 | 26 | full | 631 | 34.7 % | 35.6 % | 38.6 % | 38.7 % | 48.7 % | 81 |
| with those that wait | 28 | 26 | half | 316 | 12.5 % | 12.9 % | 13.6 % | 13.8 % | 26.7 % | 321 |
| with those that wait | 28 | 26 | zero | 0 | 2.8 % | 2.9 % | 2.8 % | 2.9 % | 7.6 % |  |
| live on Hyperliquid | 12 | 12 | full | 660 | 36.2 % | 36.1 % | 36.2 % | 36.1 % | 43.9 % | 40 |
| live on Hyperliquid | 12 | 12 | half | 330 | 14.0 % | 14.1 % | 14.0 % | 14.1 % | 17.3 % | 158 |
| live on Hyperliquid | 12 | 12 | zero | 0 | 3.5 % | 3.5 % | 3.5 % | 3.5 % | 3.5 % |  |

## The look

Not made. It needs the owner's yes; no return of these events exists.
