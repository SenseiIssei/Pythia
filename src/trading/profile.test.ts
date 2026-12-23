import { describe, expect, it } from "vitest";
import { BarSeries, type Bar } from "./bars";
import { SHARE, volumeProfile } from "./profile";

const series = (...bars: [l: number, h: number, v: number][]) => {
  const s = new BarSeries(100);
  bars.forEach(([l, h, v], i) => s.push({ t: (i + 1) * 60_000, o: l, h, l, c: h, v } as Bar));
  return s;
};

describe("volume by price", () => {
  it("spreads a candle over its own range and loses nothing", () => {
    const p = volumeProfile(series([100, 104, 8], [102, 102, 5]), 0, 1, 100, 110, new Float64Array(10));
    expect([...p.vol]).toEqual([2, 2, 7, 2, 0, 0, 0, 0, 0, 0]);
    expect(p.top).toBe(2);
  });

  it("shares a candle that ends inside a step by how far it reaches", () => {
    const p = volumeProfile(series([100.5, 102, 3]), 0, 0, 100, 104, new Float64Array(4));
    expect([...p.vol]).toEqual([1, 2, 0, 0]);
  });

  it("counts only the candles asked for", () => {
    const s = series([100, 101, 4], [105, 106, 9], [100, 101, 4]);
    expect(volumeProfile(s, 1, 1, 100, 110, new Float64Array(10)).top).toBe(5);
    expect(volumeProfile(s, -5, 99, 100, 110, new Float64Array(10)).vol.reduce((a, b) => a + b, 0)).toBeCloseTo(17, 9);
  });

  it("finds the range with 70 % around the busiest price", () => {
    const s = series([100.1, 100.2, 1], [101.1, 101.2, 5], [102.1, 102.2, 10], [103.1, 103.2, 3], [104.1, 104.2, 1]);
    const p = volumeProfile(s, 0, 4, 100, 105, new Float64Array(5));
    expect([p.from, p.top, p.to]).toEqual([1, 2, 2]);
    expect(p.vol.slice(p.from, p.to + 1).reduce((a, b) => a + b, 0)).toBeGreaterThanOrEqual(SHARE * 20);
  });

  it("stays empty without volume, uses the buffer again", () => {
    const buf = new Float64Array(3);
    buf.fill(9);
    const p = volumeProfile(series([100, 101, 0]), 0, 0, 100, 103, buf);
    expect([p.top, ...p.vol]).toEqual([-1, 0, 0, 0]);
    expect(volumeProfile(series([100, 100, 1]), 0, 0, 100, 100, buf).top).toBe(-1);
  });
});
