# Where the large Hyperliquid accounts would be liquidated, hourly: a collector. Pre-registration

Registered 2026-12-28, committed before the collector's code and before its first run on the server. Data only: no
signal, book, order, key or wallet, and nothing a bot or the engine reads changes. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Code:
`lab.collect.hl_liq_levels`, written after this file on `lab.collect.pit` and the client of `lab.collect.hl_perps_1d`.
Report: `reports/hl_liq_levels/latest.md`.

Looked at before writing, nine single answers: the leaderboard, the vault list, `metaAndAssetCtxs` and six accounts'
`clearinghouseState`, for their fields, counts, bytes and seconds, the leaderboard's account values by rank and the
venue's total open interest. No P&L, price change or return, and no liquidation price's level. **The fields exist:**
of 56 positions (two accounts, all cross) 25 had a liquidation price and 31 had null. No isolated position was among them.

## Why

The stink bids earn from liquidation cascades and know nothing about where these would begin. Hyperliquid publishes every
account's open positions with their liquidation price, as they are now, and keeps no history: what is not recorded is lost.

## Selection, once a day, never by profit (job `free-hl-liq-list`)

1. The public leaderboard (as `lab.collect.hl_leaders` reads it; 48,805 rows today) sorted by account value alone. The
   first **2,000** (from 1.2 million USD up today) are the candidates. Vaults are kept and marked from the vault list.
   P&L, ROI and volume are not looked at.
2. Every candidate is asked for its positions (`clearinghouseState`).
3. **The 500 with the largest open notional are followed that day.** An account that holds nothing is never on the list,
   so it is shorter when fewer than 500 candidates hold something; the report shows how many there are.
4. The list is stored with its day and the time it was known. The hours from then on use it, so the selection is point in
   time. The hours before it use the last one, and so do all hours of a day without a list, which are red.
5. A list needs answers from 90 % of the candidates. Else nothing is stored and the next hour tries again.

What it cannot see: the leaderboard's account value seems to count spot holdings too (more than half of today's 2,000
had no perp volume in a month), so a smaller account with a large, highly levered position can be missing. How much of the
venue is covered is measured in every run.

## Fields

Point in time with `lab.collect.pit` under `<data>/free/hl_liq_levels/`, one file per table and UTC day
(`<table>/<YYYY-MM-DD>.parquet`). Every row has ts_us (the venue's time of the state; for `lists` and `marks` the time
they were read), collected_us, known_us (= collected_us) and backfilled (always false). **A stored row is never
overwritten:** an account stored in an hour is not asked again in it.
- `addresses.parquet`, key address: the running number of every account ever followed. **The only file with an address.**
  No address is in another table, a report, the health file, the log, a fixture or the repository.
- `lists`, key account: the day, rank by notional, the leaderboard's account value, notional, vault (true or false).
- `accounts`, key (slot_us, account): the list's day, account_value, and of all its positions the count, the notional and
  how many have a liquidation price; how many are stored and their notional. An account that closed everything is stored
  with 0 positions.
- `positions`, key (slot_us, account, coin): size (signed, in coins), entry, notional (the venue's position value, USD at
  its mark, not signed), leverage, margin (`cross` or `isolated`), liq (the liquidation price; **null stays null**).
- `marks`, key (slot_us, coin): mark and open interest (in coins, one side) of the listed perps, read in the same run.
- `health.json`.

slot_us is the hour the run started in. Notional and liquidation price are stored with 7 digits (32 bits), the rest as the
venue gives it. Only the main venue's perps: a position on a HIP-3 dex or in spot is not in these answers.

**Cross and isolated are two different things.** An isolated position's liquidation price depends on its own margin and
moves when margin is added or taken. **A cross-margin liquidation price moves with the whole account:** with every other
position's profit, with each deposit and withdrawal, and it assumes that all other prices stand still. In a cascade they
do not, so the true level is nearer than the stored one when the account is long several coins. The margin mode is
stored so that a study can tell the two apart, and a study must treat them apart. In the venue's unified and portfolio
modes the collateral lies on the spot side, so account_value is then not the whole account.

