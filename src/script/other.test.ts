import { describe, expect, it } from "vitest";
import { BarSeries } from "../trading/bars";
import { TF_MS, type MarketRef } from "../trading/feeds";
import { compile } from "./compile";
import { EXAMPLES, EXAMPLE_NAMES } from "./examples";
import type { Obj } from "./heap";
import { gather, lengthOf, marketOf, type Others } from "./other";
import { Run } from "./run";

const H = 3_600_000;
const T0 = Date.UTC(2026, 0, 1);
const BTC: MarketRef = { source: "binance", symbol: "BTCUSDT" };
const HEAD = "//@version=6\nindicator(\"t\", overlay = true)\n";

function hours(n: number, seed = 0): BarSeries {
  const s = new BarSeries(n + 5);
  let c = 100 + seed;
  for (let i = 0; i < n; i++) {
    const o = c;
    c = Math.max(20, c + Math.sin((i + seed) / 7) * 2 + Math.cos(i * 1.7) * 1.5);
    s.push({ t: T0 + i * H, o, h: Math.max(o, c) + 1, l: Math.min(o, c) - 1, c, v: 10 + (i % 7) });
  }
  return s;
}
const cut = (s: BarSeries, n: number) => {
  const c = new BarSeries(n + 5);
  for (let i = 0; i < n; i++) c.push(s.at(i));
  return c;
};
/** Hours put together to candles of `ms`, the newest one maybe unfinished, as an exchange gives them. */
function joined(s: BarSeries, ms: number): BarSeries {
  const c = new BarSeries(s.n + 1);
  for (let i = 0; i < s.n; i++) {
    const t = Math.floor(s.t[i] / ms) * ms;
    const b = s.at(i);
    const k = c.n - 1;
    c.push(k >= 0 && c.t[k] === t ? { t, o: c.o[k], h: Math.max(c.h[k], b.h), l: Math.min(c.l[k], b.l), c: b.c, v: c.v[k] + b.v } : { ...b, t });
  }
  return c;
}
/** Everything from the hours of the chart itself, as read at the end of its newest candle. */
const from =
  (s: BarSeries, eth?: BarSeries): Others =>
  (w) =>
    gather(joined(w.market.symbol === "BTCUSDT" ? s : eth!, TF_MS[w.len.base]), w, s.t[s.n - 1] + H);
const run = (text: string, s: BarSeries, eth?: BarSeries) => {
  const p = compile(HEAD + text, new Run(s, H), {}, "BTC/USDT", { market: BTC, others: from(s, eth) });
  for (let i = 0; i < s.n; i++) p.step(i, null);
  return p;
};
const line = (text: string, s: BarSeries, eth?: BarSeries, k = 0) => [...run(text, s, eth).plots[k].v.slice(0, s.n)];
const all = hours(24 * 8);

