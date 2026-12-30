# The Upbit fade: the order size limit from recorded Hyperliquid books, result

**No listing week is recorded yet by the collector made for it (`upbit_quotes` still waits for one), so this is measured on comparable coins in ordinary weeks. It proposes no real money and no larger order.** The paper book, its rule and its caps stay as they are. The general recorder did run through the weeks of STRK (listed 2026-12-07), BNB (listed 2026-12-15), NOT (listed 2026-12-17); they belong to the unread look (`results/upbit_fade_unread.md`), are in none of the sets, and only their costs are shown, apart.

**Reading: the limit is real.** The limit goes from 992 to 500 USD a leg.

Pre-registered in `results/upbit_fade_depth_prereg.md` (committed first). Code: `lab.experiments.upbit_fade_depth`, a second program `lab.experiments.upbit_fade_depth_check`, tests `tests/test_upbit_fade_depth.py`. Generated 2026-12-30T06:18:53+00:00. Books of the full days 2026-11-24 to 2026-12-29. 0 trials: a cost measurement on events already counted.

## In words

- The study's limit goes from 992 to **500 USD** a leg, the 10th percentile over 48 events: **the limit is real**.
- **What it rests on.** Stressed: 20,772 books of 68 coins on 36 days, 330 coin days in all. Trading hours: 84,699 books of 72 coins on 36 days. 62 of 72 coins have a limit of their own; every event has at least 3 of them among its five.
- Beside it, not deciding: with a calm exit 500 USD ("the limit is real"); with 1 % of the books allowed not to hold the size 500 USD ("the limit is real"); one median an event 1,000 USD ("the limit is real"); with 992 USD for the coins without a limit 992 USD ("the limit is real").
- **It hangs on a few thin coins** (looked at after the run, decides nothing). ACE, INIT, MEME, SOPH, BLUR, XPL are the only coins under 2,000 USD and hold 12.0% of the events' weight; the 10th percentile falls among them, and 9.8% lie under the 500 USD. The other 88.0% carry 2,000 USD or more. A little less weight on these coins would read "the limit was the stand-in", a little more would give a still smaller limit.
- **No size passes for ACE, INIT, MEME**, not even 250 USD: by the mean cost ACE, MEME, because of books that did not hold it INIT (1). They stand beside 12 of the 48 events, for which 40 bps may have been too kind.
- In 31 of the 40 coins whose limit is under 10,000 USD the next size fails because at least one book did not hold it, not by the mean cost. The recorder keeps 20 levels, so there the limit is a lower bound. Of the coins under 2,000 USD that is INIT, XPL; the others end at the cost.
- Under 2,000 USD: ACE under 250, INIT under 250, MEME under 250, SOPH 250, BLUR 500, XPL 1,000.
- 1x, `event_books_capital`, bids and fade: the fade's limit binds from 5,272 EUR instead of 10,461; the fade binds first, from 5,272 EUR, and up to there 86 EUR a month from the mean and 44 at the lower end (before the bids, 5,754 EUR, 94 and 48).
- 1x, `three_books_capital`, all three, M4 halved: the fade's limit binds from 3,171 EUR instead of 6,293; the fade binds first, from 3,171 EUR, and up to there 73 EUR a month from the mean and 35 at the lower end (before the fade, 6,293 EUR, 144 and 68).
- 2x, `event_books_capital`, bids and fade: the fade's limit binds from 2,636 EUR instead of 5,231; the fade binds first, from 2,636 EUR, and up to there 81 EUR a month from the mean and 43 at the lower end (before the bids, 2,877 EUR, 89 and 47).
- 2x, `three_books_capital`, all three, M4 halved: the fade's limit binds from 1,584 EUR instead of 3,143; the fade binds first, from 1,584 EUR, and up to there 57 EUR a month from the mean and 26 at the lower end (before the fade, 3,143 EUR, 114 and 52).

## In the accounts, before tax

Only the fade's limit changes; the stored returns, shares and other limits stay. Income: EUR a month up to the first limit, mean / lower end. **Arithmetic, not a plan**: it applies a month of ordinary books to stored returns.

