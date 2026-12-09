# N3: new Hyperliquid perps short against BTC, from day 3 after the listing

Pre-registered in `results/hl_listing_short_n3_prereg.md` (committed first). Code: `lab.experiments.hl_listing_short_n3`,
data `lab.collect.hl_perps_1d`, tests `tests/test_hl_listing_short_n3.py`. The tables below the marker are generated.

Run 2026-12-09 on the server in a scratch folder (`/root/n3-run`, mounted as `/free`): the collector's first run
(235 perps, 56 of them delisted, 209,202 daily candles, no error) and a copy of `<data>/free/perps_all/hyperliquid`.
Nothing was written to the lab's lake. The two trials went into the run's copy of R5's registry (5,491 lines
before, 5,493 after); the server's registry gets them from `lab.ops.trial_audit --register`. No account, key,
order or book.

## Reading

**Not worth it, both rules. The new perps do lag BTC, but the squeezes take the edge and what is left is not
stable. Nothing is proposed.**

- h30 (held 30 days): 127 events, mean +380 bps of N, median +337, 52 % won, but t 1.02 and the month bootstrap's
  5th percentile -428 bps. By listing day the first half (80 events to 2024-12-31) lost 121 bps on average, the second
  (47 from 2025-01-01) made +1,232: the sign depends on the period.
- h7 (held 7 days): mean -26 bps, t -0.10. A week is too short for the lag and long enough for the squeezes.
- **The lag is there**: over 30 days the new perps lost 458 bps against BTC on average (the coin's price +90 bps
  for the short, BTC's +368 for the long). That is much less than the 15.8 % W6 measured for Binance spot listings
  from their first day, which N3 enters only from day 3 and holds as a short.
- **The squeeze decides it**: the stop at 1.40 x entry fired in 59 of 127 events at 30 days (39 at 7 days), on average
  -3,620 bps each; 20 of the 59 within two days of the entry, 32 within four. The largest: 0G went to 2.41 x its
  entry in three days.
- Funding cost the short 29 bps over 30 days on average (new perps' funding is often negative), costs 50 bps. The cost
  stresses change little (+400 bps at 5, +330 at 40).
- The 150 USD account at the 10 USD minimum took all 127 events (at most 11 open at once) and ended at 197.24 USD:
  +10.1 % a year with a drawdown of -36.1 %, DSR 0.000.

## Limits

- The stop acts on the daily trade high. Hyperliquid liquidates on its mark price, which is smoother; some stops may
  have fired on a wick the mark never reached (BABY's high was exactly 1.40 x). The stop is therefore conservative.
  Holding through the squeezes instead is not tested here: it would be a new rule and needs its own registration.
- The listing day is the first daily candle. 74 perps whose candles start before 2023-06-01 are left out, among them
  relistings whose old candles go back further; 28 whose funding started more than 7 days after the first candle are
  named below.
- Delisted perps are in (meta lists them, their candles answer); none was delisted inside a hold.
- Half spreads are fixed (15 bps on the new perp), not measured: books of perps delisted since cannot be read.
- Not independent of W6 (see the pre-registration).

<!-- generated below by lab.experiments.hl_listing_short_n3; edit above this line only -->

Generated 2026-12-09T08:16:59+00:00. Lake `/free`; nothing at or after 2026-07-01 00:00 UTC read. Costs a round trip: 4 taker fills at 4.5 bps, half spreads 15.0 bps on the new perp and 1.0 on BTC (judged), 5 and 40 beside. Squeeze stop at 1.40 x entry. Trials: hand:hl_listing_short_n3:h30, hand:hl_listing_short_n3:h7 (counted); pool 7,732.

## Listings

127 listings can be events. Left out: 74 first traded before 2023-06-01; 28 whose first funding came more than 7 days after the first candle (pre-launch hyperps and relistings); 0 without funding; 0 without a candle on day L + 2.

Left out for late funding: AERO (2024-12-04, 2025-11-11), AI (2024-01-08, 2024-02-19), AIXBT (2024-12-20, 2025-01-01), ARK (2023-09-19, 2023-10-06), AVNT (2025-09-09, 2025-09-21), BNT (2023-08-10, 2023-10-08), CAKE (2023-11-02, 2023-12-30), CYBER (2023-08-21, 2023-08-31), HEMI (2025-08-29, 2025-09-24), INIT (2025-04-16, 2025-04-24), LISTA (2024-06-20, 2024-06-28), MAV (2023-06-29, 2023-12-20), MEW (2024-06-17, 2024-07-23), MORPHO (2024-11-27, 2025-01-17), NEIROETH (2024-09-06, 2024-10-23), NTRN (2023-11-14, 2023-12-12), OM (2024-02-13, 2025-02-16), OMNI (2024-04-17, 2024-04-29), PAXG (2025-03-27, 2025-04-06), PENDLE (2023-07-28, 2023-10-26), RLB (2023-06-28, 2023-08-02), SAGA (2024-04-09, 2024-04-21), SKY (2025-09-09, 2025-09-17), SPX (2024-12-10, 2025-01-07), STABLE (2025-11-06, 2025-12-08), STRAX (2023-10-11, 2023-10-26), SYRUP (2025-05-07, 2025-06-26), UNIBOT (2023-06-14, 2023-08-02).

## Rules

Per event in bps of N (net of costs at 15 bps), t of the mean, the month bootstrap's 5th percentile:

| rule | events | mean | median | won | t | boot 5 % | half 1 / half 2 | stops (mean) | delisted | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| h30 | 127 | +380 | +337 | 52 % | 1.02 | -428 | -121 (80) / +1232 (47) | 59 (-3620) | 0 | not worth it |
| h7 | 127 | -26 | +851 | 60 % | -0.10 | -623 | -424 (80) / +652 (47) | 39 (-4042) | 0 | not worth it |

The mean per event split (bps of N) and the cost stresses (mean / t):

| rule | coin price (short) | BTC price (long) | funding | costs | at 5.0 bps | at 40.0 bps |
|---|---|---|---|---|---|---|
| h30 | +90 | +368 | -29 | -50 | +400 / 1.08 | +330 / 0.89 |
| h7 | -80 | +128 | -24 | -50 | -6 / -0.02 | -76 / -0.28 |

The 150 USD account (every event at 10 USD a leg while the margin allows):

| rule | taken | skipped | most open | end USD | a year | max DD | DSR all / hand |
|---|---|---|---|---|---|---|---|
| h30 | 127 | 0 | 11 | 197.24 | +10.1 % | -36.1 % | 0.000 / 0.000 |
| h7 | 127 | 0 | 5 | 146.88 | -0.8 % | -39.0 % | 0.000 / 0.000 |

## Reading

- **h30: not worth it**: fails t above 2 and month bootstrap 5th percentile above 0; both halves positive.
- **h7: not worth it**: fails mean net above 100 bps; t above 2 and month bootstrap 5th percentile above 0; both halves positive.
- h30 worst event LOOM (2023-09-28, stop) -6495 bps; best ZEREBRO (2025-01-02) +9252 bps.
- h7 worst event AZTEC (2026-02-12, stop) -6042 bps; best JELLY (2025-01-30) +5122 bps.