describe("candles of another length", () => {
  it("gives the last finished day, not the running one", () => {
    const v = line('plot(request.security(syminfo.tickerid, "D", close))', all);
    expect(v.slice(0, 23).every(Number.isNaN)).toBe(true);
    expect(v[23]).toBe(all.c[23]);
    expect(v[47]).toBe(all.c[47]);
    expect(v[70]).toBe(all.c[47]);
    expect(v[71]).toBe(all.c[71]);
  });

  it("looking ahead shows the day as far as it was known", () => {
    const text = 'plot(request.security(syminfo.tickerid, "D", high, lookahead = barmerge.lookahead_on))';
    const v = line(text, all);
    for (const i of [24, 30, 47]) expect(v[i]).toBe(Math.max(...all.h.slice(24, i + 1)));
    const y = line('plot(request.security(syminfo.tickerid, "D", close[1], lookahead = barmerge.lookahead_on))', all);
    for (const i of [48, 60, 71]) expect(y[i]).toBe(all.c[47]);
    expect(line('plot(request.security(syminfo.tickerid, "D", open, lookahead = barmerge.lookahead_on))', all)[50]).toBe(all.o[48]);
  });

  const SCRIPTS: Record<string, string> = {
    plain: 'plot(request.security(syminfo.tickerid, "240", ta.ema(close, 5)))',
    ahead: 'plot(request.security(syminfo.tickerid, "240", ta.ema(close, 5) + ta.highest(high, 3), lookahead = barmerge.lookahead_on))',
    tuple: '[a, b] = request.security(syminfo.tickerid, "D", [high[1], low[1]], lookahead = barmerge.lookahead_on)\nplot(a - b)',
    gaps: 'plot(nz(request.security(syminfo.tickerid, "240", close, barmerge.gaps_on), -1))',
    smooth: 'plot(request.security(ticker.heikinashi(syminfo.tickerid), "240", close))',
    kept: 'var float top = 0\ntop := math.max(top * 0.99, high)\nx = ta.sma(top, 2)\nplot(request.security(syminfo.tickerid, "240", x, lookahead = barmerge.lookahead_on))',
    other: 'plot(request.security("ETHUSDT", "240", ta.rsi(close, 4)) + request.security("ETHUSDT", "60", close))',
    otherAhead: 'plot(request.security("ETHUSDT", "240", close[1] + open, lookahead = barmerge.lookahead_on))',
    nested: 'f(t) => request.security(syminfo.tickerid, t, ta.sma(close, 2))\nplot(request.security(syminfo.tickerid, "120", f("240")))',
  };
  // The one thing that matters most: what is shown for a candle is what was
  // shown when that candle was the newest one. Nothing comes from later.
  for (const [name, text] of Object.entries(SCRIPTS))
    it(`knows nothing of the future: ${name}`, () => {
      const eth = hours(24 * 8, 5);
      const full = line(text, all, eth);
      expect(full.filter(Number.isFinite).length).toBeGreaterThan(80);
      for (let n = 50; n <= all.n; n += 1) {
        const v = line(text, cut(all, n), cut(eth, n));
        if (v[n - 1] !== full[n - 1] && !(Number.isNaN(v[n - 1]) && Number.isNaN(full[n - 1]))) throw new Error(`${name}: candle ${n - 1} showed ${v[n - 1]}, later ${full[n - 1]}`);
      }
    });

  it("works out names, functions, settings and own values on the other candles", () => {
    const text = `len = input.int(3, "Length")
src = input.source(close, "Source")
avg = ta.sma(src, len)
pull(tf, x) => request.security(syminfo.tickerid, tf, x)
twice(x, k) =>
    y = x * k
    request.security(syminfo.tickerid, "240", y)
plot(request.security(syminfo.tickerid, "240", avg))
plot(pull("240", ta.sma(close, 3)))
plot(twice(avg, 2) / 2)`;
    const [a, b, c] = [0, 1, 2].map((k) => line(text, all, undefined, k));
    const four = Array.from({ length: 24 * 2 }, (_, k) => all.c[k * 4 + 3]);
    expect(a[103]).toBeCloseTo((four[23] + four[24] + four[25]) / 3, 9);
    a.forEach((v, i) => {
      if (Number.isNaN(v)) return;
      expect(b[i]).toBeCloseTo(v, 9);
      expect(c[i]).toBeCloseTo(v, 9);
    });
  });

  it("works the newest candle out again without counting twice", () => {
    const s = cut(all, 100);
    const p = compile(`${HEAD}n = ta.cum(1)\nplot(request.security(syminfo.tickerid, "240", n * 1000 + close, lookahead = barmerge.lookahead_on))`, new Run(s, H), {}, "BTC/USDT", { market: BTC, others: from(s) });
    for (let i = 0; i < s.n; i++) p.step(i, null);
    const first = p.plots[0].v[99];
    p.step(99, null);
    p.step(99, null);
    expect(p.plots[0].v[99]).toBe(first);
    s.push({ ...s.at(99), c: 55, l: 50 });
    p.step(99, null);
    expect(p.plots[0].v[99] % 1000).toBeCloseTo(55, 9);
  });

  it("says what it cannot do, with the line", () => {
    const wrong = (text: string) => {
      try {
        run(text, all);
      } catch (e) {
        return `${(e as { at: { line: number } }).at.line}: ${(e as Error).message}`;
      }
      return "";
    };
    expect(wrong('plot(request.security("TVC:DXY", "D", close))')).toMatch(/^3: TVC:DXY is not among/);
    expect(wrong('plot(request.security("", "15", close))')).toMatch(/shorter candles/);
    expect(wrong('plot(request.security("", "D", close[-1]))')).toMatch(/look ahead/);
    expect(wrong('x = 1.0\nplot(request.security("", "D", x))\nx := close')).toMatch(/changed again/);
    expect(line('plot(nz(request.security("TVC:DXY", "D", close, ignore_invalid_symbol = true), 7))', all)[5]).toBe(7);
  });

  it("asks for every series once and waits for it", () => {
    const p = compile(`${HEAD}plot(request.security("ETHUSDT", "D", close))\nplot(request.security("ETHUSDT", "D", open))\nplot(request.security("BTCUSD", "W", open))`, new Run(all, H), {}, "BTC/USDT", { market: BTC });
    expect(p.wants.map((w) => w.key)).toEqual(["binance:ETHUSDT D", "binance:BTCUSDT W"]);
    expect(p.waits).toBe(true);
    p.step(0, null);
    expect(p.plots[0].v[0]).toBeNaN();
  });
});

