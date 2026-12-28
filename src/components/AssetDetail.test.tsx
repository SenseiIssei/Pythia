import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Venue } from "../types";

const store = vi.hoisted(() => ({ live: { armed: true, venues: ["crypto", "polymarket"], connected: [] as string[] }, mode: "native" }));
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

vi.mock("../live", () => ({ liveMode: () => store.mode }));

import { AssetDetail } from "./AssetDetail";

describe("quick practice order", () => {
  it("is locked while its venue is armed; the order window opens where Chartaurus trades the market", () => {
    store.live.armed = true;
    const coin = renderToStaticMarkup(<AssetDetail marketId="crypto" />);
    expect(coin).toContain("for practice only");
    expect(coin).toContain("Opens the order window with your account");
    expect(coin).not.toContain("Amount in practice dollars");
    expect(renderToStaticMarkup(<AssetDetail marketId="polymarket" />)).not.toContain("Opens the order window");
  });

  it("works while nothing is armed", () => {
    store.live.armed = false;
    expect(renderToStaticMarkup(<AssetDetail marketId="crypto" />)).toContain("Amount in practice dollars");
  });

  it("makes room for the order window once an own account is connected", () => {
    store.live.connected = ["crypto"];
    const html = renderToStaticMarkup(<AssetDetail marketId="crypto" />);
    store.live.connected = [];
    expect(html).toContain("Opens the order window with your account");
    expect(html).not.toContain("Quick practice order");
  });
});
