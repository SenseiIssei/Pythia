# What other tools sell, and what Chartaurus should build next

A ranking for the whole app, not only for day trading: trading platforms, bot services, portfolio and tax
overviews, calendars, news, order book and volume views. The day trading comparison with prices for
charts, scanners, journals and replay is in [DAYTRADING.md](DAYTRADING.md).

Pages were read on 2026-12-23, those of the third list on 2026-12-28; prices are as shown there that day. "Not readable" means the page refused
an automatic visit, so no price is given. Product names belong to their owners; Chartaurus is not connected to
any of them. What terms and laws allow is our reading, not legal advice.

## Ranking

Order: use for many people first, then what is possible for free with little memory. "Owner" is a
proposal; the main chat decides.

| # | What | Why | Free for everyone? | Size | Owner |
|---|---|---|---|---|---|
| 1 | **Scanner**: breakouts, unusual volume, opening range | Expensive elsewhere ($43 to $254 per month) | Yes for coins and perps. All US shares live: no | Medium | Done on 2026-12-23 (Chartaurus 8) |
| 2 | **Trading journal** (done on 2026-12-23) with import and evaluation by time, setup, mistake | The tool that shows people their own costs and errors; $30 to $80 per month elsewhere | Yes, stays on the device | Medium | Chartaurus 8 |
| 3 | **Alerts** from chart and scanner (done on 2026-12-23) | Everyone with a job needs them; limited by plan elsewhere | Yes while Chartaurus runs; computer off needs a server of one's own | Small, the channels exist | Chartaurus 8 |
| 4 | **Economic calendar**: inflation, jobs, interest rate days, with a mark on the chart | Explains sudden moves, warns before an entry | Yes: public US offices publish the dates (see below). Forecast numbers: no, they are sold | Small | Done on 2026-12-23 (Chartaurus 8) |
| 5 | **Chart patterns live on the chart** | Done: on the chart and in the scanner, searched after each closed candle, with the random hit rate beside the measured one | Yes | Done | Chartaurus 8 with 7 |
| 6 | **Portfolio in one view**: all connected accounts, value over time, spread, result after costs | EUR 90 to 360 per year elsewhere | Yes, with the person's own read-only keys or a file | Medium | Done on 2026-12-23 (Chartaurus 8): holdings from the accounts, the result from files, because accounts do not tell what was once paid |
| 7 | **Order window** with stop and target set together | Standard on every trading platform | Yes, through the person's own account | Medium | Chartaurus 9 |
| 8 | **Company filings** (new 8-K, 10-Q, 10-K) for watched shares, linked on the chart | The primary source behind most news | Yes, from the SEC, no key; needs the desktop app or a server, because the SEC wants a contact address with each request | Small | Done on 2026-12-23 (Chartaurus 8) |
| 9 | **Backtest on real prices** in the app | Shows what a rule did after costs, next to holding and random entries, with the newest part kept back | Yes for coins and perps | Large | Done on 2026-12-23 (Chartaurus 8) |
| 10 | **Order book ladder and volume by price** for one coin | EUR 22 to 70 per month elsewhere | Yes for coins and perps, only while the page is open | Medium | Done on 2026-12-23 (Chartaurus 8) |
| 11 | **Simple bots**: buy in steps (DCA), grid | The core of the bot services | Yes in practice mode. Tested after costs first, the result stands on the page | Medium | Done on 2026-12-23 (Chartaurus 8) |
| 12 | **Tax**: more import formats, one check for gaps | The app keeps a record of its own real fills and exports a CSV | The record, the import and the check: yes. A finished tax report: no, see below | Small | Done on 2026-12-23 (Chartaurus 8) |
| 13 | **News** for a watched market | Useful, but often late and noisy | Partly: official feeds and GDELT with a link. Agency news live: no | Medium | Done on 2026-12-23 (Chartaurus 8), GDELT only; the official feeds cannot be read by a web page |
| 14 | **Earnings dates** | Avoids holding a share into its report by accident | Only with a person's own key, or late from the filings. No free source found whose terms allow it for all users | Small | Done on 2026-12-23 (Chartaurus 8) as an estimate from the company's own past filings, with its counted hit rate, and a field for the announced day. Announced dates for everyone: no |

