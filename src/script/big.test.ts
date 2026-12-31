// Longer scripts the way people publish them, all written for this test:
// structure breaks, order blocks, zigzag, levels, dashboards, profiles.
import { describe, expect, it } from "vitest";
import { BarSeries } from "../trading/bars";
import { compile } from "./compile";
import { Run } from "./run";

const H = 3_600_000;
const market = (n = 1200) => {
  const s = new BarSeries(n + 20);
  let c = 100;
  for (let i = 0; i < n; i++) {
    const o = c;
    c = Math.max(5, o + 2 * Math.sin(i / 17) + 1.5 * Math.sin(i / 5.3) + Math.sin(i * 12.9898) * 1.4);
    s.push({ t: Date.UTC(2026, 0, 1) + i * H, o, c, h: Math.max(o, c) + 0.6 + Math.abs(Math.sin(i * 3.3)), l: Math.min(o, c) - 0.6 - Math.abs(Math.cos(i * 2.1)), v: 50 + 40 * Math.abs(Math.sin(i * 1.7)) });
  }
  return s;
};

export const BIG: Record<string, string> = {
  structure: `//@version=5
indicator("Structure and blocks", "SB", overlay = true, max_lines_count = 200, max_boxes_count = 100, max_labels_count = 200)
int len = input.int(5, "Swing", minval = 2, group = "Structure")
bool showBlocks = input.bool(true, "Blocks", group = "Blocks", inline = "b")
color upC = input.color(color.new(#26a69a, 0), "Up")
color dnC = input.color(#ef5350, "Down")
string mode = input.string("Close", "Broken by", options = ["Close", "Wick"])
type swing
    float price = na
    int bar = na
    bool crossed = false
type block
    box area
    float top
    float btm
    bool bull
    int born
var swing hi = swing.new()
var swing lo = swing.new()
var array<block> blocks = array.new<block>()
var int trend = 0
method mitigated(block b) =>
    b.bull ? low < b.btm : high > b.top
drawBreak(swing s, string txt, color c, bool up) =>
    line.new(s.bar, s.price, bar_index, s.price, color = c, style = line.style_dashed)
    label.new(int(math.avg(s.bar, bar_index)), s.price, txt, color = color(na), textcolor = c, style = up ? label.style_label_down : label.style_label_up, size = size.tiny)
float ph = ta.pivothigh(high, len, len)
float pl = ta.pivotlow(low, len, len)
if not na(ph)
    hi := swing.new(ph, bar_index - len)
if not na(pl)
    lo.price := pl
    lo.bar := bar_index - len
    lo.crossed := false
src = switch mode
    "Close" => close
    => high
srcLow = mode == "Close" ? close : low
if not hi.crossed and not na(hi.price) and src > hi.price
    drawBreak(hi, trend == -1 ? "CHoCH" : "BOS", upC, true)
    hi.crossed := true
    trend := 1
    if showBlocks
        int at = bar_index
        float mn = low
        for i = 1 to math.min(bar_index - hi.bar, 40)
            if low[i] < mn
                mn := low[i]
                at := bar_index - i
        idx = bar_index - at
        blocks.unshift(block.new(box.new(at, high[idx], bar_index, low[idx], border_color = na, bgcolor = color.new(upC, 80)), high[idx], low[idx], true, bar_index))
if not lo.crossed and not na(lo.price) and srcLow < lo.price
    drawBreak(lo, trend == 1 ? "CHoCH" : "BOS", dnC, false)
    lo.crossed := true
    trend := -1
if blocks.size() > 0
    for i = blocks.size() - 1 to 0
        b = blocks.get(i)
        if b.mitigated()
            b.area.delete()
            blocks.remove(i)
        else
            b.area.set_right(bar_index + 5)
if blocks.size() > 12
    blocks.pop().area.delete()
plot(blocks.size(), "Blocks", display = display.data_window)
plot(trend, "Trend", display = display.none)
alertcondition(ta.change(trend) != 0, "Change", "Trend changed")`,

  zigzag: `//@version=6
indicator("Zigzag", overlay = true, max_polylines_count = 10)
int depth = input.int(8, "Depth", minval = 2)
float dev = input.float(1.0, "Move in percent", step = 0.1)
enum Side
    up = "Up"
    down = "Down"
type Leg
    chart.point from
    chart.point to
    Side side
    line ln = na
type Settings
    int depth
    float dev
var Settings cfg = Settings.new(depth, dev)
var legs = array.new<Leg>()
method last(array<Leg> this) =>
    this.size() > 0 ? this.get(this.size() - 1) : na
method extend(Leg this, chart.point p) =>
    this.to := p
    this.ln.set_second_point(p)
    this
method percent(Leg this) => 100 * (this.to.price - this.from.price) / this.from.price
found(float price, Side side) =>
    if not na(price)
        chart.point p = chart.point.from_index(bar_index - depth, price)
        Leg l = legs.last()
        if na(l)
            legs.push(Leg.new(p, p, side, line.new(p, p, color = color.orange, width = 2)))
        else if l.side == side
            if side == Side.up ? price > l.to.price : price < l.to.price
                l.extend(p)
        else if math.abs(price / l.to.price - 1) * 100 >= cfg.dev
            legs.push(Leg.new(l.to, p, side, line.new(l.to, p, color = side == Side.up ? color.green : color.red, width = 2)))
    true
found(ta.pivothigh(depth, depth), Side.up)
found(ta.pivotlow(depth, depth), Side.down)
var polyline pl = na
if barstate.islast and legs.size() > 3
    polyline.delete(pl)
    pts = array.new<chart.point>()
    for leg in legs
        pts.push(leg.to)
    pl := polyline.new(pts, curved = true, line_color = color.gray, line_style = line.style_dotted)
    for [i, leg] in legs
        if i < legs.size() - 5
            continue
        label.new(leg.to, str.format("{0,number,#.##}% {1}", leg.percent(), str.tostring(leg.side)), style = leg.side == Side.up ? label.style_label_down : label.style_label_up)
plot(legs.size())`,

  dashboard: `//@version=5
indicator("Dashboard", overlay = true)
string pos = input.string(position.top_right, "Place", options = [position.top_right, position.bottom_left])
f_state(float v, float a, float b) =>
    [v > a ? "High" : v < b ? "Low" : "Middle", v > a ? color.red : v < b ? color.green : color.gray]
var string[] names = array.from("RSI", "ATR", "Volume", "Trend")
var table t = table.new(pos, 3, names.size() + 1, bgcolor = color.new(color.black, 20), frame_color = color.gray, frame_width = 1, border_width = 1, border_color = color.new(color.gray, 60))
float r = ta.rsi(close, 14)
float a = ta.atr(14)
[m, s, h] = ta.macd(close, 12, 26, 9)
hour4 = request.security(syminfo.tickerid, "240", ta.ema(close, 10))
if barstate.isfirst
    for [i, n] in names
        t.cell(0, i + 1, n, text_color = color.white, text_halign = text.align_left)
    table.merge_cells(t, 0, 0, 2, 0)
if barstate.islast
    [txt, c] = f_state(r, 70, 30)
    table.cell(t, 0, 0, str.upper(syminfo.ticker) + " " + timeframe.period, text_color = color.yellow, text_size = size.large)
    table.cell(t, 1, 1, str.tostring(r, format.mintick), text_color = color.white)
    table.cell(t, 2, 1, txt, text_color = c)
    t.cell(1, 2, str.tostring(a, "#.00"), text_color = color.white, tooltip = "Average range")
    t.cell(1, 3, str.tostring(volume, format.volume), bgcolor = color.new(color.blue, 70), text_color = color.white)
    t.cell(1, 4, h > 0 ? "▲" : "▼", text_color = h > 0 ? color.lime : color.red)
barcolor(h > 0 and h[1] <= 0 ? color.yellow : na)
plot(r)
plot(nz(hour4))`,

  profile: `//@version=5
indicator("Profile", overlay = true, max_boxes_count = 500, max_bars_back = 500)
int look = input.int(200, "Candles")
int rows = input.int(24, "Rows")
var box[] bars = array.new_box()
var line poc = line.new(na, na, na, na, color = color.red, extend = extend.right)
if barstate.islast
    while array.size(bars) > 0
        box.delete(array.shift(bars))
    float top = ta.highest(high, 200)
    float bot = ta.lowest(low, 200)
    float step = (top - bot) / rows
    float[] vol = array.new_float(rows, 0.0)
    for i = 0 to look - 1
        for k = 0 to rows - 1
            lo = bot + k * step
            if high[i] >= lo and low[i] < lo + step
                array.set(vol, k, array.get(vol, k) + volume[i] / math.max(1, (high[i] - low[i]) / step))
    float most = array.max(vol)
    int at = array.indexof(vol, most)
    for k = 0 to rows - 1
        w = int(array.get(vol, k) / most * 60)
        array.push(bars, box.new(bar_index - look, bot + (k + 1) * step, bar_index - look + w, bot + k * step, border_color = color.new(color.gray, 70), bgcolor = color.new(k == at ? color.red : color.blue, 70)))
    line.set_xy1(poc, bar_index - look, bot + (at + 0.5) * step)
    line.set_xy2(poc, bar_index, bot + (at + 0.5) * step)
plot(array.size(bars))
plot(line.get_y2(poc))`,

  levels: `//@version=4
study("Lines of the day", overlay=true, max_lines_count=100)
show = input(true, title="Show", type=input.bool)
var float dh = na
var float dl = na
var line lh = na
var line ll = na
new = change(time("D")) != 0
dh := new ? high : max(nz(dh, high), high)
dl := new ? low : min(nz(dl, low), low)
if new and show
    lh := line.new(bar_index, dh, bar_index + 1, dh, color=color.green, width=2)
    ll := line.new(bar_index, dl, bar_index + 1, dl, color=color.red, width=2)
    label.new(bar_index, dh, tostring(dh, "#.##"), style=label.style_none, textcolor=color.green)
if not na(lh)
    line.set_y1(lh, dh)
    line.set_xy2(lh, bar_index, dh)
    line.set_y1(ll, dl)
    line.set_xy2(ll, bar_index, dl)
    linefill.new(lh, ll, color.new(color.blue, 90))
p1 = plot(sma(close, 20), color=color.blue)
p2 = plot(sma(close, 50), color=color.orange)
fill(p1, p2, color=sma(close, 20) > sma(close, 50) ? color.new(color.green, 80) : color.new(color.red, 80))`,

  heikin: `//@version=5
indicator("Smooth candles", overlay = false)
type ohlc
    float o
    float h
    float l
    float c
smooth(int n) =>
    o = ta.ema(open, n), h = ta.ema(high, n), l = ta.ema(low, n), c = ta.ema(close, n)
    float hc = math.avg(o, h, l, c)
    var float ho = na
    ho := na(ho[1]) ? (o + c) / 2 : (ho[1] + nz(hc[1])) / 2
    ohlc.new(ho, math.max(h, ho, hc), math.min(l, ho, hc), hc)
ohlc x = smooth(10)
plotcandle(x.o, x.h, x.l, x.c, "Smooth", color = x.c > x.o ? color.green : color.red, wickcolor = color.gray, bordercolor = na)
plot(x.c)`,

  regression: `//@version=5
indicator("Channel", overlay = true)
int len = input.int(100)
calc(array<float> y) =>
    int n = y.size()
    float sx = 0, sy = 0.0, sxy = 0.0, sxx = 0.0
    for [i, v] in y
        sx += i, sy += v, sxy += i * v, sxx += i * i
    float slope = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    [slope, (sy - slope * sx) / n]
var float[] win = array.new<float>(0)
win.push(close)
if win.size() > len
    win.shift()
[slope, base] = calc(win)
var line mid = line.new(na, na, na, na, xloc = xloc.bar_time, width = 2)
if barstate.islast
    mid.set_xy1(time[len - 1], base)
    mid.set_xy2(time, base + slope * (win.size() - 1))
plot(base + slope * (win.size() - 1))
plot(ta.linreg(close, len, 0))`,
};