| account | books | leverage | M4 | net a year per 100, mean / lower end | fade binds from EUR, before | after | first limit before, EUR | income | first limit after, EUR | income |
|---|---|---|---|---|---|---|---|---|---|---|
| `event_books_capital` | fade alone | 1x | - | 7.21 / 2.32 | 15,579 | 7,852 | the fade, 15,579 | 94 / 30 | the fade, 7,852 | 47 / 15 |
| `event_books_capital` | bids and fade | 1x | - | 19.62 / 9.96 | 10,461 | 5,272 | the bids, 5,754 | 94 / 48 | the fade, 5,272 | 86 / 44 |
| `event_books_capital` | fade alone | 2x | - | 8.19 / 2.63 | 13,724 | 6,917 | the fade, 13,724 | 94 / 30 | the fade, 6,917 | 47 / 15 |
| `event_books_capital` | bids and fade | 2x | - | 36.98 / 19.78 | 5,231 | 2,636 | the bids, 2,877 | 89 / 47 | the fade, 2,636 | 81 / 43 |
| `three_books_capital` | fade alone | 1x | - | 17.37 / 6.26 | 6,293 | 3,171 | the fade, 6,293 | 91 / 33 | the fade, 3,171 | 46 / 17 |
| `three_books_capital` | bids and fade | 1x | - | 22.63 / 10.13 | 6,293 | 3,171 | the fade, 6,293 | 119 / 53 | the fade, 3,171 | 60 / 27 |
| `three_books_capital` | fade and M4 | 1x | stored | 30.39 / 16.47 | 6,293 | 3,171 | the fade, 6,293 | 159 / 86 | the fade, 3,171 | 80 / 44 |
| `three_books_capital` | all three | 1x | stored | 34.00 / 19.49 | 6,293 | 3,171 | the fade, 6,293 | 178 / 102 | the fade, 3,171 | 90 / 52 |
| `three_books_capital` | fade and M4 | 1x | halved | 23.97 / 10.03 | 6,293 | 3,171 | the fade, 6,293 | 126 / 53 | the fade, 3,171 | 63 / 26 |
| `three_books_capital` | all three | 1x | halved | 27.54 / 13.06 | 6,293 | 3,171 | the fade, 6,293 | 144 / 68 | the fade, 3,171 | 73 / 35 |
| `three_books_capital` | fade alone | 2x | - | 32.18 / 12.20 | 3,143 | 1,584 | the fade, 3,143 | 84 / 32 | the fade, 1,584 | 42 / 16 |
| `three_books_capital` | bids and fade | 2x | - | 41.51 / 19.06 | 3,143 | 1,584 | the fade, 3,143 | 109 / 50 | the fade, 1,584 | 55 / 25 |
| `three_books_capital` | fade and M4 | 2x | stored | 49.51 / 27.09 | 3,143 | 1,584 | the fade, 3,143 | 130 / 71 | the fade, 1,584 | 65 / 36 |
| `three_books_capital` | all three | 2x | stored | 56.69 / 32.89 | 3,143 | 1,584 | the fade, 3,143 | 148 / 86 | the fade, 1,584 | 75 / 43 |
| `three_books_capital` | fade and M4 | 2x | halved | 36.47 / 14.21 | 3,143 | 1,584 | the fade, 3,143 | 96 / 37 | the fade, 1,584 | 48 / 19 |
| `three_books_capital` | all three | 2x | halved | 43.50 / 19.86 | 3,143 | 1,584 | the fade, 3,143 | 114 / 52 | the fade, 1,584 | 57 / 26 |

## The size limit per comparable coin

Mean round trip of the pair in bps: 18 of fees, in at 00:30 to 03:30 UTC, out in the stressed books; the limit is the largest size at or under 40. "n not filled": so many books of the two sets did not hold the size. No limit of its own: under 30 stressed books or 7 days.

