import { describe, expect, it } from "vitest";
import { ticketFromPlan } from "./planTicket";
import type { Market } from "./types";

const markets = [
  { id: "crypto:BTC/USD", venue: "crypto", symbol: "BTC/USD", price: 50_000 },
  { id: "crypto:ETH/USD", venue: "crypto", symbol: "ETH/USD", price: 2_000 },
  { id: "alpaca:NVDA", venue: "alpaca", symbol: "NVDA", price: 180 },
] as Market[];
const btc = { source: "binance", symbol: "BTCUSDT" } as const;
const plan = { side: "long", entry: "49500", stop: "49000", target: "51000" } as const;

describe("ticketFromPlan", () => {
  it("takes prices and size over, never the way the money goes", () => {
    const r = ticketFromPlan(btc, plan, 0.01, markets, 49_600);
    expect(r).toEqual({ prefill: { marketId: "crypto:BTC/USD", side: "buy", kind: "limit", price: 49_500, qty: 0.01, stopLoss: 49_000, takeProfit: 51_000 } });
    expect("prefill" in r && r.prefill.route).toBeFalsy();
  });

  it("waits for a rise only when the entry is above the price on the chart", () => {
    const up = { ...plan, entry: "50100", target: "" };
    expect(ticketFromPlan(btc, up, 0.01, markets, 50_000)).toMatchObject({ prefill: { kind: "stop", takeProfit: undefined } });
    expect(ticketFromPlan(btc, up, 0.01, markets, 50_100)).toMatchObject({ prefill: { kind: "limit" } });
  });

  it("offers nothing for perps, other quotes, unknown coins, shorts and unfinished plans", () => {
    for (const [m, d, q] of [
      [{ source: "hyperliquid", symbol: "BTC" }, plan, 1],
      [{ source: "hyperliquid", symbol: "xyz:NVDA" }, plan, 1],
      [{ source: "binance", symbol: "ETHBTC" }, plan, 1],
      [{ source: "binance", symbol: "XYZUSDT" }, plan, 1],
      [btc, { ...plan, side: "short" }, 1],
      [btc, plan, null],
      [btc, { ...plan, entry: "" }, 1],
    ] as const)
      expect(ticketFromPlan(m, d, q, markets)).toHaveProperty("why");
  });
});
