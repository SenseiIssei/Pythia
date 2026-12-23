# Day trading tools

Pythia's tools for trading by hand: a live chart, a position calculator, a practice
mode on past days and, step by step, the rest of what day traders usually pay for. They are free, need no account and no key, and run on the person's own
device. They show and calculate. Nothing on these pages places an order.

They do not promise a profit. Our own tests found no day trading rule that earned its costs (see
[What our tests found](#what-our-tests-found)), and the app says so next to the tools.

## Compared with paid tools

Prices and limits as shown on the official pages on 2026-12-23. Several pages showed holiday discounts
that day, so the normal price can be higher. "Per month, yearly" means the monthly price when paying for
a year. Product names belong to their owners; Pythia is not connected to any of them.

| What people pay for | Examples and price | Pythia today | Free for everyone possible? |
|---|---|---|---|
| Live candle chart, indicators, drawings | [TradingView](https://www.tradingview.com/pricing/): EUR 12.95 to 199.95 per month, yearly; 2 to 50 indicators per chart by plan | **Yes**, page Chart: 1 minute to 1 day, volume, VWAP, EMA 9 and 21, SMA 50, RSI, MACD, ATR, seven drawing tools, shortcuts | Yes for coins, and for perps on shares, indices, metals and currencies |
| Position size with costs | Usually part of a journal or a chart add-on | **Yes**, page Position size and on the chart | Yes, it is arithmetic |
| Replay of past days | [TradingView](https://www.tradingview.com/pricing/) minute replay from the second plan (180 days) up; [FX Replay](https://www.fxreplay.com/pricing): $15 to $35 per month | **Yes**, page Practice trading: any past day candle by candle, with practice money and costs | Yes, as far back as the exchange gives candles away: years for coins, the last 5000 candles of each length for perps |
| Scanner for movers and breakouts | [Trade Ideas](https://www.trade-ideas.com/pricing/): $127 or $254 per month, free tier 15 minutes late; [TrendSpider](https://trendspider.com/pricing/): $43 to $66 per month, yearly, on sale | Missing, planned | Yes for coins and perps. The whole US share market live: no, that data costs money |
| Trading journal | [TradeZella](https://www.tradezella.com/pricing): $35 or $59 per month; [TraderSync](https://tradersync.com/pricing/): $29.95 to $79.95; [Tradervue](https://www.tradervue.com/site/pricing): $29.95 or $49.95; [Edgewonk](https://edgewonk.com/pricing): $197 per year | Missing, planned. The existing Journal page is the engine's own log | Yes, stored on the person's device |
| Alerts on price and indicators | [TradingView](https://www.tradingview.com/pricing/): 3 to 1000 price alerts by plan | Partly: the engine already posts to Telegram, Discord and Slack; not yet from the chart | Yes while Pythia is running. Alerts with the computer off need a server of one's own |
| Test of an idea on history | Part of several plans above | Partly: the Backtest page uses made-up prices, the lab in `research/` uses real ones | Yes |
| Order book map, footprint | [Bookmap](https://bookmap.com/pricing/): free for coins, $39 to $199 per month otherwise, data extra | Missing, not planned for now | Coins only, and it needs a lot of memory and data |
| Live US shares from the exchanges | Extra fee at nearly every tool | Missing | Not for free. With a person's own Alpaca key: live prices of one exchange (IEX) only |
| Ideas from other people, social feed | Part of several tools | Missing, not planned | Not a goal |

## Plan

Order by use per trade, and by what the next part needs from the one before.

1. **Chart.** Everything else is shown on it. Done.
2. **Position calculator.** Needed for every single trade, says honestly what costs do, and is the order
   ticket for practice mode. Done. It moved ahead of the scanner for that reason.
3. **Practice mode.** Replay a past day candle by candle and trade it with practice money and real costs.
   Done.
4. **Scanner.** Breakouts, unusual volume, opening range. After practice, because a scanner makes people
   trade more, and more trades mean more costs.
5. **Trading journal.** Practice trades go in by themselves, other trades by file; evaluation by time of
   day, setup and mistake.
6. **Alerts** from the chart and the scanner, over the channels in [ALERTS.md](ALERTS.md).

Chart patterns are found by the lab, not by the chart. The chart shows them (format below).

## Where the prices come from

The app window asks the exchange directly, without a key and without a server of ours in between. Only
sources whose terms allow this for every person are built in. This is our reading of the terms, not
legal advice; links were read on 2026-12-23.

| Source | Used for | Terms |
|---|---|---|
| Binance public market data (`data-api.binance.vision`, `data-stream.binance.vision`) | Coins, spot | [Dataset terms v1.1, 2026-12-21](https://data.binance.vision/Binance_Vision-Terms_of_Use.pdf): personal use including own trading is allowed with attribution; no redistribution and no commercial product. They name the data site "and associated endpoints"; that this covers the market data address is our reading |
| Hyperliquid public API (`api.hyperliquid.xyz`) | Perps on coins, shares, indices, metals, currencies | [API docs](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api): open without a key, 1200 weight per minute and address. No separate data licence was found. The [website terms](https://app.hyperliquid.xyz/terms) exclude people in some places, among them the US, from trading there |

Because of the Binance terms this part of Pythia must stay free and non-commercial, and it must not pass
the prices on to others.

Left out, because their terms do not allow an app for other people without a contract or a consent:
[Coinbase](https://www.coinbase.com/legal/market_data), Kraken (EEA terms, sections 11.1 and 11.5) and
OKX (API agreement, section 9.4). Bybit's terms have not been read yet.

A perp on a share is a contract that follows the share price. It trades day and night, can differ from
the stock exchange price, and does not make anyone a shareholder. The app says this where such a market
is chosen.

## What our tests found

- **Coins** ([daytrade_dt1](../research/lab/results/daytrade_dt1.md)): 164 rules on 379 perps, judged on
  January 2025 to June 2026. None passed. The median rule made about zero before costs and lost 10.7
  basis points (0.107 %) per trade after them. A round trip costs about 12 basis points.
- **US shares** ([daytrade_eq2](../research/lab/results/daytrade_eq2.md)): 41 large companies, 2024 to
  mid 2026. None passed, and none beat holding the S&P 500 fund.
- **Candle patterns** ([candles](../research/lab/results/candles.md)): 74 patterns. None held on data it
  had not seen.

## How the numbers are worked out

- **VWAP** starts again at 00:00 UTC, also for perps on shares, because they trade around the clock.
- **RSI and ATR** use Wilder's smoothing over 14 candles, **MACD** is 12, 26, 9.
- **Position size** = what the account may lose, divided by the loss per unit at the stop, costs of both
  sides included. The stop is always charged as an order at once, also when the entry was a waiting one.
- **Fees** come from `config/costs.json`, the file the engine uses; Hyperliquid's are those of the lab's
  day trading study. On Hyperliquid's markets for shares, indices and metals the
  [fee differs per market](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees), so the
  calculator asks people to look it up. All of them can be typed over.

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

## Pattern format

The Chart page opens a JSON file (Advanced, "Patterns from a file", at most 50 patterns). Either a list
or `{"patterns": [...]}`:

```json
{
  "patterns": [
    {
      "id": "BTCUSDT-5m-double-bottom-1798000000000",
      "name": "Double bottom",
      "direction": "up",
      "complete": true,
      "start": 1798000000000,
      "end": 1798012000000,
      "points": [
        { "t": 1798000000000, "p": 47010.5 },
        { "t": 1798006000000, "p": 47320.0 },
        { "t": 1798012000000, "p": 47005.0 }
      ],
      "lines": [
        { "role": "neckline", "a": { "t": 1798000000000, "p": 47320.0 }, "b": { "t": 1798012000000, "p": 47320.0 } }
      ],
      "tested": { "cases": 1240, "hitRate": 0.49, "note": "No edge after costs" }
    }
  ]
}
```

| Field | Needed | Meaning |
|---|---|---|
| `name` | yes | What a person reads |
| `points` | yes, 1 to 20 | The turning points in order; `t` in milliseconds since 1970 (UTC), `p` the price |
| `id` | no | Stable name of this find |
| `direction` | no | `up`, `down` or `none` (the default) |
| `complete` | no | `false` or missing means still forming, drawn dashed |
| `start`, `end` | no | Default: first and last point |
| `lines` | no, up to 6 | Extra lines, with a `role` such as `neckline`, `support`, `resistance` |
| `tested` | no | How this kind did in the tests: number of `cases`, `hitRate` from 0 to 1, a short `note` |

Entries that do not fit are left out; they never break the chart. The reader is
[`src/trading/patterns.ts`](../src/trading/patterns.ts).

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
