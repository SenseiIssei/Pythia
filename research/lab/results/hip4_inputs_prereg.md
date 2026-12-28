# The missing inputs of the HIP-4 record: a one-day implied volatility and HYPE's minutes. Pre-registration

Registered 2026-12-28, committed before the code and before its first run on the server. Data only: no signal, order,
account, key or wallet, and nothing a bot, a book or the engine reads changes. **No fair value, no hit rate, no
calibration and no return is computed.** Context: `results/hip4_collector_prereg.md` ("What a fair value needs"),
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Code:
`lab.collect.deribit_vol`, `lab.collect.hl_candles`, the report of `lab.collect.hip4`.

Looked at before writing, three single requests without a key: Deribit's option summary for BTC and for USDC, and three
days of HYPE's minutes. Checked in them: which expiries are listed, how many options have a bid and an ask, whether a
volatility can be worked out from a price. No contract of the HIP-4 record was opened.

## Why

A later study of Hyperliquid's daily binaries needs a volatility for the time to the settlement. The stored surface
(`free/deribit/surface.parquet`) starts at about 7 days, and of HYPE there are no minutes. Deribit gives no history of
its option quotes and Hyperliquid keeps minutes for about 3.5 days, so a day without a record is lost for good.

## 1. Short expiries: `<data>/free/deribit/short.parquet`

Job `free-deribit`, hourly at :05, as before. Source: `public/get_book_summary_by_currency` (every option's mark
volatility, forward, best bid and ask). **For BTC and ETH it is the answer the job already asks for, no request more.**

**SOL: listed, and added to this table only.** Deribit has no SOL book of its own, its SOL options are settled in USDC and
come with `currency=USDC` (names `SOL_USDC-...`): expiries of 2026-12-29, 12-30 and 2027-01-01 are listed, 23 of 30 and
25 of 26 options of the two dailies with a bid and an ask. That is one request more an hour. The same answer holds
**HYPE** options with daily expiries (28 of 40 and 31 of 38 quoted). They are not part of this registration and are not
stored; adding them would cost no request and needs a word from the owner.

One row per currency, listed expiry more than 0 and up to 72 hours ahead, and hour. Point in time with `lab.collect.pit`
(ts_us, collected_us, known_us, backfilled = false), key (slot_us, currency, expiry_us): the first run of an hour stays,
a second one in the same hour adds nothing it had. ts_us is the run's time, the same as in `surface.parquet`.
- `slot_us` the hour; `quote_us` the venue's own time of the newest line used (known_us is never before it);
- `expiry_us` (08:00 UTC), `hours_left`; `hip4_us` (06:00 UTC of the expiry's day), `hip4_hours_left`, below 0 once
  it is past. Hours count from quote_us (from ts_us when the venue gives none);
- `forward`: the venue's underlying price of this expiry, the median over its options;
- `atm_iv`: the mark volatility at the forward, straight between the listed strikes below and above it; these two with
  their volatilities as `strike_lo`, `iv_lo`, `strike_hi`, `iv_hi` (a binary's value depends on the slope there). With
  strikes on one side only, the nearest one's;
- `call25_iv`, `call25_strike`, `put25_iv`, `put25_strike`: the option whose Black-76 delta is nearest to 0.25, only when
  it is within 0.10 of it, else empty (close to the expiry the strikes are too far apart); `rr25` = call minus put;
- `n_options` listed, `n_quoted` with both a bid and an ask;
- `bid_iv`, `ask_iv`, `quote_strike`, `quote_kind` (C or P): of the option nearest the money that has both, the one out of
  the money when call and put do. The answer gives prices, so both are worked out with Black-76 at rate 0 (BTC and ETH
  quote in coins: price times forward). Done with the mark price instead, this gave the venue's own mark volatility
  within 0.1 points on 21 BTC and 10 SOL options near the money.

Volatilities are fractions a year of 365 days. **`surface.parquet` keeps its columns, its rows and its values**, and is
stored before the new part runs. A failure of the new part never fails the job; it turns the feeds row `deribit` red, and
so does a currency whose short expiries are 4 hours old or miss more than 2 hours in 7 days, the row's existing limits.
An answer without an expiry in reach is a note. About 200 rows a day.

## The gap between 06:00 and 08:00 UTC

A HIP-4 contract settles at 06:00 UTC, Deribit's daily options at 08:00. Both times and the hours left to each are stored.
**How a study would bridge it; nothing of it is computed here:**
1. Work in total variance, w = volatility squared times the time left. For a contract that settles at S (06:00), take the
   first expiry after it, E (08:00 of the same day).
2. When an expiry before S is still listed (06:00 to 08:00 of the day before), w(S) lies on the straight line between the
   two expiries' w.
3. After that only E is there: w(S) = w(E) times the share of the variance that falls before S. The plain share is (S minus
   now) / (E minus now). It is 22 of 24 at the start, but 55 minutes of 2 h 55 at 05:05, so near the settlement the
   plain share decides the result. The better one weighs the hours by their usual variance, from stored minutes of days
   before the contract. The study fixes one of them before it looks.
4. Deribit settles on the average of its index over the last 30 minutes, which takes about 20 minutes of variance off
   E. HIP-4 settles on the perp's mark at one moment. The study says whether it corrects for that.
5. The target is rarely the forward: a binary needs the volatility at the target and the slope there (from strike_lo,
   strike_hi and the 25-delta strikes), and the forward is Deribit's, not Hyperliquid's mark.

## 2. HYPE's minutes: `<data>/free/hl_candles/m1.parquet`

`HYPE` joins the coins of `lab.collect.hl_candles` (job `free-hl-candles`, hourly at :50): same request, file, key and
rules as the 20 coins there (`candleSnapshot` 1m, closed minutes only, first run 3 days back). One request more an hour,
about 0.02 MB a day.

F1 reads BTC, ETH and SOL there, F2 its 17 coins. Both stay as they are, shown by a test that replays both with and
without HYPE rows. HYPE is asked last, after the 20 are stored. **Its coverage, its gaps, its age and a failed request are a
note of their own in `health.json` (`notes`) and never an error**, so the feeds row `hl-candles` and the overview judge the
same 20 coins as before.

## 3. Report

`reports/hip4/latest.md` gets one line per input (BTC, ETH and SOL one-day volatility, HYPE minutes): hours or minutes
stored, how many are missing between the first and the newest, and the newest value's age. An hour counts when it holds an
expiry at most 24 hours ahead. Counts only: no volatility, forward or price.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.

All of this lies in R6's lockbox window (from 2026-07-01): storing it is no look at it. The study needs its own
registration and its own trials, 2027-03-28 at the earliest. Open, and the owner's to clear before any money: whether a
private person in Germany may trade these contracts is unchecked.