| coin | books in hours | stressed books | days | 250 USD | 500 USD | 1,000 USD | 2,000 USD | 3,500 USD | 5,000 USD | 10,000 USD | limit USD | ends by | limit, calm exit | limit, 1 % not filled allowed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AAVE | 1331 | 325 | 4 | 19.5 | 19.7 | 20.1 | 20.7 | 21.5 | 2 not filled | 88 not filled | 3,500 | book | 3,500 | 5,000 |
| ACE | 1257 | 803 | 8 | 165.0 | 169.6 | 180.7 | 199.6 | 231.7 | 269.6 | 30 not filled | under 250 | cost | under 250 | under 250 |
| ADA | 1331 | 47 | 2 | 19.9 | 20.2 | 20.8 | 21.8 | 22.7 | 23.2 | 24.2 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| AERO | 1331 | 331 | 7 | 23.3 | 24.0 | 25.2 | 27.1 | 10 not filled | 22 not filled | 121 not filled | 2,000 | book | 2,000 | 2,000 |
| ALGO | 999 | 190 | 7 | 23.1 | 23.7 | 25.2 | 27.7 | 30.8 | 33.5 | 74 not filled | 5,000 | book | 3,500 | 5,000 |
| APE | 888 | 513 | 4 | 28.9 | 30.9 | 34.5 | 39.6 | 45.8 | 51.8 | 96 not filled | 2,000 | cost | 2,000 | 2,000 |
| APT | 1331 | 381 | 5 | 22.3 | 22.8 | 23.9 | 25.6 | 27.2 | 28.4 | 31.6 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| ARB | 1331 | 170 | 5 | 21.2 | 21.7 | 22.7 | 24.0 | 25.4 | 26.4 | 29.1 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| ASTER | 1331 | 113 | 2 | 22.4 | 22.9 | 23.5 | 24.5 | 25.6 | 1 not filled | 5 not filled | 3,500 | book | 3,500 | at least 10,000 |
| ATOM | 1331 | 34 | 2 | 23.0 | 23.9 | 26.0 | 29.2 | 33.0 | 36.0 | 7 not filled | 5,000 | book | 5,000 | 5,000 |
| AVAX | 1331 | 36 | 2 | 19.7 | 19.9 | 20.2 | 20.7 | 21.4 | 2 not filled | 7 not filled | 3,500 | book | 3,500 | 3,500 |
| BCH | 1331 | 248 | 2 | 19.9 | 20.3 | 21.2 | 22.4 | 23.7 | 24.6 | 26.9 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| BERA | 1109 | 250 | 6 | 28.7 | 29.5 | 31.9 | 35.2 | 38.8 | 41.8 | 50.5 | 3,500 | cost | 5,000 | 3,500 |
| BIGTIME | 1183 | 555 | 4 | 28.6 | 30.0 | 33.1 | 37.7 | 42.8 | 47.1 | 5 not filled | 2,000 | cost | 2,000 | 2,000 |
| BLUR | 1257 | 229 | 7 | 36.8 | 39.3 | 44.4 | 52.1 | 63.0 | 1 not filled | 37 not filled | 500 | cost | 500 | 500 |
| BNB | 1034 | 19 | 1 | 19.3 | 19.5 | 19.7 | 20.2 | 20.8 | 21.2 | 22.1 | none | - | none | none |
| CRV | 1331 | 48 | 1 | 21.2 | 21.8 | 23.3 | 25.2 | 26.8 | 28.0 | 31.0 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| DOGE | 1331 | 168 | 4 | 19.2 | 19.3 | 19.5 | 19.8 | 20.2 | 20.5 | 21.3 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| DOT | 1331 | 97 | 2 | 20.9 | 21.1 | 21.7 | 22.7 | 23.8 | 24.6 | 26.4 | at least 10,000 | - | 5,000 | at least 10,000 |
| ENA | 1331 | 807 | 13 | 20.1 | 20.4 | 20.9 | 21.8 | 22.7 | 1 not filled | 47 not filled | 3,500 | book | 3,500 | 5,000 |
| ETC | 1331 | 90 | 3 | 24.0 | 24.3 | 25.3 | 27.8 | 32.5 | 37.1 | 34 not filled | 5,000 | book | 5,000 | 5,000 |
| ETHFI | 1331 | 106 | 4 | 23.9 | 24.3 | 25.3 | 26.8 | 28.8 | 30.6 | 33 not filled | 5,000 | book | 3,500 | 5,000 |
| FET | 1331 | 529 | 6 | 21.3 | 22.0 | 23.5 | 25.6 | 27.9 | 29.4 | 35 not filled | 5,000 | book | 5,000 | 5,000 |
| FIL | 1331 | 225 | 4 | 20.4 | 20.8 | 21.8 | 23.7 | 25.7 | 1 not filled | 5 not filled | 3,500 | book | 3,500 | at least 10,000 |
| GRAM | 1257 | 133 | 3 | 22.6 | 23.0 | 23.6 | 24.4 | 1 not filled | 1 not filled | 30 not filled | 2,000 | book | 2,000 | 5,000 |
| HBAR | 1331 | 202 | 3 | 20.9 | 21.5 | 22.8 | 24.8 | 26.9 | 1 not filled | 2 not filled | 3,500 | book | 3,500 | at least 10,000 |
| HYPE | 925 | 27 | 2 | 18.9 | 19.0 | 19.2 | 19.4 | 2 not filled | 7 not filled | 15 not filled | none | - | none | none |
| ICP | 1331 | 127 | 2 | 21.6 | 22.1 | 23.2 | 24.9 | 27.0 | 28.5 | 32.4 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| INIT | 1331 | 2845 | 29 | 1 not filled | 19 not filled | 34 not filled | 97 not filled | 281 not filled | 451 not filled | 819 not filled | under 250 | book | under 250 | 250 |
| INJ | 1331 | 170 | 3 | 21.6 | 22.0 | 23.0 | 24.6 | 26.3 | 27.7 | 30 not filled | 5,000 | book | 5,000 | 5,000 |
| LDO | 1183 | 371 | 5 | 23.4 | 24.1 | 25.6 | 27.7 | 29.9 | 31.8 | 4 not filled | 5,000 | book | 5,000 | at least 10,000 |
| LINK | 1331 | 96 | 2 | 19.1 | 19.3 | 19.6 | 20.2 | 20.8 | 21.2 | 11 not filled | 5,000 | book | 5,000 | at least 10,000 |
| LTC | 1331 | 30 | 3 | 19.5 | 19.7 | 20.2 | 21.1 | 22.1 | 22.8 | 24.2 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| MEGA | 517 | 14 | 1 | 24.6 | 27.1 | 31.3 | 37.6 | 43.6 | 48.5 | 24 not filled | none | - | none | none |
| MEME | 924 | 463 | 6 | 46.6 | 47.5 | 49.5 | 51.3 | 54.2 | 57.3 | 68.5 | under 250 | cost | under 250 | under 250 |
| MET | 258 | 0 | 0 | - | - | - | - | - | - | - | none | - | none | none |
| NEAR | 1331 | 266 | 6 | 19.3 | 19.5 | 19.8 | 20.3 | 20.9 | 21.3 | 22.5 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| ONDO | 1331 | 50 | 4 | 21.3 | 21.7 | 22.5 | 23.9 | 25.1 | 25.9 | 28.3 | at least 10,000 | - | 5,000 | at least 10,000 |
| OP | 1331 | 114 | 5 | 22.9 | 23.4 | 25.2 | 27.8 | 29.9 | 31.4 | 35.2 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| PENDLE | 296 | 0 | 0 | - | - | - | - | - | - | - | none | - | none | none |
| PENGU | 1331 | 60 | 5 | 24.1 | 24.7 | 25.8 | 27.2 | 28.6 | 29.6 | 32.3 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| PUMP | 1331 | 923 | 11 | 22.3 | 22.5 | 22.9 | 23.6 | 24.3 | 25.0 | 27.0 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| PYTH | 702 | 120 | 3 | 25.2 | 25.9 | 27.2 | 29.4 | 32.3 | 35.0 | 70 not filled | 5,000 | book | 5,000 | 5,000 |
| RENDER | 1109 | 53 | 2 | 23.4 | 24.2 | 26.1 | 29.1 | 2 not filled | 4 not filled | 51 not filled | 2,000 | book | 2,000 | 5,000 |
| RUNE | 369 | 52 | 1 | 29.5 | 30.1 | 31.8 | 35.3 | 39.7 | 43.2 | 5 not filled | 3,500 | cost | 2,000 | 3,500 |
| SAND | 443 | 3 | 1 | 22.6 | 23.1 | 25.8 | 30.4 | 37.9 | 44.0 | 3 not filled | none | - | none | none |
| SEI | 1294 | 399 | 4 | 23.1 | 23.5 | 24.6 | 26.6 | 29.0 | 3 not filled | 69 not filled | 3,500 | book | 3,500 | 5,000 |
| SKY | 1331 | 483 | 9 | 24.9 | 25.8 | 27.9 | 31.9 | 37.2 | 10 not filled | 737 not filled | 3,500 | book | 3,500 | 3,500 |
| SOL | 1331 | 73 | 3 | 18.9 | 19.0 | 19.1 | 19.2 | 19.3 | 19.4 | 1 not filled | 5,000 | book | 5,000 | at least 10,000 |
| SOPH | 887 | 416 | 8 | 37.9 | 42.8 | 54.5 | 73.0 | 95.4 | 117.7 | 2 not filled | 250 | cost | 250 | 250 |
| STRK | 1035 | 1769 | 16 | 22.8 | 23.4 | 24.4 | 25.9 | 27.5 | 28.8 | 32.2 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| STX | 406 | 1 | 1 | 27.7 | 28.1 | 29.2 | 30.9 | 32.5 | 33.7 | 39.6 | none | - | none | none |
| SUI | 1331 | 125 | 3 | 19.2 | 19.3 | 19.6 | 20.0 | 20.6 | 21.1 | 5 not filled | 5,000 | book | 5,000 | at least 10,000 |
| TAO | 1331 | 246 | 4 | 19.9 | 20.1 | 20.7 | 21.5 | 22.6 | 23.5 | 25.9 | at least 10,000 | - | 5,000 | at least 10,000 |
| TIA | 1331 | 243 | 5 | 22.3 | 22.7 | 23.9 | 25.8 | 28.1 | 29.9 | 16 not filled | 5,000 | book | 3,500 | 5,000 |
| TRUMP | 1331 | 415 | 8 | 21.6 | 21.9 | 22.5 | 23.6 | 24.9 | 1 not filled | 62 not filled | 3,500 | book | 5,000 | 5,000 |
| TRX | 1331 | 0 | 0 | - | - | - | - | - | - | - | none | - | none | none |
| UMA | 629 | 0 | 0 | - | - | - | - | - | - | - | none | - | none | none |
| UNI | 1331 | 217 | 3 | 19.2 | 19.4 | 19.7 | 20.4 | 21.1 | 21.7 | 16 not filled | 5,000 | book | 5,000 | 5,000 |
| VIRTUAL | 1183 | 164 | 4 | 21.6 | 22.7 | 24.5 | 27.0 | 30.1 | 32.7 | 2 not filled | 5,000 | book | 5,000 | at least 10,000 |
| WIF | 1331 | 368 | 6 | 25.3 | 26.0 | 27.5 | 29.3 | 31.2 | 32.7 | 36.5 | at least 10,000 | - | 5,000 | at least 10,000 |
| WLD | 1331 | 602 | 8 | 19.9 | 20.2 | 20.9 | 22.1 | 23.2 | 23.9 | 25.7 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| WLFI | 1331 | 199 | 5 | 23.0 | 23.9 | 25.3 | 27.2 | 29.2 | 30.9 | 1 not filled | 5,000 | book | 5,000 | at least 10,000 |
| XLM | 1331 | 129 | 2 | 20.4 | 20.8 | 21.8 | 23.1 | 24.2 | 24.9 | 26.8 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| XPL | 1331 | 264 | 7 | 21.5 | 22.4 | 23.6 | 1 not filled | 16 not filled | 69 not filled | 411 not filled | 1,000 | book | 1,000 | 2,000 |
| XRP | 1331 | 9 | 1 | 19.0 | 19.0 | 19.1 | 19.3 | 19.4 | 19.6 | 20.0 | none | - | none | none |
| ZEC | 1331 | 1007 | 11 | 19.1 | 19.2 | 19.4 | 19.7 | 20.0 | 20.3 | 3 not filled | 5,000 | book | 5,000 | at least 10,000 |
| ZRO | 1331 | 316 | 6 | 22.0 | 22.8 | 23.9 | 25.3 | 3 not filled | 8 not filled | 165 not filled | 2,000 | book | 2,000 | 5,000 |
| kBONK | 1331 | 157 | 3 | 25.6 | 26.2 | 27.3 | 28.7 | 29.9 | 30.9 | 34.2 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| kLUNC | 998 | 96 | 4 | 28.6 | 30.3 | 32.9 | 36.0 | 40.2 | 44.3 | 58 not filled | 2,000 | cost | 3,500 | 2,000 |
| kPEPE | 1331 | 561 | 5 | 21.5 | 21.7 | 22.0 | 22.5 | 23.1 | 23.6 | 24.9 | at least 10,000 | - | at least 10,000 | at least 10,000 |
| kSHIB | 1331 | 80 | 2 | 23.8 | 24.3 | 25.3 | 26.4 | 27.3 | 27.9 | 29.0 | at least 10,000 | - | at least 10,000 | at least 10,000 |

