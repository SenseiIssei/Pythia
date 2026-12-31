# Scripts

Write your own indicators and strategies on the **Scripts** page, or paste ones you already have. Chartaurus reads a part of Pine Script, version 3 to 6. The reader and everything that runs a script were written anew for Chartaurus; nothing was taken from anybody else's code.

Pine Script is a trademark of TradingView, Inc. Chartaurus has no connection with TradingView. Whoever wrote a script decides what you may do with it, so look at its licence before you copy one.

## How it works

- The chart follows while you type, a third of a second after the last key. A mistake is named with its line, and the chart keeps the last version that worked.
- Inputs of the script become fields under the editor.
- "Show it on the Trade page" draws a script on every chart there, up to four at once.
- A strategy shows where it would have gone in and out. **Nothing in a script sends an order**, neither with practice money nor with real money.
- "Test it on past prices" runs a strategy with real costs, compares it with simply holding and with 500 runs that trade at random moments, and keeps the newest 30 % hidden until you ask for them.

Scripts stay on your device and are part of the backup under Settings.

## What works

| Part | What |
| --- | --- |
| Language | variables, `var`, `varip`, `:=`, `+=`, `?:`, `if`, `switch`, `for ... to`, `while`, functions with default values, several values at once, `[1]` for earlier candles, lines that go on |
| Prices and time | `open`, `high`, `low`, `close`, `volume`, `hl2`, `hlc3`, `ohlc4`, `time`, `hour`, `dayofweek`, `timestamp`, sessions, `barstate`, `syminfo`, `timeframe` |
| Averages | `sma`, `ema`, `rma`, `wma`, `hma`, `vwma`, `alma`, `swma`, `linreg`, `vwap` |
| Movement | `rsi`, `macd`, `stoch`, `cci`, `cmo`, `mfi`, `tsi`, `wpr`, `mom`, `roc`, `change`, `dmi`, `obv`, `accdist` |
| Range | `atr`, `tr`, `bb`, `bbw`, `kc`, `supertrend`, `sar`, `stdev`, `variance`, `dev`, `median`, `range`, `percentrank`, `correlation` |
| Finding things | `highest`, `lowest`, `pivothigh`, `pivotlow`, `cross`, `crossover`, `crossunder`, `rising`, `falling`, `barssince`, `valuewhen`, `cum` |
| Drawing | `plot` in all common styles, `plotshape`, `plotchar`, `hline`, `bgcolor` |
| Orders | `strategy.entry`, `order`, `exit` with stop, target and trailing stop, `close`, `close_all`, `cancel` |

## What is left out, with a note

Labels, lines, boxes and tables, fillings between lines, coloured candles, alerts and `strategy.risk`. The rest of the script runs.

## What does not work yet

Other markets or candle lengths inside a script (`request.security`), lists (arrays, maps, matrices), libraries, own types and methods. The page says so and names the line.

## Where results can differ

- The history loaded is shorter than elsewhere. Averages that remember everything, like `ema` and `rsi`, need some candles to settle.
- An order is filled at the start of the next candle at the earliest. A candle that touches stop and target counts as the stop. A waiting purchase needs the price to go through it.
- The costs you choose replace what the script says about fees. Nothing is borrowed, whatever the script asks for. Without a size in the script, each trade uses the whole account.
- Hours and days are counted in UTC.

## Limits

60,000 letters a script, 20 scripts, 2 million steps a candle. A loop that never ends is stopped and named. A script can compute and draw, and nothing else: no network, no files, no accounts, no keys. Its text is never run as program code.
