# Stink bids: the order size limit from recorded Hyperliquid books, result

Pre-registered in `results/stinkbid_exit_depth_prereg.md` (committed first). Code: `lab.experiments.stinkbid_exit_depth`, tests `tests/test_stinkbid_exit_depth.py`. Generated 2026-12-26T08:56:23+00:00. Books of the full days 2026-11-24 to 2026-12-25. 0 trials: a cost measurement on fills already counted.

**Reading: the limit was the proxy.** About a month of recording holds few cascades and nothing like 2025-10-10, when books may have been far thinner. **So this proposes no real money and no larger size**; no paper book, rule or exit changes.

## In words

- The median limit of the 19 coins that have one of their own is at least 2,000 USD: **the limit was the proxy**. With 103 USD for the others the median of all 20 is at least 2,000.
- On Hyperliquid's own minutes alone 6 coins have a limit of their own, median at least 2,000 USD ("the limit was the proxy"); with the old one for the others the median is 103, which would read "the limit is real", only because those were not measured.
- Below 2,000 USD: FIL 1,000 (not dearer, but 1 of its 498 stressed books did not hold 2,000).
- Without a limit of its own: TRX.
- The study's limit (10th percentile over the judged fills) goes from 103 to 1,943 USD. The entries' volume stand-in alone would give 2,974.
- 1x at 20 bps, stink bids alone (`stinkbid_capital`): the limit binds from 109,134 EUR instead of 5,761; up to there 810 EUR a month from the mean, 338 at the lower end (before 43 and 18). With the Upbit fade: the fade's stand-in depth binds first, from 10,461 EUR, and up to there 154 EUR a month from the mean and 71 at the lower end (before 5,754 EUR, 85 and 39).
- 2x at 20 bps, stink bids alone (`stinkbid_capital`): the limit binds from 54,567 EUR instead of 2,880; up to there 794 EUR a month from the mean, 317 at the lower end (before 42 and 17). With the Upbit fade: the fade's stand-in depth binds first, from 5,231 EUR, and up to there 146 EUR a month from the mean and 71 at the lower end (before 2,877 EUR, 80 and 39).
- S1's 9 bps hold 3 bps for the walk through the book. At 1,000 USD in stress the mean is above that in: ATOM 5.5, DOT 3.6.
- **The larger equities are arithmetic, not a plan.** They apply this month's books to four years of returns, 2025-10-10 included, and end near the largest size measured. What stays: that minute cost the stink bids' account at 2x 87 % of its starting equity (`results/stinkbid_capital.md`), and S1 failed step 2 of the ladder on deflation.
- Stressed books: 5,306, but on 12 days only (11-27, 12-03, 12-04, 12-05, 12-09, 12-10, 12-14, 12-15, 12-17, 12-18, 12-20, 12-22).

## The size limit per coin

The largest size whose mean round trip in the stressed set is at or under 20 bps: 1.5 maker entry, 4.5 taker exit, the measured exit cost. Only the six sizes, nothing above 2,000. Mean round trip in bps:

