// Scripts to start from. Simple textbook rules, to show the language. None of
// them is a way to earn money, and the test on past prices shows that quickly.

// i18n: data
export const EXAMPLE_NAMES = ["Two averages", "Breakout with a stop", "RSI with levels", "Supertrend", "Bands and back", "Highs and lows with boxes", "Overview table"];

/** In the order of their names. */
// i18n: keep
export const EXAMPLES = [
  `//@version=5
strategy("Two averages", overlay=true)

fast = ta.ema(close, input.int(20, "Fast", minval=2))
slow = ta.ema(close, input.int(50, "Slow", minval=3))

if ta.crossover(fast, slow)
    strategy.entry("Buy", strategy.long)
if ta.crossunder(fast, slow)
    strategy.close("Buy")

plot(fast, "Fast", color=color.blue)
plot(slow, "Slow", color=color.orange)
`,
  `//@version=5
strategy("Breakout with a stop", overlay=true)

length = input.int(40, "Candles to look back", minval=5)
width = input.float(3, "Stop distance in ATR", minval=0.5, step=0.5)

top = ta.highest(high, length)[1]
atr = ta.atr(14)

var float stop = na
if strategy.position_size == 0
    stop := close - width * atr
else
    // The stop only ever moves up.
    stop := math.max(stop, close - width * atr)

if close > top and strategy.position_size == 0
    strategy.entry("Buy", strategy.long)
strategy.exit("Stop", "Buy", stop=stop)

plot(top, "High", color=color.gray)
plot(strategy.position_size > 0 ? stop : na, "Stop", color=color.red)
`,
  `//@version=5
indicator("RSI with levels")

length = input.int(14, "Length", minval=2)
low = input.int(30, "Low level")
high_level = input.int(70, "High level")

value = ta.rsi(close, length)
tint = value > high_level ? color.red : value < low ? color.green : color.purple

plot(value, "RSI", color=tint, linewidth=2)
hline(30, "Low")
hline(70, "High")
bgcolor(value < low ? color.new(color.green, 88) : na)
`,
  `//@version=5
indicator("Supertrend", overlay=true)

factor = input.float(3.0, "Factor", minval=0.5, step=0.5)
length = input.int(10, "Length", minval=1)

[line, direction] = ta.supertrend(factor, length)
up = direction < 0

plot(up ? line : na, "Up", color=color.teal, linewidth=2)
plot(up ? na : line, "Down", color=color.red, linewidth=2)
plotshape(ta.change(direction) < 0, "Turns up", shape.triangleup, location.belowbar, color.teal)
plotshape(ta.change(direction) > 0, "Turns down", shape.triangledown, location.abovebar, color.red)
`,
  `//@version=5
strategy("Bands and back", overlay=true)

length = input.int(20, "Length", minval=5)
width = input.float(2.0, "Width", minval=0.5, step=0.1)

[middle, upper, lower] = ta.bb(close, length, width)

if ta.crossover(close, lower)
    strategy.entry("Buy", strategy.long)
if close > middle
    strategy.close("Buy")

plot(middle, "Middle", color=color.gray)
plot(upper, "Upper", color=color.blue)
plot(lower, "Lower", color=color.blue)
`,
  `//@version=5
indicator("Highs and lows with boxes", overlay=true, max_boxes_count=50)

length = input.int(10, "Candles on each side", minval=2)
keep = input.int(6, "Boxes to keep", minval=1, maxval=40)

type zone
    box area
    float edge
    bool top

var zones = array.new<zone>()
atr = ta.atr(14)

add(float p, bool top) =>
    tint = top ? color.red : color.green
    inner = top ? p - atr / 2 : p + atr / 2
    zones.push(zone.new(box.new(bar_index - length, math.max(p, inner), bar_index, math.min(p, inner), border_color=tint, bgcolor=color.new(tint, 85)), p, top))
    if zones.size() > keep
        zones.shift().area.delete()

high_here = ta.pivothigh(length, length)
low_here = ta.pivotlow(length, length)
if not na(high_here)
    add(high_here, true)
if not na(low_here)
    add(low_here, false)

// A box grows until the price closes beyond it.
for z in zones
    if z.top ? close <= z.edge : close >= z.edge
        z.area.set_right(bar_index)
`,
  `//@version=5
indicator("Overview table", overlay=true)

length = input.int(50, "Average", minval=5)
average = ta.sma(close, length)
atr = ta.atr(14)
[day_average, day_rsi] = request.security(syminfo.tickerid, "D", [ta.sma(close, 20), ta.rsi(close, 14)])

var board = table.new(position.top_right, 2, 4, border_width=1)

row(int at, string name, string value, color tint) =>
    table.cell(board, 0, at, name, text_color=color.gray, text_size=size.small)
    table.cell(board, 1, at, value, text_color=tint, text_size=size.small)

if barstate.islast
    row(0, "Average", close > average ? "above" : "below", close > average ? color.green : color.red)
    row(1, "Day average", close > day_average ? "above" : "below", close > day_average ? color.green : color.red)
    row(2, "Day RSI", str.tostring(day_rsi, "#.0"), color.blue)
    row(3, "ATR", str.tostring(atr / close * 100, "#.00") + " %", color.blue)

plot(average, "Average", color=color.orange)
`,
];

// i18n: keep
export const EMPTY = `//@version=5
indicator("My line", overlay=true)

plot(ta.sma(close, 20), "Average", color=color.blue)
`;
