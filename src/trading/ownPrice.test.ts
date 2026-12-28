import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ownPriceText } from "../components/OwnPriceLine";
import { watchOwnPrice } from "./ownPrice";

const doc = { visibilityState: "visible", l: new Set<() => void>(), addEventListener: (_: string, f: () => void) => doc.l.add(f), removeEventListener: (_: string, f: () => void) => doc.l.delete(f) };

describe("the price at the own exchange", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    doc.visibilityState = "visible";
    vi.stubGlobal("document", doc);
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("is asked for once however many look, not while the page is hidden, and never after the last one left", async () => {
    const read = vi.fn(async () => ({ venue: "kraken", symbol: "BTC/USD", bid: 99, ask: 101 }));
    const [a, b] = [vi.fn(), vi.fn()];
    const offA = watchOwnPrice("m", false, "usd", a, read);
    const offB = watchOwnPrice("m", false, "usd", b, read);
    await vi.advanceTimersByTimeAsync(10);
    expect(read).toHaveBeenCalledTimes(1);
    expect(a.mock.lastCall![0]).toMatchObject({ bid: 99 });
    expect(b.mock.lastCall![0]).toMatchObject({ bid: 99 });
    offA();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(read).toHaveBeenCalledTimes(2);
    doc.visibilityState = "hidden";
    await vi.advanceTimersByTimeAsync(60_000);
    expect(read).toHaveBeenCalledTimes(2);
    doc.visibilityState = "visible";
    doc.l.forEach((f) => f());
    await vi.advanceTimersByTimeAsync(10);
    expect(read).toHaveBeenCalledTimes(3);
    offB();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(read).toHaveBeenCalledTimes(3);
    expect(doc.l.size).toBe(0);
  });

  it("goes away when the exchange stops answering, instead of standing there old", async () => {
    let ok = true;
    const got = vi.fn();
    const off = watchOwnPrice("m2", false, "usd", got, async () => {
      if (!ok) throw new Error("down");
      return { venue: "kraken", symbol: "BTC/USD", bid: 99, ask: 101 };
    });
    await vi.advanceTimersByTimeAsync(10);
    expect(got.mock.lastCall![0]).not.toBeNull();
    ok = false;
    await vi.advanceTimersByTimeAsync(10_000);
    expect(got.mock.lastCall![0]).toBeNull();
    off();
  });
});

it("a difference is named with its direction, a tiny one is not made to look important", () => {
  const own = { venue: "kraken", symbol: "BTC/USD", bid: 100.1, ask: 100.3, atMs: 1 };
  expect(ownPriceText(own, 100, "usd", 1)).toMatchObject({ far: true, text: expect.stringContaining("0.20 % above the chart") });
  expect(ownPriceText(own, 100.5, "usd", 1)!.text).toContain("below the chart");
  expect(ownPriceText(own, 100.21, "usd", 1)).toMatchObject({ far: false });
  // Euros are compared in dollars.
  expect(ownPriceText({ ...own, bid: 90, ask: 90 }, 99, "eur", 1.1)).toMatchObject({ far: false });
  expect(ownPriceText(own, 0, "usd", 1)).toBeNull();
});
