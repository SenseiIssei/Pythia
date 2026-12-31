# Day trading tools

Chartaurus's tools for trading by hand: a live chart, a scanner, a position calculator, a practice
mode on past days and, step by step, the rest of what day traders usually pay for. They are free, need no account and no key, and run on the person's own
device. Scanner, calculator and practice mode place no order. On the chart, Buy, Sell and a finished plan open the
order window beside it, for markets that Chartaurus trades. It starts with the account chosen at the top of the
app, and nothing is sent without its preview and a confirmation (rules: SAFETY.md, section 3h).
What the person holds and has ordered shows as lines, and a stop or target can be dragged (see
[Own orders on the chart](#own-orders-on-the-chart)).

They do not promise a profit. Our own tests found no day trading rule that earned its costs (see
[What our tests found](#what-our-tests-found)), and the app says so next to the tools.

## Compared with paid tools

Prices and limits as shown on the official pages on 2026-12-23. Several pages showed holiday discounts
that day, so the normal price can be higher. "Per month, yearly" means the monthly price when paying for
a year. Product names belong to their owners; Chartaurus is not connected to any of them.

| What people pay for | Examples and price | Chartaurus today | Free for everyone possible? |
|---|---|---|---|
| Live candle chart, indicators, drawings | [TradingView](https://www.tradingview.com/pricing/): EUR 12.95 to 199.95 per month, yearly; 2 to 50 indicators per chart by plan | **Yes**, page Chart: 1 minute to 1 day, volume, VWAP, EMA 9 and 21, SMA 50, RSI, MACD, ATR, seven drawing tools, shortcuts | Yes for coins, and for perps on shares, indices, metals and currencies |
| A list of one's own markets with live prices | [TradingView](https://www.tradingview.com/pricing/): one list of 30 free, more from EUR 12.95 (2026-12-24) | **Yes**, above the chart: up to 20 markets, coins and perps mixed, with the change over 24 hours | Yes |
| Levels of the day: yesterday, this week, last week | An indicator at most tools; [TradingView](https://www.tradingview.com/pricing/): 2 at once free, 5 from EUR 12.95 (2026-12-24) | **Yes**, switch Day levels on the trading page | Yes |
| Several charts at once | [TradingView](https://www.tradingview.com/pricing/): 1 free, 2 from EUR 12.95, 4 from EUR 29.95 (2026-12-24) | **Yes**, one, two or four in the advanced view, each with its own candle length and market | Yes |
| Position size with costs | Usually part of a journal or a chart add-on | **Yes**, page Position size and on the chart | Yes, it is arithmetic |
| Replay of past days | [TradingView](https://www.tradingview.com/pricing/) minute replay from the second plan (180 days) up; [FX Replay](https://www.fxreplay.com/pricing): $15 to $35 per month | **Yes**, page Practice trading: any past day candle by candle, with practice money and costs | Yes, as far back as the exchange gives candles away: years for coins, the last 5000 candles of each length for perps |
| Scanner for movers and breakouts | [Trade Ideas](https://www.trade-ideas.com/pricing/): $127 or $254 per month, free tier 15 minutes late; [TrendSpider](https://trendspider.com/pricing/): $43 to $66 per month, yearly, on sale | **Yes**, page Scanner: breakouts, unusual volume, big moves and the opening range in the 60 busiest coins, 30 coin perps, or 30 perps on shares and the rest | Yes for coins and perps. The whole US share market live: no, that data costs money |
| Trading journal | [TradeZella](https://www.tradezella.com/pricing): $35 or $59 per month; [TraderSync](https://tradersync.com/pricing/): $29.95 to $79.95; [Tradervue](https://www.tradervue.com/site/pricing): $29.95 or $49.95; [Edgewonk](https://edgewonk.com/pricing): $197 per year | **Yes**, page Trading journal: practice trades by themselves, others from a CSV file; results after costs by time of day, weekday, setup, mistake, market. No direct link to a broker yet. The existing Journal page is the engine's own log | Yes, stored on the person's device |
| Alerts on price and indicators | [TradingView](https://www.tradingview.com/pricing/): 3 to 1000 price alerts by plan | **Yes**, page Price alerts, set on the chart or in the Scanner: price levels, RSI, VWAP and three averages, scanner hits; up to 30, in the window, as a device notification and to Telegram, Discord or Slack | Yes while Chartaurus is open on a device; with every device off, a server of one's own watches coins after each closed candle |
| Economic calendar | Free at many sites, with forecasts that are licensed | **Yes**, page Economic calendar and marks on the chart: US inflation, jobs, growth, producer prices, Fed and ECB. No forecasts, no results | The dates: yes. Forecasts: no, they are sold |
| Company reports beside the chart | Part of several plans; the reports themselves are free at the SEC | **Yes**, on the trading page for perps on 92 US-listed shares: annual, quarterly and current reports with a link to each, and marks on the chart | Yes, in the desktop app and with a server of one's own. A plain browser gets the link to the SEC's page |
| Test of an idea on history | Part of several plans above | **Yes**, page Backtest: a strategy on real past candles of one market, after costs, next to holding and random entries, with the newest part kept back | Yes, as far back as the exchange gives candles away |
| Simple bots: grid, buy in steps | [3Commas](https://3commas.io/pricing): $15 to $105 per month | **Yes**, page Practice bots, with practice money only: both on real prices, next to holding, with a try on past prices first. No bot that buys more after every fall (often sold as a DCA bot) | Yes for coins and perps |
| Live order book, volume by price | [Exocharts](https://exocharts.com): web EUR 28, desktop EUR 49 per month; [ATAS](https://atas.net/pricing/): EUR 599.40 for a year on sale | **Yes**, in the advanced view of the trading page: the live book in three step sizes with what an order costs right now, and the volume by price of the candles in view | Yes for coins and perps. US shares: no, their books cost money |
| Putting the files of all exchanges together for the tax | [Blockpit](https://blockpit.io/pricing): EUR 49 to 549 per tax year for the report | **Partly**, page Tax files: reads the exports of Binance, Kraken, Coinbase, Bitpanda, CoinTracking and plain lists of trades, says what is missing, saves one file for a tax tool. No gains, no tax, no report | Yes for the check. The report: no, rules differ by country and change |
| News for the market on the chart | [Benzinga Pro](https://www.benzinga.com/pro/pricing/): $37 to $197 per month (2026-12-23) | **Partly**, on the trading page: headlines with a link from the open lists of the GDELT Project, picked by words. Late by 5 to 20 minutes or more, English only | Yes. Live agency news: no, it is sold |
| All accounts in one view | EUR 90 to 360 per year, see [FEATURE-RANKING.md](FEATURE-RANKING.md) | **Yes for coins**, page Portfolio: every coin over all accounts, value day by day, result after costs from the exchanges' files. Shares at a linked broker count in the holdings, not in the result; no perps, no margin | Yes, with own read-only keys or files |
| Order book map, footprint | [Bookmap](https://bookmap.com/pricing/): free for coins, $39 to $199 per month otherwise, data extra | Missing, not planned for now | Coins only, and it needs a lot of memory and data |
| Live US shares from the exchanges | Extra fee at nearly every tool | Missing | Not for free. With a person's own Alpaca key: live prices of one exchange (IEX) only |
| Ideas from other people, social feed | Part of several tools | Missing, not planned | Not a goal |

Platforms, bots, portfolio, tax, calendars and news are compared in [FEATURE-RANKING.md](FEATURE-RANKING.md),
together with a ranking of what to build next.

## Plan

Order by use per trade, and by what the next part needs from the one before.

1. **Chart.** Everything else is shown on it. Done.
2. **Position calculator.** Needed for every single trade, says honestly what costs do, and is the order
   ticket for practice mode. Done. It moved ahead of the scanner for that reason.
3. **Practice mode.** Replay a past day candle by candle and trade it with practice money and real costs.
   Done.
4. **Scanner.** Breakouts, unusual volume, opening range. After practice, because a scanner makes people
   trade more, and more trades mean more costs. Done, with chart patterns as a
   list of their own.
5. **Trading journal.** Practice trades go in by themselves, other trades by file; evaluation by time of
   day, setup and mistake. Done.
6. **Alerts** from the chart and the scanner, over the channels in [ALERTS.md](ALERTS.md).
   Done.
7. **Economic calendar.** Official release times, marked on the chart. Done.
8. **Order book and volume by price.** Beside and on the chart. Done.
9. **Backtest on real prices.** Any of the app's one-market strategies on past candles. Done.
10. **Company reports.** What the company behind a share market filed with the SEC, below and on the chart. Done.
11. **Practice bots.** A grid and purchases in steps, with practice money, tested after costs first. Done.
12. **Tax files.** The exports of all exchanges in one list, a check for gaps, one file for a tax tool. Done.
13. **News.** Headlines for the market on the chart, with a link. Done.
14. **Portfolio.** All accounts together, value over time, result after costs. Done.
15. **Quarterly results.** An estimate of the next date for companies behind share markets, or the announced day typed in. Done.

From the [second list](FEATURE-RANKING.md#second-list):

16. **My markets.** One's own list with live prices above the chart. Done.
17. **Levels of the day.** Yesterday, this week and last week as lines on the chart. Done.
18. **Several charts.** Two or four at once. Done.

Chart patterns come from the engine's own search (below).

## For somebody new

Gone through as a new person on 2026-12-24. The simple view of the trading page starts with four steps that need no money: read the chart, practise on a
past day, work out how much to buy, look back in the journal. They go away for good when closed. "What the words mean" at the end of the Chart and
Practice pages explains candle, perp, short, stop, costs and every line in plain sentences, because the hints on the switches cannot be reached on a phone.
Empty pages say what to do first and have the button for it, and the position calculator explains its fields and fills in an example. Nobody
outside has tried this yet.

## Where the prices come from

The app window asks the exchange directly, without a key and without a server of ours in between. Only
sources whose terms allow this for every person are built in. This is our reading of the terms, not
legal advice; links were read on 2026-12-23.

| Source | Used for | Terms |
|---|---|---|
| Binance public market data (`data-api.binance.vision`, `data-stream.binance.vision`) | Coins, spot | [Dataset terms v1.1, 2026-12-21](https://data.binance.vision/Binance_Vision-Terms_of_Use.pdf): personal use including own trading is allowed with attribution; no redistribution and no commercial product. They name the data site "and associated endpoints"; that this covers the market data address is our reading |
| Hyperliquid public API (`api.hyperliquid.xyz`) | Perps on coins, shares, indices, metals, currencies | [API docs](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api): open without a key, 1200 weight per minute and address. No separate data licence was found. The [website terms](https://app.hyperliquid.xyz/terms) exclude people in some places, among them the US, from trading there |
| [Tiingo](https://www.tiingo.com), with the person's own free token | Currencies, gold and silver, US shares for whoever has no Alpaca key | Read on 2026-12-31: programs may let people put in their own token, Tiingo has to be named, the data are for that person only. Free: 50 reads an hour, 1000 a day |
| [Alpha Vantage](https://www.alphavantage.co), with the person's own free key | Shares of other countries, daily candles | Read on 2026-12-31: free keys are for personal use. Free: 25 reads a day, the last 100 days |
| European Central Bank, reference rates (`data-api.ecb.europa.eu`) | Euro and other currencies on the Portfolio page, one rate a day | [Copyright notice](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html): free use, the ECB must be named as the source and shown accurately. The page names it |

Because of the Binance terms this part of Chartaurus must stay free and non-commercial, and it must not pass
the prices on to others.

Left out, because their terms do not allow an app for other people without a contract or a consent:
[Coinbase](https://www.coinbase.com/legal/market_data), Kraken (EEA terms, sections 11.1 and 11.5) and
OKX (API agreement, section 9.4). Bybit's terms have not been read yet.

**Tiingo and Alpha Vantage** ([`src/trading/world.ts`](../src/trading/world.ts), [`crates/pythia-core/src/world.rs`](../crates/pythia-core/src/world.rs)):
the core asks them and keeps the key, in the key store of the desktop app or in `TIINGO_TOKEN` and `ALPHAVANTAGE_KEY` of a server of one's own. The window never sees a key.
Neither pushes prices for free, so the newest candles are read again every 3 to 30 minutes, only while a chart shows them, and more seldom after a refusal. The chart says
"Every 3 min" or "Daily" where it says "Live" elsewhere, and offers no price alerts and no order book there. Days of Alpha Vantage are kept in memory for six hours, 24 markets at most.

**The money of a market** ([`src/trading/quote.ts`](../src/trading/quote.ts)): coins are listed in dollars, euros, Bitcoin and 20 other moneys, and every price is shown in its own. Plans, position
size, orders, practice, bots and tests count in dollars, so they offer dollar markets only.

**Perps of smaller groups**: Hyperliquid lets others run markets of their own. Besides the large group "xyz" the list holds "io" and "para", with their name in brackets. The others had next to no trading on 2026-12-31.

A perp on a share is a contract that follows the share price. It trades day and night, can differ from
the stock exchange price, and does not make anyone a shareholder. The app says this where such a market
is chosen.

## What our tests found

- **Coins** ([daytrade_dt1](../research/lab/results/daytrade_dt1.md)): 164 rules on 379 perps, judged on
  January 2025 to June 2026. None passed. The median rule made about zero before costs and lost 10.7
  basis points (0.107 %) per trade after them. A round trip costs about 12 basis points.
- **US shares** ([daytrade_eq2](../research/lab/results/daytrade_eq2.md)): 41 large companies, 2024 to
  mid 2026. None passed, and none beat holding the S&P 500 fund.
- **Chart patterns** (`research/lab/results/chart_patterns.md`): 31 kinds in 245 cells. Their targets were
  reached about as often as from random entries, on 1 hour coin candles 42.1 % against 41.8 %. None passed
  the money tests.
- **Candle patterns** ([candles](../research/lab/results/candles.md)): 74 patterns. None held on data it
  had not seen.

## How the numbers are worked out

- **VWAP** starts again at 00:00 UTC, also for perps on shares, because they trade around the clock.
- **Day levels** (yesterday's high, low and close, this week's open, last week's high and low) come from the exchange's daily candles, one small
  request when switched on and after each midnight ([`src/trading/levels.ts`](../src/trading/levels.ts)). Days end at 00:00 UTC and weeks begin on
  Monday, so for perps on shares they differ from the stock exchange's own day. We have not tested whether prices turn at them.
- **RSI and ATR** use Wilder's smoothing over 14 candles, **MACD** is 12, 26, 9, **Bollinger Bands** are the average of 20 candles and two
  standard deviations of the same candles, the **stochastic** is 14, 3, 3. All of these, and two averages of any length up to 400 candles
  (EMA or SMA), can be set by the person ([`src/trading/lengths.ts`](../src/trading/lengths.ts)). Alerts and the scanner keep the usual lengths.
- **Funding** is Hyperliquid's hourly rate times 24, with the average of the last seven days beside it. **Open interest** is what the
  exchange counts in coins, times its mark price ([`src/trading/funding.ts`](../src/trading/funding.ts)). A coin of Binance shows the numbers
  of the same coin's perp on Hyperliquid; a coin without one says so.
- **Position size** = what the account may lose, divided by the loss per unit at the stop, costs of both
  sides included. The stop is always charged as an order at once, also when the entry was a waiting one.
- **Fees** come from `config/costs.json`, the file the engine uses; Hyperliquid's are those of the lab's
  day trading study. On Hyperliquid's markets for shares, indices and metals the
  [fee differs per market](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees), so the
  calculator asks people to look it up. All of them can be typed over.

## Own orders on the chart

On the chart of a coin that Chartaurus trades, the chosen account's holding, waiting orders, stop and target are lines
([`src/trading/ownLines.ts`](../src/trading/ownLines.ts)). A stop or target can be dragged. Letting go changes nothing: a window shows the old
and the new price and what it would bring, and only its button hands the new price to the engine, which checks it again. The keys B and X open
the order window to buy or to sell; they never send.

The chart shows Binance's price, the order goes to the person's own exchange. While something is held or ordered here, and in the order
window, Chartaurus asks that exchange for its price every 10 seconds and shows the difference from 5 basis points (0.05 %) on. An amount in euros
is compared through the euro rate the engine uses.

**Limits for a day** (Orders page, [`day_rules.rs`](../crates/pythia-core/src/engine/day_rules.rs)): an end after a loss or a number of buys. The
engine keeps them, so they hold for real orders and for every window. Practice, demo and real money count apart, from 00:00 to 00:00 UTC. The
loss is what was closed today after fees plus the change of open positions since the day began. Then only buying by hand stops, and waiting buys
are taken back; selling, stops and the autopilots go on. A stricter limit holds at once, a looser one from the next day once something was
traded. The **checklist** before a buy stays on the device and holds back the button only.

## How practice orders fill

The rules lean against the person, because a real market does too
([`src/trading/practice.ts`](../src/trading/practice.ts)):

- An order at once fills at the opening price of the next candle and pays the full costs.
- A waiting order fills only when the price goes through it, not on a touch.
- A stop fills at its price, or at the open when the market jumped past it.
- When one candle holds both stop and target, it counts as the stop.
- A target does not count in the candle that filled a waiting order.

Not modelled: interest for shorts, funding payments of perps, orders that fill in parts, and the effect
of one's own order on the price. The practice account and its last 500 trades are kept on the device; a
run in progress ends when the app is closed or reloaded.

## My markets, and one line for all charts

The list above the chart holds up to 20 markets, kept on the device ([`src/trading/watchlist.ts`](../src/trading/watchlist.ts)). Somebody new sees
five examples. The change is that of the last 24 hours, not since midnight. The strip is drawn once a second at most and nothing is asked while the page or
the window is hidden.

Charts and list share one open line per exchange ([`src/trading/line.ts`](../src/trading/line.ts)), because Hyperliquid
[allows ten](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits) per internet address. A change of market or
candle length keeps the line; it closes two seconds after the last one stopped listening.

**Several charts** ([`src/trading/split.ts`](../src/trading/split.ts)): the ones beside the first follow its market until somebody picks another for
them. Indicators, drawings, alerts, day levels and a planned trade show on every chart of the same market; a line drawn on one is on the others at once.
Chart patterns are searched for the first chart only. The others keep 2,000 candles each instead of 6,000.

**Views with a name** ([`src/trading/views.ts`](../src/trading/views.ts)), in the advanced view: market, candle length, indicators with their settings and
the number of charts are kept under a name and come back with one click. Up to 12, on the device, about 600 characters each plus formulas of one's own. Drawings belong to their
market and are not part of a view; an indicator of one's own that was deleted meanwhile is left out.

## What the scanner looks for

It reads the busiest markets of a group once, then sleeps until the next candle closes and reads only the
new candles ([`src/trading/scanner.ts`](../src/trading/scanner.ts), rules in
[`src/trading/scan.ts`](../src/trading/scan.ts)). It rests while its page is not open, unless an alert
listens. A check uses only the candle and those before it.

- **Breakout**: the first close beyond the high or low of the 50 candles before.
- **Volume**: at least five times the middle volume of the 50 candles before, once per busy spell. It does not
  know that some hours are always busier, so many markets show up together when New York opens.
- **Big move**: at least two and a half times the average range of the 14 candles before.
- **Opening range** (5 and 15 minute candles): the day's first close beyond its first half hour. The day starts
  at 00:00 UTC, for shares and the rest at 9:30 in New York, Monday to Friday; holidays are not known.

**Rules of one's own** ([`src/trading/scanRules.ts`](../src/trading/scanRules.ts)): up to six, each of up to five conditions that must hold at the same
closed candle: a new high or low, above or below VWAP or an average, RSI, volume, a move, the change in 24 hours. A rule lists a market on the
first candle where all hold, not on every one after it. Its hits can also be an alert. The message to the chat then says "Your rule" and never
the name, because the engine takes no free text there.

The limits (5 times, 2.5 times, 50 candles) are chosen so that the list stays readable. They are not tested
for profit. Our own tests of breakout and opening range rules found none that earned its costs.

## How the trading journal works

It keeps up to 3000 practice trades and 3000 own trades on the device, never added together
([`src/trading/journal.ts`](../src/trading/journal.ts)). Amounts in different currencies are not added
either; dollar coins count as dollars.

- **Reading a file** ([`src/trading/journalImport.ts`](../src/trading/journalImport.ts)): any CSV file with
  market, side, time, price and quantity. Chartaurus guesses the columns by their names, shows the outcome, and
  the person can correct it before anything is kept. There is no fixed list of exchanges, and no format has been
  tried with a real export yet; the tests use files written after public field lists.
- **Single buys and sells** become trades from flat to flat, with average prices. A rest below 1 % of the
  position counts as sold, because some exchanges take their fee out of the coin.
- **Left out and said so**: positions still open, sales without a purchase in the file, rows that are something
  else. Fees in a third coin (BNB for example) are not counted, and the page says that too.
- **Not read**: funding payments, dividends, share splits.
- **Luck**: with 30 trades or more the page shows the range in which the true average may lie (95 %, as if the
  trades were independent of each other). Below that it only says that there are too few.

## How price alerts work

The app window watches ([`src/trading/alarmWatch.ts`](../src/trading/alarmWatch.ts)), straight from the
exchange, whatever page is open. Without an alert nothing of it is loaded. With several windows open one
watches; when it closes, another takes over.

- **Price levels**: one open line per exchange pushes the prices of all watched markets, US shares included. A level counts from
  the moment it was set, goes off once and switches itself off.
- **RSI, VWAP, EMA 9 and 21, SMA 50**: read once after each candle closes, never within a candle. It goes off
  when the candle before was on the other side, once or every time.
- **Scanner**: the hits of one group, candle length and kind, gathered into one message in about ten minutes at
  most. At most two at a time. The page and the alert share one reader.
- **Closed or asleep**: at the next start, and after every break in the line, it reads the candles in between and
  tells late, with the time. Up to 16 hours are read in minutes, longer gaps in longer candles, so the time is
  then less exact. Indicators look back 1000 candles, the scanner 12.
- **Sending**: `POST /api/alerts/chart` of the engine or the desktop app's webhook ([ALERTS.md](ALERTS.md)).
  Quiet hours, mute and the category switch count. The page shows what became of each message.
- **With this device off**: who uses Chartaurus with a server of their own can switch on "Also when this device is
  off" while setting an alert. The server then watches it too
  ([`crates/pythia-core/src/engine/alarms.rs`](../crates/pythia-core/src/engine/alarms.rs)), with the closed
  candles it has anyway (5 minutes by default), and asks no exchange for more. So it is slower than the open
  window: it notices a level after the candle closed, not in the same second. In the candle an alert was set in
  only the close counts, because the rest of it may have been before; a level touched for a moment there is told
  when a device opens again. Its prices come from its own source
  (Kraken first, in dollars) and can differ a little from Binance's. It can watch the coins it has candles for,
  RSI and averages up to 1h and VWAP up to 4h on 5-minute candles; no perps, no shares, no scanner. The window
  says when it cannot. Device and server tell each alert once between them, whoever is first. At most 30 on a
  server, kept over restarts. The desktop app has no server: there Chartaurus has to be running.

An alert can come late or not at all (no network, a sleeping computer, a browser that puts the tab to sleep).
It is no replacement for a stop order at the exchange, and the page says so.

## Chart patterns

Off until a person switches them on: "Patterns" above the chart, "Chart patterns" in the Scanner. The search is
the engine's (`chart_patterns::scan`, format 1 of [CHART-PATTERNS.md](CHART-PATTERNS.md)) and runs on the device each time
a candle closes, on the last 500 closed candles, in the scanner on the up to 400 it keeps
([`src/trading/patternScan.ts`](../src/trading/patternScan.ts)):

- **Desktop app**: the engine answers (command `chart_patterns`).
- **Browser**: the same source file as WebAssembly, `src/trading/patterns.wasm`, built from
  `crates/pythia-patterns-wasm`. After a change to `chart_patterns.rs` or `chart_pattern_stats.json` run
  `npm run patterns` (once before: `rustup target add wasm32-unknown-unknown`). Tests compare the file with the lab's
  fixture and numbers.

The chart lists the living patterns and the last five that ended. It draws the three newest living ones, or the one a
person picks; ended ones are faint. The scanner lists what a close confirmed in the last 12 candles, apart from its other
hits, because there are many: 81 to 113 in 60 markets when we counted. There is no alert for them.

A hit rate is only shown together with that of random entries, and says on what it was measured: coins on 1 hour,
4 hour and daily candles. Other candle lengths, and perps on shares and the rest, say "not measured". Binance also lists
markets that follow shares between its coins; the app cannot tell them apart. Wherever patterns are on it says that none
made money after costs in a way that held up.

## Economic calendar

The dates are written down in [`src/trading/events.ts`](../src/trading/events.ts), October 2026 to December 2027, read from the
offices' own pages on 2026-12-23. Nothing is downloaded: the pages are not made for apps to read from a window, and the
BLS turns automatic requests away. So the dates have to be **checked again before each release** and carried on when the
offices publish 2028 (then also move `CHECKED`). The page shows the day of the last check.

| Dates | Source | Terms |
|---|---|---|
| US inflation, jobs, producer prices | [BLS](https://www.bls.gov/schedule/2027/home.htm), 8:30 in New York | [Free to use](https://www.bls.gov/bls/linksite.htm), source named |
| Fed decisions | [Federal Reserve](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm), 14:00 in New York; each date is tentative until the meeting before it | [Public domain](https://www.federalreserve.gov/disclaimer.htm), source named |
| Growth, PCE inflation | [BEA](https://www.bea.gov/news/schedule), 8:30; the page names no time zone, we take New York's | Its page asks for the source; we found no wording on reuse, it is a US office |
| ECB decisions | [ECB](https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html), [14:15 in Frankfurt](https://www.ecb.europa.eu/press/pr/date/2022/html/ecb.pr220627~73acedf868.en.html) | [Free to use](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html) if accurate and the source is named |

The chart marks the candle a release falls into, up to 4 hour candles. The line above it mentions the next one from a day
before, warns in the last hour and for half an hour after. It sleeps until the next of these moments.

**How much prices move** (counted once on 2026-12-23, a description, not a trading test): the distance between Bitcoin's highest
and lowest price in the 30 minutes after a release, 5 minute candles of Binance, January 2023 to December 2026, against the middle
of the five weekdays before at the same New York time. US inflation: 1.24 % against 0.46 %, wider in 45 of 47 cases. Fed: 1.14 %
against 0.46 %, wider in 32 of 32. Buying US shares ahead of Fed days left nothing after costs from 2016 on
([fomc_drift](../research/lab/results/fomc_drift.md)).

## Order book and volume by price

Both are in the advanced view of the trading page and off until switched on.

**Order book** ([`src/trading/book.ts`](../src/trading/book.ts)). Read by this window from the same two sources as the candles, under the
same terms, and only while the panel is on screen and the window is visible.

- **Binance**: one read of 1000 prices a side, 5000 if the wide steps need them, then the changes once a second. When a change is
  missing the book is read again, at most every 10 seconds. The read ends somewhere: prices beyond it are unknown, and a row that
  is only partly known is left out instead of shown too small.
- **Hyperliquid**: 20 prices a side, grouped by the exchange, then packed changes about twice a second (subscription `l2`). The
  older `l2Book` came only every 18 seconds when measured on 2026-12-23, although its page says 0.5.
- **Rows**: a step is the fifth, fourth or third digit of the price. Buyers are rounded down and sellers up, so no price looks better
  than it is.
- **A click on a price** fills in a limit order at that price in the order window. Buying or selling stays as chosen, and nothing is sent: checking and
  confirming come after it as always. In wide steps it is the rounded price of the row.
- **Cost of an order**: walks the orders until the amount is filled and compares the average price with the middle. Fees are not in
  it. Hyperliquid's wide steps carry rounded prices only, so the cost shows in the fine step alone.

Checked on 2026-12-23: a book kept up for 25 seconds was the same, price by price, as one read afresh (BTC and DOGE on Binance, 11
comparisons each), and the same as Hyperliquid's own full book at the same moment (BTC and NVDA, the best five prices a side, 221
comparisons).

**What it is worth.** Our lab tested whether more buyers than sellers in the book say where a coin goes the next day (about 50 coins,
2024 to mid 2026): not beyond chance, and trading it lost money after costs
([depth_signal_o1](../research/lab/results/depth_signal_o1.md)). Shorter times are not tested. The page says so. The cost of an
order is what the book does show.

**Volume by price** ([`src/trading/profile.ts`](../src/trading/profile.ts)). Counted from the candles in view, no extra data. A candle does not
say where between its low and high the volume was, so it is spread evenly: a picture of busy and quiet prices, not a count of
single trades. The strong bar is the busiest price, the darker ones around it hold 70 % of the volume.

## Backtest on real prices

The page Backtest replays a strategy on past candles of one market ([`src/trading/realtest.ts`](../src/trading/realtest.ts)), from the
same two sources as the chart: up to 20,000 candles on Binance, 5000 on Hyperliquid. The signals come from the code that runs the
strategies. The made-up market of before is still there, as the second choice on the page.

- **Fills lean against the rule**: a signal at the end of a candle is filled at the next open; stop and target in one candle count as
  the stop, also in the candle of the entry; a jumped stop fills at the open behind it; a target fills only when the price goes through.
- **Costs** of the chosen exchange on both sides. Funding of perps, borrowing for shorts and the extra price of a large order are not
  counted; the page says so.
- **The newest 30 % are kept back** and shown only on request. The page counts how many settings of a strategy were tried and how
  many were held against that part, on this device ([`src/trading/testLog.ts`](../src/trading/testLog.ts)).
- **Random entries**: 500 runs with about as many trades, the same exits, costs and share of shorts. A profit counts for something
  only if at most 5 in 100 such runs do as well, after allowing for the number of settings tried. Below 30 trades there is no verdict.
- **Not covered**: coins that disappeared cannot be chosen, so the past looks kinder than it was. One market is not a portfolio.
  The lab in `research/` stays the place for a real study.

Checked on 2026-12-23: a separate calculation in Python of the EMA cross on 6000 hourly BTC candles gave the same trades, result,
costs, fall and holding return in both parts. On 20,000 hourly BTC candles (September 2024 to December 2026) all six strategies
lost money after costs in both parts, as did the middle one of the random runs.

## Company reports

On the trading page, for perps on shares ([`src/trading/filings.ts`](../src/trading/filings.ts), [`filings.rs`](../crates/pythia-core/src/filings.rs)): the
newest 40 annual, quarterly and current reports of the company (forms 10-K, 10-Q, 8-K, for companies from abroad 20-F, 40-F, 6-K), in plain
words, each with a link to the document at the SEC, and a mark on the chart up to 4 hour candles. The button Reports switches it off.

- **Source**: `data.sec.gov`, the SEC's own service, without a key. Free to reuse, the source is to be named
  ([SEC privacy page](https://www.sec.gov/privacy), [FAQ](https://www.sec.gov/about/webmaster-frequently-asked-questions), read on 2026-12-23).
- **Rules of the SEC** ([access](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)): a contact address in every program's request, at most 10
  requests a second. So the person types in their own address in the desktop app, or sets `PYTHIA_SEC_CONTACT` on a server; without it
  nothing is asked. It goes to the SEC only. Requests go one at a time, at most five a second, and an answer is good for a minute.
- **A plain browser** cannot send such an address, so it shows the link to the company's page at the SEC and no list.
- **Which company**: a list by hand of 92 tickers. "GOLD" or "CL" are companies at the SEC and metal or oil here, so nothing is guessed. Every
  number was confirmed on 2026-12-23: the SEC lists the same ticker under it. New share markets have to be added there.
- **How fast**: the SEC says a report is in this service within about a second. The page looks every five minutes while it is on screen.
- **What it is worth.** Our lab tested buying large US shares after surprisingly good quarterly numbers: the gain could not be told from luck
  ([pead_xbrl](../research/lab/results/pead_xbrl.md)). The page says so.

## Quarterly results

No free source gives announced dates to every user, so the app **estimates** the next one from the company's reports at the SEC
([`src/trading/results.ts`](../src/trading/results.ts)): the day the same quarter's numbers came a year ago, plus 52 weeks. The day of the numbers is
the last 8-K with item 2.02 before each 10-Q or 10-K, or that report itself. The person can type in the day the company announced; that one
goes first until it has passed.

**How good it is**, counted once on 2026-12-23 with this very function on the filings of 624 large US companies, 18,174 results from 2019 to 2026,
asked 30 days ahead with only what was filed by then:

| Off by | Share of the estimates |
|---|---|
| hit the day | 48.9 % |
| at most 1 day | 63.8 % |
| at most 7 days | 94.5 % |
| at most 14 days | 99.0 % |

In 1.6 % the numbers came more than a week early, in 0.9 % there was no estimate. For the companies of our own list the rates were about the same
(1,432 results, 14 days ahead). The middle of three years and the same distance to the end of the quarter were tried on 2010 to 2018 and hit the day less
often. The page shows the numbers for the day and the week beside each estimate.

- Shown in the company's card on the trading page, as a line above the chart from a week before, and as a list on the Economic calendar for
  the companies whose chart was opened. At most 60 are kept, on this device only. No request is added: the reports are read anyway.
- Companies from abroad (6-K) get no estimate, because their filings do not say which one has the numbers. In a plain browser nothing is read from the SEC, so only a
  typed day shows.
- "Before" and "after trading" is the time of last year's filing in New York. During trading hours nothing is said, because the filing
  often comes hours after the numbers.
- Looked at and left out: the calendars of [Alpha Vantage](https://www.alphavantage.co/documentation/) and [Finnhub](https://finnhub.io/terms-of-service). Both need an account
  of the person's own and allow personal use only, and Alpha Vantage does not say which of its days are announced and which are guessed.

## Practice bots

The page Practice bots ([`src/trading/bots.ts`](../src/trading/bots.ts), [`botStore.ts`](../src/trading/botStore.ts)) runs up to eight bots
with practice money. Nothing there can place an order.

- **Grid**: a range around the first price, split into steps of the same percentage. Each step buys at its lower line and sells at its
  upper one. Steps above the first price start with coins, those below with money. No borrowing, no stop.
- **Buy in steps**: the money split into equal purchases at fixed times. It never sells.
- **Nothing runs in the background.** A bot is its settings and a small state. When the page opens, the candles since the last time are
  read (5 minutes long, longer ones after more than 17 days away) and worked through, with the same result as if it had been watching.
- **Fills lean against the bot**: the first purchase at the open of the next candle; a waiting order only when the price goes through its
  line, and never better than its line; inside a candle the shortest way that fits its four numbers. Fees as in the position calculator.
- **Not counted**: funding on perps, interest on money that waits. The page says the first.

**What we measured** on 2026-12-23, with the same code (`VITE_BOT_STUDY=1 npx vitest run src/trading/bots.study.test.ts`). Coins, settings
and comparisons were written into that file before the first run. Ten large coins of early 2021 (BTC, ETH, BNB, XRP, ADA, DOGE, DOT, LTC,
LINK, SOL), all hourly candles on Binance since 2017 or since their start, Binance spot costs. The first line of each kind is the one that counts.

| Bot | Runs | Gained | Above holding | Above half and half | Middle (holding) | Average (holding, half and half) | Worst (holding) | Usual deepest fall (holding) |
|---|---|---|---|---|---|---|---|---|
| Grid 20 % each way, 20 steps, 90 days | 328 | 211 | 209 | 145 | +5.7 % (-6.5 %) | **-1.8 %** (+28.7 %, +14.4 %) | -60.9 % (-65.4 %) | 15.9 % (38.3 %) |
| Grid 10 % | 328 | 191 | 205 | 113 | +3.4 % (-6.5 %) | -5.1 % (+28.7 %, +14.4 %) | -63.2 % (-65.4 %) | 18.8 % (38.3 %) |
| Grid 30 % | 328 | 210 | 209 | 173 | +7.3 % (-6.5 %) | +0.2 % (+28.7 %, +14.4 %) | -57.2 % (-65.4 %) | 14.0 % (38.3 %) |
| 52 weekly purchases, one year | 78 | 37 | 36 | 24 | -9.1 % (+13.2 %) | +39.4 % (+267.0 %, +133.5 %) | -73.0 % (-94.3 %) | 45.9 % (64.4 %) |
| 90 daily purchases | 328 | 147 | 162 | 141 | -2.3 % (-6.5 %) | +7.5 % (+28.7 %, +14.4 %) | -40.8 % (-65.4 %) | 23.4 % (38.3 %) |

A grid wins often and little, and loses seldom and much: it did better than holding in all 179 runs in which the coin fell, and in only 30
of the 149 in which it rose. Buying in steps takes away much of the fall and much of the gain. Neither earned more than simply being
invested. The averages lean on a few very large rises; the coins move together, so the runs are not independent; and coins that
vanished are missing, which flatters holding most. BTC was calculated a second time with separate code, with the same results.

## Tax files

The page Tax files ([`src/trading/taxFiles.ts`](../src/trading/taxFiles.ts) reads, [`taxCheck.ts`](../src/trading/taxCheck.ts) checks) puts the CSV
files of several exchanges into one list. The files stay in the memory of the window: nothing is stored or sent. It works out no gains and
gives no tax advice.

- **Files**: Binance (statement, two forms of the list of trades), Kraken (ledger, list of trades), Coinbase, Bitpanda, CoinTracking (import form and
  own export), and any list with market, side, time, price and quantity. In the desktop app and with a server, Chartaurus's own real fills too.
- **Amounts** are what really moved. A fee in one of the two coins is inside them, as CoinTracking asks for
  ([Entering Fees](https://cointracking.freshdesk.com/en/support/solutions/articles/29000007202-custom-csv-import)); a fee in a third coin is a row of its own.
- **No guessing**: a row the file does not explain is listed as unclear and left out of the saved file. That is so for
  several trades in the same second at Binance, futures and margin rows, and words we do not know.
- **The check** looks for: more leaving than ever came in, deposits without an origin, withdrawals without an arrival (a transfer counts as found when it
  arrives at another place within three days with at most 5 % less), balances in a Kraken ledger that no row explains, rows in two
  files, one exchange in two kinds of files, rows that cannot be read, and 90 days without any row.
- **The saved file** has the words and columns from CoinTracking's
  [list of accepted values](https://cointracking.freshdesk.com/en/support/solutions/articles/29000051869), times in UTC. Whether other tools read it is not checked.
  Blockpit describes an import of CoinTracking's own full export, which has other columns
  ([its guide](https://intercom.help/blockpit/en/articles/12137132-switch-from-cointracking-to-blockpit-migration)).

Where the formats come from: Kraken explains [its ledger](https://support.kraken.com/articles/360001169383-how-to-interpret-ledger-history-fields); for the others the
column names and words were read on 2026-12-23 in two open source tax tools,
[BittyTax](https://github.com/BittyTax/BittyTax) and [CoinTaxman](https://github.com/provinzio/CoinTaxman). Only these facts were used, no code. **No real export
of a person was at hand**, so the first import should be compared with the account.

Checked on 2026-12-23 with made-up accounts: a separate program lived through a year at Binance and Kraken with exact numbers and
wrote both exports. The saved file added up to the same holdings to the last digit, for 3,940 rows and for 158,893, and all 68 and 3,014 transfers were
found. With half of a file or five rows taken out, the check said so.

## Portfolio

The page Portfolio ([`src/trading/portfolio.ts`](../src/trading/portfolio.ts) calculates, [`portfolioPrices.ts`](../src/trading/portfolioPrices.ts) gets
the prices) has two parts that are never mixed.

**Held now** reads the connected accounts and watched addresses, the same reading as Your accounts, and adds up each coin over all of them.
Names such as `LDBTC` (Binance Earn) and `ETH2.S` (Kraken staking) count as the coin behind them. Dollar coins count as one dollar.
An account that does not answer and a coin without a price are named, and the sum is marked as too low. An Alpaca paper account is practice
money: it is shown and never added. Since this page the open positions at Alpaca count too; before, only the cash did.

One value a day is noted while the page is open, on this device only, at most 1500 days, and can be removed. A sum with a hole in it is not
noted, because it would look like a loss. The accounts do not report deposits, so this line is no result.

**What it brought, after costs** comes from the CSV files that Tax files reads:

    result = worth now + taken out - paid in

- Paid in and taken out are money and coins that came from outside or left, at the price of that day. A transfer found on both ends is
  neither; only what the network kept is a cost.
- Fees are inside the amounts already, so they are in the result and shown once beside it. The gap between buying and selling price is in
  no file.
- Prices are the closing prices of each UTC day at Binance. Without one, the price of the person's own last trade counts. The page lists
  coins valued that way, coins without any price, markets that are closed, and prices more than three times away from what the person paid,
  which can be another coin with the same short name.
- More left than ever came in: the missing part counts as paid in on that day, so that no gain comes out of nothing, and it is listed.
- "Same money in Bitcoin" puts each payment into Bitcoin on its day, without costs. It is a yardstick for looking back, not a tip.

Checked on 2026-12-23 with two made-up accounts (1,905 entries, transfers between them) against a second calculation that shares no code
with the app: paid in, costs, rewards and the Bitcoin comparison equal to the cent, the result up to 35 cents of 2 million euros, because the
price moved between the two readings. Not checked with a real person's files.

Not in it: perps, futures, margin, tokens at a watched address, tax.

## News

The switch News on the trading page shows headlines for the market below the chart ([`src/trading/news.ts`](../src/trading/news.ts) reads,
[`newsWords.ts`](../src/trading/newsWords.ts) has the words). It is off at first, because it loads several MB an hour.

- **Source**: the [article lists of the GDELT Project](https://blog.gdeltproject.org/announcing-the-gdelt-article-list-rss-feed/), a packed text file with every article
  GDELT saw, made for linking to articles. GDELT's data may be used
  ["for any academic, commercial, or governmental use"](https://www.gdeltproject.org/about.html) with a citation and a link, both stand under the list (read on 2026-12-23).
  The post on the lists names no terms of its own. The articles belong to their sites: we show the headline, the site's name, the time and the link, no teaser and no picture.
- **How it reads**: the window loads the files itself, in every form of Chartaurus, two for each quarter of an hour, five minutes after it began. The last hour first,
  up to six on request, and only while the page is on screen. Everyone loads the same files, so nobody learns which market is watched.
- **Why not GDELT's search**, which would load a few kB: it turned away 7 of our 9 requests on 2026-12-23, even with 45 seconds between them.
- **Which headlines**: names by hand for about 60 coins, the companies from the list of reports and more, metals, oil, currencies and indices. For a company
  the headline must also have a business word, or "Apple" brings singers and phones for sale. A market without words gets the general headlines and says so.
  The same headline on several sites is shown once.
- **Left out by words**: price forecasts and buying tips, adverts of shops and law firms, pages with quotes, and four sites (old stories under today's date, satire, cricket).

What it cannot do: it is late, some headlines do not belong, and some that do are missing. Small coins often have none. An old story can carry today's time, because the time is the one
the page gives, or else when GDELT saw it. Nobody checks whether a headline is true. GDELT's files can be missing; the page says so. We have not tested whether trading on headlines pays;
buying large US shares after surprisingly good quarterly numbers could not be told from luck in our lab.

Looked at on 2026-12-23 over six hours (134,179 articles, about 42,000 in English): 1,448 headlines were kept, 48 about NVIDIA, 30 about oil, 14 about Bitcoin, 3 about Ethereum, 1 about Solana.

## Memory and speed

The chart is one canvas drawn by our own code, without a chart library. It draws only when something
changes, and only the candles in view. At most 6000 candles are kept, in 288 kB. The connection to the
exchange closes when the page is left.

Measured on 2026-12-23 on the built app in a Chromium 1440 x 900 without a window (Windows 11), not in the
desktop app itself: Chart, Position size and Practice trading add about 80 kB of code, loaded only when
opened. The live BTC chart keeps 3 to 5 MB of script memory; its page process holds 45 to 50 MB, against
37 MB for a page without a chart, and the browser's graphics process about 25 to 50 MB more. With nobody
touching it the chart needs about 1 to 2 % of one processor core, and practice mode at ten candles a
second about as much. Dragging the chart draws at the full rate of the screen, with a late frame now and
then.

The scanner, measured the same way: the first look at 60 coins takes 5 to 11 seconds and 1.1 MB, each later
one 55 kB, and between two candles it asks for nothing. Its candles take at most 1.2 MB; script memory is
about 4 MB, the page process 64 MB shortly after the first look. While it waits the page uses no measurable
processor time.

Price alerts, measured the same way: 3 kB (1 kB packed) more at the start, the rest is loaded with the first alert. With
three markets on two exchanges and one VWAP alert the page process holds 52 MB, script memory 5 MB, and it uses about
0.6 % of one processor core, most of it for the prices the exchanges push. Before the first alert: nothing.

Chart patterns, measured the same way: 134 kB (53 kB packed) loaded when they are first switched on. A search takes
about half a millisecond, all 60 markets of the scanner together 11 ms. Its own memory is 1.4 MB. The page processes stayed
within what they need without patterns: 49 to 54 MB with the 1 minute chart, 59 to 61 MB with the scanner.

The calendar adds 9 kB of code (4 kB packed), loaded with its page or the chart, and no request. The chart page took 54 to 64 MB.

Order book and volume by price, measured the same way with BTC on Binance, side by side: 59 to 61 MB with both, 51 to 54 MB without,
0.3 % against 0.2 % of one processor core. The book takes about 8 kB a second on Binance and 1 kB on Hyperliquid, plus 60 kB
(or 310 kB) for the read. Switched off it closes its line.

The backtest, measured the same way with 20,000 candles: 2 to 7 seconds, nearly all of it waiting for the exchange; the calculation
holds the page for 0.13 to 0.21 seconds. The candles take 1 MB and are let go after the run: script memory went from 2.2 to 3.5 MB and
stayed there over five runs. The page process held 43 MB before and 68 MB shortly after eight runs in a row.

The tax files, measured the same way: 32 kB of code (13 kB packed), loaded with the page. Two usual files (3,940 rows) take the page process from 37 to 44 MB. Two
very large ones (13 MB, 158,893 rows) are read and checked in under a second; the rows need 10 MB of script memory and are let go with "Remove all", while
the process held 129 to 189 MB, which the browser gives back in its own time. No processor time when idle.

News, measured the same way: 16 kB of code (8 kB packed), loaded when somebody switches it on. The first headlines stood there after 1.4 seconds, the last hour
after 4.5 seconds and half a second of processor time; between two quarters it costs nothing measurable. Chart and one hour of news hold 67 MB in the page process (57 MB without), six hours
119 MB a while after reading (164 MB right after), with 5 MB of script memory. At most 3,000 headlines are kept, nothing is stored on the device.

Company reports: one request takes about 0.1 seconds and 160 kB; the engine keeps 40 lines a company, for at most 16 companies, for a minute.

Practice bots, measured the same way: 18 kB of code (8 kB packed), loaded with the page. The page process holds 37 MB before and 71 MB after
two tries on past prices with two bots running; on screen it uses no measurable processor time and asks once every five minutes. Closed:
nothing. Two bots caught up with 25 days in 0.6 seconds. A stored bot takes about 3 kB.

The portfolio, measured the same way: 20 kB of code (8 kB packed), loaded with the page. The page process holds 42 to 45 MB with four accounts and 55 to 58 MB with
two usual files; the result is there after about 1.5 seconds, most of it waiting for prices. Two very large files (158,893 rows) take
1.6 to 1.9 seconds and 13 MB of script memory, let go with "Remove all"; the process then still held about 150 MB, which the browser gives back in its own
time. Idle it uses 0 to 0.2 % of one processor core, and nothing is asked for again until Refresh or a new visit.

Quarterly results, measured the same way: at most 12 kB more code on the trading page, no request of their own. The calendar page held 65 MB right after
the chart page and used no measurable processor time.

My markets and several charts, measured on 2026-12-24 on the built app in the same way, but 1440 x 1150, each setting in a fresh browser for 20 seconds
with live prices, one to three runs while other programs were busy on the computer:

| trading page | Page process | One processor core | Lines to exchanges |
|---|---|---|---|
| One chart, list empty | 56 to 58 MB | 0.6 to 1.1 % | 1 |
| One chart, five markets in the list | 55 to 56 MB | 0.6 to 1.4 % | 2 |
| Two charts | 60 to 61 MB | 0.9 to 1.9 % | 2 |
| Four charts | 62 to 67 MB | 0.8 to 0.9 % | 2 |

So the list costs nothing that can be told from chance, and three more charts about 6 to 11 MB. All charts showed the same market here. Script memory
stayed between 3.4 and 3.8 MB. The desktop app was not started with these parts yet.

Speed and memory of the live chart, measured on 2026-12-28 on the built app in a Chromium 1440 x 1000 without a window and without a graphics card, on a computer
kept busy by other programs:

- **From the exchange to the page:** Binance pushes the running candle only every two seconds. Its trades are now laid over it, so a changed price of
  BTC stood on the page after 8 ms (middle value; 95 of 100 within 153 ms), against 1,320 ms (1,949 ms) with the candles alone, both measured side by side over
  65 seconds. The trades cost about 3 kB a second. Hyperliquid's candles come more often (0.2 to 0.3 seconds) and are used as they are.
- **From an arrived price to the finished picture:** 0.7 ms (95 of 100 within 3 ms), with every indicator on 1.4 ms (2.9 ms).
- **Dragging:** about 85 pictures a second, none later than 25 ms.
- **Processor:** about 2 % of one core with one chart and about 3 % with four. It was 0.7 % before the trades: more pictures are drawn.
- **Memory over one hour**, nothing attached to the browser: the page process went from 64 to 213 MB with one chart (BTC with VWAP, SMA 50,
  Bollinger Bands, RSI and funding) and from 78 to 280 MB with four, and stayed there from about the 47th minute on. It is no leak: after a forced
  clean-up in a test of 34,000 pictures in nine minutes it fell from 158 to 64 MB, and script memory stayed at 4 to 15 MB. The rest is what the browser's own
  drawing leaves behind and clears late. A page cannot start that clean-up itself. In a comparison of three and a half minutes, writing the line of numbers above the chart caused about two thirds of it.

**In the real desktop app**, checked on 2026-12-23 on Windows 11 with a copy that had its own data folder and key store, and no keys: all day trading
pages work with live prices, saving files and opening links too. With the chart open, all processes together held 283 MB (Chartaurus itself 18 MB, the
rest is the system's WebView2) and used 1.4 % of one processor core; in the tray 283 MB and 0.8 %. A price alert went off in the tray 0.9 seconds
after it was set and was handed to Windows. (Since then the tray takes far less, see below.) The copy was built with less optimisation than a release. Not checked there: real accounts, the SEC
(it needs a person's own address) and other systems than Windows.

**In the tray, on Windows** ([`src-tauri/src/rest.rs`](../src-tauri/src/rest.rs), [`src/keepOpen.ts`](../src/keepOpen.ts)), measured the same way with the
chart open before. "Private" is what the processes asked for, "RAM" what they really occupy:

| In the tray | Private | RAM | One processor core |
|---|---|---|---|
| Before | 270 MB | 140 MB | 1 to 3 % |
| At once, or as long as something holds the page | 255 to 268 MB | 88 to 90 MB | 0.8 % |
| After five minutes, page closed | 16 MB | 13 MB | 0 to 0.4 % |

A closed page is back after 0.5 to 1.5 seconds, on the same page and in the same place. It is not closed while a price alert is on or one that went off
has not been seen, while tax files are open, during a practice day, or while a calculation runs or its result has not been seen. Minimised
windows are never closed. An RSI alert was still read 3.4 seconds after every full minute when the window had been away for eight minutes. The engine, the autopilot and orders do not depend on the page.
Checked again on 2026-12-24 in a separate copy with the real five minutes: the page closed itself (22 MB held instead of 256), a click on the tray
symbol opened the same page again, and "Quit" ended the program cleanly with the page closed.
