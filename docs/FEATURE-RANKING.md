# What other tools sell, and what Pythia should build next

A ranking for the whole app, not only for day trading: trading platforms, bot services, portfolio and tax
overviews, calendars, news, order book and volume views. The day trading comparison with prices for
charts, scanners, journals and replay is in [DAYTRADING.md](DAYTRADING.md).

Pages were read on 2026-12-23; prices are as shown there that day. "Not readable" means the page refused
an automatic visit, so no price is given. Product names belong to their owners; Pythia is not connected to
any of them. What terms and laws allow is our reading, not legal advice.

## Ranking

Order: use for many people first, then what is possible for free with little memory. "Owner" is a
proposal; the main chat decides.

| # | What | Why | Free for everyone? | Size | Owner |
|---|---|---|---|---|---|
| 1 | **Scanner**: breakouts, unusual volume, opening range | Expensive elsewhere ($43 to $254 per month) | Yes for coins and perps. All US shares live: no | Medium | Done on 2026-12-23 (Pythia 8) |
| 2 | **Trading journal** (done on 2026-12-23) with import and evaluation by time, setup, mistake | The tool that shows people their own costs and errors; $30 to $80 per month elsewhere | Yes, stays on the device | Medium | Pythia 8 |
| 3 | **Alerts** from chart and scanner (done on 2026-12-23) | Everyone with a job needs them; limited by plan elsewhere | Yes while Pythia runs; computer off needs a server of one's own | Small, the channels exist | Pythia 8 |
| 4 | **Economic calendar**: inflation, jobs, interest rate days, with a mark on the chart | Explains sudden moves, warns before an entry | Yes: public US offices publish the dates (see below). Forecast numbers: no, they are sold | Small | Done on 2026-12-23 (Pythia 8) |
| 5 | **Chart patterns live on the chart** | Done: on the chart and in the scanner, searched after each closed candle, with the random hit rate beside the measured one | Yes | Done | Pythia 8 with 7 |
| 6 | **Portfolio in one view**: all connected accounts, value over time, spread, result after costs | EUR 90 to 360 per year elsewhere | Yes, with the person's own read-only keys or a file | Medium | Done on 2026-12-23 (Pythia 8): holdings from the accounts, the result from files, because accounts do not tell what was once paid |
| 7 | **Order window** with stop and target set together | Standard on every trading platform | Yes, through the person's own account | Medium | Pythia 9 |
| 8 | **Company filings** (new 8-K, 10-Q, 10-K) for watched shares, linked on the chart | The primary source behind most news | Yes, from the SEC, no key; needs the desktop app or a server, because the SEC wants a contact address with each request | Small | Done on 2026-12-23 (Pythia 8) |
| 9 | **Backtest on real prices** in the app | Shows what a rule did after costs, next to holding and random entries, with the newest part kept back | Yes for coins and perps | Large | Done on 2026-12-23 (Pythia 8) |
| 10 | **Order book ladder and volume by price** for one coin | EUR 22 to 70 per month elsewhere | Yes for coins and perps, only while the page is open | Medium | Done on 2026-12-23 (Pythia 8) |
| 11 | **Simple bots**: buy in steps (DCA), grid | The core of the bot services | Yes in practice mode. Tested after costs first, the result stands on the page | Medium | Done on 2026-12-23 (Pythia 8) |
| 12 | **Tax**: more import formats, one check for gaps | The app keeps a record of its own real fills and exports a CSV | The record, the import and the check: yes. A finished tax report: no, see below | Small | Done on 2026-12-23 (Pythia 8) |
| 13 | **News** for a watched market | Useful, but often late and noisy | Partly: official feeds and GDELT with a link. Agency news live: no | Medium | Done on 2026-12-23 (Pythia 8), GDELT only; the official feeds cannot be read by a web page |
| 14 | **Earnings dates** | Avoids holding a share into its report by accident | Only with a person's own key, or late from the filings. No free source found whose terms allow it for all users | Small | Done on 2026-12-23 (Pythia 8) as an estimate from the company's own past filings, with its counted hit rate, and a field for the announced day. Announced dates for everyone: no |

## Second list

All 14 rows above are done or with Pythia 9. This is what paid tools still do and Pythia does not, read on
2026-12-24 with the same order: use for many first, then free for everyone and little memory. Prices are per
month as the pages showed them that day, several of them with holiday discounts.

