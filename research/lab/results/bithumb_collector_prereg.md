# Bithumb won markets, daily candles and listing days: a collector. Pre-registration

Registered 2026-12-24, committed before the collector's code and its first run. Data only: no signal, book, order or
account, and nothing a bot, a wallet or the engine reads changes. Context: `results/review_2026-10-27.md` (sections 2
and 3), R5's registry, R6's windows, the readiness ladder. Looked at before writing: Bithumb's documentation and terms,
two market lists, one warning list and about 25 single candle requests for their format, dates and row counts. No
return and no count of events was computed. Pattern: `lab.collect.flow` (upbit_all), `results/upbit_quotes_prereg.md`.
Code: `lab.collect.bithumb` (written after this file). Report: `reports/bithumb/latest.md`.

## Why

`results/upbit_listing_fade.md` rests on one exchange and 95 events. Bithumb is Korea's second large won exchange with
listing days of its own. This collects its public daily candles, so that a later study, registered on its own, can
replicate the unchanged rule on events that are not Upbit's.

## Source (public, no key)

| what | call | when |
|---|---|---|
| the market list | `GET api.bithumb.com/v1/market/all?isDetails=true`, the `KRW-` markets (491 on 2026-12-24) | once a run |
| the warning flags | `GET /v1/market/virtual_asset_warning`: market, type, step, end | once a run |
| daily candles | `GET /v1/candles/days?market=&count=&to=`, at most 200, newest first | per market |

What the single requests showed:
- **Day boundary: a Korean day**, 00:00 to 24:00 KST, 15:00 UTC of the day before to 15:00 UTC, in 2013 as today (the
  example in the documentation shows 09:00 KST and is wrong). Upbit's day runs 00:00 to 24:00 UTC.
- `to` is KST and excludes a candle that starts at that time. Before the first candle the answer is an empty list.
- **How far back:** KRW-BTC starts 2013-12-27, other old markets at different days in 2017.
- **A short page is not the end:** days can be missing (KRW-BTC, May 2014). Only an empty page ends a history.
- **Delisted markets are not served:** KRW-LUNA answers HTTP 200 with an error object, as an unknown name does. The
  history before the first run is today's survivors, as Upbit's.

## Terms (read 2026-12-24)

- API terms, in force since 2020-03-27: the service lets a user connect their own program to query data and place
  orders (art. 2), prices named among the data (art. 5). They go before the general terms (art. 4). Automated reads are
  what the API is for.
- **Art. 6 (1) no. 4 forbids handing the data obtained, prices included, to others.** So no Bithumb candle enters this
  public repository, in results, fixtures or logs; the tests run on made-up candles. The files stay on the server.
- General terms, in force since 2026-11-26: no similar service for others and no commercial activity with the service
  (art. 11); access can be limited for unapproved automation that overloads or disturbs the system, and for copying or
  spreading service information without consent. Read here as: the published API within its limits, for one's own
  research, is allowed. That is a reading, not legal advice, and a new version of the terms can change it.

## Pace

Published: 150 requests a second per IP and category, a minute's block above. Sent: at most 4 a second, one at a time,
with a generic User-Agent. A 429 waits Retry-After, at least 60 s; the third one, a wait over 10 minutes, a 403 or a
418 ends the run, and so do 40 minutes. What was read is stored, the next run goes on. A daily run is about 500
requests, 2 to 4 minutes; the first about 3,000 to 4,000, 15 to 30 minutes.

## Storage

Point in time with `lab.collect.pit` under `<data>/free/bithumb/`, the first value of a key stays:
- `candles_1d.parquet`: market, ts_us (**the UTC start of the Korean day, 15:00 UTC of the day before**), day_kst (the
  Korean date), open, high, low, close, value_krw, collected_us, known_us, backfilled. Only closed days. A row read
  within a day of its close is live, known when collected; an older one is backfilled, known an hour after its close.
- `markets.parquet`: one list a UTC day: market, Bithumb's English name, warning, caution (TYPE:STEP, comma-separated).
- `health.json`.

A market's first history is stored only when it was read to its end, so a cut run never leaves a hole behind it. Later
runs read from three days before the newest stored day, which fills a day that was missing. A market that disappears
keeps its history. A list with under 200 won markets, or under 80 % of the last stored one's, is refused.

**Reused ticker.** A market that was missing from a stored list and comes back under another English name is another
coin: its first day after the gap is a listing of its own. The same name coming back is no new listing. A name that
changes while listed is shown, not judged. What happened before the first list cannot be seen.

## Health rule (feed `bithumb`)

Red when under 95 % of the won markets listed today have yesterday's candle (the last closed Korean day); when a day of
the last 7 has under 95 % of today's markets that had started by then; when the list was not read or a part failed; when
the newest good day or the last run is too old.

## Report

Counts and dates only, **no price, price change or return after a listing day, in no report and no log**:
- markets, first days by year, markets that vanished, came back as another coin or changed their name;
- the markets whose history starts on the API's oldest day, which are not listings, and the days on which five or more
  markets start together;
- listings with a Binance USDT perp at least 30 days old on that day (first bar at least 30 days before, still with bars
  on the day; the listing fade's own ticker map, its pegged and renamed coins left out);
- **independent events**: those more than 30 days away from the same coin's first Upbit won day in
  `<data>/flow/upbit_krw_1d.parquet`, or without one.

Days are Korean dates. Only the dates of Binance's and Upbit's files are read. The rule's checks that need prices (a
dead or reused perp, a ticker clash) are the study's, so the counts are upper bounds. Upbit removes delisted markets
from its list: a coin it dropped before 2026-10-21 looks independent and may not be.

## When the replication can be registered

From the first day on which the first history is complete (every listed market read) and the feed is green, and only
**with at least 40 independent events** from 2021-01-01 to 2026-06-23, the fade's own window. Later listings lie in R6's
lockbox and are counted beside. Under 40 the study is not worth running and is not registered. The study has to settle
the entry: Bithumb's day ends 9 hours before the UTC close at which the fade trades.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
