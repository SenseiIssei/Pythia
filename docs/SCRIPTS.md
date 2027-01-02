# Scripts

Write your own indicators and strategies on the **Scripts** page, or paste ones you already have. Chartaurus reads a part of Pine Script, version 3 to 6. The reader and everything that runs a script were written anew for Chartaurus; nothing was taken from anybody else's code.

Pine Script is a trademark of TradingView, Inc. Chartaurus has no connection with TradingView. Whoever wrote a script decides what you may do with it, so look at its licence before you copy one.

## How it works

- The chart follows while you type, a third of a second after the last key. A mistake is named with its line, and the chart keeps the last version that worked.
- Inputs of the script become fields under the editor.
- "Show it on the Trade page" draws a script on every chart there, up to four at once.
- A strategy shows where it would have gone in and out. **Nothing in a script sends an order**, neither with practice money nor with real money.
- "Test it on past prices" runs a strategy with real costs, compares it with simply holding and with 500 runs that trade at random moments, and keeps the newest 30 % hidden until you ask for them.
- On the AI Signals page a script can go along to the four AI roles. They get its values, not its text.

## In a terminal

`chartaurus script my.pine BTCUSDT --tf 4h` runs a script without the app, `--watch` says after every finished candle what it shows, and `chartaurus roles BTCUSDT --script my.pine` gives its values to the four AI roles. All commands are in [the guide of the command line](../cli/README.md).

It is the same code as in the app, packed into `server/src/scripts.js` by `npm run scripts:terminal` and run by QuickJS inside `pythia-server`. A script has no network, no files and two minutes. Candles come from Binance or from a file; `request.security` reads markets of Binance only. Lines, boxes, labels and tables are not shown.

Scripts stay on your device and are part of the backup under Settings.

## What works

| Part | What |
| --- | --- |
| Language | variables, `var`, `varip`, `:=`, `+=`, `?:`, `if`, `switch`, `for ... to`, `for ... in`, `while`, functions with default values, several values at once, `[1]` for earlier candles, lines that go on |
| Own types | `type` with fields and default values, `Name.new()`, `copy()`, `method`, the same method for several types |
| Lists | `array`, `map` and `matrix` with their functions, also written as methods; `str.*` for texts |
| Other markets and lengths | `request.security` with a market, a candle length and any expression, also Heikin Ashi candles |
| Prices and time | `open`, `high`, `low`, `close`, `volume`, `hl2`, `hlc3`, `ohlc4`, `time`, `hour`, `dayofweek`, `timestamp`, sessions, `barstate`, `syminfo`, `timeframe` |
| Averages | `sma`, `ema`, `rma`, `wma`, `hma`, `vwma`, `alma`, `swma`, `linreg`, `vwap` |
| Movement | `rsi`, `macd`, `stoch`, `cci`, `cmo`, `mfi`, `tsi`, `wpr`, `mom`, `roc`, `change`, `dmi`, `obv`, `accdist` |
| Range | `atr`, `tr`, `bb`, `bbw`, `kc`, `kcw`, `supertrend`, `sar`, `stdev`, `variance`, `dev`, `median`, `mode`, `range`, `percentrank`, `correlation`, `cog`, `rci` |
| Finding things | `highest`, `lowest`, `pivothigh`, `pivotlow`, `cross`, `crossover`, `crossunder`, `rising`, `falling`, `barssince`, `valuewhen`, `cum` |
| Drawing | `plot` in all common styles, `plotshape`, `plotchar`, `plotcandle`, `plotbar`, `hline`, `fill`, `bgcolor`, `barcolor`; `line`, `label`, `box`, `polyline`, `linefill` and `table` |
| Orders | `strategy.entry`, `order`, `exit` with stop, target and trailing stop, `close`, `close_all`, `cancel` |

## Other markets and candle lengths

`request.security("BINANCE:ETHUSDT", "D", close)` reads another market or a longer candle. Two things matter:

- **No look ahead.** On past candles a script sees a longer candle only once it was over, whatever `lookahead` says. Results on past prices are therefore often worse than elsewhere, and closer to what would have happened.
- **The market has to be among those of Chartaurus.** Coins come from Binance, `.P` names from Hyperliquid, US shares through your Alpaca key, currencies, gold and silver (`OANDA:EURUSD`, `TVC:GOLD`) through your Tiingo key, and shares from Frankfurt, London and Toronto (`XETR:SAP`, `LSE:TSCO`, `TSX:SHOP`), days only, through your Alpha Vantage key. Where another exchange stands in, the page says so. Indices like `TVC:DXY` are missing.

## What is left out, with a note

Joined cells in tables, alerts and `strategy.risk`. The rest of the script runs.

## What does not work yet

Libraries (`import`, `library`), fillings with a colour gradient, candles inside a candle (`request.security_lower_tf`), `request.financial` and the other `request` functions besides `security`. The page says so and names the line.

## Where results can differ

- The history loaded is shorter than elsewhere. Averages that remember everything, like `ema` and `rsi`, need some candles to settle.
- An order is filled at the start of the next candle at the earliest. A candle that touches stop and target counts as the stop. A waiting purchase needs the price to go through it.
- The costs you choose replace what the script says about fees. Nothing is borrowed, whatever the script asks for. Without a size in the script, each trade uses the whole account.
- Hours and days are counted in UTC.

## Limits

60,000 letters a script, 20 scripts, 2 million steps a candle, 50 lines, labels and boxes each at a time, up to 500 where the script asks for more (the oldest go first). A loop that never ends is stopped and named. A script can compute and draw, and nothing else: no network, no files, no accounts, no keys. Its text is never run as program code.
