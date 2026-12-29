# Hyperliquid's own leverage limits and margin tiers, recorded: pre-registration

Registered 2026-12-29, committed before the code and before its first run on the server. Data only: no signal, book, order,
return or account, and nothing a bot, a wallet or the engine reads changes. Context: `results/review_2026-10-27.md` (sections
2 and 3), R5's registry, R6's windows, the readiness ladder. Code: `lab.collect.perps_all` (job `free-perps-all`, unchanged).

Looked at before writing: one real `meta` answer of 2026-12-29 (fields, the tables, how many perps have which limit), the
venue's pages on margin tiers and margining, and the six studies' stored results. Which of the 20 coins has which limit was
not looked up.

## Why

`stinkbid_capital`, `event_books_capital`, `three_books_capital`, `stinkbid_hl_lows`, `stinkbid_cap` and `stinkbid_hedge` set
the maintenance margin at 5 % of the notional (1/6 for the fade's short and M4) because no venue table was stored. At a margin
ratio of 13.5 % on 2025-10-10 that guess decides whether the 2x account lives.

## What the answer holds

`meta` has `universe` (235 perps) and `marginTables` (7 tables).
- A perp: `maxLeverage`, `marginTableId`; `isDelisted` only when true (58); `onlyIsolated` and `marginMode` only on 8, all
  delisted and `strictIsolated`. An absent field is stored as false or null.
- A table: id, description and `marginTiers`, each with `lowerBound` (USD of notional) and `maxLeverage`. **Listed are only ids 50
  to 56.** An id under 50 is by the venue's page a single tier with that largest leverage; 201 perps have one. So a perp whose
  table is not in the list is the normal case there and a hole only from id 50 on.
- The venue's formula: the maintenance rate of a tier is half the initial margin at its largest leverage, and a higher tier's rate
  counts only for the part above its lower bound (their "maintenance deduction").

## The record

`<data>/free/perps_all/hyperliquid/margin.parquet`, from the `meta` answer the job already asks for each hour: **no request more**.
One row per perp and per table, `kind` tells which:
- `kind` (perp, table), `name` (the venue's name; the table's id), `max_leverage`, `margin_table_id`, `only_isolated`, `margin_mode`,
  `delisted` (perps), `description`, `tiers` (tables: lower bound, largest leverage), `listed` (false once an answer no longer
  names it), `read_us` (when the answer came).
- All rows on the first run, afterwards **a row only when a value changed**. No stored row is ever altered.
- `listings.json`, the funding files and the schedule stay as they are.

## The reader

`perps_all.margin_at(coin, day, notional)` gives the maintenance share of that notional by the formula above, from the newest rows
read by 00:00 UTC of the day. **For a day before the first record it gives the first recorded limit and says so** (`known` false, with
a note): a limit applied to the past, not a known one. The first record and not the newest, so that a study gives the same number
when run again later. A table from id 50 on that was never recorded gives no share at all, a coin never recorded an error.

## Health rule (feed `perps-all`, no new row)

- Red (`errors`, `hyperliquid_margin`) when the margin part fails, when a perp comes without a usable limit or a table without usable
  tiers (the others are stored), or when a perp's table from id 50 on is missing from an answer although the record already holds
  tables. A missing table that a perp still uses is taken for an incomplete answer: its stored tiers stay in force.
- A note, not red: tables missing while none was ever recorded; a perp whose limit differs from its table's first tier.
- The funding goes on in every case, and a margin error alone does not make the job fail. That the hourly answer is still read shows
  in the health file (`margin.read_at`), not in the parquet, which stands still while nothing changes.

## Report

`reports/perps_all/latest.md`: perps per largest leverage, live and delisted; the 20 coins of S1 and X17 with limit and maintenance
share beside the 5 %; the changes recorded so far.

## The write-up

`results/hl_margin_record.md`, **arithmetic on the limits only**: per study, for its coins, the recorded share against its stand-in; too
kind is a coin that needs more than was assumed, too strict one that needs less. Notional: the first tier, checked against the sizes
the studies use. Coins: the 20 for the stink bids, BTC for the legs, the fade's 49 stored events, and for M4 the coins its paper book
held (the study's own targets are not stored) beside all live perps. The largest factor by which a stand-in is too kind is set
beside the stored lowest margin ratios: a ratio above the largest share any of an account's coins can need is above it for every mix of
them. **No account is simulated again and no capital figure replaced.** All of it is today's limit on days from 2022 to 2026.

## Studies to compute again later, each on its own registration

With the coin's own share instead of the stand-in: `stinkbid_capital` (its 1x to 3x cells), `stinkbid_hl_lows` (the 2x account at the
venue's lows), `stinkbid_cap`, `stinkbid_hedge`, `event_books_capital`, `three_books_capital`. `stinkbid_breadth` uses the same 5 % for
many more, smaller coins and belongs to them. `upbit_fade_hl_prices` takes 1/6 for the short alone. The paper book
`upbit_fade` already reads the venue's limit and needs nothing. Since the record starts today, those reruns apply
a later limit to the past and must say so.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
