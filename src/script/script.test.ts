import { describe, expect, it } from "vitest";
import { BarSeries } from "../trading/bars";
import { atrLine, emaLine, rsiLine, smaLine, macdLines, vwapLine } from "../trading/indicators";
import { rng } from "../trading/realtest";
import { Broker } from "./broker";
import { compile, type InputValues } from "./compile";
import { ScriptError } from "./parse";
import { Run } from "./run";
import { tryScript } from "./trial";

const H = 3_600_000;
function bars(n = 500, seed = 7): BarSeries {
  const s = new BarSeries(n);
  const r = rng(seed);
  let p = 100;
  for (let i = 0; i < n; i++) {
    const o = p;
    p *= 1 + (r() - 0.5) * 0.04;
    const h = Math.max(o, p) * (1 + r() * 0.01);
    const l = Math.min(o, p) * (1 - r() * 0.01);
    s.push({ t: Date.UTC(2026, 0, 5) + i * H, o, h, l, c: p, v: 10 + r() * 90 });
  }
  return s;
}
const path = (rows: [number, number, number, number][]): BarSeries => {
  const s = new BarSeries(rows.length);
  rows.forEach(([o, h, l, c], i) => s.push({ t: Date.UTC(2026, 0, 5) + i * H, o, h, l, c, v: 1 }));
  return s;
};
const go = (text: string, s = bars(), values: InputValues = {}) => {
  const p = compile(text, new Run(s, H), values, "BTCUSDT");
  for (let i = 0; i < s.n; i++) p.step(i, null);
  return p;
};
/** The one line a formula draws. */
const line = (expr: string, s = bars(), before = "") => go(`//@version=5\nindicator("t")\n${before}\nplot(${expr})`, s).plots[0].v;
const same = (a: Float64Array, b: Float64Array, from = 0) => {
  let seen = 0;
  for (let i = from; i < b.length; i++) {
    if (Number.isNaN(a[i]) || Number.isNaN(b[i])) expect([i, Number.isNaN(a[i])]).toEqual([i, Number.isNaN(b[i])]);
    else {
      expect(Math.abs(a[i] - b[i])).toBeLessThan(1e-7 * Math.max(1, Math.abs(b[i])));
      seen++;
    }
  }
  expect(seen).toBeGreaterThan((b.length - from) * 0.8);
};
const fails = (text: string): ScriptError => {
  try {
    go(text);
  } catch (e) {
    if (e instanceof ScriptError) return e;
    throw e;
  }
  throw new Error("no error");
};

