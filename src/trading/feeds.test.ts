import { describe, expect, it } from "vitest";
import { baseOf, marketKey, marketLabel, parseBinance, parseBinanceList, parseHl, parseHlList, parseMarketKey, parseStream } from "./feeds";
import { costPresets } from "./costs";

describe("market names", () => {
  it("survive the round trip through a key, colons included", () => {
    for (const m of [
      { source: "binance", symbol: "BTCUSDT" },
      { source: "hyperliquid", symbol: "xyz:NVDA" },
    ] as const) {
      expect(parseMarketKey(marketKey(m))).toEqual(m);
    }
  });
  it("reject anything that is not a market", () => {
    for (const k of ["", "BTC", "kraken:BTC", "binance:", "binance:A&limit=9", "binance:../x?y"]) expect(parseMarketKey(k)).toBeNull();
  });
  it("read well", () => {
    expect(marketLabel({ source: "binance", symbol: "BTCUSDT" })).toBe("BTC/USDT");
    expect(marketLabel({ source: "hyperliquid", symbol: "xyz:NVDA" })).toBe("NVDA perp");
    expect(baseOf({ source: "binance", symbol: "ETHUSDT" })).toBe("ETH");
  });
});

describe("exchange answers", () => {
  // Shapes as both exchanges sent them on 2026-12-23.
  it("reads candles", () => {
    const b = { t: 1798028700000, o: 47384.95, h: 47384.95, l: 47365.88, c: 47372.23, v: 7.51554, b: 7 };
    expect(parseBinance([[b.t, "47384.95000000", "47384.95000000", "47365.88000000", "47372.23000000", "7.51554000", 1798028759999, "355995.8", 463, "7.0", "336046.0", "0"]])).toEqual([b]);
    expect(parseHl([{ t: 1, T: 2, s: "BTC", i: "1m", o: "47376.0", c: "47370.0", h: "47377.0", l: "47363.0", v: "22.45", n: 167 }])).toEqual([{ t: 1, o: 47376, h: 47377, l: 47363, c: 47370, v: 22.45 }]);
    expect(parseBinance({ code: -1121 })).toEqual([]);
    expect(parseHl(null)).toEqual([]);
  });
  it("reads pushes and ignores the rest", () => {
    expect(parseStream("binance", '{"e":"kline","k":{"t":5,"s":"BTCUSDT","o":"1","c":"2","h":"3","l":"0.5","v":"9"}}')).toEqual({ symbol: "BTCUSDT", bar: { t: 5, o: 1, h: 3, l: 0.5, c: 2, v: 9 } });
    expect(parseStream("hyperliquid", '{"channel":"candle","data":{"t":5,"s":"xyz:NVDA","o":"1","c":"2","h":"3","l":"0.5","v":"9"}}')?.symbol).toBe("xyz:NVDA");
    expect(parseStream("hyperliquid", '{"channel":"pong"}')).toBeNull();
    expect(parseStream("binance", "not json")).toBeNull();
  });
  it("lists the busiest markets first and leaves out what does not trade", () => {
    const rows = parseBinanceList([
      { symbol: "AAAUSDT", openPrice: "1", lastPrice: "1.1", quoteVolume: "5" },
      { symbol: "BBBUSDT", openPrice: "2", lastPrice: "1", quoteVolume: "50" },
      { symbol: "ETHBTC", openPrice: "1", lastPrice: "1", quoteVolume: "999" },
      { symbol: "USDCUSDT", openPrice: "1", lastPrice: "1.0001", highPrice: "1.0002", lowPrice: "0.9999", quoteVolume: "9999" },
      { symbol: "OLDUSDT", openPrice: "0", lastPrice: "0", quoteVolume: "0" },
    ]);
    expect(rows.map((r) => [r.symbol, r.change])).toEqual([["BBBUSDT", -0.5], ["AAAUSDT", expect.closeTo(0.1, 10)]]);
    const hl = parseHlList([{ universe: [{ name: "BTC" }, { name: "GONE", isDelisted: true }] }, [{ markPx: "110", prevDayPx: "100", dayNtlVlm: "7" }, { markPx: "1", prevDayPx: "1", dayNtlVlm: "1" }]]);
    expect(hl).toEqual([{ source: "hyperliquid", symbol: "BTC", price: 110, change: expect.closeTo(0.1, 10), volume: 7 }]);
  });
});

describe("cost presets", () => {
  it("start with a venue for each source and never cost nothing", () => {
    const p = costPresets("BTC");
    expect(p.map((x) => x.id)).toEqual(expect.arrayContaining(["binance", "hyperliquid"]));
    for (const x of p) expect(x.taker + x.slip).toBeGreaterThan(0);
  });
});
