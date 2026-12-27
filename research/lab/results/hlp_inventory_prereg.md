# HLP's positions per coin every 15 minutes: a collector. Pre-registration

Registered 2026-12-27, committed before the collector's code and before its first run on the server. Data only: no
signal, book, order, account or wallet, and nothing a bot or the engine reads changes. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Code:
`lab.collect.hlp_positions`, written after this file on `lab.collect.pit` and the client of `lab.collect.hl_perps_1d`.
Report: `reports/hlp_positions/latest.md`.

Looked at before writing: four single answers (`vaultDetails` of HLP, `allMids`, `clearinghouseState` of HLP and of its
first child) for their fields, counts and bytes. No P&L, price change or return was looked at.

## Why

HLP, Hyperliquid's own vault, makes markets and takes over positions the order book cannot liquidate. Its inventory shows
where forced sellers were just absorbed. The venue answers with the state of now only, there is no history to fetch:
what is not recorded is lost. `free/hlp` holds the vault's value and P&L, `free/hl_leaders` leaves vaults out.

## Source (public, no key): `POST api.hyperliquid.xyz/info`

1. `vaultDetails` of HLP names its child vaults (7 today, relationship type `parent`). Read on every run and stored.
2. `allMids`: every mid. Kept are the main venue's perps (236 names, those without `@`, `#`, `/` or `:`).
3. `clearinghouseState` of HLP and of each child. HLP's own account is empty today, one child alone holds 175 coins.
   An account that holds nothing answers with an empty position list and its margin summary.

Only the main venue's perps: a position on a HIP-3 dex or in spot is not in these answers and is not recorded.

## Fields

Point in time with `lab.collect.pit` under `<data>/free/hlp_positions/`, one file per table and UTC day
(`<table>/<YYYY-MM-DD>.parquet`). Every row has ts_us (the venue's time of the state; for `children` and `mids`, which
carry none, the time it was read), collected_us, known_us (= collected_us), backfilled (always false) and slot_us, the
quarter hour the run started in. **A stored row is never overwritten:** an account stored in a slot is not asked again in it.
- `children`, key (slot_us, address): the child vaults HLP named.
- `accounts`, key (slot_us, address): account_value, notional (total), margin_used, coins (how many it holds, 0 for an
  empty one).
- `positions`, key (slot_us, address, coin): size (signed, in coins, as the venue gives it), notional (USD at the mark,
  not signed), entry, upnl, leverage, leverage_type. A coin without a row in a slot whose account is stored was not held.
- `mids`, key (slot_us, coin): mid. The change of a notional is then price (old size at the two mids) and size.
- `health.json`.

## A run (job `free-hlp-positions`, minutes 8, 23, 38 and 53 of every hour)

- **Weight:** `vaultDetails` 20, `allMids` 2, `clearinghouseState` 2 each: **38 a run with 7 children**, of the 1,200 a
  minute an address has. 10 requests, one every 2.5 s, about 25 s.
- **Slot:** no other Hyperliquid job starts in these minutes. The 5-minute jobs start at :05 and so on and take about 70 s,
  hourly ones start at :15, :17, :25, :35 and :50, daily ones at :02 and :55 among others. Two long ones overlap at a
  slow pace (`free-perps-all` 400 a minute, `free-hl-perps-1h` 290): with `perps-books` (240) all stay under 1,200.
- A 429 waits Retry-After, at least 60 s; the third one, a 403 or a 418 ends the run, and so do 8 minutes. What was read
  is stored, the next run starts anew. Other failures and a cut answer are tried 3 times, then the next account.
- An answer that lacks a field, or holds something that is no number, stores nothing of that account.
- When the list cannot be read, or names no child, the last stored one is used and the run is red.
- A child that leaves the list is asked until the end of the day after it was last named, and noted.

## Health rule (feed `hlp-positions`)

Red when
1. the last run, or the newest stored account, is older than 45 minutes;
2. HLP, a child on today's list or a child named yesterday does not answer (a child that left the list and still answers
   is a note);
3. under 90 % of yesterday's 96 slots are there. A slot is there when the list and HLP and every child on it are stored.
   On the first day the slots count from the first stored one;
4. the list or the mids of the last run were not read.

An empty child is stored as empty and is neither an error nor a note.

## Disk

Simulated with one child's real answer: 7 children with 175 coins each, 96 slots, every number new in every slot (the
worst case) take 2.7 MB a day, the mids 0.2 MB. That is **under the 5 MB a day allowed, so every run stores a full snapshot**
and nothing is left out. The report shows the measured number and says so when a day is over 5 MB. Kept forever. The
folder is not in the backup; the report names the line, the owner decides.

## What may be read

Counts only, in the report, the health file and the log: accounts, coins held, slots there and missed, MB a day. **No
size, no notional, no price, no price change and no profit.**

## The hypothesis for later, not tested here

A trader whose position the book cannot close is liquidated at any price, and HLP takes the position over below (or
above) what it would fetch without haste. **The liquidated traders pay.** If so, prices recover after HLP was handed a
large position, and bids resting far below the market (the stink bids) earn more in such hours. Against it: HLP's ordinary
market making moves the same inventory, a position taken over and closed between two slots is not seen, HLP may sell what
it took and press the price itself, and the recovery may be gone before anyone can act on a 15-minute record. **The least
record a study needs: 90 full days and at least 10 separate cascades,** at least 24 hours apart. What counts as a cascade is
fixed in the study's own registration from sizes and counts alone, before any price after it is looked at. With fewer than
10 the study waits; it does not lower the number.

The study needs its own registration and its own trials. All of this record lies in R6's lockbox window (from
2026-07-01): storing it is no look at it.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
