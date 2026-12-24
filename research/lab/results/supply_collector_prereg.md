# Circulating supply per coin and day: a collector. Pre-registration

Registered 2026-12-24, committed before the collector's code and its first run. Data only: no signal, book, order or
account, and nothing a bot, a wallet or the engine reads changes. Context: `results/review_2026-10-27.md` (sections 2
and 3), R5's registry, R6's windows, the readiness ladder. Pattern: `lab.collect.um_daily_rest`. Code:
`lab.collect.supply` (written after this file).

**Third attempt.** It was built twice (lanes 12102 and 12105) and stopped both times by the lane's file guard, not by
its content: the first changed the catalog and added a map file, the second changed the `backup` section of `jobs.yaml`.
Neither is in the repository, so this is a rebuild from their reports. Now the coin map is code inside the module, and
catalog and backup stay as they are.

Looked at before writing: the two lane reports, Binance's list of perps, one 24 hour ticker, and about 15 single
requests on ten symbols for format, dates, units and the hour at which a value changes. No return was computed.

## Why

New coins entering circulation (unlocks, emissions) are supply that somebody may sell. A study of that dilution needs
the circulating supply as it was known on the day; the lab has none. This collects it. The study is registered on its
own, later.

## Source (public, no key)

`GET fapi.binance.com/futures/data/openInterestHist?symbol=&period=1d&limit=`: Binance's open interest statistics. Each
row carries `CMCCirculatingSupply`, CoinMarketCap's figure. What the requests showed:

- A row is stamped 00:00 UTC and equals the 5-minute row of that minute: the value as it stood when the day began. On
  the one coin looked at by the hour the figure changed once a day, between 02:30 and 03:00 UTC, so a row is up to a day
  behind CoinMarketCap.
- **History: the last 30 days only** (2026-11-25 to 2026-12-24 here; lane 12102 saw it start on 11-24 a day before).
- The figure is in the contract's unit: 1000SHIB's is SHIB's supply divided by 1,000, 1MBABYDOGE's by 1,000,000.
- A symbol without open interest statistics answers an empty list (1000XUSDT, or a name that does not exist); one
  without a supply answers 0 (gold). Neither is stored: the coin is missing that day.

Beside it once a run: `fapi/v1/exchangeInfo` (which perps trade) and `fapi/v1/ticker/24hr` (which are liquid).

## Coins

Every USDT perpetual on a coin (contract type PERPETUAL, underlying COIN) trading on 2026-12-24: 515, written into the
module, with the unit of the 1000 and 1000000 contracts. Perps on stocks, metals, currencies and indices have no
supply. Trading coin perps the map lacks, and mapped ones that no longer trade, are named in the health notes; the map
is changed by hand.

## Fields

Point in time with `lab.collect.pit` under `<data>/free/supply/`; the first value of a key stays, nothing is
overwritten:

- `supply.parquet`, one row per coin and day: ts_us (the day), symbol, coin, unit, raw (the source's text, unchanged),
  supply (raw as a number, still in the contract's unit), collected_us, known_us, backfilled. The run's own day is live,
  known when collected. An earlier day (the first run's 30, or one a missed run left out) is backfilled, known a day
  after its stamp.
- `jumps.parquet`, see below. `health.json`.

A mapped coin without a stored row asks for 30 days, the others for the last 4, which also fills a missed run. A day
read again with another raw value than the stored one is counted in the notes, never replaced: whether the source
rewrites its history decides how far the backfilled days can be trusted.

## Pace

One request every second, about 515 a run, about 9 minutes (lane 12105's measure); the endpoint's limit is 1,000 in 5
minutes per IP. A 429 waits Retry-After, at least 30 s; the third one, a wait over 10 minutes, a 403 or a 418 ends the
run, and so do 25 minutes. What was read is stored, the next run asks for the rest. A second run on the same day asks
only for the coins still without that day's row.

## Jump rule

A coin's stored value against its previous stored one: a change of more than 20 % up or down is a row in
`jumps.parquet` with both days and both raw values. Its kind is one of two:

- **`jump, not judged`**: a real unlock, a correction at CoinMarketCap or an error. Lane 12105 noted that real large
  unlocks fall under the same flag (MON on 2026-11-26 more than doubled, probably one). So a flag is neither an error to
  drop nor a dilution to count: the later study has to separate them, by a rule fixed before it looks at returns.
- **`power of ten, not judged`**: the ratio is within 2 % of 10, 100, 1,000 and so on or their inverse, as when a
  contract's unit changes (1000PEPE and the like).

No row of `supply.parquet` is changed or left out because of a flag.

## Health rule (feed `supply`)

Red when under 80 % of the mapped coins have the day's row, or under 60 of the 100 most liquid perps; when a day of the
last 7 stayed under 80 %; when the lists were not read; when the newest good day or the last run is over 27 hours old.

"The 100 most liquid perps" are the trading USDT perps on coins with the most volume in the 24 hour ticker, mapped or
not. Perps on stocks and metals are left out: they are about half of the 100 largest today and can have no supply.

## Terms

The endpoint is public and documented. Binance's terms for market data could not be read from the server; an open point
for the owner. Until it is settled **no raw value is published**: none in this repository, in a fixture, a report or a
log. The tests run on made-up numbers.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