| coin | stressed books | days | 50 USD | 100 USD | 250 USD | 500 USD | 1,000 USD | 2,000 USD | limit USD | limit, Hyperliquid's minutes alone (books) |
|---|---|---|---|---|---|---|---|---|---|---|
| BTC | 255 | 3 | 6.3 | 6.3 | 6.3 | 6.3 | 6.3 | 6.4 | at least 2,000 | at least 2,000 (255) |
| ETH | 370 | 6 | 6.5 | 6.5 | 6.5 | 6.5 | 6.5 | 6.6 | at least 2,000 | at least 2,000 (298) |
| SOL | 269 | 3 | 6.3 | 6.4 | 6.5 | 6.5 | 6.5 | 6.6 | at least 2,000 | at least 2,000 (269) |
| AAVE | 228 | 3 | 7.0 | 7.1 | 7.1 | 7.3 | 7.5 | 7.9 | at least 2,000 | none, old one (0) |
| ADA | 300 | 4 | 7.4 | 7.4 | 7.6 | 7.7 | 8.0 | 8.4 | at least 2,000 | none, old one (0) |
| ATOM | 222 | 3 | 9.1 | 9.3 | 9.8 | 10.3 | 11.5 | 13.5 | at least 2,000 | none, old one (0) |
| AVAX | 223 | 3 | 7.3 | 7.4 | 7.6 | 7.8 | 8.0 | 8.5 | at least 2,000 | none, old one (0) |
| BCH | 156 | 2 | 7.6 | 7.6 | 7.7 | 8.0 | 8.5 | 9.3 | at least 2,000 | none, old one (0) |
| DOGE | 367 | 5 | 6.6 | 6.6 | 6.7 | 6.7 | 6.9 | 7.1 | at least 2,000 | at least 2,000 (72) |
| DOT | 301 | 4 | 8.8 | 8.8 | 8.9 | 9.1 | 9.6 | 10.2 | at least 2,000 | none, old one (0) |
| FIL | 498 | 7 | 7.8 | 7.9 | 8.1 | 8.4 | 9.0 | 10.1 (1 unfilled) | 1,000 | at least 2,000 (144) |
| LINK | 223 | 3 | 6.9 | 7.0 | 7.1 | 7.2 | 7.4 | 7.6 | at least 2,000 | none, old one (0) |
| LTC | 152 | 2 | 7.6 | 7.7 | 7.8 | 8.1 | 8.5 | 9.1 | at least 2,000 | none, old one (0) |
| NEAR | 501 | 6 | 6.8 | 6.8 | 6.9 | 7.0 | 7.2 | 7.5 | at least 2,000 | at least 2,000 (72) |
| PEPE | 299 | 4 | 7.8 | 7.9 | 8.0 | 8.2 | 8.4 | 8.7 | at least 2,000 | none, old one (0) |
| SUI | 370 | 4 | 6.8 | 6.9 | 6.9 | 7.1 | 7.3 | 7.7 | at least 2,000 | none, old one (0) |
| TRX | 0 | 0 | - | - | - | - | - | - | none, old one | none, old one (0) |
| UNI | 272 | 3 | 7.0 | 7.1 | 7.2 | 7.3 | 7.6 | 8.1 | at least 2,000 | none, old one (0) |
| XLM | 149 | 2 | 7.3 | 7.4 | 7.4 | 7.7 | 8.3 | 9.2 | at least 2,000 | none, old one (0) |
| XRP | 151 | 2 | 6.5 | 6.6 | 6.6 | 6.7 | 6.9 | 7.0 | at least 2,000 | none, old one (0) |

## In the accounts, before tax

