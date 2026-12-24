import { describe, expect, it } from "vitest";
import { FIRST_WATCH, MAX_WATCH, cleanWatch, parseDays, raiseWatch, toggleWatch } from "./watchlist";

describe("my markets", () => {
  it("start with a few examples, but stay empty when somebody emptied them", () => {
    expect(cleanWatch(null)).toEqual(FIRST_WATCH);
    expect(cleanWatch([])).toEqual([]);
  });
  it("drop what is no market, what is there twice and what is too much", () => {
    expect(cleanWatch(["binance:BTCUSDT", "kraken:BTC", 7, "binance:BTCUSDT", "hyperliquid:xyz:NVDA"])).toEqual(["binance:BTCUSDT", "hyperliquid:xyz:NVDA"]);
    expect(cleanWatch(Array.from({ length: 50 }, (_, i) => `binance:A${i}USDT`))).toHaveLength(MAX_WATCH);
  });
  it("go in, out and up, and a full list takes no more", () => {
    expect(toggleWatch(["a", "b"], "b")).toEqual(["a"]);
    expect(toggleWatch(["a"], "b")).toEqual(["a", "b"]);
    const full = Array.from({ length: MAX_WATCH }, (_, i) => String(i));
    expect(toggleWatch(full, "x")).toEqual(full);
    expect(raiseWatch(["a", "b", "c"], "c")).toEqual(["a", "c", "b"]);
    expect(raiseWatch(["a", "b"], "a")).toEqual(["a", "b"]);
    expect(raiseWatch(["a", "b"], "x")).toEqual(["a", "b"]);
  });
  it("read the first prices and skip what has none", () => {
    expect([...parseDays([{ symbol: "BTCUSDT", openPrice: "100", lastPrice: "90" }, { symbol: "OLDUSDT", openPrice: "0", lastPrice: "0" }])]).toEqual([["binance:BTCUSDT", { price: 90, change: expect.closeTo(-0.1, 12) }]]);
    expect(parseDays({ code: -1121 }).size).toBe(0);
  });
});