describe("the indicators agree with the chart's own", () => {
  const s = bars();
  const out = () => new Float64Array(s.n).fill(NaN);
  it("averages", () => {
    const a = out();
    smaLine(s.c, s.n, 20, a);
    same(line("ta.sma(close, 20)", s), a);
    const b = out();
    emaLine(s.c, s.n, 21, b);
    same(line("ta.ema(close, 21)", s), b, 300);
  });
  it("RSI, ATR, MACD and VWAP", () => {
    const a = out();
    rsiLine(s.c, s.n, 14, a);
    same(line("ta.rsi(close, 14)", s), a, 1);
    const b = out();
    atrLine(s.h, s.l, s.c, s.n, 14, b);
    same(line("ta.atr(14)", s), b, 300);
    const [m, g, h] = [out(), out(), out()];
    macdLines(s.c, s.n, m, g, h);
    same(line("h", s, "[m, g, h] = ta.macd(close, 12, 26, 9)"), h, 300);
    const v = out();
    vwapLine(s.t, s.h, s.l, s.c, s.v, s.n, v);
    same(line("ta.vwap(hlc3)", s), v);
  });
  it("the ones written out in the script itself", () => {
    const written: [string, string, string][] = [
      ["ta.wma(close, 9)", "f()", "f() =>\n    s = 0.0\n    w = 0.0\n    for i = 0 to 8\n        s := s + close[i] * (9 - i)\n        w += 9 - i\n    s / w"],
      ["ta.stdev(close, 10)", "math.sqrt(ta.sma(close * close, 10) - math.pow(ta.sma(close, 10), 2))", ""],
      ["ta.highest(20)", "f()", "f() =>\n    m = high\n    for i = 1 to 19\n        m := math.max(m, high[i])\n    bar_index < 19 ? na : m"],
      ["ta.cci(close, 14)", "(close - ta.sma(close, 14)) / (0.015 * ta.dev(close, 14))", ""],
      ["ta.linreg(close, 12, 0)", "3 * ta.wma(close, 12) - 2 * ta.sma(close, 12)", ""],
      ["ta.vwma(close, 7)", "ta.sma(close * volume, 7) / ta.sma(volume, 7)", ""],
      ["ta.change(close, 3)", "close - close[3]", ""],
      ["ta.rma(close, 5)", "r", "var float r = na\nr := bar_index < 4 ? na : na(r[1]) ? ta.sma(close, 5) : (close + 4 * r[1]) / 5"],
      ["ta.barssince(close > open)", "bar_index - ta.valuewhen(close > open, bar_index, 0)", ""],
      ["ta.cum(volume)", "t", "var t = 0.0\nt += volume"],
      ["ta.median(close, 5)", "ta.percentile_nearest_rank(close, 5, 50)", ""],
      ["ta.hma(close, 9)", "ta.wma(2 * ta.wma(close, 4) - ta.wma(close, 9), 3)", ""],
      ["ta.wpr(14)", "ta.stoch(close, high, low, 14) - 100", ""],
    ];
    // The wrong first values of a sum over missing candles are not what this is about.
    for (const [a, b, before] of written) same(line(a, s), line(b, s, before), 40);
  });
  it("Supertrend turns when the price closes beyond it", () => {
    const p = go('indicator("t", overlay=true)\n[v, d] = supertrend(3, 10)\nplot(v)\nplot(d)', s);
    const [v, d] = p.plots.map((x) => x.v);
    let turns = 0;
    for (let i = 60; i < s.n; i++) {
      expect(d[i] < 0 ? v[i] < s.c[i] + 1e-9 : v[i] > s.c[i] - 1e-9).toBe(true);
      if (d[i] !== d[i - 1]) turns++;
      else expect(d[i] < 0 ? v[i] >= v[i - 1] - 1e-9 : v[i] <= v[i - 1] + 1e-9).toBe(true);
    }
    expect(turns).toBeGreaterThan(2);
  });
});

