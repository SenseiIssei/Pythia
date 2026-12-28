# Gate 7 for picks_ls_v2

Pre-registered in `results/gate7_picks_prereg.md` (committed first). Code: `lab.paper.gate7_picks`, called by
`lab.paper.review_perps`; tests `tests/test_gate7_picks.py`. Run 2026-12-28 on the server's data, read only. The tables
below the marker are generated. No book, rule, limit, job, live file or wallet changed; 0 trials.

## Verdict

**The capital number cannot be believed yet: the gate is at "not yet" (83 days, 12 of 30 rebalances, about the end of
April 2027), the book so far moves with its replay at 0.51 only, and one more day of record moves the number itself from
16,710 to 109,328 EUR (W2's arithmetic on the journal to 2026-12-27 and to 2026-12-28; 10,192 on 2026-12-23).**

| | value |
|---|---|
| gate 7, the line that counts | **not yet**: 83/30 days, 12/30 rebalances |
| correlation with the replay, filled at 00:00 UTC | 0.51 over 81 rows (the limit is 0.70) |
| at the book's own run hour, known rows, never judged | 0.66 over 72 rows; judged rows (after 2026-12-28): 0 |
| paper against replay, same rows (2026-10-07 to 12-26) | +23.0 % against +10.1 % |
| booked costs against the model | 1.00x **by construction**: the journal books the band's own 10 bps, it proves nothing |
| at Kraken Futures' recorded books | 8.9 bps a unit traded, less than the booked 10 |

If the correlation stayed where it is, the book would fail in April, as m4_perps, perps_neutral and funding_carry do now.

## The replay

- PLS2's stored band came back first: 903 days, largest difference 5.0e-11, which is the rounding of the stored file. Its
  scores were no longer on the server; M2 v2 fitted again today on the rows to 2026-06-30 gives the same series.
- The replay's paper days use M2 v2's 2026Q4 fold (575,460 rows). Shifting it by a day either way gives a correlation of
  0.07 and 0.08, so the days are aligned (a code check, not used for any verdict).
- The widest row is one coin. On 2026-12-21 the replay earned +5.3 %, the paper +1.5 %: the replay was short INITUSDT,
  whose Binance perp fell from 0.32 to 0.19 that day while its spot fell to 0.23 only. The paper did not hold it. The
  line at the run hour shifts returns on spot bars, so for such a coin it is only roughly right.

## Which score the paper used

Neither of the two fits in `models/picks_7d`: they are the engine's export. The book fits M2 v2 again inside every
rebalance and keeps no model, but since 2026-10-21 it records the rank of every coin. Of its 20 legs a rebalance the
replay holds 12 to 19, 15.3 on average. The 56 of 240 it lacks:

- **The spot panel, 22.** The recorded ranks give the leg, the same recipe on today's data does not. On 2026-11-25, 12-09
  and 12-16 the paper ranked **89, 95 and 102 coins, today's panel has 162, 173 and 183 for those days**, so
  it chose from little more than half of the universe. 14 of the 22 fall on these three. The nightly backfill ended "ok"
  before the book ran on all three mornings; why the coins were missing is not known here.
- **The perp side, 13.** The book's perp rows are a day older than its spot rows (the archive ends two days back at 05:30
  UTC). With the recorded ranks and the perps' last day before the decision day, 7 of the 10 rebalances come out 20 of 20
  and the others 18 or 19. This column was added after the first numbers and is not in the registration; names only.
- **The fit, 10**: the weekly refit against the quarter's.
- **The leak fix, 5**: only the code before 2026-12-22 gives the leg. M2's fit is chaotic in its input
  (`results/picks_ls_v2_leak_fix.md`), so this says "the old code would have", not that the leak itself chose the coin.
- **Cannot be told, 6**: the first two rebalances have no recorded ranks. Whether the rebalance of 2026-12-23 ran the old
  or the new code cannot be told from the names either (18 and 17 of 20; the recorded ranks 20).

## Costs and reach

- Kraken Futures: 5 bps taker plus a half spread of 3.7 bps on the 82 % of the traded weight with a recorded book, 8.7 bps.
  Hyperliquid: 4.5 plus 1.0, 5.5 bps on 80 %. With the coins without a book left at 10 bps: 8.9 and 6.4. The booked 10 bps
  is not too low. This is the best quote only (a leg is about 600 USD), recorded since 2026-11-23, and a coin is recorded
  only while it is among the 100 most liquid, so its thin days are missing.
- The traded weight rebuilt from names and prices matches the journal's turnover within 0.006 at every rebalance.
- **Most of the book can be traded where the owner can trade**: 17 to 20 of 20 legs on Kraken Futures, 16 to 19 on
  Hyperliquid. What is missing is nearly always a short, and those shorts earned much of the return: with the listed legs
  alone and the rest in cash **+15.9 % on Kraken Futures, +8.3 % on Hyperliquid, against +23.0 %** for all 20 the same way
  (the journal has +22.9 % to that run). A book without them is also up to 0.20 net long. Prices and funding are Binance's.

