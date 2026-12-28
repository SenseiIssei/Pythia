import { describe, expect, it } from "vitest";
import { atrLine, emaLine, highLine, lowLine, macdLines, rsiKeep, rsiLine, smaLine, vwapLine } from "./indicators";

const run = (n: number, f: (out: Float64Array) => void) => {
  const out = new Float64Array(n);
  f(out);
  return [...out];
};

describe("indicator lines", () => {
  it("SMA and EMA wait for enough candles, then match by hand", () => {
    const x = [1, 2, 3, 4, 8];
    expect(run(5, (o) => smaLine(x, 5, 3, o))).toEqual([NaN, NaN, 2, 3, 5]);
    // seed 2, then k = 0.5: 3, 5.5
    expect(run(5, (o) => emaLine(x, 5, 3, o))).toEqual([NaN, NaN, 2, 3, 5.5]);
  });

  it("highest and lowest look at the last candles only", () => {
    const x = [5, 1, 4, 4, 2, 3];
    expect(run(6, (o) => highLine(x, 6, 3, o))).toEqual([NaN, NaN, 5, 4, 4, 4]);
    expect(run(6, (o) => lowLine(x, 6, 3, o))).toEqual([NaN, NaN, 1, 1, 2, 2]);
    expect(run(6, (o) => highLine(x, 6, 2, o, 1))).toEqual([NaN, NaN, 4, 4, 4, 3]);
  });

  it("go on from where they were with the same numbers as from the start", () => {
    const N = 300;
    const c = Array.from({ length: N }, (_, i) => 100 + Math.sin(i / 7) * 9 + Math.sin(i * 1.3) * 2);
    const h = c.map((x, i) => x + 1 + (i % 3));
    const l = c.map((x, i) => x - 1 - (i % 4));
    const same = (a: Float64Array, b: Float64Array) => a.every((x, i) => (Number.isNaN(b[i]) ? Number.isNaN(x) : Math.abs(x - b[i]) < 1e-9));
    for (const len of [1, 2, 14, 60]) {
      for (const from of [0, 5]) {
        for (const start of [1, from + len - 1, from + len, from + len + 1, N - 1]) {
          const lines = {
            sma: (o: Float64Array, n: number, at: number) => smaLine(c, n, len, o, from, at),
            ema: (o: Float64Array, n: number, at: number) => emaLine(c, n, len, o, from, at),
            high: (o: Float64Array, n: number, at: number) => highLine(c, n, len, o, from, at),
            low: (o: Float64Array, n: number, at: number) => lowLine(c, n, len, o, from, at),
            atr: (o: Float64Array, n: number, at: number) => atrLine(h, l, c, n, len, o, at),
          };
          for (const [name, f] of Object.entries(lines)) {
            const whole = new Float64Array(N);
            const parts = new Float64Array(N);
            f(whole, N, 0);
            f(parts, start, 0);
            f(parts, N, start);
            expect(same(parts, whole), `${name} ${len} from ${from} at ${start}`).toBe(true);
          }
        }
        const keep = rsiKeep();
        const whole = new Float64Array(N);
        const parts = new Float64Array(N);
        rsiLine(c, N, len, whole, from);
        for (const n of [3, 40, 41, 41, 200, N]) rsiLine(c, n, len, parts, from, keep);
        expect(same(parts, whole), `rsi ${len} from ${from}`).toBe(true);
      }
    }
  });

  it("RSI matches Wilder's published example", () => {
    // The usual 14 day example; both values worked out separately with exact fractions.
    const c = [44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4245, 45.8433, 46.0826, 45.8931, 46.0328, 45.614, 46.282, 46.282, 46.0028];
    const r = run(c.length, (o) => rsiLine(c, c.length, 14, o));
    expect(r[13]).toBeNaN();
    expect(r[14]).toBeCloseTo(70.5328, 3);
    expect(r[15]).toBeCloseTo(66.3186, 3);
  });

  it("RSI is 100 on a pure rise, 0 on a pure fall and 50 on no move", () => {
    const up = Array.from({ length: 20 }, (_, i) => 1 + i);
    expect(run(20, (o) => rsiLine(up, 20, 14, o))[19]).toBe(100);
    expect(run(20, (o) => rsiLine([...up].reverse(), 20, 14, o))[19]).toBe(0);
    expect(run(20, (o) => rsiLine(new Array(20).fill(3), 20, 14, o))[19]).toBe(50);
  });

  it("ATR counts the gap from the last close", () => {
    const h = [10, 10, 20];
    const l = [8, 8, 19];
    const c = [9, 9, 19];
    // true ranges 2, 2, 11 (20 - 9): seed 2, then (2 + 11) / 2
    expect(run(3, (o) => atrLine(h, l, c, 3, 2, o))).toEqual([NaN, 2, 6.5]);
  });

  it("MACD is the gap of its two averages, and its histogram the gap to the signal", () => {
    const n = 60;
    const c = Array.from({ length: n }, (_, i) => 100 + Math.sin(i / 5) * 4 + i * 0.1);
    const line = new Float64Array(n);
    const sig = new Float64Array(n);
    const hist = new Float64Array(n);
    macdLines(c, n, line, sig, hist);
    const f = run(n, (o) => emaLine(c, n, 12, o));
    const s = run(n, (o) => emaLine(c, n, 26, o));
    expect(line[24]).toBeNaN();
    expect(line[25]).toBeCloseTo(f[25] - s[25], 10);
    expect(sig[32]).toBeNaN();
    expect(sig[33]).toBeCloseTo([...line.slice(25, 34)].reduce((a, b) => a + b, 0) / 9, 10);
    expect(hist[59]).toBeCloseTo(line[59] - sig[59], 10);
  });

  it("VWAP weighs by volume and starts again at 00:00 UTC", () => {
    const D = 86_400_000;
    const p = [10, 20, 50, 70];
    const out = run(4, (o) => vwapLine([D, D + 1, 2 * D, 2 * D + 1], p, p, p, [1, 3, 0, 2], 4, o));
    expect(out).toEqual([10, 17.5, 50, 70]);
  });
});
