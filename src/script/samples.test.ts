// Whole scripts in the styles people really use (version 3 to 6), written for
// this test. They must run from the first candle to the last.

import { describe, expect, it } from "vitest";
import { BarSeries } from "../trading/bars";
import { Broker } from "./broker";
import { compile } from "./compile";
import { gather } from "./other";
import { Run } from "./run";

const SAMPLES: Record<string, string> = {
v6strat: `//@version=6
strategy("MACD v6", "M", overlay = false, initial_capital = 10000, default_qty_type = strategy.percent_of_equity, default_qty_value = 50, commission_type = strategy.commission.percent, commission_value = 0.1, pyramiding = 0, calc_on_every_tick = false, process_orders_on_close = false)
// Inputs
int fastLen = input.int(12, "Fast", minval = 1, maxval = 200, group = "MACD")
int slowLen = input.int(26, "Slow", minval = 1, group = "MACD")
string maType = input.string("EMA", "MA", options = ["EMA", "SMA", "RMA"])
float slPct = input.float(2.0, "SL %") / 100
float tpPct = input.float(4.0, "TP %") / 100
bool longsOnly = input.bool(false, "Only long")
start = input.time(timestamp("1 Jan 2020"), "From")
ma(float s, simple int len, string t) =>
    switch t
        "EMA" => ta.ema(s, len)
        "SMA" => ta.sma(s, len)
        => ta.rma(s, len)
macd = ma(close, fastLen, maType) - ma(close, slowLen, maType)
signal = ta.sma(macd, 9)
hist = macd - signal
inRange = time >= start
longC = ta.crossover(macd, signal) and inRange and barstate.isconfirmed
shortC = ta.crossunder(macd, signal) and inRange
if longC
    strategy.entry("L", strategy.long, comment = "go", alert_message = "x")
if shortC and not longsOnly
    strategy.entry("S", strategy.short)
if strategy.position_size > 0
    strategy.exit("XL", from_entry = "L", stop = strategy.position_avg_price * (1 - slPct), limit = strategy.position_avg_price * (1 + tpPct))
else if strategy.position_size < 0
    strategy.exit("XS", from_entry = "S", stop = strategy.position_avg_price * (1 + slPct), limit = strategy.position_avg_price * (1 - tpPct))
hline(0, "Zero", color = color.new(#787B86, 50))
plot(hist, "Hist", style = plot.style_columns, color = hist >= 0 ? (hist[1] < hist ? #26A69A : #B2DFDB) : (hist[1] < hist ? #FFCDD2 : #FF5252))
p1 = plot(macd, "MACD", #2962FF)
p2 = plot(signal, "Signal", #FF6D00)
fill(p1, p2, color.new(color.blue, 90))
var label l = na
if barstate.islast
    l := label.new(bar_index, high, str.format("{0}", macd))`,

ut: `//@version=6
indicator("Structure", overlay = true, max_labels_count = 500)
swing = input.int(10, "Swing")
showH = input(true, "Show")
var float lastHigh = na
var float lastLow = na
var bool trendUp = false
ph = ta.pivothigh(high, swing, swing)
pl = ta.pivotlow(low, swing, swing)
if not na(ph)
    lastHigh := ph
if not na(pl)
    lastLow := pl
bos = ta.crossover(close, lastHigh)
choch = ta.crossunder(close, lastLow)
if bos and not trendUp
    trendUp := true
    label.new(bar_index, high, "BOS", style = label.style_label_down)
    line.new(bar_index[1], lastHigh, bar_index, lastHigh)
if choch and trendUp
    trendUp := false
plot(showH ? lastHigh : na, "H", trendUp ? color.green : color.red, 1, plot.style_linebr)
plotshape(bos, "bos", shape.triangleup, location.belowbar, color.rgb(0, 200, 100), size = size.small)
plotarrow(bos ? 1 : na)`,
grid: `//@version=5
strategy("RSI + trend", overlay=true, pyramiding=3, default_qty_type=strategy.cash, default_qty_value=1000, currency=currency.USD, margin_long=100)
useTrend = input.bool(true, "Trend filter")
emaLen = input.int(200, "EMA", minval=1, maxval=500, step=10)
trendEma = ta.ema(close, emaLen)
rsi = ta.rsi(close, 14)
longCond = ta.crossover(rsi, 30) and (not useTrend or close > trendEma)
strategy.entry("Long", strategy.long, when=longCond)
strategy.close("Long", when=ta.crossunder(rsi, 70), comment="TP")
if (longCond)
    strategy.entry(id="Long2", direction=strategy.long, qty=0.5, limit=close * 0.99)
if (hour(time) == 0)
    strategy.cancel("Long2")
strategy.exit("ts", "Long", trail_points=close * 0.01 / syminfo.mintick, trail_offset=close * 0.01 / syminfo.mintick, loss=500)
profit = strategy.openprofit + strategy.netprofit
wins = strategy.wintrades / math.max(1, strategy.closedtrades)
plot(strategy.equity, "Equity")
plot(profit)
plot(wins)
table t = table.new(position.top_right, 2, 2)
if barstate.islastconfirmedhistory
    table.cell(t, 0, 0, "Win")`,
v3: `//@version=3
study("Old", overlay=true)
len = input(14)
up = change(high)
down = -change(low)
p = rma(tr, len)
plus = fixnan(100 * rma(up > down and up > 0 ? up : 0, len) / p)
plot(plus, color=blue)
plot(sma(close, len), color=red, style=line, linewidth=2)`,
sar: `//@version=5
indicator("Mixed", overlay=false)
psar = ta.sar(0.02, 0.02, 0.2)
[diplus, diminus, adx] = ta.dmi(14, 14)
k = ta.sma(ta.stoch(close, high, low, 14), 3)
d = ta.sma(k, 3)
sum = 0.0
for i = 0 to 9 by 1
    sum += close[i] * (10 - i)
avg = sum / 55
int cnt = 0
while cnt < 3
    cnt += 1
float r = switch
    adx > 25 => 1.0
    adx > 20 =>
        x = adx / 25
        x
    => 0.0
plot(r), plot(k, "K", color.blue), plot(d, "D", color.orange)
hline(80, linestyle=hline.style_dotted), hline(20)
h1 = hline(50)
plot(ta.percentrank(close, 50), color=color.from_gradient(k, 0, 100, color.red, color.green))
pivot = (high[1] + low[1] + close[1]) / 3
newDay = ta.change(time("D")) != 0
var float dayOpen = na
if newDay
    dayOpen := open
plot(dayOpen)
plotcandle(open, high, low, close)
str = str.tostring(close, "#.##") + " x"
isUp = close > open ? "up" : "down"
plot(isUp == "up" ? 1 : -1)
varip int ticks = 0
ticks += 1
plot(syminfo.ticker == "BTCUSDT" ? 1 : 0)
plot(timeframe.isintraday ? timeframe.multiplier : 0)
alert("x", alert.freq_once_per_bar)`,
htf: `//@version=5
indicator("HTF", overlay=true)
d = request.security(syminfo.tickerid, "D", ta.ema(close, 20))
plot(d)`,
arr: `//@version=5
indicator("Arr")
a = array.new_float(0)
array.push(a, close)
plot(array.size(a))`,
};
const NOT_YET: Record<string, string> = { arr: "arrays" };