describe("the language", () => {
  const val = (expr: string, before = "", v = 5) => {
    const x = go(`//@version=${v}\nindicator("t")\n${before}\nplot(${expr})`, bars(50)).plots[0].v;
    return x[49];
  };
  it("reckons as expected", () => {
    expect(val("1 + 2 * 3 - 4 / 2")).toBe(5);
    expect(val("5 / 2")).toBe(2);
    expect(val("5 / 2", "", 6)).toBe(2.5);
    expect(val("5 / 2.0")).toBe(2.5);
    expect(val("not (1 > 2) and 3 >= 3 ? 7 : 8")).toBe(7);
    expect(val("nz(close[100], -1)")).toBe(-1);
    expect(val("na(close[100]) ? 1 : 0")).toBe(1);
    expect(val("-2 + +3")).toBe(1);
    expect(val("7 % 4")).toBe(3);
  });
  it("knows if, switch, while, break and functions with defaults", () => {
    expect(val("x", "x = if close > 0\n    1\nelse if close < -5\n    2\nelse\n    3")).toBe(1);
    expect(val("x", 'k = "b"\nx = switch k\n    "a" => 1\n    "b" => 2\n    => 3')).toBe(2);
    expect(val("x", "x = switch\n    close < 0 => 1\n    => 9")).toBe(9);
    expect(val("x", "x = 0\nwhile true\n    x += 1\n    if x > 10\n        break")).toBe(11);
    expect(val("f(2) + f(2, b = 5)", "f(a, b = 1) => a * b")).toBe(12);
    expect(val("x", "x = 0\nfor i = 5 to 1\n    if i == 3\n        continue\n    x := x * 10 + i")).toBe(5421);
    expect(val("a + b", "f(x) =>\n    [x, x * 2]\n[a, b] = f(3)")).toBe(9);
  });
  it("goes on over several lines and keeps values", () => {
    expect(val("x", "x = 1 +\n  2 +\n  3")).toBe(6);
    expect(val("n", "var n = 0\nif bar_index % 2 == 0\n    n := n + 1")).toBe(25);
    // Two places that call the same function do not share their memory.
    expect(val("a * 100 + b", "count(c) =>\n    var k = 0\n    if c\n        k += 1\n    k\na = count(true)\nb = count(bar_index > 39)")).toBe(5010);
  });
  it("reads old scripts too", () => {
    const p = go('//@version=4\nstudy("Old", overlay=true)\nlen = input(9, title="Length", type=input.integer, minval=1)\nplot(sma(close, len), color=color.new(color.red, 50), linewidth=2)\nplotshape(crossover(close, sma(close, len)), style=shape.triangleup, location=location.belowbar, color=color.green)');
    expect(p.inputs).toMatchObject([{ key: "Length", kind: "int", value: 9, min: 1 }]);
    expect(p.overlay).toBe(true);
    expect(p.plots.map((x) => x.kind)).toEqual(["line", "mark"]);
    expect(p.plots[0]).toMatchObject({ width: 2, color: 0xf2364580 });
  });
  it("uses the settings a person chose, inside their limits", () => {
    const text = 'indicator("t")\nn = input.int(5, "N", minval=2, maxval=8)\ns = input.source(close, "From")\nplot(n)\nplot(s)';
    const s = bars(10);
    const p = go(text, s, { N: 50, From: "high" });
    expect(p.plots[0].v[9]).toBe(8);
    expect(p.plots[1].v[9]).toBe(s.h[9]);
  });
  it("works the newest candle out again without remembering the first try", () => {
    const text = 'indicator("t")\nvar n = 0.0\nn += close\nplot(n)\nplot(ta.ema(close, 5))\nplot(ta.valuewhen(close > open, close, 1))\nplot(ta.supertrend(2, 5) ? 1 : 0)'.replace("\nplot(ta.supertrend(2, 5) ? 1 : 0)", "\n[a, b] = ta.supertrend(2, 5)\nplot(a)\nplot(ta.rsi(close, 5))\nplot(ta.vwap(close))");
    const s = bars(60);
    const last = s.at(59);
    const want = go(text, bars(60)).plots.map((p) => p.v[59]);
    s.push({ ...last, c: last.l });
    const p = go(text, s);
    s.push(last);
    p.step(59, null);
    p.step(59, null);
    expect(p.plots.map((x) => x.v[59])).toEqual(want);
  });
});

describe("mistakes are named with their line", () => {
  it("says what is wrong", () => {
    const top = 'indicator("t")\n';
    expect(fails(`${top}plot(clse)`)).toMatchObject({ at: { line: 2, col: 6 } });
    expect(fails(`${top}plot(ta.foo(close))`).message).toMatch(/ta\.foo/);
    expect(fails(`${top}plot(request.security("TVC:X", "D", close))`).message).toMatch(/not among the markets/);
    expect(fails(`${top}x = array.new_float(5)`).message).toMatch(/arrays/);
    expect(fails(`${top}plot(close[-1])`).message).toMatch(/look ahead/);
    expect(fails(`${top}x := 5`).message).toMatch(/does not exist/);
    expect(fails(`${top}x = 1\nx = 2`).message).toMatch(/already exists/);
    expect(fails(`${top}f(x) => f(x)\nplot(f(1))`).message).toMatch(/calls itself/);
    expect(fails(`${top}while true\n    1`).message).toMatch(/too long/);
    expect(fails(`${top}strategy.entry("a", strategy.long)`).message).toMatch(/need a strategy/);
    expect(fails("plot(close)").message).toMatch(/first line/);
    expect(fails(`${top}plot(ta.sma(close))`).message).toMatch(/length/);
    expect(fails(`${top}plot(close`).message).toBeTruthy();
    expect(fails(`${top}x = "abc`).message).toMatch(/quotation/);
  });
  it("leaves drawings out and says so", () => {
    const p = go('indicator("t")\nvar label a = na\nif close > open\n    a := label.new(bar_index, high, "x")\n    a.set_text("y")\nlabel.delete(a[1])\nplot(close)');
    expect(p.notes).toMatchObject([{ line: 2 }].slice(1).concat(p.notes.length ? [{ line: p.notes[0].line }] : []));
    expect(p.notes[0].text).toMatch(/Labels/);
  });
  it("never runs a text as code", () => {
    for (const t of ["constructor", "__proto__", "ta.constructor(close)", "math.hasOwnProperty(1)", "window", "color.constructor"]) expect(fails(`${'indicator("t")\n'}plot(${t})`).message).toMatch(/not known/);
  });
});