## Second list

All 14 rows above are done or with Chartaurus 9. This is what paid tools still do and Chartaurus does not, read on
2026-12-24 with the same order: use for many first, then free for everyone and little memory. Prices are per
month as the pages showed them that day, several of them with holiday discounts.

| # | What | Who sells it | Free for everyone? | Size | State |
|---|---|---|---|---|---|
| 1 | **A list of one's own markets** with live prices beside the chart | [TradingView](https://www.tradingview.com/pricing/): one list of 30 free, more from EUR 12.95 | Yes. Both exchanges push the prices, a few hundred bytes a second for each market | Small | Done on 2026-12-24 (Chartaurus 8) |
| 2 | **Several charts at once**, such as one market in 5 minutes and 1 hour | [TradingView](https://www.tradingview.com/pricing/): 1 free, 2 from EUR 12.95, 4 from EUR 29.95 | Yes. Each chart needs some memory, so four at most | Medium | Done on 2026-12-24 (Chartaurus 8) |
| 3 | **Levels of the day**: yesterday's high, low and close, this week's open, last week's high and low | An indicator at most chart tools; [TradingView](https://www.tradingview.com/pricing/) allows 2 indicators free, 5 from EUR 12.95 | Yes, one small request a day | Small | Done on 2026-12-24 (Chartaurus 8) |
| 4 | **Limits of one's own**: stop for today after a set loss or number of trades, and a checklist before a trade | [Edgewonk](https://www.edgewonk.com/pricing): $35, or $197 a year, with trading plans and setup checklists | Yes, on the device. For practice trades and the journal; for real orders it belongs to Chartaurus 9 | Small | Done on 2026-12-28 (Chartaurus 8): the engine holds back buys, real ones too; the checklist stays on the device |
| 5 | **Funding and open interest** of perps: what holding costs per day, and how much money is in the market | [CoinGlass](https://www.coinglass.com/pricing) data access from $29 | Yes for Hyperliquid, whose [public data](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals) carries both without a key | Small | Done on 2026-12-28 (Chartaurus 8) |
| 6 | **More indicators and own lengths**: Bollinger Bands, Stochastic, an average over any number of candles | [TradingView](https://www.tradingview.com/pricing/): 2 to 50 at once by plan | Yes, arithmetic | Small | Done on 2026-12-28 (Chartaurus 8) |
| 7 | **Scanner rules of one's own**: several conditions together, such as a breakout with volume above VWAP | [TrendSpider](https://trendspider.com/pricing/): $82 to $321 listed, $43 to $68 on sale | Yes for the markets the scanner reads now | Medium | Done on 2026-12-28 (Chartaurus 8) |
| 8 | **Buyers against sellers per candle**: how much of the volume was bought at once | Part of the volume footprint, [TradingView](https://www.tradingview.com/pricing/) from EUR 29.95 | Yes for coins: Binance's candles [carry the number](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints). Perps: only while the page is open | Small | Done on 2026-12-28 (Chartaurus 7) |
| 9 | **When a market moves**: usual range and volume by hour and weekday | [TrendSpider](https://trendspider.com/pricing/), seasonality | Yes, from past candles. To know when it is busy, not as a forecast | Small | Done on 2026-12-28 (Chartaurus 7) |
| 10 | **Map of the market**: all markets as tiles, by size and change | [Finviz Elite](https://finviz.com/elite.ashx): $39.50 for the live one | Yes for coins and perps, from the list the market search already reads. The size is what was traded in 24 hours: what a coin is worth in all is in neither list | Small | Done on 2026-12-28 (Chartaurus 7) |

Looked at and left out:

- **Unusual option trades** ([Unusual Whales](https://unusualwhales.com/pricing), $50 to $120): the data behind it is sold.
- **Maps of expected liquidations** ([CoinGlass Prime](https://www.coinglass.com/prime), $28): estimates, not public numbers.
- **Short sale volume from FINRA**: its [terms](https://www.finra.org/terms-of-use) allow one's own use and forbid
  showing it elsewhere without consent.
- **Positions of large traders in futures** ([CFTC](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm)): public domain and
  free, but published on Friday for the Tuesday before. Too slow for day trading.
- **Purchases by a company's own managers** (SEC, Form 4): free, but they arrive days after the trade. Better placed with the
  company reports than in a day trading tool.

## Third list

Read on 2026-12-28: what 16 tools do, what their users praise and complain about, and what of it Chartaurus still lacks. Same order as above:
use for many first, then what is possible for free with little memory. Size and owner are a proposal.

| # | What | Why, and who has it | Free and with little memory? | Size | Owner | State |
|---|---|---|---|---|---|---|
| 1 | **Own position and open orders as lines on the chart**, stop and target moved with the mouse | Today the chart shows only the plan and the alerts, so after buying one looks at another page. Users of [Coinbase on TradingView](https://www.tradingview.com/broker/Coinbase_Advanced/reviews) complain about how stop and target are handled | Yes. Each move goes through preview and confirmation | Small to medium | Chartaurus 9 with 8 | Done on 2026-12-28 |
| 2 | **A stop that follows the price, and selling in parts** at several targets, for orders by hand | [3Commas](https://uk.trustpilot.com/review/3commas.io) users miss this since its new version. Chartaurus has a following stop only for autopilots | Yes. While it is followed, Chartaurus has to run; the last stop stays at the exchange | Medium | Chartaurus 9 | The following stop: done on 2026-12-28, as an auto plan. Selling in parts: done on 2026-12-29, up to three targets |
| 3 | **A click on a price in the order book** fills in the limit order | [Kraken Desktop](https://www.kraken.com/desktop) advertises such a ladder | Yes, the book is already there | Small | Chartaurus 8 | Done on 2026-12-28 |
| 4 | **Everything in one file**: drawings, lists, alerts, journal, saved and brought back | These live only in the storage of one browser. Users of [3Commas](https://uk.trustpilot.com/review/3commas.io) lost bots and history when it changed its version | Yes, a file on the device. Never keys | Small | Chartaurus 1 | Done on 2026-12-29 |
| 5 | **What the same order costs at each exchange**, side by side | Entry fees differ several times over: [Kraken Pro](https://www.kraken.com/pro/fees) takes 0.80 % for an order filled at once, Binance 0.10 % | Yes, arithmetic. The fees in `config/costs.json` have to be right first, see below | Small | Chartaurus 9 | Done on 2026-12-28 |
| 6 | **Price alerts with the computer off** | [TradingView](https://www.tradingview.com/pricing/): 3 price alerts free, each for a month. [Kraken Pro](https://apps.apple.com/us/app/kraken-pro-crypto-trading/id1473024338) users complain about slow ones | Yes for people with a server of their own: it looks after every closed candle (5 minutes by default), coins only | Medium | Chartaurus 7 | Done on 2026-12-28 |
| 7 | **On the phone like an app** | [Trade Republic](https://apps.apple.com/de/app/trade-republic-broker-bank/id1410703839): 4.6 stars from 445,553 ratings; praised for being simple | Yes, as a web app from one's own server. No app store | Small to install, medium to be good | Chartaurus 1 | Installing done on 2026-12-29 |
| 8 | **Chart views with a name**: indicators, markets and layout in one click | [Kraken Desktop](https://www.kraken.com/desktop), [TrendSpider](https://trendspider.com/pricing/) (5 in its first plan) | Yes, a few hundred bytes each | Small | Chartaurus 8 | Done on 2026-12-28 |
| 9 | **Buying a fixed amount regularly** at one's own exchange | [Trade Republic](https://www.wiwo.de/vergleich/trade-republic-gebuehren/): savings plans on funds cost nothing | Yes. Real money without a click per purchase: only if Jakob wants it, with its own limits | Medium | Chartaurus 9 | Needs a decision |
| 10 | **Own indicators as a short formula** | Its script language is named as a strength of [TradingView](https://jeangalea.com/tradingview-review/) | Yes: a small calculator, no foreign code | Medium to large | Chartaurus 7 | Done on 2026-12-28 |
| 11 | **US shares on the chart** with a person's own Alpaca key | [Interactive Brokers](https://www.trustpilot.com/review/interactivebrokers.com) is praised for its many markets. Chartaurus's chart shows shares only as perps | Yes, prices of one exchange (IEX) | Medium | Chartaurus 3 | Done on 2026-12-28 |
| 12 | **Back to set shares**: 60 % of this, 40 % of that, with the orders worked out | One of [Pionex's](https://coinbureau.com/review/pionex/) bots | Yes, as a proposal that still has to be confirmed | Medium | Chartaurus 9 | Done on 2026-12-28, as an auto plan |

Left out: markets for other people's strategies ([Cryptohopper](https://gainium.io/review/cryptohopper)) and copying trades, for the reasons
under [What we cannot do](#what-we-cannot-do-or-only-with-a-persons-own-key); arbitrage bots, because they need money at several exchanges and
speed that a home computer does not have.

**Fees to correct first.** `config/costs.json` counts Kraken with 0.25 % and 0.40 %. Since 2026-07-09 its lowest tier is
[0.40 % and 0.80 %](https://blog.kraken.com/product/pro/new-kraken-pro-fee-tiers). For Coinbase Advanced it has 0.40 % and 0.60 %;
[a news report](https://cryptodaily.co.uk/2026/09/coinbase-advanced-fees-usdc-vip-tiers) gives 0.25 % and 0.50 % for the EU and 0.50 % and 0.90 % for the US since
2026-09-16, which we have not seen on Coinbase's own page.

### Where Chartaurus stands

Better:

- **Price.** Everything here is free. The bot services start at $15 to $29 a month, TradingView's first plan at EUR 12.95.
- **No limits that sell a plan.** Up to 30 alerts and four charts, and as many indicators at once as there are. TradingView's free plan: 3 price alerts, 1 chart, 2 indicators.
- **Keys stay on the person's own device or server.** 3Commas [confirmed in December 2022](https://cointelegraph.com/news/3commas-ceo-confirms-api-key-leak-following-warning-from-cz) that its customers' keys had leaked.
- **It says what does not work.** Chart patterns, candles and bots stand next to their measured result after costs, also when that is "it brings nothing".

Worse:

- **Few indicators**: 10, against more than 400 at [TradingView](https://jeangalea.com/tradingview-review/), though now also six of one's own as a formula. Theirs is a whole language, ours only reckons: no loops, no memory of its own.
- **No app for the phone**. Alerts with the computer off need a server of one's own; without one they work only while Chartaurus runs.
- **Few markets**: coins, perps and US shares. Interactive Brokers has [more than 170 markets](https://www.stockbrokers.com/review/interactivebrokers).
- **Orders by hand** in parts need Chartaurus to run, because no exchange here documents several targets for one stop. Perps only as practice or demo.
- **No support desk and no track record.** Altrady, TrendSpider and Bitsgap are praised above all for quick help. Chartaurus has no public reviews at all.

### What users say

Ratings as shown on 2026-12-28. Many providers invite their customers to rate, and people with a problem write more often than others: a rough picture, not a
measurement. Reddit, G2 and Capterra could not be read.

| Product | Praised | Complained about | Rating |
|---|---|---|---|
| TradingView | Charts | Limits of the free plan, constant offers, support | [Trustpilot](https://www.trustpilot.com/review/tradingview.com): 71 % one star of 1,854, score withheld there; [Apple](https://apps.apple.com/us/app/id1205990992): 4.8 of 437,000 |
| TrendSpider | Help, getting started | Hard to learn, pushy offers | [4.8 of 1,018](https://www.trustpilot.com/review/trendspider.com) |
| Altrady | Quick help, bots, order handling | Price for beginners, crowded chart | [4.8 of 417](https://www.trustpilot.com/review/altrady.com) |
| Coinigy | Many exchanges in one place | Bugs in the new version, slow help | [2.2 of 12](https://www.trustpilot.com/review/coinigy.com) |
| 3Commas | Several exchanges in one place | Forced change to the new version, lost bots and history | [3.2 of 1,762](https://uk.trustpilot.com/review/3commas.io) |
| Bitsgap | Help, easy bots | Losses, real results unlike the practice ones | [3.9 of 646](https://uk.trustpilot.com/review/bitsgap.com) |
| Cryptohopper | Help, flexible | Cost, bugs, losses | [3.3 of 365](https://www.trustpilot.com/review/cryptohopper.com) |
| Pionex | Working bots | Frozen money, refused withdrawals | [2.5 of 655](https://www.trustpilot.com/review/Pionex.com) |
| Kraken (all) | Easy, fees of Pro | Frozen money, support | [3.1 of 9,994](https://uk.trustpilot.com/review/kraken.com) |
| Coinbase (all) | Simple, quick | Locked accounts, repeated identity checks | [3.9 of 23,498](https://www.trustpilot.com/review/coinbase.com) |
| Trade Republic | Simple, cheap, interest | Support, transfers, tax papers | [4.7 of 92,293](https://de.trustpilot.com/review/traderepublic.com); [Finanztip](https://www.finanztip.de/erfahrungen/trade-republic/): 71 % negative of 2,013 |
| Interactive Brokers | Many markets, low fees | Hard to use, support | [2.9 of 5,633](https://www.trustpilot.com/review/interactivebrokers.com) |
| MetaTrader 5 | | Freezes, updates that break things | [1.4 of 184](https://au.trustpilot.com/review/metatrader5.com) |
| Freqtrade | Complete, free ([collected posts](https://www.elseboard.com/post/freqtrade-review-what-github-and-reddit-users-are-saying-about-the-automated-trading-bot)) | Public strategies that lose, hard manual | [58,500 stars](https://github.com/freqtrade/freqtrade) on GitHub |
| Hummingbot | | [Open bugs](https://github.com/hummingbot/hummingbot/issues), among them double orders after a lost answer | [21,900 stars](https://github.com/hummingbot/hummingbot) |
| OpenBB | | Its company [gives the software away](https://openbb.co/blog/openbb-belongs-to-everyone/) since August 2026; the workspace lives on [at FINOS](https://www.finos.org/blog/the-agentic-desktop-announcing-finos-workspace) | [77,100 stars](https://github.com/OpenBB-finance/OpenBB) |

What comes back most often: money that cannot be reached, slow help, and new versions that break what people had. The first cannot happen inside Chartaurus, because
the money stays at the exchange. The last one can: row 4 is the answer to it.

### Memory and start time

Nobody names a start time, and few name their memory:

| Product | Memory | Source |
|---|---|---|
| Kraken Desktop | Usually below 1 GB | [Kraken](https://support.kraken.com/articles/how-to-install-kraken-desktop) |
| Interactive Brokers TWS | 8 GB in the computer, 16 GB better | [IBKR](https://www.interactivebrokers.ie/en/trading/tws-requirements.php?nhf=T), seen in search results only |
| TradingView Desktop | 400 to 600 MB | [a blog](https://supa.is/article/tradingview-desktop-app-vs-web-browser-which-version-2026), without saying how it was measured |
| Freqtrade | 2 GB in the computer | [its page](https://github.com/freqtrade/freqtrade) |
| Hummingbot | 4 GB for each instance | [its manual](https://hummingbot.org/client/installation/) |

A fair comparison needs the whole app measured on one computer, the same way for all. That has not been done.

What the four parts added on 2026-12-28 cost, measured in Chromium on a Windows computer:

| Part | Memory | Computing | Network |
|---|---|---|---|
| Buyers and sellers | 48 kB for each chart | 0.2 ms more per picture with candles of usual width, 1.2 ms with thousands in view | Nothing more for coins. BTC perp: about 2 kB a second while it is switched on |
| Busy hours | Only the 31 results are kept | 1 ms, once | About 120 kB, once |
| Own indicator | 48 kB for each step, for example 144 kB for `sma(close, 20) - ema(close, 50)`; the heaviest one tried took 816 kB | 0.1 to 2.7 ms once for 6,000 candles, then at most 0.05 ms for each new price | Nothing |
| Market map | About the same as any other page | Below 0.1 ms to lay out 70 tiles | About 170 kB every two minutes for coins, 150 kB for perps, nothing while hidden |

## What we cannot do, or only with a person's own key

- **Live prices of all US shares**: exchanges charge for them. With a person's own Alpaca key: live prices
  from one exchange (IEX) only ([Alpaca](https://docs.alpaca.markets/docs/market-data-faq)).
- **Futures data (CME)**: costs per person, for example $4 to $16 per month and exchange at
  [NinjaTrader](https://ninjatrader.com/eu/en-de/pricing/).
- **Agency news and analyst forecasts**: licensed text and numbers. We link, we do not copy.
- **Footprint and order book history for shares**: needs paid data. For coins it needs a lot of memory, so
  only the live view is on the list.
- **Finished tax reports**: rules differ by country and change each year. Chartaurus records and exports; a tax
  tool or adviser does the report.
- **Copying other people's trades, or signals for money**: in many countries this needs a licence. Not
  planned.
- **Bots that promise a return**: our studies found no simple rule that held after costs. Not planned as a
  promise, only as a tool with its measured result next to it.

## What others charge

### Trading platforms and bots

| Product | Price as shown | Worth noting |
|---|---|---|
| [3Commas](https://3commas.io/pricing) | $20, $50, $140 per month; $15, $38, $105 when paid yearly (2026-12-28) | Starter: spot only, 2 grid bots, 5 DCA bots. Demo account free |
| [Composer](https://www.composer.trade/pricing) | $0; $10 per month; $32 per month, yearly | Free: one automated strategy, unlimited backtests |
| [QuantConnect](https://www.quantconnect.com/pricing) | Plan prices not readable | Free: unlimited backtests, no live and no paper trading |
| [Freqtrade](https://www.freqtrade.io/en/stable/) | Free, open source | Bot for many coin exchanges, dry run, backtest; needs Docker or Python and 2 GB of memory (recommended) |
| [NinjaTrader](https://ninjatrader.com/eu/en-de/pricing/) (EU) | $0.09 to $0.99 per contract and side, plus exchange, clearing and other fees | Free simulation; $35 per month for an account that logs in but does not trade |
| [MetaTrader 5](https://www.metatrader5.com/en) | Free download | Strategy tester, own language, paid market for robots and signals |
| [Quantower](https://www.quantower.com/pricing) | 70 per month (currency not shown), less for longer terms | Free limited version; outside data costs extra |
| [Bitsgap](https://bitsgap.com/pricing) | $29, $69, $149 per month; $23, $55, $119 when paid yearly (2026-12-28) | Free: trading by hand, 20 practice bots; 7 days of the largest plan to try |
| [Altrady](https://www.altrady.com/pricing) | EUR 28, 50, 90 per month; 20, 35, 63 when paid yearly (2026-12-28) | Free: practice trading, a small scanner |
| Cryptohopper | $29, $69, $129 per month according to [another provider](https://gainium.io/review/cryptohopper); its own page is not readable | |
| Pionex | No subscription, 0.05 % on spot trades according to [a review](https://coinbureau.com/review/pionex/) | An exchange with bots built in |
| Interactive Brokers | US shares: $0, or from $0.005 a share, according to [NerdWallet](https://www.nerdwallet.com/reviews/investing/brokers/interactive-brokers) | Live data mostly costs extra |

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
