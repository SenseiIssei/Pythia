import { describe, expect, it, vi } from "vitest";
import type { Market } from "../types";
import { addAlarm } from "./alarmStore";
import { alarmMarkets, chartFor, shareIdIn } from "./shareMarket";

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

describe("shares with a price alarm", () => {
  it("are named to the core, which never lets them make room", () => {
    const store = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) });
    vi.stubGlobal("window", { dispatchEvent: () => true, addEventListener: () => {}, removeEventListener: () => {} });
    addAlarm({ market: "alpaca:PLTR", rule: { kind: "price", up: true, level: 30 }, repeat: false });
    expect(alarmMarkets()).toContain("alpaca:PLTR");
  });
});