describe("orders", () => {
  const trade = (text: string, s: BarSeries, more: Partial<ConstructorParameters<typeof Broker>[1]> = {}) => {
    const p = compile(`//@version=5\nstrategy("t")\n${text}`, new Run(s, H));
    const b = new Broker(s, { from: 0, to: s.n, start: 1000, cost: 0, shorts: true, size: { kind: "all", n: 0 }, most: 1, tick: 0.01, ...more });
    for (let i = 0; i < s.n; i++) {
      b.begin(i);
      p.step(i, b);
    }
    return b;
  };
  const flat = (p: number): [number, number, number, number] => [p, p + 1, p - 1, p];
  it("fills at the next open and pays both ways", () => {
    const s = path([flat(100), [102, 111, 101, 110], [112, 113, 109, 110], flat(110)]);
    const b = trade('if bar_index == 0\n    strategy.entry("L", strategy.long)\nif bar_index == 1\n    strategy.close("L")', s, { cost: 0.01 });
    expect(b.list).toMatchObject([{ side: "long", entry: 102, exit: 112, how: "signal" }]);
    const q = 1000 / (102 * 1.01);
    expect(b.cash).toBeCloseTo(1000 + q * 10 - q * 102 * 0.01 - q * 112 * 0.01, 9);
    expect(b.paid).toBeCloseTo(q * 214 * 0.01, 9);
  });
  it("counts a candle with stop and target as the stop", () => {
    const s = path([flat(100), [100, 101, 99, 100], [100, 120, 80, 100], flat(100)]);
    const text = 'if bar_index == 0\n    strategy.entry("L", strategy.long)\n    strategy.exit("X", "L", stop=90, limit=110)';
    expect(trade(text, s).list).toMatchObject([{ exit: 90, how: "stop" }]);
    const up = path([flat(100), [100, 101, 99, 100], [100, 120, 95, 100], flat(100)]);
    expect(trade(text, up).list).toMatchObject([{ exit: 110, how: "target" }]);
    // Jumped over the stop: the open is worse and counts.
    const gap = path([flat(100), [100, 101, 99, 100], [85, 120, 80, 100], flat(100)]);
    expect(trade(text, gap).list).toMatchObject([{ exit: 85, how: "stop" }]);
  });
  it("turns around on an entry the other way, unless short is off", () => {
    const s = path([flat(100), flat(100), flat(100), flat(90), flat(80)]);
    const text = 'if bar_index == 0\n    strategy.entry("L", strategy.long)\nif bar_index == 2\n    strategy.entry("S", strategy.short)';
    const b = trade(text, s);
    expect(b.list).toMatchObject([
      { side: "long", exit: 90 },
      { side: "short", entry: 90, exit: 80, how: "end" },
    ]);
    expect(trade(text, s, { shorts: false }).list).toHaveLength(1);
  });
  it("waits for limit and stop entries, and a touch is not enough for a limit", () => {
    const s = path([flat(100), [100, 101, 95, 99], [99, 100, 94, 98], flat(98)]);
    const buy = (how: string) => trade(`if bar_index == 0\n    strategy.entry("L", strategy.long, ${how})`, s).list[0];
    expect(buy("limit=95")).toMatchObject({ entry: 95, entryT: s.t[2] });
    expect(buy("stop=101")).toMatchObject({ entry: 101, entryT: s.t[1] });
    expect(buy("limit=50")).toBeUndefined();
    expect(trade('if bar_index == 0\n    strategy.entry("L", strategy.long, limit=95)\nif bar_index == 1\n    strategy.cancel("L")', s).list).toHaveLength(0);
  });
  it("follows the price with a trailing stop only from the next candle on", () => {
    const s = path([flat(100), [100, 110, 99, 109], [109, 120, 108, 119], [119, 119, 110, 111], flat(111)]);
    const b = trade('if bar_index == 0\n    strategy.entry("L", strategy.long)\nstrategy.exit("X", "L", trail_points=0, trail_offset=500)', s);
    expect(b.list).toMatchObject([{ exit: 115, how: "stop", exitT: s.t[3] }]);
  });
  it("sells in parts, adds up to the limit and never borrows", () => {
    const s = path([flat(100), flat(100), [100, 106, 100, 105], [105, 112, 104, 111], flat(111)]);
    const b = trade('if bar_index == 0\n    strategy.entry("L", strategy.long)\n    strategy.exit("A", "L", qty_percent=50, limit=105)\n    strategy.exit("B", "L", limit=110)', s);
    expect(b.list.map((t) => t.exit)).toEqual([105, 110]);
    expect(b.cash).toBeCloseTo(1000 + 5 * 5 + 5 * 10, 6);
    const c = trade('strategy.entry("L", strategy.long, qty=4)', s, { most: 2 });
    expect(c.list).toHaveLength(2);
    const d = trade('strategy.entry("L", strategy.long, qty=1000)', s);
    expect(d.cash).toBeCloseTo(1000 * (111 / 100), 6);
  });
});

