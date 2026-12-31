import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Bar } from "./bars";
import { baseOf, marketKey, marketLabel, parseBinancePairs, parseMarketKey, type MarketRef } from "./feeds";
import { costIn, inDollars, priceIn, quoteOf, signOf, sumIn } from "./quote";
import { wideOf } from "./newsWords";
import { dayOf, freshness, pairName, pairsFor, pollEvery, streamWorldBars, worldBars } from "./world";
import { marketOf } from "../script/other";

const m = (key: string): MarketRef => parseMarketKey(key)!;
const DAY = 86_400_000;
const bar = (t: number, c: number): Bar => ({ t, o: c, h: c, l: c, c, v: 0 });

describe("the money of a market", () => {
  it("is known for every source", () => {
    const of = (k: string) => [marketLabel(m(k)), baseOf(m(k)), quoteOf(m(k)), inDollars(m(k))];
    expect(of("binance:BTCEUR")).toEqual(["BTC/EUR", "BTC", "EUR", false]);
    expect(of("binance:SOLUSDC")).toEqual(["SOL/USDC", "SOL", "USDC", true]);
    expect(of("binance:USDTTRY")).toEqual(["USDT/TRY", "USDT", "TRY", false]);
    expect(of("binance:WBTCBTC")).toEqual(["WBTC/BTC", "WBTC", "BTC", false]);
    expect(of("hyperliquid:xyz:NVDA")).toEqual(["NVDA perp", "NVDA", "USD", true]);
    expect(of("hyperliquid:io:NVDA")).toEqual(["NVDA perp (io)", "NVDA", "USD", true]);
    expect(of("tiingo:FX:EURUSD")).toEqual(["EUR/USD", "EUR", "USD", true]);
    expect(of("tiingo:FX:USDJPY")).toEqual(["USD/JPY", "USD", "JPY", false]);
    expect(of("tiingo:AAPL")).toEqual(["AAPL", "AAPL", "USD", true]);
    expect(of("alphavantage:SAP.DEX")).toEqual(["SAP.DEX", "SAP", "EUR", false]);
    expect(of("alphavantage:TSCO.LON")).toEqual(["TSCO.LON", "TSCO", "GBX", false]);
    expect(quoteOf(m("alphavantage:X.QQQ"))).toBeNull();
    // Nothing of a dollar in front of nothing.
    expect(quoteOf(m("binance:USDT"))).toBeNull();
  });
  it("shows prices the way that money is written", () => {
    expect(priceIn(m("binance:BTCUSDT"), 47_000.5)).toBe("$47,000.50");
    expect(priceIn(m("binance:BTCEUR"), 44_000.5)).toBe("€44,000.50");
    expect(priceIn(m("binance:ETHBTC"), 0.0321456)).toBe("0.0321456 BTC");
    expect(priceIn(m("tiingo:FX:EURUSD"), 1.0598)).toBe("1.05980");
    expect(priceIn(m("tiingo:FX:USDJPY"), 157.1)).toBe("157.100");
    expect(priceIn(m("tiingo:FX:XAUUSD"), 4321.5)).toBe("4,321.50");
    expect(priceIn(m("alphavantage:TSCO.LON"), 432.1)).toBe("432.10 GBX");
    expect(priceIn(m("alphavantage:X.QQQ"), 5)).toBe("5.00");
    expect(priceIn(m("binance:BTCEUR"), NaN)).toBe("n/a");
    expect([sumIn(m("binance:BTCEUR"), 2e6), sumIn(m("binance:ETHBTC"), 1200), signOf(m("binance:ETHBTC")), signOf(m("binance:BTCEUR"))]).toEqual(["€2.00M", "1.20K BTC", "BTC", "€"]);
    expect([costIn(m("binance:BTCUSDC"), 1.5), costIn(m("binance:BTCEUR"), 1.5), costIn(m("binance:ETHBTC"), 0.0002)]).toEqual(["$1.50", "€1.50", "0.0002 BTC"]);
  });
  it("survives the round trip and still refuses nonsense", () => {
    for (const k of ["tiingo:FX:EURUSD", "alphavantage:SAP.DEX", "hyperliquid:para:10Y"]) expect(marketKey(m(k))).toBe(k);
    for (const k of ["toString:X", "constructor:X", "tiingo:", "tiingo:a?b"]) expect(parseMarketKey(k)).toBeNull();
  });
  it("sorts headlines: only coins are about coins", () => {
    expect([wideOf(m("binance:BTCEUR")), wideOf(m("tiingo:FX:EURUSD")), wideOf(m("alphavantage:SAP.DEX"))]).toEqual(["crypto", "economy", "economy"]);
  });
});

