# Hyperliquid's own leverage limits and margin tiers: the record, and what the capital studies had guessed

2026-12-29. Pre-registered in `results/hl_margin_record_prereg.md` (committed first). Code: `lab.collect.perps_all`, tests
`tests/test_perps_all.py`. **0 trials. Arithmetic on the limits only: no account was simulated again and no capital figure is
replaced.** The numbers come from one real `meta` answer read on 2026-12-29 at 09:35 UTC with the new code; the server's
record starts with the job's first run after the deploy.

**The 5 % was a fair guess for the stink bids and 1/6 a hard one for the fade and M4.** Of the 20 coins it is right for 13, too
kind for 3 (ATOM, FIL, XLM need 10 %) and too strict for 4 (BTC 1.25 %, ETH 2 %, SOL and XRP 2.5 %). None of the 20 is capped at 3x.

**What this cannot say:** the limits are those of today. What the venue asked on 2025-10-10 or in 2022 is not recorded anywhere here,
and it may have been stricter.

## What is stored

`<data>/free/perps_all/hyperliquid/margin.parquet`: 242 rows on the first run (235 perps, 7 margin tables), 6 KB, then a row only
on a change. The answer differs from what the task expected in two points:
- It lists tables 50 to 56 only. An id under 50 is a single tier with that leverage; 201 of the 235 perps have one.
- Isolated only are 8 perps, all of them delisted. No live perp is kept out of a cross account.

| largest leverage | maintenance | live | delisted | second tier |
|---|---|---|---|---|
| 3x | 16.67 % | 87 | 44 | none |
| 5x | 10.00 % | 58 | 7 | none |
| 10x | 5.00 % | 28 | 5 | 5x from 3M USD (10 perps, DOT and TRX among them) or 20M (20), 3 delisted without |
| 20x | 2.50 % | 2 | 2 | SOL 10x from 70M, XRP 10x from 40M, 2 delisted without |
| 25x | 2.00 % | 1 | 0 | ETH 15x from 100M |
| 40x | 1.25 % | 1 | 0 | BTC 20x from 150M |

The studies' orders are at most a few thousand USD, so only first tiers matter for them.

## The coins

| coins | 3x (16.67 %) | 5x (10 %) | 10x (5 %) | more |
|---|---|---|---|---|
| stink bids, 20 | none | ATOM, FIL, XLM | AAVE, ADA, AVAX, BCH, DOGE, DOT, LINK, LTC, NEAR, kPEPE, SUI, TRX, UNI | SOL, XRP 20x, ETH 25x, BTC 40x |
| the fade's 49 events | 21 | 21 | 7: ENA, JUP, ONDO, kPEPE, PUMP, UNI, WLD | none |
| M4, the 69 coins its paper book opened so far | 16 | 31 | 19 | SOL, ETH, BTC |

The fade at 3x: ALT, BABY, BIGTIME, BIO, CC, DOOD, HYPER, IO, MEGA, MET, MEW, MINA, MOODENG, SKR, SKY, SUPER, SYRUP, VVV, YGG, ZETA,
ZORA. At 5x: COMP, ENS, ETHFI, FIL, ICP, INJ, JTO, MON, OP, PENDLE, PENGU, PYTH, RENDER, SPX, TAO, TIA, VIRTUAL, W, WIF, XPL, ZK. The
targets behind `three_books_capital`'s M4 are not stored, so its paper book's journal stands in; for any live perp the
answer is the same, because nothing on the venue needs more than 1/6.

## Per study: too kind, too strict

| study | too kind | right | too strict |
|---|---|---|---|
| `stinkbid_capital` | 5 % for ATOM, FIL, XLM: half of what is needed | 13 coins | 5 % for BTC (4 times), ETH (2.5), SOL and XRP (2) |
| `stinkbid_hl_lows` | the same three | the same 13 | the same four |
| `stinkbid_cap` | the same three | the same 13 | the same four |
| `stinkbid_hedge` | the same three | the same 13 | the same four, **and the BTC short at 5 % instead of 1.25 %**, about half of the account's notional |
| `event_books_capital` | the bids' three | the bids' 13; 1/6 for the fade's 21 coins at 3x | the bids' four; BTC's long (4 times); 1/6 for 21 fades at 5x (1.67 times) and 7 at 10x (3.3) |
| `three_books_capital` | the bids' three | as above; 1/6 for M4's coins at 3x (16 of 69) | as above; 1/6 for M4's other 53 coins, from 1.67 times at 5x to 13 times for BTC |

**All 60 bids at equal size** need 5.16 % on average, against 5 %. With 49 open, as on 2025-10-10, it is between 4.3 and 5.9 %,
depending on which are missing. The errors nearly cancel.

## Does the 2x account live?

A stand-in is too kind by a factor of 2 at most, and only for three coins. So an account whose stored margin ratio never fell under
10 % stays above these limits **whatever mix of its coins was open**. (Where 1/6 was assumed the ratio is already scaled to 5 %, so the same
bar holds.)

| study | lowest stored ratio of a cell without a liquidation | above 10 % |
|---|---|---|
| `stinkbid_capital`, `stinkbid_cap` | 18.1 % (2x, 20 bps) | yes |
| `event_books_capital` | 18.3 % (2x, stink bids alone) | yes |
| `stinkbid_hl_lows` | 13.4 % (2x, 20 bps, whole day) | yes |
| `three_books_capital` | 11.0 % (2x, stink bids and M4) | yes |
| `stinkbid_hedge` | 10.4 % (2x with the short) | yes, just |

- **At today's limits none of these cells would have been liquidated**, the 2x account at the venue's lows (13.5 % at 9 bps) included.
- The 3x cells of `stinkbid_capital` and `stinkbid_cap` that were liquidated had less than nothing left at that minute's lows
  (-0.7 and -0.9 %): no limit saves them. The two 3x cells of `stinkbid_hedge` with the short had 1.6 and 4.9 %; with BTC's 1.25 %
  that is open and only a rerun can say.
- Whether an account lives is one question. What equity it needs is unchanged by this file: every figure in the six studies stays as it
  was, with its stand-in, until a rerun is registered.

## What waits for the table

The reruns named in the registration: `stinkbid_capital`, `stinkbid_hl_lows`, `stinkbid_cap`, `stinkbid_hedge`, `event_books_capital`,
`three_books_capital`, and `stinkbid_breadth`, whose many other coins were not looked at here: for each capped at 3x or 5x its 5 % is too kind.
By the arithmetic above they would move the liquidation line little for the 20 coins. They call
`perps_all.margin_at(coin, day, notional)`; for every day before the first record it answers with the first recorded limit and
`known` false.

## Limits

- One answer of one day. The venue's page gives the formula; no liquidation was observed to check it.
- The venue liquidates on its mark price, the studies mark at traded lows.
- The record is hourly: a limit changed and changed back within an hour is not seen.
- The history of the limits cannot be asked for again, and `free/perps_all` is not in the server's backup. The line for
  `backup: include:` in research/ops/jobs.yaml, if the owner wants it: `- free/perps_all/hyperliquid/margin.parquet`.