## Past event coins that are recorded, apart

Not deciding. 37 coins with a judged event, books of the same days and not of their listing weeks; stressed: 8,170 books of 31 coins on 30 days.

| coin | event | stressed books | days | 250 USD | 500 USD | 1,000 USD | 2,000 USD | 3,500 USD | 5,000 USD | 10,000 USD | limit USD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAVE | KRW-AAVE | 325 | 4 | 19.5 | 19.7 | 20.1 | 20.7 | 21.5 | 2 not filled | 88 not filled | 3,500 |
| AERO | KRW-AERO | 331 | 7 | 23.3 | 24.0 | 25.2 | 27.1 | 10 not filled | 22 not filled | 121 not filled | 2,000 |
| ALGO | KRW-ALGO | 190 | 7 | 23.1 | 23.7 | 25.2 | 27.7 | 30.8 | 33.5 | 74 not filled | 5,000 |
| ALT | KRW-ALT | 0 | 0 | - | - | - | - | - | - | - | none |
| AVAX | KRW-AVAX | 36 | 2 | 19.7 | 19.9 | 20.2 | 20.7 | 21.4 | 2 not filled | 7 not filled | 3,500 |
| BABY | KRW-BABY | 0 | 0 | - | - | - | - | - | - | - | none |
| BIGTIME | KRW-BIGTIME | 555 | 4 | 28.6 | 30.0 | 33.1 | 37.7 | 42.8 | 47.1 | 5 not filled | 2,000 |
| BLUR | KRW-BLUR | 229 | 7 | 36.8 | 39.3 | 44.4 | 52.1 | 63.0 | 1 not filled | 37 not filled | 500 |
| DOGE | KRW-DOGE | 168 | 4 | 19.2 | 19.3 | 19.5 | 19.8 | 20.2 | 20.5 | 21.3 | at least 10,000 |
| ENA | KRW-ENA | 807 | 13 | 20.1 | 20.4 | 20.9 | 21.8 | 22.7 | 1 not filled | 47 not filled | 3,500 |
| ETHFI | KRW-ETHFI | 106 | 4 | 23.9 | 24.3 | 25.3 | 26.8 | 28.8 | 30.6 | 33 not filled | 5,000 |
| FIL | KRW-FIL | 225 | 4 | 20.4 | 20.8 | 21.8 | 23.7 | 25.7 | 1 not filled | 5 not filled | 3,500 |
| ICP | KRW-ICP | 127 | 2 | 21.6 | 22.1 | 23.2 | 24.9 | 27.0 | 28.5 | 32.4 | at least 10,000 |
| INJ | KRW-INJ | 170 | 3 | 21.6 | 22.0 | 23.0 | 24.6 | 26.3 | 27.7 | 30 not filled | 5,000 |
| JTO | KRW-JTO | 0 | 0 | - | - | - | - | - | - | - | none |
| MEGA | KRW-MEGA | 14 | 1 | 24.6 | 27.1 | 31.3 | 37.6 | 43.6 | 48.5 | 24 not filled | none |
| NEAR | KRW-NEAR | 266 | 6 | 19.3 | 19.5 | 19.8 | 20.3 | 20.9 | 21.3 | 22.5 | at least 10,000 |
| ONDO | KRW-ONDO | 50 | 4 | 21.3 | 21.7 | 22.5 | 23.9 | 25.1 | 25.9 | 28.3 | at least 10,000 |
| OP | KRW-OP | 114 | 5 | 22.9 | 23.4 | 25.2 | 27.8 | 29.9 | 31.4 | 35.2 | at least 10,000 |
| PENDLE | KRW-PENDLE | 0 | 0 | - | - | - | - | - | - | - | none |
| PENGU | KRW-PENGU | 60 | 5 | 24.1 | 24.7 | 25.8 | 27.2 | 28.6 | 29.6 | 32.3 | at least 10,000 |
| PUMP | KRW-PUMP | 923 | 11 | 22.3 | 22.5 | 22.9 | 23.6 | 24.3 | 25.0 | 27.0 | at least 10,000 |
| PYTH | KRW-PYTH | 120 | 3 | 25.2 | 25.9 | 27.2 | 29.4 | 32.3 | 35.0 | 70 not filled | 5,000 |
| RENDER | KRW-RENDER | 53 | 2 | 23.4 | 24.2 | 26.1 | 29.1 | 2 not filled | 4 not filled | 51 not filled | 2,000 |
| SKY | KRW-SKY | 483 | 9 | 24.9 | 25.8 | 27.9 | 31.9 | 37.2 | 10 not filled | 737 not filled | 3,500 |
| SOL | KRW-SOL | 73 | 3 | 18.9 | 19.0 | 19.1 | 19.2 | 19.3 | 19.4 | 1 not filled | 5,000 |
| TAO | KRW-TAO | 246 | 4 | 19.9 | 20.1 | 20.7 | 21.5 | 22.6 | 23.5 | 25.9 | at least 10,000 |
| TIA | KRW-TIA | 243 | 5 | 22.3 | 22.7 | 23.9 | 25.8 | 28.1 | 29.9 | 16 not filled | 5,000 |
| UNI | KRW-UNI | 217 | 3 | 19.2 | 19.4 | 19.7 | 20.4 | 21.1 | 21.7 | 16 not filled | 5,000 |
| VIRTUAL | KRW-VIRTUAL | 164 | 4 | 21.6 | 22.7 | 24.5 | 27.0 | 30.1 | 32.7 | 2 not filled | 5,000 |
| W | KRW-W | 0 | 0 | - | - | - | - | - | - | - | none |
| WIF | KRW-WIF | 368 | 6 | 25.3 | 26.0 | 27.5 | 29.3 | 31.2 | 32.7 | 36.5 | at least 10,000 |
| WLD | KRW-WLD | 602 | 8 | 19.9 | 20.2 | 20.9 | 22.1 | 23.2 | 23.9 | 25.7 | at least 10,000 |
| XPL | KRW-XPL | 264 | 7 | 21.5 | 22.4 | 23.6 | 1 not filled | 16 not filled | 69 not filled | 411 not filled | 1,000 |
| ZK | KRW-ZK | 0 | 0 | - | - | - | - | - | - | - | none |
| kPEPE | KRW-PEPE | 561 | 5 | 21.5 | 21.7 | 22.0 | 22.5 | 23.1 | 23.6 | 24.9 | at least 10,000 |
| kSHIB | KRW-SHIB | 80 | 2 | 23.8 | 24.3 | 25.3 | 26.4 | 27.3 | 27.9 | 29.0 | at least 10,000 |