describe("scripts as people write them", () => {
  const s = new BarSeries(600);
  let c = 100;
  for (let i = 0; i < 600; i++) {
    const o = c;
    c = Math.max(20, c + Math.sin(i / 9) * 2 + Math.cos(i * 1.7) * 1.5);
    s.push({ t: Date.UTC(2026, 0, 1) + i * 3_600_000, o, h: Math.max(o, c) + 1, l: Math.min(o, c) - 1, c, v: 10 + (i % 7) });
  }
  const run = (text: string) => {
    const p = compile(text, new Run(s, 3_600_000), {}, "BTCUSDT", { market: { source: "binance", symbol: "BTCUSDT" }, others: (w) => gather(s, { ...w, len: { ...w.len, base: "1h" } }, Infinity) });
    const b = p.strategy ? new Broker(s, { from: 0, to: s.n, start: p.start, cost: 0, shorts: true, size: p.size, most: p.most, tick: 0.01 }) : null;
    for (let i = 0; i < s.n; i++) {
      b?.begin(i);
      p.step(i, b);
    }
    return { p, b };
  };
  for (const [name, text] of Object.entries(SAMPLES))
    it(name, () => {
      if (NOT_YET[name]) return expect(() => run(text)).toThrow(NOT_YET[name]);
      const { p, b } = run(text);
      expect(p.plots.some((x) => x.v.some((v) => Number.isFinite(v)))).toBe(true);
      if (name === "v6strat") expect(b!.marks.length).toBeGreaterThan(10);
    });
});
