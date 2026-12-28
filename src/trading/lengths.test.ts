import { describe, expect, it } from "vitest";
import { readLengths } from "../components/LengthsSheet";
import { bandLines, smaLine, stochLines } from "./indicators";
import { USUAL, cleanLengths, nameOf } from "./lengths";

const cols = (n: number, k: number) => Array.from({ length: k }, () => new Float64Array(n));

describe("bands and stochastic", () => {
  it("Bollinger Bands match the mean and deviation worked out one by one, also at large prices", () => {
    const n = 400;
    const c = Float64Array.from({ length: n }, (_, i) => 97_000 + Math.sin(i / 7) * 900 + (i % 5) * 3);
    const [mid, up, low] = cols(n, 3);
    bandLines(c, n, 20, 2, mid, up, low);
    expect(mid[18]).toBeNaN();
    for (const i of [19, 200, 399]) {
      const w = [...c.slice(i - 19, i + 1)];
      const m = w.reduce((a, b) => a + b, 0) / 20;
      const d = Math.sqrt(w.reduce((a, b) => a + (b - m) ** 2, 0) / 20);
      expect(mid[i]).toBeCloseTo(m, 6);
      expect(up[i]).toBeCloseTo(m + 2 * d, 5);
      expect(low[i]).toBeCloseTo(m - 2 * d, 5);
    }
  });

  it("the stochastic is the place of the close in the range, smoothed twice", () => {
    const h = [10, 12, 14, 14, 14];
    const l = [8, 9, 10, 10, 10];
    const c = [9, 11, 14, 11, 12];
    const [k, d] = cols(5, 2);
    stochLines(h, l, c, 5, 3, 1, 2, k, d);
    // (14-8)/6, (11-9)/5, (12-10)/4
    expect([...k]).toEqual([NaN, NaN, 100, 40, 50]);
    expect([...d]).toEqual([NaN, NaN, NaN, 70, 45]);
    stochLines([5, 5, 5], [5, 5, 5], [5, 5, 5], 3, 2, 1, 1, k, d);
    expect(k[2]).toBe(50);
  });

  it("an average can begin later in a column", () => {
    const [o] = cols(5, 1);
    smaLine([NaN, NaN, 2, 4, 6], 5, 2, o, 2);
    expect([...o]).toEqual([NaN, NaN, NaN, 3, 5]);
  });
});

describe("lengths of one's own", () => {
  it("fall back to the usual ones where something stored makes no sense", () => {
    expect(cleanLengths(null)).toEqual(USUAL);
    expect(cleanLengths({ rsi: 0, atr: 2.5, ma1: { kind: "x", n: 1e9 }, macd: { fast: 30, slow: 10, signal: 9 }, bands: { n: 1, k: NaN }, stoch: 5 })).toEqual(USUAL);
    expect(cleanLengths({ ...USUAL, rsi: 7, ma2: { kind: "ema", n: 100 } })).toMatchObject({ rsi: 7, ma2: { kind: "ema", n: 100 } });
  });
  it("are named on the chart", () => {
    expect([nameOf("ma1", USUAL), nameOf("bands", USUAL), nameOf("stoch", USUAL), nameOf("vwap", USUAL)]).toEqual(["EMA 50", "Bollinger 20, 2", "Stochastic 14, 3, 3", null]);
  });
  it("say which field does not fit instead of changing it quietly", () => {
    const text = { "ma1.n": "50", "ma2.n": "200", "bands.n": "20", "bands.k": "2,5", "stoch.n": "14", "stoch.smooth": "3", "stoch.d": "3", "macd.fast": "12", "macd.slow": "26", "macd.signal": "9", rsi: "9", atr: "14" };
    const kinds = { ma1: "sma", ma2: "ema" } as const;
    expect(readLengths(text, kinds)).toEqual({ ...USUAL, ma1: { kind: "sma", n: 50 }, ma2: { kind: "ema", n: 200 }, bands: { n: 20, k: 2.5 }, rsi: 9 });
    expect(readLengths({ ...text, rsi: "x" }, kinds)).toEqual({ bad: "rsi" });
    expect(readLengths({ ...text, "macd.fast": "40" }, kinds)).toEqual({ bad: "macd.fast" });
  });
});