## Checks

- The stored replay of the four other books and their rows (and tsmom's two) are the same to the digit with the code
  before and after, from the same panel and journals.
- The weekly job on 2 cores: 15 minutes the first time (M2 v2 fitted for the band check, then kept in the review's cache),
  2.5 GB; its limits are 1 hour and 6 GB. The job's old part alone took 3 minutes here.
- The weekly page's flag for the book turns from "Tor 7 ohne Zeile" to "Tor 7 noch nicht".

## Seen on the way, not changed

The thin spot panel on three of twelve rebalances looks like a data fault of the paper run, not like the model. The book,
its rule and its record stay as they are here; finding the cause, and whether the book should refuse to rebalance on such
a panel, is a repair of its own.

The first weekly `gate7-replay` after the deploy (Sunday 22:30 UTC) writes the replay on the server; until then the row
stands with "no replay yet".

<!-- generated below by lab.paper.gate7_picks; edit above this line only -->

Generated 2026-12-28T08:46:57+00:00, journal to 2026-12-28. The stored band back first: {'ok': True, 'max_diff': 4.997778666609998e-11, 'days': 903}.

## Legs of the paper found again, of 20

| rebalance | R replay | N own recipe today | O the same, old code | S recorded ranks | S with the perp rows a day older | coins ranked then / on today's panel | why the replay lacks them |
|---|---|---|---|---|---|---|---|
| 2026-10-07 | 16 | 16 | 15 | n/a | n/a | n/a / 239 | the fit: PAXGUSDT; cannot be told: ONEUSDT, VTHOUSDT, MOVRUSDT |
| 2026-10-14 | 15 | 16 | 16 | n/a | n/a | n/a / 249 | the fit: PUMPUSDT; the leak fix: PAXGUSDT; cannot be told: HBARUSDT, MOVRUSDT, APTUSDT |
| 2026-10-21 | 16 | 18 | 18 | 19 | 20 | 243 / 243 | the fit: SOLUSDT, ZECUSDT; the spot panel: ENAUSDT; the perp side: ONDOUSDT |
| 2026-10-28 | 16 | 17 | 18 | 20 | 20 | 236 / 236 | the fit: XLMUSDT; the leak fix: MAGICUSDT; the spot panel: HBARUSDT, ONDOUSDT |
| 2026-11-04 | 15 | 14 | 16 | 17 | 20 | 218 / 218 | the leak fix: ONDOUSDT, BATUSDT; the spot panel: LTCUSDT, ZECUSDT; the perp side: MAGICUSDT |
| 2026-11-11 | 17 | 19 | 19 | 20 | 20 | 193 / 195 | the fit: XAUTUSDT, ARBUSDT; the spot panel: ONDOUSDT |
| 2026-11-18 | 17 | 17 | 16 | 19 | 20 | 175 / 177 | the spot panel: XRPUSDT, HBARUSDT; the perp side: BEAMXUSDT |
| 2026-11-25 | 12 | 12 | 12 | 18 | 20 | 89 / 162 | the spot panel: HBARUSDT, 1000SHIBUSDT, LTCUSDT, PENGUUSDT, ENAUSDT, ETHFIUSDT; the perp side: ZECUSDT, PROMUSDT |
| 2026-12-02 | 15 | 16 | 16 | 16 | 18 | 171 / 172 | the fit: PAXGUSDT, ZECUSDT; the perp side: PENGUUSDT, UNIUSDT, INJUSDT |
| 2026-12-09 | 13 | 12 | 13 | 17 | 19 | 95 / 173 | the spot panel: PAXGUSDT, DOTUSDT, UNIUSDT, PENGUUSDT; the perp side: OPUSDT, ETHFIUSDT, PROMUSDT |
| 2026-12-16 | 13 | 11 | 13 | 18 | 19 | 102 / 183 | the leak fix: XLMUSDT; the spot panel: 1000SHIBUSDT, PENGUUSDT, TAOUSDT, ZROUSDT; the perp side: PROMUSDT, RAREUSDT |
| 2026-12-23 | 19 | 17 | 18 | 20 | 20 | 181 / 181 | the fit: LINKUSDT |

56 legs of 240 are not the replay's: 10 the fit, 5 the leak fix, 22 the spot panel, 13 the perp side, 6 cannot be told.

## The turnover at a venue's cost

| venue | taker | recorded half spread | recorded coins | their share of the weight traded | all, the rest at the booked 10 bps |
|---|---|---|---|---|---|
| Kraken Futures | 5.0 | 3.68 | 8.68 bps | 81.7 % | 8.93 bps |
| Hyperliquid | 4.5 | 0.96 | 5.46 bps | 79.5 % | 6.39 bps |

Without a book on Kraken Futures: PROMUSDT (2.3 %), NILUSDT (2.2 %), WALUSDT (2.1 %), MOVRUSDT (1.4 %), BEAMXUSDT (1.3 %), METUSDT (1.2 %), MAGICUSDT (1.2 %), RAREUSDT (1.2 %), LSKUSDT (1.1 %), VTHOUSDT (1.1 %), OGNUSDT (1.1 %), ONEUSDT (1.0 %), HOMEUSDT (0.6 %), LISTAUSDT (0.6 %).

Without a book on Hyperliquid: PROMUSDT (2.3 %), WALUSDT (2.1 %), MOVRUSDT (1.4 %), QNTUSDT (1.4 %), MUBARAKUSDT (1.3 %), BEAMXUSDT (1.3 %), MAGICUSDT (1.2 %), RAREUSDT (1.2 %), LSKUSDT (1.1 %), VTHOUSDT (1.1 %), OGNUSDT (1.1 %), XAUTUSDT (1.1 %), BATUSDT (1.1 %), ONEUSDT (1.0 %), PORTALUSDT (0.6 %), HOMEUSDT (0.6 %), LISTAUSDT (0.6 %).

## The legs a venue lists (a description, not a rule)

| rebalance to | Kraken Futures: legs (long, short) | return | Hyperliquid: legs (long, short) | return | all 20 legs | journal | turnover journal / rebuilt |
|---|---|---|---|---|---|---|---|
| 2026-10-07 to 2026-10-14 | 17 (10, 7) | +1.46 % | 16 (10, 6) | +0.10 % | +3.51 % | +3.31 % | 1.001 / 1.001 |
| 2026-10-14 to 2026-10-21 | 19 (10, 9) | +1.27 % | 17 (10, 7) | +0.19 % | +1.42 % | +1.76 % | 0.642 / 0.639 |
| 2026-10-21 to 2026-10-28 | 19 (10, 9) | +1.32 % | 18 (10, 8) | +0.56 % | +1.47 % | +1.66 % | 0.643 / 0.646 |
| 2026-10-28 to 2026-11-04 | 18 (10, 8) | -1.18 % | 16 (10, 6) | -2.08 % | -0.42 % | +0.02 % | 0.642 / 0.642 |
| 2026-11-04 to 2026-11-11 | 17 (10, 7) | +0.91 % | 17 (10, 7) | +0.16 % | +0.75 % | +0.21 % | 0.531 / 0.527 |
| 2026-11-11 to 2026-11-18 | 19 (10, 9) | +4.54 % | 17 (9, 8) | +3.63 % | +5.15 % | +5.12 % | 0.654 / 0.654 |
| 2026-11-18 to 2026-11-25 | 19 (10, 9) | +2.40 % | 18 (10, 8) | +2.04 % | +3.34 % | +3.35 % | 0.810 / 0.811 |
| 2026-11-25 to 2026-12-02 | 18 (10, 8) | -1.11 % | 17 (10, 7) | -1.06 % | -0.94 % | -1.24 % | 0.751 / 0.751 |
| 2026-12-02 to 2026-12-09 | 20 (10, 10) | +3.79 % | 19 (10, 9) | +2.80 % | +3.78 % | +3.87 % | 0.755 / 0.749 |
| 2026-12-09 to 2026-12-16 | 19 (10, 9) | +3.42 % | 18 (10, 8) | +3.26 % | +3.92 % | +3.80 % | 0.583 / 0.582 |
| 2026-12-16 to 2026-12-23 | 18 (10, 8) | -0.29 % | 17 (10, 7) | -0.11 % | +0.25 % | +0.36 % | 0.648 / 0.650 |
| 2026-12-23 to 2026-12-27 | 18 (10, 8) | -1.44 % | 17 (10, 7) | -1.34 % | -1.09 % | -1.20 % | 1.026 / 1.029 |

Together: Kraken Futures +15.93 %, Hyperliquid +8.27 %, all 20 legs +23.01 % the same way.

Not listed on Kraken Futures (rebalances): PROMUSDT (3), BEAMXUSDT (2), MAGICUSDT (2), NILUSDT (2), WALUSDT (2), HOMEUSDT (1), LISTAUSDT (1), LSKUSDT (1), METUSDT (1), OGNUSDT (1), ONEUSDT (1), RAREUSDT (1), VTHOUSDT (1).

Not listed on Hyperliquid (rebalances): QNTUSDT (5), MOVRUSDT (4), BATUSDT (3), MUBARAKUSDT (3), PROMUSDT (3), BEAMXUSDT (2), MAGICUSDT (2), WALUSDT (2), HOMEUSDT (1), LISTAUSDT (1), LSKUSDT (1), OGNUSDT (1), ONEUSDT (1), PORTALUSDT (1), RAREUSDT (1), VTHOUSDT (1), XAUTUSDT (1).

Legs without a bar, held at 0 %: none.