describe("pairs in every money", () => {
  it("compares their volumes in dollars", () => {
    const t = (symbol: string, lastPrice: string, quoteVolume: string) => ({ symbol, openPrice: lastPrice, lastPrice, highPrice: "9", lowPrice: "1", quoteVolume });
    const rows = parseBinancePairs([t("BTCUSDT", "50000", "1000"), t("ETHBTC", "0.05", "1"), t("BTCEUR", "45000", "10"), t("EURUSDT", "1.1", "5"), t("USDTTRY", "40", "4000"), t("BTCTRY", "2000000", "80000"), t("币USDT", "1", "9"), t("NOQUOTE", "1", "9")]);
    expect(rows.map((r) => [r.symbol, Math.round(r.volume)])).toEqual([["ETHBTC", 50_000], ["BTCTRY", 2000], ["BTCUSDT", 1000], ["USDTTRY", 100], ["BTCEUR", 11], ["EURUSDT", 5]]);
    expect(parseBinancePairs({ code: 1 })).toEqual([]);
  });
});

describe("currencies and shares of other countries", () => {
  it("offers pairs by code and by name, and takes any other two currencies", () => {
    expect(pairsFor("")).toContain("EURUSD");
    expect(pairsFor("eur/usd")).toEqual(["EURUSD"]);
    expect(pairsFor("gold")).toEqual(["XAUUSD"]);
    expect(pairsFor("yen")).toEqual(["USDJPY", "EURJPY", "GBPJPY"]);
    expect(pairName("EURUSD", "de")).toBe("Euro / US-Dollar");
    expect(pairName("XAUUSD", "fil")).toMatch(/^Gold \/ /);
    expect(pairsFor("eur sek")).toEqual(["EURSEK"]);
    expect(pairsFor("sap")).toEqual([]);
  });
  it("tells the change since the day before closed", () => {
    expect(dayOf([bar(DAY, 90), bar(DAY + 5, 100), bar(2 * DAY, 105), bar(2 * DAY + 5, 110)])).toEqual({ price: 110, change: expect.closeTo(0.1, 10) });
    expect(dayOf([bar(DAY, 90)])).toEqual({ price: 90, change: null });
    expect(dayOf([])).toBeNull();
  });
  it("are found by the names scripts use", () => {
    const of = (t: string) => marketOf(t)?.market;
    expect(of("OANDA:EURUSD")).toEqual({ source: "tiingo", symbol: "FX:EURUSD" });
    expect(of("TVC:GOLD")).toEqual({ source: "tiingo", symbol: "FX:XAUUSD" });
    expect(of("XETR:SAP")).toEqual({ source: "alphavantage", symbol: "SAP.DEX" });
    expect(of("TVC:DXY")).toBeUndefined();
    expect(of("BINANCE:BTCPLN")).toEqual({ source: "binance", symbol: "BTCPLN" });
  });
  it("says what to do without a backend", async () => {
    await expect(worldBars("tiingo", "FX:EURUSD", "1h", null, 10)).rejects.toThrow(/desktop app or a backend/);
  });
});

describe("prices that are asked for again", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  it("stays inside the free 50 reads an hour, and waits longer after a refusal", async () => {
    expect((60 * 60_000) / pollEvery("tiingo", "1m")).toBeLessThanOrEqual(20);
    expect(freshness("tiingo", "5m").label).toBe("Every 3 min");
    const states: string[] = [];
    const got: number[] = [];
    let fail = false;
    const read = vi.fn(() => (fail ? Promise.reject(new Error("limit")) : Promise.resolve([bar(1, 1), bar(2, 2)])));
    const stop = streamWorldBars("tiingo", "FX:EURUSD", "5m", { bar: (b) => got.push(b.c), state: (s) => states.push(s) }, read);
    expect(read).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(3 * 60_000);
    expect(got).toEqual([1, 2]);
    fail = true;
    await vi.advanceTimersByTimeAsync(3 * 60_000);
    expect([read.mock.calls.length, states.at(-1)]).toEqual([2, "lost"]);
    await vi.advanceTimersByTimeAsync(3 * 60_000);
    expect(read).toHaveBeenCalledTimes(2);
    fail = false;
    await vi.advanceTimersByTimeAsync(3 * 60_000);
    expect([read.mock.calls.length, states.at(-1)]).toEqual([3, "live"]);
    stop();
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    expect(read).toHaveBeenCalledTimes(3);
  });
  it("never asks again for daily candles of Alpha Vantage", async () => {
    const read = vi.fn(() => Promise.resolve([]));
    streamWorldBars("alphavantage", "SAP.DEX", "1d", { bar: () => {}, state: () => {} }, read)();
    await vi.advanceTimersByTimeAsync(DAY);
    expect(read).not.toHaveBeenCalled();
    expect(freshness("alphavantage", "1d").label).toBe("Daily");
  });
});
