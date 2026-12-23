# xs_fund_noise: how often the float residue in xs_daily's funding sums decided a pick (2026-12-23)

Measurement only. **0 new trials**, nothing registered, no code of a book changed, no model saved, data read only.
`python -m lab.experiments.xs_fund_noise --models DIR --out DIR --refit` on the server's panel of 2026-12-23 06:16 UTC
(decision day 2026-12-22, 813,043 rows). Asked for after `picks_ls_v2_leak_fix.md`, which only reported xs_daily's
residue.

## Answer

- **No stored rebalance that could be checked was changed by the residue.** Most M4 rebalances cannot be checked:
  each retrain overwrites the model.
- With a fixed model the residue hardly matters: at most 17 of 1,813 days, none in 2026.
- **It matters at the retrain.** Two builds of the same data give M4 models that differ in about 2 of 20 names.
  Rounding changes as much as any rebuild does, no more. What it buys is that rebuilds become identical.
- `funding_carry` sorts on fund7 itself: 362 of 2,331 days since 2020-08 (15.5 %), 15 of 352 in 2026.

## The residue is not only at zero

Rates are multiples of 1e-8, their float sums are off by up to 1.1e-16. Coins whose true sums are equal (most often at
the default rate) are therefore put in an order the data does not hold. On the 408,610 eligible rows with a perp:

| column | tied rows | tied rows the residue splits | days | residue at a true zero |
|---|---|---|---|---|
| fund1 | 153,414 | 2,491 | 103 | 0 |
| fund7 | 48,259 | 46,740 | 1,974 of 2,431 | 720 |
| fund_hold | 152,348 | 142 | 58 | 0 |

fund7's rank moves by 0.006 on average and by 0.35 at most (ranks run from 0 to 1). The residue also changes from build
to build: summing the same files again gives other last digits in fund7 on about 190,000 rows, in fund1 and fund_hold
on about 16,000 each. **Rounded to 12 decimals, every row of both builds is equal.**

## 1. Who reads the columns

| reader | fund1, fund7 | fund_hold |
|---|---|---|
| paper `m4_perps`, `m4_hl_small`, `m4_hl_5x5` | model features as ranks (2.4 to 2.5 % and 2.6 to 2.8 % of the gain) | training label (net 7-day return) |
| paper `m4_ls` (rank3) | model features as ranks | not used by its label |
| paper `funding_carry` | fund7 is the score: sorted, 10 lowest long, 10 highest short | no |
| paper `perps_neutral` | through the signals of m4_perps and funding_carry; its low-vol part does not read funding | no |
| forward report's bands, ladder | through m4h, M4S2, FCS2 and PNS2B (same ranks, same sort) | funding booked, 1e-17 is nothing |
| studies xs_daily, m4_residual, m4h, m4_step2, two_leads_t6, t6b, reachable_venues_t12 | ranks | labels and funding booked |
| studies funding_carry, funding_carry_step2, perps_forward_beta, round_two | fund7 as the score | funding booked |
| `xs_daily.short_ok` (`no_paying_shorts`) | filter `fund7 < 0`, the only sign test; no paper book uses it | no |
| m4f_funding_filter | fund1 summed over 3 days, a filter with its own threshold | no |
| `lab.leak` | rebuilds the ranks and the choices | no |

Studies that only take M4's scores (m4_coinbase, m4_fill_c2) carry it through the model. regime, vol_daily and m2_v3 make sums of their own, not xs_daily's. **`m4_hl_5x5` is the template of the parked real money
pilot** (`hl_live` can follow it): it is affected in the same way as the other M4 books.

## 2. The stored rebalances

Each run again with the books' own functions, from the holdings of that morning, on the panel as stored, rounded and
summed again. A run counts as reproduced when the stored panel gives exactly the stored book.

| book | stored runs | model still there | reproduced exactly | changed by rounding | names |
|---|---|---|---|---|---|
| m4_perps | 59 | 8 (16 to 23 Dec) | 7 | **0 of 8** | none |
| m4_hl_small | 52 | 5 (19 to 23 Dec) | 5 | **0 of 5** | none |
| m4_hl_5x5 | 23 | 2 (22 and 23 Dec) | 2 | **0 of 2** | none |
| funding_carry | 59 | needs none | 42 | **0 of 59** | none |
| perps_neutral | 60 | see its parts | see its parts | 0 where both parts can be checked | none |
| m4_ls | 71 | | | no pick to check | none |