describe("names of lengths and markets", () => {
  it("reads lengths", () => {
    const at = (t: string, d: number) => new Date(lengthOf(t)!.end(lengthOf(t)!.no(d))).toISOString();
    const d = Date.UTC(2026, 11, 30, 13);
    expect(at("60", d)).toBe("2026-12-30T14:00:00.000Z");
    expect(at("D", d)).toBe("2026-12-31T00:00:00.000Z");
    expect(at("W", d)).toBe("2027-01-04T00:00:00.000Z");
    expect(at("M", d)).toBe("2027-01-01T00:00:00.000Z");
    expect(at("3M", Date.UTC(2026, 1, 3))).toBe("2026-04-01T00:00:00.000Z");
    expect(lengthOf("120")!.base).toBe("1h");
    expect(lengthOf("1440")!.text).toBe("D");
    for (const t of ["", "S", "15S", "x", "0"]) expect(lengthOf(t)).toBeNull();
  });
  it("reads markets", () => {
    const m = (t: string) => {
      const x = marketOf(t);
      return x && `${x.market.source}:${x.market.symbol}${x.like ? " like" : ""}`;
    };
    expect(m("BINANCE:ETHUSDT")).toBe("binance:ETHUSDT");
    expect(m("COINBASE:BTCUSD")).toBe("binance:BTCUSDT like");
    expect(m("BINANCE:SOLUSDT.P")).toBe("hyperliquid:SOL like");
    expect(m("NASDAQ:AAPL")).toBe("alpaca:AAPL");
    expect(m("SPY")).toBe("alpaca:SPY");
    expect(m("CRYPTOCAP:BTC.D")).toBeNull();
    expect(m("SP:SPX")).toBeNull();
  });
});

describe("the example scripts", () => {
  const long = hours(24 * 40);
  const drawn = (p: ReturnType<typeof run>, kind: string) => (p.run.drawn.get(kind)?.a ?? []) as Obj[];
  it("draw a result on real candles, without a gap in a table", () => {
    EXAMPLES.forEach((text, i) => {
      const p = compile(text, new Run(long, H), {}, "BTC/USDT", { market: BTC, others: from(long) });
      for (let k = 0; k < long.n; k++) p.step(k, null);
      const cells = drawn(p, "table").flatMap((t) => [...(t.get("cells") as unknown as { m: Map<number, Obj> }).m.values()].map((c) => String(c.get("text"))));
      expect(cells.filter((x) => /NaN/.test(x)), EXAMPLE_NAMES[i]).toEqual([]);
      if (EXAMPLE_NAMES[i] === "Overview table") expect(cells).toHaveLength(8);
      if (EXAMPLE_NAMES[i] === "Highs and lows with boxes") expect(drawn(p, "box").length).toBeLessThanOrEqual(6);
    });
  });
});
