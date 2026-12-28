import { describe, expect, it } from "vitest";
import type { Market } from "../types";
import { chartFor, shareIdIn } from "./shareMarket";

const m = (id: string, venue: string, symbol: string) => ({ id, venue, symbol }) as unknown as Market;
const markets = [m("alpaca:AAPL", "alpaca", "AAPL"), m("crypto:BTC/USD", "crypto", "BTC/USD")];

describe("a US share on the trade page", () => {
  it("is tradable once the engine has its market", () => {
    expect(shareIdIn(markets, { source: "alpaca", symbol: "AAPL" })).toBe("alpaca:AAPL");
    expect(shareIdIn(markets, { source: "alpaca", symbol: "PLTR" })).toBeNull();
    expect(shareIdIn(markets, { source: "binance", symbol: "AAPL" })).toBeNull();
  });
  it("opens its chart from a position or an order, coins stay with their own rule", () => {
    expect(chartFor(markets, "AAPL")).toEqual({ source: "alpaca", symbol: "AAPL" });
    expect(chartFor(markets, "BTC/USD")).toBeNull();
  });
});
