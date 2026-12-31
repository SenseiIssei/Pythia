import { describe, expect, it, vi } from "vitest";
import { orderFor, priceAt, settleDue, type RolesEntry, type RolesReport } from "./roles";
import type { Bar } from "./trading/bars";
import type { Market } from "./types";

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const NOW = 1_800_000_000_000;
const btc = { source: "binance", symbol: "BTCUSDT" } as const;
const bar = (t: number, c: number): Bar => ({ t, o: c, h: c, l: c, c, v: 1 });
const report: RolesReport = { pro: ["a"], con: ["b"], risks: ["c"], summary: "s", changeMind: "", stop: 90.1234567, target: 120, facts: "f", inputTokens: 1, outputTokens: 1 };
const entry = (over: Partial<RolesEntry> = {}): RolesEntry => ({ id: 1, market: "binance:BTCUSDT", name: "BTC/USDT", provider: "x", model: "m", days: 7, at: NOW - HOUR, due: NOW, price: 100, p: 0.6, base: 0.5, counts: true, report, ...over });
const markets = [{ id: "crypto:BTC/USD", symbol: "BTC/USD", venue: "crypto" }] as Market[];

describe("the price when an answer's time is over", () => {
  it("is the last one before that moment, never a later one", async () => {
    const read = vi.fn(async () => [bar(NOW - 2 * HOUR, 1), bar(NOW - HOUR, 2), bar(NOW - HOUR / 2, 3), bar(NOW, 4)]);
    expect(await priceAt(btc, NOW, read)).toBe(2);
    expect(read).toHaveBeenCalledWith(btc, "1h", NOW, undefined, 100);
  });
  it("is unknown when the market has been silent for days", async () => {
    expect(await priceAt(btc, NOW, async () => [bar(NOW - 8 * DAY, 1)])).toBeNull();
    expect(await priceAt(btc, NOW, async () => [])).toBeNull();
  });
});

it("scores what is over, once, and goes on when one market cannot be read", async () => {
  const entries = [entry(), entry({ id: 2, due: NOW + 1 }), entry({ id: 3, counts: false }), entry({ id: 4, end: 5 }), entry({ id: 5, market: "binance:ETHUSDT" })];
  const view = { entries, scores: [], enough: 30 };
  const settled: [number, number][] = [];
  const at = async (m: { symbol: string }) => {
    if (m.symbol === "BTCUSDT") throw new Error("too many requests");
    return 7;
  };
  const done = await settleDue(view, NOW, at, async (id, end) => {
    settled.push([id, end]);
    return { ...view, enough: 99 };
  });
  expect(settled).toEqual([[5, 7]]);
  expect(done.enough).toBe(99);
});

describe("the way to an order", () => {
  it("fills in practice money, stop and target, and leaves the amount to the person", () => {
    const o = orderFor(entry(), markets, NOW);
    expect(o).toEqual({ prefill: { marketId: "crypto:BTC/USD", side: "buy", kind: "market", route: "paper", draft: true, stopLoss: 90.1235, takeProfit: 120 } });
  });
  it.each([
    ["no higher price expected", { p: 0.5 }],
    ["no levels", { report: { ...report, stop: undefined } }],
    ["an old answer", { at: NOW - 2 * DAY }],
    ["a perp", { market: "hyperliquid:BTC" }],
    ["a pair in lira", { market: "binance:BTCTRY" }],
  ])("is closed for %s", (_, over) => {
    expect(orderFor(entry(over), markets, NOW)).toHaveProperty("why");
  });
});