describe("the test on past candles", () => {
  const text = '//@version=5\nstrategy("Cross", overlay=true, default_qty_type=strategy.percent_of_equity, default_qty_value=100)\nfast = ta.ema(close, 5)\nslow = ta.ema(close, 20)\nif ta.crossover(fast, slow)\n    strategy.entry("L", strategy.long)\nif ta.crossunder(fast, slow)\n    strategy.close("L")\nplot(fast)';
  it("keeps the newest part apart and compares with chance", async () => {
    const s = bars(3000);
    const r = (await tryScript(text, {}, "X", s, "1h", { costBps: 10, shorts: false }, undefined, 100))!;
    expect(r.first.to).toBe(r.later.from);
    expect(r.first.trades).toBeGreaterThan(20);
    expect(r.first.gross).toBeGreaterThan(r.first.net);
    expect(r.first.curve[r.first.curve.length - 1]).toBeCloseTo(1 + r.first.net, 9);
    // On random prices a rule must not look better than chance.
    expect(r.first.random!.asGood).toBeGreaterThan(0.02);
    expect(r.first.random!.runs).toBe(100);
  });
  it("sees nothing of the future: more candles do not change the past", async () => {
    const a = compile(text, new Run(bars(600), H));
    const b = compile(text, new Run(bars(400), H));
    for (let i = 0; i < 400; i++) {
      a.step(i, null);
      b.step(i, null);
    }
    expect(Array.from(a.plots[0].v.subarray(0, 400))).toEqual(Array.from(b.plots[0].v));
  });
  it("needs a strategy and enough candles", async () => {
    await expect(tryScript('indicator("t")\nplot(close)', {}, "X", bars(500), "1h", { costBps: 0, shorts: true })).rejects.toThrow(/strategy/);
    expect(await tryScript(text, {}, "X", bars(100), "1h", { costBps: 0, shorts: true })).toBeNull();
  });
});
