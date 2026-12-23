import { describe, expect, it } from "vitest";
import { BarSeries, validBar, type Bar } from "./bars";

const bar = (t: number, c = 10): Bar => ({ t, o: c, h: c + 1, l: c - 1, c, v: 5 });

describe("BarSeries", () => {
  it("replaces the newest candle, appends newer ones and drops older ones", () => {
    const s = new BarSeries(8);
    expect(s.push(bar(100)).change).toBe("append");
    expect(s.push(bar(100, 12)).change).toBe("update");
    expect(s.c[0]).toBe(12);
    expect(s.push(bar(200)).change).toBe("append");
    expect(s.push(bar(100, 99)).change).toBe("none");
    expect(s.n).toBe(2);
  });

  it("never grows past its cap and says how many fell off the front", () => {
    const s = new BarSeries(16);
    for (let i = 1; i <= 16; i++) s.push(bar(i));
    expect(s.push(bar(17))).toEqual({ change: "append", shifted: 2 });
    expect(s.n).toBe(15);
    expect(s.t[0]).toBe(3);
    expect(s.t[s.n - 1]).toBe(17);
  });

  it("puts older candles in front, the closest ones first when space is short", () => {
    const s = new BarSeries(6);
    for (const t of [50, 60, 70]) s.push(bar(t));
    expect(s.prepend([10, 20, 30, 40, 50].map((t) => bar(t)))).toBe(3);
    expect([...s.t]).toEqual([20, 30, 40, 50, 60, 70]);
    expect(s.prepend([bar(5)])).toBe(0);
  });

  it("refuses candles that cannot be one", () => {
    expect(validBar({ t: 1, o: 1, h: 0.5, l: 0.4, c: 1, v: 0 })).toBe(false);
    expect(validBar({ t: 1, o: 1, h: 2, l: 0, c: 1, v: 0 })).toBe(false);
    expect(validBar({ t: NaN, o: 1, h: 2, l: 1, c: 1, v: 0 })).toBe(false);
    expect(validBar({ t: 1, o: 1, h: 2, l: 1, c: 1, v: NaN })).toBe(false);
    expect(validBar(bar(1))).toBe(true);
  });

  it("finds the candle a moment falls in", () => {
    const s = new BarSeries(8);
    for (const t of [10, 20, 40]) s.push(bar(t));
    expect([5, 10, 19, 20, 39, 40, 99].map((t) => s.indexAt(t))).toEqual([-1, 0, 0, 1, 1, 2, 2]);
  });
});