const go = (text: string, s = market()) => {
  const p = compile(text, new Run(s, H), {}, "BTCUSDT");
  const t = performance.now();
  for (let i = 0; i < s.n; i++) p.step(i, null);
  return { p, s, ms: performance.now() - t };
};

describe("longer scripts as people publish them", () => {
  for (const [name, text] of Object.entries(BIG))
    it(name, () => {
      const { p, s } = go(text);
      const end = () => p.plots.map((x) => x.v[s.n - 1]);
      const shapes = () => [...p.run.drawn].map(([k, l]) => `${k}:${l.a.length}`);
      expect(p.plots.some((x) => x.v.some((v) => Number.isFinite(v)))).toBe(true);
      // The newest candle comes again and again: nothing may be counted twice.
      p.step(s.n - 1, null);
      const [a, b] = [end(), shapes()];
      for (let k = 0; k < 4; k++) p.step(s.n - 1, null);
      expect(end()).toEqual(a);
      expect(shapes()).toEqual(b);
    });
  it("the channel is the same as the built-in one", () => {
    const { p, s } = go(BIG.regression);
    expect(p.plots[0].v[s.n - 1]).toBeCloseTo(p.plots[1].v[s.n - 1], 6);
  });
  it("draws what it should", () => {
    const { p } = go(BIG.structure);
    expect(p.run.drawn.get("line")!.a.length).toBeGreaterThan(20);
    expect(p.run.drawn.get("line")!.a.length).toBeLessThanOrEqual(200);
    const z = go(BIG.zigzag).p;
    expect(z.run.drawn.get("polyline")!.a).toHaveLength(1);
    expect(z.run.drawn.get("label")!.a).toHaveLength(5);
    // One filling per pair of lines, however often it is asked for.
    const l = go(BIG.levels).p.run.drawn;
    expect(l.get("linefill")!.a.length).toBeLessThanOrEqual(l.get("line")!.a.length / 2);
    expect(go(BIG.profile).p.plots[0].v[1199]).toBe(24);
  });
  it("stays fast", () => {
    const s = market(20_000);
    for (const [name, text] of Object.entries(BIG)) expect([name, go(text, s).ms < 1500]).toEqual([name, true]);
  });
});
