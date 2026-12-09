# cb_maker_exit: S1's stink bids at Coinbase's fees with a resting time exit (pre-registration)

Pre-registered on 2026-12-09, before the study's code and before any fill of this rule was counted. The owner chose
this study on 2026-12-09 (idea T1 of the Coinbase ideas). C1 (`results/stinkbid_c1_prereg.md`) runs S1's rule on
Coinbase's minutes and sells a position that has not reached its take profit after 6 hours at market, paying the
taker fee. On the owner's account (maker 0.25 %, taker 0.50 %, read on 2026-12-09 through the read-only connector)
a round trip costs 50 bps with a take profit and 75 bps with a time exit. The question: does a time exit that rests
as a maker sell for one hour before it goes to market keep S1 positive after Coinbase's fees?

What is known before writing, and what it implies: S1 (`results/stinkbid_s1.md`) on Binance spot, BTC, ETH and SOL,
2022-12 to 2026-11: 346 fills, gross +93.7 bps a fill pooled, +23.2 bps in its last year (42 fills), 49 % take
profits. Step 2 (`results/stinkbid_step2.md`) failed on deflation (DSR 0.022 over 7,682 trials) and on the PBO.
X17 (`results/stinkbid_x17.md`): the same rule on 17 other coins, gross +64.9 bps pooled. C1's paper record
(`<data>/paper/stinkbid_cb/journal.csv`, 2026-12-09): 13 fills, gross +136.3 bps, 5 time exits. On S1's gross a
round trip of about 53 bps leaves roughly +40 bps pooled and about -30 bps in the last year: rule 4 below will
probably fail. The study is run anyway because the owner asked for it and because a fail closes the question for C1's
executor.

This is a variant of a rule that failed step 2. A pass would not undo that: it allows only a forward paper book, never
money.

## Data

Binance spot 1 minute candles of BTCUSDT, ETHUSDT and SOLUSDT from the lake (`hist/binance_spot/klines_1m`), minutes
open before 2026-12-01, as S1 and step 2 used them; Binance's minutes stand in for Coinbase's (C1's twin: 13 fills on
both, 0 only on one). C1's own Coinbase minutes from 2026-12-03 are replayed under the same rule and reported, never
judged (too few).

## The rule

S1's rule unchanged in everything but the time exit (`lab.experiments.stinkbid_s1`: levels 4, 7 and 10 %, the bid
at the last close before every full hour for 60 minutes, filled when a minute's low is 0.2 % through, one position
per coin and level, take profit at entry x 1.03 filled 0.2 % through from the minute after the fill, 10 USD orders,
a 90 USD book).

- **Time exit, resting:** at the minute where S1 would sell at its close (the first minute ending 6 hours or more
  after the fill's end, minute x), the position is instead offered by a post-only limit sell at P = close(x). The
  take profit order stays. From the minute after x, the first minute whose high is at least 0.2 % above P fills the
  limit at P (S1's fill rule); a minute whose high reaches the take profit 0.2 % through fills it at the take profit
  only when the limit has not filled in or before that minute.
- **Fallback:** if neither fills within 60 minutes, the position is sold at market at the close of the first minute
  ending 60 minutes or more after x's end. Data ending first: sold at the last close at market.
- S1's own exits stay as they are: a take profit before x, and x itself when the take profit and the time exit fall
  in one minute (the lower of the two prices, counted as S1 counts it).
- The next bid of the level is the one set at the first full hour after the exit minute (S1's rule), so a resting
  exit can delay the level's next bid by up to an hour.

## Costs (judged: the owner's rates)

Maker 0.25 % on the entry, on a take profit and on a filled resting exit; taker 0.50 % on a fallback or end exit;
plus S1's 3 bps adverse selection on every fill. A take profit round trip 53 bps, a resting exit 53 bps, a fallback
78 bps. Beside it, reported and not judged: C1's other two schedules (mid 0.40 / 0.60 %, intro 0.60 / 1.20 %) and the
fees without the 3 bps, as C1 books them.

## Periods

Judged: 2022-12-01 to 2026-11-30, S1's four 12 month blocks (Y1 2022-12 to 2023-11, Y2 2023-12 to 2024-11, Y3 2024-12
to 2025-11, Y4 2025-12 to 2026-11); a fill belongs to the block of its fill minute. Before (reported, not judged): from
each coin's first month to 2022-11-30.

## The pass (all must hold; judged window, BTC, ETH and SOL and the three levels pooled, the owner's rates)

1. at least 50 fills;
2. mean net return per fill above 20 bps;
3. at least 3 of the 4 blocks with a positive net P&L sum (a block without a fill is not positive);
4. the last block (Y4) with a mean net return per fill above 0 bps;
5. the book's drawdown below 15 %;
6. the mean net return per fill above that of the same fills' baseline, S1's own market time exit at the same rates
   (C1's rule), by more than 0 bps.

Also reported, not judged: each block, coin and level; the share of time exits that filled resting and that fell
back; the mean price of a resting exit against S1's close(x) and of a fallback against it; gross per fill; the t
statistic of the net return per fill; the DSR per fill over R5's pool (step 2's way, daily clock), which a later
step 2 would need; the before period; C1's Coinbase minutes.

## What follows

Pass: a pre-registration for a second forward paper book beside C1 on Coinbase's minutes with this exit; C1, its
executor and its judging stay as they are. Fail: the idea ends, C1 keeps its market time exit; the result stays as a
record. Either way no money and no executor change.

## Trials

One trial, `hand:cb_maker_exit:rule`, family hand, registered in R5 before the numbers (the run's registry copy;
the server's registry gets it when the study runs there) and declared in trial_audit. No level, coin, wait, price or
fee is tried after a number is seen.

## Output

`lab.experiments.cb_maker_exit` (S1's module reused, its own output unchanged, tested), `results/cb_maker_exit.md` and
`.json`, `tests/test_cb_maker_exit.py` on a fixture.

No number.