## The listing weeks the general recorder ran through, apart

Costs only, bps, without fees: the pair in on d + 1 and out on d + 8, 00:30 to 03:30 UTC. No price move of these markets was computed, so it is not said whether any of them was in a squeeze. Too few to say anything.

| market | d | side | books | 250 USD | 500 USD | 1,000 USD | 2,000 USD | 3,500 USD | 5,000 USD | 10,000 USD |
|---|---|---|---|---|---|---|---|---|---|---|
| KRW-STRK | 2026-12-07 | in, d + 1 | 37 | 2.4 | 2.6 | 3.2 | 4.3 | 5.3 | 6.1 | 7.9 |
| KRW-STRK | 2026-12-07 | out, d + 8 | 37 | 2.0 | 2.3 | 2.7 | 3.2 | 4.1 | 4.8 | 6.8 |
| KRW-BNB | 2026-12-15 | in, d + 1 | 37 | 0.3 | 0.4 | 0.5 | 0.7 | 1.0 | 1.2 | 1.7 |
| KRW-BNB | 2026-12-15 | out, d + 8 | 37 | 0.4 | 0.4 | 0.6 | 0.8 | 1.0 | 1.1 | 1.5 |
| KRW-NOT | 2026-12-17 | in, d + 1 | 0 | - | - | - | - | - | - | - |
| KRW-NOT | 2026-12-17 | out, d + 8 | 37 | 18.8 | 20.2 | 21.7 | 23.0 | 24.3 | 24.9 | 27.9 |

## Checks

- With 992 USD the stored numbers came back first. `event_books_capital`: the depth of every event 0, all fills equal, all cells 0 (largest relative differences). `three_books_capital`: the 6 cells without M4 rebuilt 0, needs, orders and limits of all cells from the stored weeks 0. M4's own path was not fitted again.
- Broken books among the comparable coins: none; books of a set without a usable BTC book in the same slot: 3.
- After the run: the second program, which shares no code with this one, walks the 300 sampled books to the same costs on both sides (largest difference under 1e-10 bps) and gives every coin's limit and the study's again.

## Limits of this measurement

- Comparable coins, not listing weeks. A listing week's book can be deeper or thinner.
- One book every 5 minutes: the seconds in which a squeeze empties the asks are mostly missed, and a shown quote can be pulled.
- Stressed is 10 % in 24 hours, on one month. The fade's worst event more than doubled.
- After a rise the short is worth more than N, so buying it back is a larger order than the size walked here.
- Nothing above 10,000 USD was walked.
