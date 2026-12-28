import { describe, expect, it } from "vitest";
import { hereFacts } from "./components/OwnHere";
import { moneyFacts } from "./freeCash";
import { keepSame, type Store } from "./store";
import { NO_HAND } from "./ticket";

const ID = "crypto:BTC/USD";
const store = (price: number, over: object = {}) =>
  ({
    portfolio: { cash: 1000, equity: 1000 + price },
    markets: [{ id: ID, venue: "crypto", symbol: "BTC/USD", price }],
    positions: [{ key: `hand|${ID}`, book: "hand", marketId: ID, venue: "crypto", symbol: "BTC/USD", qty: 0.5, avgPrice: 100, lastPrice: price, unrealized: (price - 100) / 2, live: true }],
    live: { connected: ["crypto"], demoVenues: [] },
    hand: { ...NO_HAND, levels: [{ key: `hand|${ID}`, stopLoss: 90, takeProfit: 0 }] },
    ...over,
  }) as unknown as Store;

describe("parts of the trading page that show no moving price", () => {
  it("keep still when only prices moved, and hear of what they show", () => {
    const here = keepSame<ReturnType<typeof hereFacts>>();
    const at = (s: Store) => here(hereFacts(s, "live", { source: "binance", symbol: "BTCUSDT" }));
    const first = at(store(110));
    expect(first).toMatchObject({ id: ID, route: "live", count: 2, drag: true });
    expect(at(store(120))).toBe(first);
    expect(at(store(120, { positions: [] }))).toMatchObject({ count: 0, drag: false });

    const money = keepSame<ReturnType<typeof moneyFacts>>();
    const paper = money(moneyFacts(store(110), "crypto", "paper"));
    expect(paper).toEqual({ there: false, cash: 1000, rate: 0 });
    expect(money(moneyFacts(store(120), "crypto", "paper"))).toBe(paper);
    expect(money(moneyFacts(store(120, { portfolio: { cash: 900 } }), "crypto", "paper")).cash).toBe(900);
    // Practice money says nothing about a real account.
    expect(moneyFacts(store(110), "crypto", "live")).toEqual({ there: true, cash: 0, rate: 0 });
  });
});
