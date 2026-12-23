import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Venue } from "../types";

const store = vi.hoisted(() => ({ live: { armed: true, venues: ["crypto", "polymarket"] } }));
vi.mock("../store", () => ({
  useStore: () => ({
    ...store,
    markets: (["crypto", "polymarket"] as Venue[]).map((venue) => ({ id: venue, venue, symbol: "X", price: 0.5, change24h: 0, kind: "spot" })),
    history: {},
    historyTimes: {},
    positions: [],
    barBacked: new Set<string>(),
  }),
}));

import { AssetDetail } from "./AssetDetail";

describe("quick practice order", () => {
  it("is locked while its venue is armed, and leads to the Trade page where that trades it", () => {
    store.live.armed = true;
    const coin = renderToStaticMarkup(<AssetDetail marketId="crypto" />);
    expect(coin).toContain("for practice only");
    expect(coin).toContain("Open on the Trade page");
    expect(coin).not.toContain("Amount in practice dollars");
    expect(renderToStaticMarkup(<AssetDetail marketId="polymarket" />)).not.toContain("Trade page");
  });

  it("works while nothing is armed", () => {
    store.live.armed = false;
    expect(renderToStaticMarkup(<AssetDetail marketId="crypto" />)).toContain("Amount in practice dollars");
  });
});
