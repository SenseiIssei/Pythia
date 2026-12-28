import { afterEach, describe, expect, it, vi } from "vitest";
import { chosenAccount } from "./account";
import { onOpenPage } from "./navigate";
import { openOrder, ordersFor } from "./holdingOrder";
import { formFrom, takeTicket } from "./ticket";
import type { Market, PositionView } from "./types";

const markets = [
  { id: "crypto:BTC/USD", venue: "crypto", symbol: "BTC/USD" },
  { id: "perps:BTC", venue: "perps", symbol: "BTC" },
  { id: "alpaca:AAPL", venue: "alpaca", symbol: "AAPL" },
] as Market[];
const held = (over: Partial<PositionView>) => ({ marketId: "crypto:BTC/USD", live: true, qty: 1, book: "hand", ...over }) as PositionView;
const btc = { name: "BTC", kind: "coin" } as const;

afterEach(() => vi.unstubAllGlobals());

describe("orders from a holding", () => {
  it("buys more of a coin or a share Chartaurus has a market for, and offers nothing for the rest", () => {
    expect(ordersFor(btc, markets, [])).toEqual({ buy: { marketId: "crypto:BTC/USD", side: "buy" }, sell: null });
    expect(ordersFor({ name: "AAPL", kind: "share" }, markets, [])?.buy.marketId).toBe("alpaca:AAPL");
    expect(ordersFor({ name: "Cash", kind: "cash" }, markets, [])).toBeNull();
    expect(ordersFor({ name: "OBSCURE", kind: "coin" }, markets, [])).toBeNull();
  });

  it("sells only what was bought by hand with real money", () => {
    expect(ordersFor(btc, markets, [held({ live: false, book: "hand-paper" }), held({ book: "autopilot-1" }), held({ marketId: "crypto:ETH/USD" })])?.sell).toBeNull();
    expect(ordersFor(btc, markets, [held({})])?.sell).toEqual({ marketId: "crypto:BTC/USD", side: "sell", currency: "usd" });
    // Two books: the larger one, in its own money.
    expect(ordersFor(btc, markets, [held({ qty: 0.1 }), held({ qty: 2, book: "hand-eur" })])?.sell?.currency).toBe("eur");
  });

  it("opens the order window on the real account and fills in no amount to buy", () => {
    const w = new EventTarget();
    vi.stubGlobal("window", w);
    const seen: string[] = [];
    onOpenPage((id) => seen.push(id));
    openOrder(ordersFor(btc, markets, [held({})])!.buy);
    expect(seen).toEqual(["trade"]);
    expect(chosenAccount()).toBe("live");
    const p = takeTicket()!;
    expect(formFrom(p, chosenAccount()!)).toMatchObject({ route: "live", side: "buy", amount: "", all: false });
    expect(formFrom(ordersFor(btc, markets, [held({})])!.sell!, "live")).toMatchObject({ side: "sell", all: true, currency: "usd" });
  });
});