- The other 51, 47 and 21 M4 runs **cannot be checked**: their models are overwritten and in no backup.
- 17 funding_carry runs and m4_perps' of 16 Dec are not reproduced exactly. On 12 of the 17 and on 16 Dec the journal
  has fewer listed coins than the panel now: the perp archive was incomplete that morning. The other five differ by one
  or two names, cause not looked for. A tie check that does not need
  the coin set rules the residue out for 16 of the 17: no pick shared its rounded fund7 with a coin left out. The
  one left open is **2026-11-16, SAGAUSDT**.
- m4_ls has journaled no pick in 71 runs and is flat since 2026-10-10: it decides on yesterday only, whose perp archive is not
  there at 04:45 UTC, and unlike the other books it does not step back a day. Not part of this task, not changed.

## 3. The panel's history, model fixed

The newest model of each book on all days from 2022 (in sample for most of them, so this counts choices and says
nothing on returns). "One day": both choose from the same holdings, the pure effect. "Own path": each keeps its own
holdings; one other name stays until it leaves the buffer.

| book | one day, days changed | share of names | 2026 | own path, days that differ | share of names |
|---|---|---|---|---|---|
| m4_perps (Kraken's coins) | 17 of 1,813 | 0.05 % | 0 of 352 | 825 | 2.7 % |
| m4_hl_small | 6 of 1,813 | 0.02 % | 0 of 352 | 301 | 1.0 % |
| m4_hl_5x5 | 4 of 1,813 | 0.02 % | 0 of 352 | 90 | 0.5 % |
| funding_carry, study form since 2020-08 | 362 of 2,331 | 2.8 % | 15 of 352, 0.4 % | | |
| funding_carry, on the coins Kraken lists today | 214 of 1,813 | 1.8 % | 20 of 352, 0.8 % | | |
| perps_neutral (0.30 M4, 0.38 carry, tranches held 3 days) | 296 of 1,813 | 0.7 % of weight | 24 of 352, 0.3 % | | |

funding_carry's Sharpe from 2024 at 10 bps is 0.743 as stored, 0.749 rounded, 0.742 and 0.751 on two other builds
(correlation with the stored series 0.998 or more). On 382 days a true tie sits on the cut, and rounding alone does not say which
of the tied coins to take.

**Retrain** (reg7n fitted in memory on today's panel, thrown away; best and worst 10 of 100 on the last 30 days):

| fitted on | days with another choice | names of 20 that differ |
|---|---|---|
| the same panel again (control) | 0 of 30 | 0 |
| the same data summed again | 27 and 28 of 30 | 1.9 and 2.1 |
| rounded | 28 of 30 | 2.0 |

This is the mechanism behind `xs_daily_leak_fix.md`'s rebuilt panel, where 7e-18 moved m4_perps from 0.64 to 0.46
late and from 0.48 to 1.29 on time.

## 4. picks_ls_v2, 2026-12-23

12 of 12 rebalances counted now, still none decided by the residue. On 23 December the only zero sum was again
ANTUSDT, which has no spot pair since 2024 and is never scored. This is the short filter only: fund7 was also a feature
of its models until the fix, and those models are not kept.

## 5. Recommendation

**Worth fixing, for reproducibility, not for return, and not urgent.** Two lines of work, each needing Jakob's yes:

1. Round fund1, fund7 and fund_hold to 12 decimals right after their sums in `xs_daily.perp_daily`.
2. Give true ties a fixed order in `funding_carry.candidates` and `xs_daily.book` (more liquid first, then the name).

- **Running books:** a fixed model picks the same in 2026, so no forced retrain is needed. At the next regular
  retrain about 2 of 20 names differ from what the unrounded build would have given, as after any rebuild.
- **Bands and records:** they stay valid as recorded. Recomputing them would give M4 one more draw of the refit, with
  shifts as in the table of `xs_daily_leak_fix.md`; funding_carry's would hardly move. If they are recomputed, then
  once, after a pre-registration.
- **When:** the retrains follow from the stored models: m4_hl_small 2026-12-26 06:00 UTC, m4_hl_5x5 2026-12-29 06:15,
  m4_ls and m4_perps 2026-12-30 (04:45, 05:15). Cleanest is **2026-12-25 after 06:30 UTC and before 04:45 UTC on the
  26th**: every M4 book then moves over at its own retrain. If that is too soon, the same gap a week later (2027-01-01).
- Worth adding: keep each retrained model under its date (about 1 MB a week and book), so that a question like this
  can be answered for every rebalance.

## Not measured

- The 51, 47 and 21 M4 rebalances without a model, and the exact residue of each morning's build: only the build of
  2026-12-23 06:16 is stored, the others were overwritten. The rebuilds stand in for them.
- The coins listed in the past: the history uses today's Kraken list and, for the two Hyperliquid books, the perps their
  journals never dropped.
- Bands with rounded sums: that needs the walk-forward refits and is no part of a measurement.