## A run and its budget

| Job | When | Requests | Weight | Takes |
|---|---|---|---|---|
| `free-hl-liq-levels` | every hour at :55 | `metaAndAssetCtxs`, 500 accounts | 20 + 1,000 | about 4 minutes |
| `free-hl-liq-list` | every hour at :18, asks only while the day has no list | 2 files of the stats host, 2,000 accounts | 4,000 | about 16 minutes, once a day |

- **Weight:** the client is paced at 250 a minute, so any 60 s stay **under 300** of the 1,200 the server's address has,
  shared with every other job. The two jobs share a lock and never overlap.
- **Minutes:** neither starts with `free-hyperliquid` (:15), `free-hip3` (:25), `free-perps-all` (:35), `free-hip4` (:04,
  :09 to :59) or `free-hlp-positions` (:08, :23, :38, :53). The hourly run lies between :55 and :59, when all but the
  5-minute books are through. The list lies between :18 and :35, after `free-hyperliquid` and the live account's check at
  :17 and before `free-perps-all`; the short runs of the others inside it (420 for `free-hip3`, 128 for `free-hip4`, 240
  a minute for `perps-books`) leave the sum under 1,200. The same holds at 01:55 beside `free-hl-perps-1h` (290).
- A 429 waits Retry-After, at least 60 s; the third one, a 403 or a 418 ends the run, and so do 9 minutes (the list: 26).
  What was read is stored. Other failures and a cut answer are tried 3 times, then the next account.
- A second run in the same hour asks only what the first one lacks, and adds nothing when that is nothing.
- An answer that lacks a field, or holds something that is no number, stores nothing of that account.

## Health rule (feed `hl-liq-levels`)

Red when
1. the last run, or the newest stored account, is older than 3 hours;
2. under 90 % of the day's list are stored in the run's hour;
3. the marks of the hour, or the day's list, are not there.

## Disk

Simulated with every number new in every hour. If all 500 accounts held 35 coins, as the widest one looked at does, a day
would take 11.6 MB (8.9 with the two short fields), **over the 5 MB allowed. So hourly only positions over 50,000 USD are
stored**, and of those at most the 8,000 largest of a run: that is 4.2 MB a day at the worst, about 4.7 with the accounts
and marks. **The share lost is named:** `accounts` counts all positions and their notional before the cut, and the report
shows the share of positions and of notional that was left out. Kept forever. The folder is not in the backup; the
report names the line, the owner decides.

## What may be read

Counts and shares only, in the report, the health file and the log: accounts, positions, the share with a liquidation price,
the share of the venue's open interest covered, the share left out, hours there, MB a day. Every open contract has a long
and a short, so the open interest covered is the notional read over twice the open interest. **No price level, no distance
to a price, no account's size, no return.**

## The hypothesis for later, not tested here

A cascade needs positions that must be closed at the same prices. **The liquidated traders pay**, with market orders at any
price, and whoever has a bid there is paid for it. If the levels are known before, a stink bid's fill where much notional
would be liquidated should recover more than one where little would. Against it: large accounts add margin or close before
their level is reached, cross levels move, the 500 are not the small, highly levered accounts that fall first, and everyone
can read the same answer.

**The least record a study needs: 90 full days, each with at least 90 % of its 24 hours, and at least 10 separate
cascades**, at least 24 hours apart, as in `results/hlp_inventory_prereg.md`. An hour is there when 90 % of its list and
the marks are stored. What counts as a cascade is fixed in the study's own registration, before any price after one is
looked at. With fewer than 10 the study waits; it does not lower the number.

The study needs its own registration and its own trials. All of this record lies in R6's lockbox window (from
2026-07-01): storing it is no look at it.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