Limits: old 103 USD (5 % of a minute's volume at entry and exit), new 1,943 (the exit from the books), both the 10th percentile over the judged fills; on Hyperliquid's minutes alone 152. First coin: the smallest limit of any coin, 1,000 USD, from where one coin's exit is too large. EUR a month in brackets, mean / lower end. The fade's limit is its stored stand-in depth; where it binds before the bids' there is no income beside theirs.

| account | leverage | bids' cost bps | net a year per 100, mean / lower end | old limit binds from EUR | new limit binds from EUR | first coin from EUR | fade binds from EUR |
|---|---|---|---|---|---|---|---|
| `stinkbid_capital`, stink bids alone | 1x | 9 | 11.03 / 5.82 | 5,761 (53 / 28) | 109,134 (1,003 / 529) | 56,155 (516 / 272) | - |
| `stinkbid_capital`, stink bids alone | 2x | 9 | 21.73 / 11.22 | 2,880 (52 / 27) | 54,567 (988 / 510) | 28,077 (508 / 263) | - |
| `stinkbid_capital`, stink bids alone | 1x | 20 | 8.91 / 3.71 | 5,761 (43 / 18) | 109,134 (810 / 338) | 56,155 (417 / 174) | - |
| `stinkbid_capital`, stink bids alone | 2x | 20 | 17.47 / 6.96 | 2,880 (42 / 17) | 54,567 (794 / 317) | 28,077 (409 / 163) | - |
| `event_books_capital`, stink bids alone | 1x | 9 | 10.59 / 2.78 | 5,754 (51 / 13) | 108,994 (962 / 252) | 56,083 (495 / 130) | - |
| `event_books_capital`, stink bids alone | 1x | 20 | 8.33 / 0.58 | 5,754 (40 / 3) | 108,994 (757 / 52) | 56,083 (389 / 27) | - |
| `event_books_capital`, with the fade | 1x | 9 | 19.62 / 9.96 | 5,754 (94 / 48) | 108,994, after the fade | 56,083, after the fade | 10,461 (171 / 87) |
| `event_books_capital`, with the fade | 1x | 20 | 17.68 / 8.10 | 5,754 (85 / 39) | 108,994, after the fade | 56,083, after the fade | 10,461 (154 / 71) |
| `event_books_capital`, stink bids alone | 2x | 9 | 20.72 / 4.97 | 2,877 (50 / 12) | 54,497 (941 / 226) | 28,041 (484 / 116) | - |
| `event_books_capital`, stink bids alone | 2x | 20 | 16.19 / 0.45 | 2,877 (39 / 1) | 54,497 (735 / 20) | 28,041 (378 / 11) | - |
| `event_books_capital`, with the fade | 2x | 9 | 36.98 / 19.78 | 2,877 (89 / 47) | 54,497, after the fade | 28,041, after the fade | 5,231 (161 / 86) |
| `event_books_capital`, with the fade | 2x | 20 | 33.48 / 16.39 | 2,877 (80 / 39) | 54,497, after the fade | 28,041, after the fade | 5,231 (146 / 71) |

The return streams are the stored ones. The pair at 20 bps is the stored account with the bids charged 20 instead of 9, the fade's size and its 40 bps as stored. Not in these numbers: tax, funding of the stink bids, a thinner book than this month's.

## Coverage

9,216 slots a coin. Broken: no ask or a crossed book. Scale: the median of mid over the venue's own minute close.

| coin | usable books | coverage | broken | scale | Hyperliquid's minutes from (UTC) |
|---|---|---|---|---|---|
| BTC | 9,209 | 99.92% | 0 | 0.99999 | 2026-11-28 11:00 |
| ETH | 9,207 | 99.90% | 0 | 0.99997 | 2026-11-28 11:00 |
| SOL | 9,208 | 99.91% | 0 | 0.99999 | 2026-11-28 11:00 |
| AAVE | 9,204 | 99.87% | 0 | 0.99999 | 2026-12-06 09:00 |
| ADA | 9,205 | 99.88% | 0 | 0.99996 | 2026-12-06 09:00 |
| ATOM | 9,202 | 99.85% | 0 | 1.00000 | 2026-12-06 09:00 |
| AVAX | 9,204 | 99.87% | 0 | 0.99999 | 2026-12-06 09:00 |
| BCH | 9,203 | 99.86% | 0 | 0.99997 | 2026-12-06 09:00 |
| DOGE | 9,206 | 99.89% | 0 | 0.99997 | 2026-12-06 09:00 |
| DOT | 9,203 | 99.86% | 0 | 0.99997 | 2026-12-06 09:00 |
| FIL | 9,203 | 99.86% | 0 | 0.99996 | 2026-12-06 09:00 |
| LINK | 9,205 | 99.88% | 0 | 0.99999 | 2026-12-06 09:00 |
| LTC | 9,203 | 99.86% | 0 | 1.00001 | 2026-12-06 09:00 |
| NEAR | 9,208 | 99.91% | 0 | 0.99998 | 2026-12-06 09:00 |
| kPEPE | 9,207 | 99.90% | 0 | 0.99988 | 2026-12-06 09:00 |
| SUI | 9,205 | 99.88% | 0 | 0.99997 | 2026-12-06 09:00 |
| TRX | 9,203 | 99.86% | 0 | 1.00000 | 2026-12-06 09:00 |
| UNI | 9,205 | 99.88% | 0 | 0.99999 | 2026-12-06 09:00 |
| XLM | 9,203 | 99.86% | 0 | 0.99996 | 2026-12-06 09:00 |
| XRP | 9,208 | 99.91% | 0 | 1.00000 | 2026-12-06 09:00 |

## The sets

| set | books | separate days |
|---|---|---|
| all | 184,101 | 32 |
| stressed | 5,306 | 12: 11-27, 12-03, 12-04, 12-05, 12-09, 12-10, 12-14, 12-15, 12-17, 12-18, 12-20, 12-22 |
| stressed, Hyperliquid's minutes alone | 1,110 | 11: 12-03, 12-04, 12-05, 12-09, 12-10, 12-14, 12-15, 12-17, 12-18, 12-20, 12-22 |
| real exits of F1 and F2 | 8 (0 without a book) | 4: 12-03, 12-05, 12-20, 12-22 |

## All books: exit cost against the mid, bps

Median / mean / 90th / 99th percentile.

| coin | books | 50 USD | 100 USD | 250 USD | 500 USD | 1,000 USD | 2,000 USD | unfilled at 2,000 |
|---|---|---|---|---|---|---|---|---|
| BTC | 9,209 | 0.1 / 0.1 / 0.1 / 0.8 | 0.1 / 0.1 / 0.1 / 0.9 | 0.1 / 0.1 / 0.1 / 1.1 | 0.1 / 0.2 / 0.2 / 1.3 | 0.1 / 0.2 / 0.2 / 1.5 | 0.1 / 0.2 / 0.3 / 1.6 | 0 |
| ETH | 9,207 | 0.3 / 0.4 / 0.4 / 1.2 | 0.3 / 0.4 / 0.4 / 1.3 | 0.3 / 0.4 / 0.4 / 1.5 | 0.3 / 0.4 / 0.4 / 1.6 | 0.3 / 0.4 / 0.4 / 1.8 | 0.3 / 0.4 / 0.4 / 2.0 | 0 |
| SOL | 9,208 | 0.1 / 0.2 / 0.3 / 1.4 | 0.1 / 0.2 / 0.4 / 1.6 | 0.1 / 0.2 / 0.6 / 2.0 | 0.1 / 0.2 / 0.7 / 2.2 | 0.1 / 0.3 / 0.8 / 2.4 | 0.1 / 0.3 / 1.0 / 2.7 | 0 |
| AAVE | 9,204 | 0.3 / 0.4 / 0.9 / 1.9 | 0.3 / 0.4 / 1.0 / 2.1 | 0.4 / 0.5 / 1.1 / 2.4 | 0.4 / 0.6 / 1.3 / 2.7 | 0.6 / 0.8 / 1.6 / 3.1 | 0.9 / 1.1 / 2.1 / 3.6 | 0 |
| ADA | 9,205 | 0.4 / 0.7 / 1.2 / 2.6 | 0.7 / 0.7 / 1.3 / 2.9 | 0.7 / 0.8 / 1.6 / 3.1 | 0.8 / 0.9 / 1.8 / 3.4 | 1.1 / 1.2 / 2.1 / 3.8 | 1.5 / 1.6 / 2.7 / 4.5 | 0 |
| ATOM | 9,202 | 1.6 / 1.7 / 2.7 / 5.2 | 1.7 / 1.9 / 3.1 / 5.7 | 2.1 / 2.3 / 4.1 / 6.9 | 2.4 / 2.9 / 5.3 / 8.9 | 3.5 / 4.0 / 6.9 / 11.4 | 5.5 / 5.9 / 9.1 / 14.1 | 0 |
| AVAX | 9,204 | 0.4 / 0.5 / 1.0 / 2.2 | 0.4 / 0.5 / 1.1 / 2.5 | 0.4 / 0.6 / 1.3 / 2.8 | 0.5 / 0.6 / 1.4 / 3.1 | 0.6 / 0.8 / 1.6 / 3.6 | 0.9 / 1.1 / 2.0 / 4.0 | 0 |
| BCH | 9,203 | 0.5 / 0.6 / 1.1 / 2.6 | 0.5 / 0.6 / 1.2 / 2.7 | 0.5 / 0.6 / 1.2 / 2.8 | 0.6 / 0.8 / 1.5 / 3.1 | 1.0 / 1.2 / 2.2 / 3.8 | 1.7 / 1.8 / 3.0 / 4.8 | 0 |
| DOGE | 9,206 | 0.2 / 0.3 / 0.7 / 1.8 | 0.2 / 0.3 / 0.7 / 2.0 | 0.2 / 0.4 / 0.8 / 2.2 | 0.3 / 0.4 / 0.9 / 2.5 | 0.4 / 0.5 / 1.1 / 2.8 | 0.5 / 0.7 / 1.4 / 3.2 | 0 |
| DOT | 9,203 | 1.2 / 1.3 / 2.3 / 4.3 | 1.2 / 1.3 / 2.3 / 4.5 | 1.2 / 1.4 / 2.5 / 4.7 | 1.3 / 1.5 / 2.6 / 5.1 | 1.6 / 1.8 / 3.1 / 5.7 | 2.1 / 2.3 / 3.7 / 6.4 | 0 |
| FIL | 9,203 | 0.8 / 1.0 / 1.9 / 4.8 | 0.8 / 1.0 / 1.9 / 4.9 | 0.9 / 1.1 / 2.2 / 5.1 | 1.0 / 1.3 / 2.6 / 5.7 | 1.5 / 1.8 / 3.4 / 6.8 | 2.5 / 2.8 / 4.6 / 8.1 | 1 |
| LINK | 9,205 | 0.3 / 0.4 / 0.9 / 1.8 | 0.3 / 0.4 / 0.9 / 2.0 | 0.3 / 0.5 / 1.0 / 2.3 | 0.4 / 0.5 / 1.2 / 2.6 | 0.6 / 0.7 / 1.4 / 2.9 | 0.9 / 1.0 / 1.8 / 3.4 | 0 |
| LTC | 9,203 | 0.3 / 0.5 / 1.0 / 2.5 | 0.3 / 0.5 / 1.1 / 2.8 | 0.4 / 0.6 / 1.3 / 3.1 | 0.5 / 0.7 / 1.6 / 3.5 | 0.8 / 1.0 / 2.1 / 4.1 | 1.3 / 1.5 / 2.7 / 4.8 | 0 |
| NEAR | 9,208 | 0.2 / 0.4 / 0.9 / 2.3 | 0.2 / 0.4 / 0.9 / 2.4 | 0.2 / 0.5 / 1.1 / 2.8 | 0.3 / 0.5 / 1.2 / 3.0 | 0.5 / 0.7 / 1.5 / 3.4 | 0.8 / 0.9 / 1.9 / 3.9 | 0 |
| PEPE | 9,207 | 1.4 / 1.5 / 1.5 / 3.2 | 1.4 / 1.5 / 1.6 / 3.5 | 1.4 / 1.6 / 2.3 / 3.8 | 1.4 / 1.7 / 2.8 / 4.1 | 1.4 / 1.9 / 3.3 / 4.7 | 1.5 / 2.1 / 3.8 / 5.7 | 0 |
| SUI | 9,205 | 0.3 / 0.4 / 0.8 / 1.9 | 0.3 / 0.4 / 0.9 / 2.0 | 0.3 / 0.4 / 0.9 / 2.2 | 0.3 / 0.5 / 1.1 / 2.5 | 0.5 / 0.6 / 1.3 / 2.9 | 0.7 / 0.9 / 1.6 / 3.4 | 0 |
| TRX | 9,203 | 0.2 / 0.3 / 0.5 / 1.3 | 0.2 / 0.3 / 0.6 / 1.4 | 0.2 / 0.3 / 0.7 / 1.8 | 0.3 / 0.4 / 0.8 / 2.0 | 0.5 / 0.6 / 1.1 / 2.5 | 0.9 / 1.0 / 1.8 / 3.1 | 0 |
| UNI | 9,205 | 0.2 / 0.4 / 0.8 / 1.9 | 0.2 / 0.4 / 0.9 / 2.1 | 0.3 / 0.5 / 1.0 / 2.5 | 0.4 / 0.6 / 1.2 / 2.8 | 0.6 / 0.7 / 1.5 / 3.2 | 0.9 / 1.1 / 2.0 / 3.8 | 0 |
| XLM | 9,203 | 0.8 / 0.8 / 1.6 / 2.9 | 0.8 / 0.8 / 1.6 / 3.1 | 0.8 / 0.9 / 1.7 / 3.4 | 0.9 / 1.1 / 2.0 / 4.0 | 1.3 / 1.5 / 2.5 / 4.7 | 2.0 / 2.1 / 3.3 / 5.5 | 0 |
| XRP | 9,208 | 0.1 / 0.1 / 0.3 / 1.1 | 0.1 / 0.2 / 0.4 / 1.3 | 0.1 / 0.2 / 0.5 / 1.5 | 0.1 / 0.2 / 0.6 / 1.8 | 0.1 / 0.3 / 0.7 / 2.1 | 0.1 / 0.4 / 0.9 / 2.4 | 0 |

## Stressed books: exit cost against the mid, bps

Median / mean / 90th / 99th percentile.

| coin | books | 50 USD | 100 USD | 250 USD | 500 USD | 1,000 USD | 2,000 USD | unfilled at 2,000 |
|---|---|---|---|---|---|---|---|---|
| BTC | 255 | 0.1 / 0.3 / 0.7 / 2.3 | 0.1 / 0.3 / 0.7 / 2.3 | 0.1 / 0.3 / 0.9 / 2.3 | 0.1 / 0.3 / 0.9 / 2.6 | 0.1 / 0.3 / 1.0 / 2.8 | 0.1 / 0.4 / 1.0 / 3.1 | 0 |
| ETH | 370 | 0.4 / 0.5 / 0.8 / 2.2 | 0.4 / 0.5 / 0.8 / 2.3 | 0.4 / 0.5 / 0.9 / 3.1 | 0.4 / 0.5 / 1.0 / 3.2 | 0.4 / 0.5 / 1.1 / 3.5 | 0.4 / 0.6 / 1.1 / 3.5 | 0 |
| SOL | 269 | 0.1 / 0.3 / 0.9 / 2.3 | 0.1 / 0.4 / 1.0 / 2.4 | 0.1 / 0.5 / 1.2 / 3.3 | 0.1 / 0.5 / 1.4 / 3.6 | 0.1 / 0.5 / 1.5 / 3.8 | 0.1 / 0.6 / 1.5 / 3.9 | 0 |
| AAVE | 228 | 0.9 / 1.0 / 1.9 / 3.2 | 1.0 / 1.1 / 1.9 / 4.2 | 1.0 / 1.1 / 2.1 / 4.4 | 1.1 / 1.3 / 2.4 / 4.5 | 1.4 / 1.5 / 2.7 / 4.8 | 1.7 / 1.9 / 3.2 / 5.2 | 0 |
| ADA | 300 | 1.2 / 1.4 / 2.6 / 4.5 | 1.3 / 1.4 / 2.6 / 4.5 | 1.3 / 1.6 / 2.7 / 5.0 | 1.6 / 1.7 / 3.0 / 5.1 | 1.8 / 2.0 / 3.4 / 5.8 | 2.2 / 2.4 / 4.1 / 6.8 | 0 |
| ATOM | 222 | 2.7 / 3.1 / 5.0 / 8.6 | 3.0 / 3.3 / 5.4 / 9.2 | 3.5 / 3.8 / 6.4 / 11.4 | 3.8 / 4.3 / 7.4 / 12.3 | 5.0 / 5.5 / 8.9 / 13.5 | 6.7 / 7.5 / 11.6 / 15.4 | 0 |
| AVAX | 223 | 1.2 / 1.3 / 2.6 / 3.9 | 1.2 / 1.4 / 2.8 / 4.1 | 1.4 / 1.6 / 3.1 / 4.6 | 1.5 / 1.8 / 3.4 / 5.2 | 1.8 / 2.0 / 3.9 / 5.7 | 2.2 / 2.5 / 4.5 / 6.2 | 0 |
| BCH | 156 | 1.5 / 1.6 / 2.9 / 4.2 | 1.5 / 1.6 / 2.9 / 4.2 | 1.5 / 1.7 / 3.1 / 4.4 | 1.8 / 2.0 / 3.5 / 5.0 | 2.3 / 2.5 / 4.1 / 6.1 | 3.0 / 3.3 / 5.4 / 7.0 | 0 |
| DOGE | 367 | 0.4 / 0.6 / 1.5 / 2.4 | 0.5 / 0.6 / 1.5 / 2.5 | 0.5 / 0.7 / 1.6 / 2.6 | 0.5 / 0.7 / 1.7 / 2.8 | 0.6 / 0.9 / 1.9 / 3.5 | 0.8 / 1.1 / 2.2 / 4.7 | 0 |
| DOT | 301 | 2.4 / 2.8 / 4.7 / 6.8 | 2.5 / 2.8 / 4.7 / 8.4 | 2.6 / 2.9 / 4.9 / 9.2 | 2.7 / 3.1 / 5.2 / 10.3 | 3.2 / 3.6 / 5.9 / 11.5 | 3.7 / 4.2 / 6.7 / 12.1 | 0 |
| FIL | 498 | 1.5 / 1.8 / 3.9 / 8.4 | 1.5 / 1.9 / 3.9 / 8.5 | 1.6 / 2.1 / 4.2 / 9.0 | 1.8 / 2.4 / 4.8 / 10.3 | 2.5 / 3.0 / 5.6 / 12.1 | 3.5 / 4.1 / 7.1 / 16.0 | 1 |
| LINK | 223 | 0.9 / 0.9 / 1.7 / 3.1 | 0.9 / 1.0 / 1.8 / 3.2 | 0.9 / 1.1 / 1.9 / 3.9 | 1.0 / 1.2 / 2.0 / 4.0 | 1.2 / 1.4 / 2.3 / 4.5 | 1.5 / 1.6 / 2.7 / 5.3 | 0 |
| LTC | 152 | 1.4 / 1.6 / 2.8 / 5.3 | 1.5 / 1.7 / 3.0 / 5.6 | 1.6 / 1.8 / 3.5 / 5.9 | 1.8 / 2.1 / 3.7 / 6.5 | 2.3 / 2.5 / 4.4 / 6.9 | 2.9 / 3.1 / 5.2 / 7.4 | 0 |
| NEAR | 501 | 0.5 / 0.8 / 1.8 / 3.8 | 0.5 / 0.8 / 1.8 / 3.8 | 0.6 / 0.9 / 2.0 / 4.3 | 0.7 / 1.0 / 2.2 / 4.4 | 0.9 / 1.2 / 2.5 / 5.1 | 1.3 / 1.5 / 3.0 / 5.6 | 0 |
| PEPE | 299 | 1.7 / 1.8 / 2.9 / 4.6 | 1.7 / 1.9 / 3.1 / 4.9 | 1.8 / 2.0 / 3.5 / 5.2 | 1.8 / 2.2 / 3.7 / 5.4 | 1.8 / 2.4 / 4.2 / 6.2 | 1.9 / 2.7 / 4.6 / 7.6 | 0 |
| SUI | 370 | 0.7 / 0.8 / 1.8 / 3.7 | 0.7 / 0.9 / 1.8 / 4.0 | 0.7 / 0.9 / 1.9 / 4.3 | 0.9 / 1.1 / 2.1 / 4.6 | 1.1 / 1.3 / 2.6 / 5.6 | 1.4 / 1.7 / 3.2 / 6.6 | 0 |
| UNI | 272 | 0.9 / 1.0 / 2.0 / 3.0 | 0.9 / 1.1 / 2.2 / 3.5 | 0.9 / 1.2 / 2.2 / 3.9 | 1.1 / 1.3 / 2.5 / 4.3 | 1.4 / 1.6 / 2.9 / 6.8 | 1.8 / 2.1 / 3.6 / 7.1 | 0 |
| XLM | 149 | 1.0 / 1.3 / 2.4 / 4.6 | 1.0 / 1.4 / 2.8 / 4.8 | 1.0 / 1.4 / 2.9 / 5.5 | 1.4 / 1.7 / 2.9 / 6.0 | 2.0 / 2.3 / 4.0 / 6.9 | 2.9 / 3.2 / 6.1 / 8.5 | 0 |
| XRP | 151 | 0.3 / 0.5 / 1.2 / 2.8 | 0.3 / 0.6 / 1.3 / 2.8 | 0.4 / 0.6 / 1.4 / 2.9 | 0.5 / 0.7 / 1.7 / 3.0 | 0.6 / 0.9 / 2.1 / 3.7 | 0.7 / 1.0 / 2.4 / 4.5 | 0 |

## The paper books' real exits by time

The usable book nearest to the end of the exit minute; exit cost against the mid, bps.

| book | coin | level | exit (UTC) | book is away, s | stressed | 50 USD | 100 USD | 250 USD | 500 USD | 1,000 USD | 2,000 USD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F1 | BTC | 4% | 2026-12-03 15:40 | +39 | yes | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.3 |
| F1 | ETH | 4% | 2026-12-05 04:47 | -86 | yes | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 |
| F1 | SOL | 4% | 2026-12-05 04:47 | -85 | yes | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| F1 | BTC | 4% | 2026-12-05 04:48 | -147 | yes | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| F1 | ETH | 7% | 2026-12-05 04:48 | -146 | yes | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 |
| F1 | SOL | 7% | 2026-12-05 04:48 | -145 | yes | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| F2 | DOGE | 4% | 2026-12-20 20:53 | -142 | yes | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| F2 | FIL | 4% | 2026-12-22 11:23 | -131 | yes | 0.1 | 0.1 | 0.1 | 0.3 | 0.9 | 2.3 |

## Checks

- With the old limit the stored numbers come back: `stinkbid_capital` (fills, volume ratios, limits, accounts at 1x and 2x, equities) with a largest relative difference of 0, `event_books_capital` (all cells at 9 bps, the equities from which the limits bind) 0, the old limit through this study's own code 0.
- The stink bids alone at 20 bps in `event_books_capital`'s account give `stinkbid_capital`'s stored weeks at 20 bps again.
- After the run: a second program that shares no code with this one gives the same sets, means, medians, unfilled counts and limits (largest difference under 1e-9 bps).

## Limits of this measurement

- One book every 5 minutes: the seconds in which a cascade empties a book are mostly missed.
- After one touch 72 books in a row count as stressed, most of them hours later. That is when the rule leaves, but it is few events: the days count, not the books.
- A shown book can be pulled before the order arrives. The entries keep their volume stand-in.
