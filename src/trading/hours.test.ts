import { describe, expect, it, vi } from "vitest";
import type { Bar } from "./bars";
import { ENOUGH, busyTimes, extremes, readHours } from "./hours";

const H = 3_600_000;
// A Monday, 00:00 in the reader's own time.
const MON = new Date(2026, 5, 1).getTime();
const bar = (t: number, range: number, v = 10): Bar => ({ t, o: 100, h: 100 * (1 + range), l: 100, c: 100, v });

describe("usual hours", () => {
  it("finds the busy hour and day in local time, whatever one wild hour did", () => {
    const bars: Bar[] = [];
    for (let k = 0; k < 24 * 7 * 11; k++) {
      const d = new Date(MON + k * H);
      bars.push(bar(MON + k * H, (d.getHours() === 15 ? 0.02 : 0.01) + (d.getDay() === 5 ? 0.005 : 0), d.getHours() === 3 ? 1 : 10));
    }
    bars[3] = bar(bars[3].t, 5);
    const b = busyTimes(bars, MON + 1e12)!;
    expect(b.hours[15].move).toBeCloseTo(0.02, 10);
    expect(b.hours[3].move).toBeCloseTo(0.01, 10);
    expect(b.hours[15].n).toBe(77);
    expect(extremes(b.hours, "move")!.most).toBe(15);
    expect(extremes(b.hours, "traded")!.least).toBe(3);
    expect(b.hours[0].traded).toBeCloseTo(1000, 6);
    // Monday first: Friday is the fifth.
    expect(extremes(b.days, "move")!.most).toBe(4);
  });
  it("leaves out the hour under way and says when there is too little", () => {
    const few = Array.from({ length: 24 * (ENOUGH - 1) }, (_, k) => bar(MON + k * H, 0.01));
    expect(busyTimes(few, MON + 1e12)!.hours[0].move).toBeNaN();
    expect(extremes(busyTimes(few, MON + 1e12)!.hours, "move")).toBeNull();
    expect(busyTimes([bar(MON, 0.01)], MON + H - 1)).toBeNull();
    expect(busyTimes([], MON)).toBeNull();
  });
  it("reads two pages, the older one in front and nothing twice", async () => {
    const read = vi.fn().mockResolvedValueOnce([bar(5 * H, 0.01), bar(6 * H, 0.01)]).mockResolvedValueOnce([bar(4 * H, 0.01), bar(5 * H, 0.01)]);
    const got = await readHours({ source: "binance", symbol: "BTCUSDT" }, undefined, read);
    expect(got.map((b) => b.t / H)).toEqual([4, 5, 6]);
    expect(read.mock.calls[1][2]).toBe(5 * H);
  });
});
