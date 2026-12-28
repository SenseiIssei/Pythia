import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("../store", () => {
  const store = {
    live: { armed: false, venues: [], connected: [] },
    hand: null,
    portfolio: { cash: 1000 },
    positions: [],
    cryptoCostVenue: "kraken",
    markets: [{ id: "crypto:SOL/USD", venue: "crypto", symbol: "SOL/USD", price: 100, change24h: 0, kind: "crypto" }],
  };
  return { useStore: () => store, useStorePick: (pick: (s: typeof store) => unknown) => pick(store) };
});

import { Trade } from "../pages/Trade";
import { offerTicket, takeTicket } from "../ticket";

describe("the numbers another page hands to the order window", () => {
  // Seen in the app: the first time the Orders page opened, React rendered it
  // twice and the second time the order window was empty.
  it("are still there when a render of the page is dropped", () => {
    const p = { marketId: "crypto:SOL/USD", side: "buy", kind: "limit", price: 100 } as const;
    offerTicket(p);
    expect(renderToStaticMarkup(<Trade />)).toContain("Orders");
    expect(takeTicket()).toEqual(p);
  });
});
