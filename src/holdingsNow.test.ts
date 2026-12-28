import { afterEach, describe, expect, it, vi } from "vitest";

const now = Date.now();
const markets = [
  { id: "crypto:BTC/USD", venue: "crypto", symbol: "BTC/USD", price: 60_000, updatedAt: now },
  { id: "crypto:ETH/USD", venue: "crypto", symbol: "ETH/USD", price: 3_000, updatedAt: now },
  { id: "crypto:SOL/USD", venue: "crypto", symbol: "SOL/USD", price: 150, updatedAt: now - 3_600_000 },
];
vi.mock("./engine", () => ({ isTauri: () => true, getEngine: () => ({ markets: () => markets, barBacked: () => ["crypto:BTC/USD", "crypto:SOL/USD"] }) }));
const held = ["BTC", "ETH", "SOL", "USD"].map((asset) => ({ asset, free: 2, total: 2 }));
vi.mock("./live", () => ({ walletSnapshot: async () => ({ accounts: [{ id: "k", kind: "exchange", provider: "kraken", label: "Kraken", connected: true, canTrade: true, usdTotal: 0, balances: held }] }) }));

afterEach(() => vi.unstubAllGlobals());

describe("holdingsNow", () => {
  it("values coins by the engine's own fresh prices when the public list does not answer, and never by simulated or old ones", { timeout: 60_000 }, async () => {
    vi.stubGlobal("fetch", async () => Promise.reject(new Error("no connection")));
    const { holdingsNow } = await import("./holdingsNow");
    const v = await holdingsNow();
    expect(v.holdings.find((h) => h.name === "BTC")?.usd).toBe(120_000);
    expect(v.usd).toBe(120_002);
    expect([...v.unpriced].sort()).toEqual(["ETH", "SOL"]);
  });
});