| # | What | Who sells it | Free for everyone? | Size | State |
|---|---|---|---|---|---|
| 1 | **A list of one's own markets** with live prices beside the chart | [TradingView](https://www.tradingview.com/pricing/): one list of 30 free, more from EUR 12.95 | Yes. Both exchanges push the prices, a few hundred bytes a second for each market | Small | Done on 2026-12-24 (Pythia 8) |
| 2 | **Several charts at once**, such as one market in 5 minutes and 1 hour | [TradingView](https://www.tradingview.com/pricing/): 1 free, 2 from EUR 12.95, 4 from EUR 29.95 | Yes. Each chart needs some memory, so four at most | Medium | Done on 2026-12-24 (Pythia 8) |
| 3 | **Levels of the day**: yesterday's high, low and close, this week's open, last week's high and low | An indicator at most chart tools; [TradingView](https://www.tradingview.com/pricing/) allows 2 indicators free, 5 from EUR 12.95 | Yes, one small request a day | Small | Done on 2026-12-24 (Pythia 8) |
| 4 | **Limits of one's own**: stop for today after a set loss or number of trades, and a checklist before a trade | [Edgewonk](https://www.edgewonk.com/pricing): $35, or $197 a year, with trading plans and setup checklists | Yes, on the device. For practice trades and the journal; for real orders it belongs to Pythia 9 | Small | Done on 2026-12-28 (Pythia 8): the engine holds back buys, real ones too; the checklist stays on the device |
| 5 | **Funding and open interest** of perps: what holding costs per day, and how much money is in the market | [CoinGlass](https://www.coinglass.com/pricing) data access from $29 | Yes for Hyperliquid, whose [public data](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals) carries both without a key | Small | Done on 2026-12-28 (Pythia 8) |
| 6 | **More indicators and own lengths**: Bollinger Bands, Stochastic, an average over any number of candles | [TradingView](https://www.tradingview.com/pricing/): 2 to 50 at once by plan | Yes, arithmetic | Small | Done on 2026-12-28 (Pythia 8) |
| 7 | **Scanner rules of one's own**: several conditions together, such as a breakout with volume above VWAP | [TrendSpider](https://trendspider.com/pricing/): $82 to $321 listed, $43 to $68 on sale | Yes for the markets the scanner reads now | Medium | Done on 2026-12-28 (Pythia 8) |
| 8 | **Buyers against sellers per candle**: how much of the volume was bought at once | Part of the volume footprint, [TradingView](https://www.tradingview.com/pricing/) from EUR 29.95 | Yes for coins: Binance's candles [carry the number](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints). Perps: only while the page is open | Small | Open |
| 9 | **When a market moves**: usual range and volume by hour and weekday | [TrendSpider](https://trendspider.com/pricing/), seasonality | Yes, from past candles. To know when it is busy, not as a forecast | Small | Open |
| 10 | **Map of the market**: all markets as tiles, by size and change | [Finviz Elite](https://finviz.com/elite.ashx): $39.50 for the live one | Yes for coins and perps, from the list the market search already reads | Small | Open |

Looked at and left out:

- **Unusual option trades** ([Unusual Whales](https://unusualwhales.com/pricing), $50 to $120): the data behind it is sold.
- **Maps of expected liquidations** ([CoinGlass Prime](https://www.coinglass.com/prime), $28): estimates, not public numbers.
- **Short sale volume from FINRA**: its [terms](https://www.finra.org/terms-of-use) allow one's own use and forbid
  showing it elsewhere without consent.
- **Positions of large traders in futures** ([CFTC](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm)): public domain and
  free, but published on Friday for the Tuesday before. Too slow for day trading.
- **Purchases by a company's own managers** (SEC, Form 4): free, but they arrive days after the trade. Better placed with the
  company reports than in a day trading tool.

## What we cannot do, or only with a person's own key

- **Live prices of all US shares**: exchanges charge for them. With a person's own Alpaca key: live prices
  from one exchange (IEX) only ([Alpaca](https://docs.alpaca.markets/docs/market-data-faq)).
- **Futures data (CME)**: costs per person, for example $4 to $16 per month and exchange at
  [NinjaTrader](https://ninjatrader.com/eu/en-de/pricing/).
- **Agency news and analyst forecasts**: licensed text and numbers. We link, we do not copy.
- **Footprint and order book history for shares**: needs paid data. For coins it needs a lot of memory, so
  only the live view is on the list.
- **Finished tax reports**: rules differ by country and change each year. Pythia records and exports; a tax
  tool or adviser does the report.
- **Copying other people's trades, or signals for money**: in many countries this needs a licence. Not
  planned.
- **Bots that promise a return**: our studies found no simple rule that held after costs. Not planned as a
  promise, only as a tool with its measured result next to it.

## What others charge

### Trading platforms and bots

| Product | Price as shown | Worth noting |
|---|---|---|
| [3Commas](https://3commas.io/pricing) | $15, $38, $105 per month (with $20, $50, $140 shown beside them, probably a sale) | Starter: spot only, 2 grid bots, 5 DCA bots. Demo account free |
| [Composer](https://www.composer.trade/pricing) | $0; $10 per month; $32 per month, yearly | Free: one automated strategy, unlimited backtests |
| [QuantConnect](https://www.quantconnect.com/pricing) | Plan prices not readable | Free: unlimited backtests, no live and no paper trading |
| [Freqtrade](https://www.freqtrade.io/en/stable/) | Free, open source | Bot for many coin exchanges, dry run, backtest; needs Docker or Python and 2 GB of memory (recommended) |
| [NinjaTrader](https://ninjatrader.com/eu/en-de/pricing/) (EU) | $0.09 to $0.99 per contract and side, plus exchange, clearing and other fees | Free simulation; $35 per month for an account that logs in but does not trade |
| [MetaTrader 5](https://www.metatrader5.com/en) | Free download | Strategy tester, own language, paid market for robots and signals |
| [Quantower](https://www.quantower.com/pricing) | 70 per month (currency not shown), less for longer terms | Free limited version; outside data costs extra |
| Cryptohopper, Pionex, Interactive Brokers | Not readable | |

### Portfolio and tax

| Product | Price as shown | Worth noting |
|---|---|---|
| [Parqet](https://parqet.com/pricing) | EUR 0; 11.99; 29.99 per month | Free: 1 portfolio, 2 connections |
| [getquin](https://www.getquin.com/pricing) | EUR 0; 89.99; 149.99 per year | Free: unlimited connections |
| [Blockpit](https://blockpit.io/pricing) | EUR 49 to 549 per tax year; Plus EUR 59 per year | Free: tracking and preview; the report costs |
| Koinly, CoinTracking, Delta | Not readable | |

### News, calendars, screeners

| Product | Price as shown | Worth noting |
|---|---|---|
| [Finviz Elite](https://finviz.com/elite.ashx) | $39.50 per month or $299.50 per year | Free tier: delayed prices, no export |
| [StocksToTrade](https://www.stockstotrade.com/pricing) | $179.95 per month or $1,899.50 per year | US shares |
| Benzinga Pro, Earnings Whispers | Not readable, or no price shown | |

### Order book and volume

| Product | Price as shown | Worth noting |
|---|---|---|
| [ATAS](https://atas.net/pricing/) | EUR 599.40 for a year (sale until 2026-12-29) | Free start version |
| [Exocharts](https://exocharts.com) | Web EUR 28, desktop EUR 49 per month; less when paid yearly; plus VAT | Free for a few coin pairs; no trading |
| [CoinGlass](https://www.coinglass.com/pricing) data access | $29 to $699 per month | Data interface, not the charts |
| TradingLite | Not readable | |

## Sources for calendars and news

| Source | Key | What the page says | Use |
|---|---|---|---|
| [SEC EDGAR](https://www.sec.gov/os/accessing-edgar-data) | No | Free to download, 10 requests a second at most; content [may be passed on](https://www.sec.gov/privacy) | Filings: yes |
| [BLS calendar](https://www.bls.gov/schedule/news_release/) (inflation, jobs) | No | Dates and times also as an ICS file; [own material is free to use](https://www.bls.gov/bls/linksite.htm), please cite | Calendar: yes |
| [Federal Reserve](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) | No | Meeting days as a web page only; [may be copied](https://www.federalreserve.gov/disclaimer.htm) with the source named | Calendar: yes, dates kept in a small file |
| [ECB](https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html) | No | Meeting days as a web page only; free use if accurate and the source is named | Calendar: yes, terms read on 2026-12-23 |
| [GDELT](https://www.gdeltproject.org/about.html) | No | Unlimited use with a citation and a link. The search turned away 7 of 9 requests on 2026-12-23, the published article lists work | News links: yes, from the lists |
| [FRED](https://fred.stlouisfed.org/docs/api/terms_of_use.html) | Yes | Allowed in apps with a notice; some series belong to others | Only with a person's own key |
| [Finnhub](https://finnhub.io/terms-of-service) | Yes | Personal use, no sharing of data or results | Not built in |
| [Alpha Vantage](https://www.alphavantage.co/terms_of_service/) | Yes | Personal, non-commercial use | Only with a person's own key |
| [CoinGecko](https://www.coingecko.com/en/api_terms) | See their plans | No passing on of access; "Powered by CoinGecko" required | Only with a person's own key |

The calendar keeps its dates in the app and downloads nothing ([DAYTRADING.md](DAYTRADING.md)).
