# Yesterday's perp daily bars from the public REST API: a collector and its parity with the archive (pre-registration)

Pre-registered 2026-12-23, before the collector's code and its first run. Data only, care and not a study: no book,
rule, signal or parameter changes, no performance number is made, no book reads the new bars. What was looked at
before writing: how many symbols have a file of 2026-12-19 to 12-22 in `hist/binance_um/klines_1d` (906 each day, all
quoted in USDT), how many of 2026-12-21's bars have no trade (142, contracts that no longer trade), the columns of
those files, the modification times of BTCUSDT's, the decision day in the newest signal or order file of the M4 books,
and two requests to the API to see that it answers (its time and BTCUSDT's bars of 12-22 and 12-23). No other bar was
compared, no return, fill or book value was used.

## Why

The perps books decide at 04:45 to 06:15 UTC on the newest day with perp bars. Binance publishes the daily archive of
day d at about 09:15 UTC of d+1 and the backfill runs at 03:30, so d arrives with the backfill of d+2 and the signals
are 2 days old where the rule asks for 1. The REST API has the bar right after midnight. The M4 picks move with small
input changes (`results/xs_daily_leak_fix.md`), so before anything is switched the two sources have to be shown equal.

## Collector (`lab.collect.um_daily_rest`, job `um-daily-rest`)

- **Endpoint:** the public futures API without a key, the host `lab.paper.m4_ls` uses. `GET /fapi/v1/time`,
  `GET /fapi/v1/exchangeInfo` (every perpetual with status TRADING, of every contract type and quote coin),
  then `GET /fapi/v1/klines?interval=1d&limit=4` per symbol: the open bar and the last 3 closed ones.
- **Fields:** those of `hist/binance_um/klines_1d`: open_time_us, close_time_us, open, high, low, close, volume,
  quote_volume, taker_buy_volume, taker_buy_quote_volume, trades. Plus symbol and `lab.collect.pit`'s columns.
- **Closed only:** a bar is stored only when its close time is at least 10 minutes before the request, on the earlier
  of the server's and the local clock. An open bar is never stored.
- **Point in time:** `free/um_daily_rest/`, never `hist/`. known_us is the time of the request; the first value seen
  for a symbol and day stays. A bar read by 04:00 UTC of the next day is on time, a later one is marked backfilled.
- **Budget:** 00:15 UTC every perp, 02:15 UTC only those that still lack a bar. One request every 0.25 s at weight 1:
  about 240 of the 2,400 weight a minute an IP has, about 4 minutes a run. A 429 waits Retry-After (at least 30 s), the
  third one in a run or a wait over 10 minutes stops it, a 418 stops it at once. A run ends after 40 minutes at the
  latest, so before 04:00.
- **Health row `um-daily-rest`:** red when under 98 % of the perps trading now and listed before today have
  yesterday's bar.

## Parity rule (`reports/um_daily_rest`)

A symbol day is compared once the archive has the day (the last 35 days). It is **equal** when open, high, low, close,
quote volume and taker buy volume each differ by at most 1e-9 of the larger of the two values. A symbol day the archive
has with at least one trade while the collector has no bar counts as a difference. Bars the archive has without any
trade (contracts that no longer trade) and perps the archive does not hold are counted next to it, not in the share.

- The verdict counts bars read on time only; bars read late are shown apart.
- **Equal:** at least 99.9 % of the symbol days, over at least 7 days. Below that: **not equal**. Under 7 days: **not
  yet**. Every difference is listed with both values in any case.
- Symbols are compared under their own ticker. A renamed perp is two symbols; nothing is joined by name.

The report also shows, per run of m4_perps, funding_carry, perps_neutral, m4_hl_small and m4_hl_5x5, the decision day
the book stored and the newest day it could have used: the newest one with bars for 98 % of the perps, read before that
run. m4_ls stores no decision day.

The thresholds (1e-9, 99.9 %, 98 %, 7 days) are the task's, not chosen from data. A switch of the books is not part of
this; it would need its own pre-registration after 7 days of parity.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
