import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { READ_MS, Reading, type Read } from "./reading";

const read = (c: number, picked = false): Read => ({ bar: { t: 0, o: c, h: c, l: c, c, v: 1 }, prev: null, r: { i: 0, picked, values: {}, formulas: [], scripts: [] } });

describe("the numbers above the chart", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  it("draws a few times a second however many trades come, and ends on the last one", () => {
    const x = new Reading();
    const drawn: number[] = [];
    x.subscribe(() => drawn.push(x.get()!.bar.c));
    for (let i = 1; i <= 100; i++) {
      x.set(read(i));
      vi.advanceTimersByTime(10);
    }
    vi.advanceTimersByTime(READ_MS);
    expect(drawn[0]).toBe(1);
    expect(drawn.length).toBeLessThanOrEqual(1000 / READ_MS + 1);
    expect(drawn.at(-1)).toBe(100);
    // Nothing left running.
    expect(vi.getTimerCount()).toBe(0);
  });

  it("shows the candle under the pointer, and an empty chart, at once", () => {
    const x = new Reading();
    x.set(read(1));
    x.set(read(2));
    x.set(read(3, true));
    expect(x.get()!.bar.c).toBe(3);
    x.set(null);
    expect(x.get()).toBeNull();
    vi.advanceTimersByTime(READ_MS);
    expect(x.get()).toBeNull();
  });

  it("leaves no timer behind when the chart goes away", () => {
    const x = new Reading();
    x.set(read(1));
    x.set(read(2));
    x.stop();
    expect(vi.getTimerCount()).toBe(0);
    expect(x.get()!.bar.c).toBe(1);
  });
});
