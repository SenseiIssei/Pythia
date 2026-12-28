// The order window's market for a US share on the chart. The engine follows
// twenty shares by itself; any other is added the first time its chart opens.

import { useEffect, useState } from "react";
import type { Market } from "../types";
import type { MarketRef } from "./feeds";
import { addStockMarket } from "./stocks";

/** The engine's id of a share on the chart, or null while it has none. */
export const shareIdIn = (markets: readonly Market[], m: MarketRef): string | null => {
  if (m.source !== "alpaca") return null;
  const id = `alpaca:${m.symbol}`;
  return markets.some((x) => x.id === id) ? id : null;
};

/** The chart of a market the engine trades, for a symbol from the positions or orders. */
export function chartFor(markets: readonly Market[], symbol: string): MarketRef | null {
  const share = markets.find((m) => m.venue === "alpaca" && m.symbol === symbol);
  return share ? { source: "alpaca", symbol: share.symbol } : null;
}

/**
 * Adds the share on the chart to the engine's markets when it has none yet.
 * Returns why that failed, or null while it works or is not needed.
 */
export function useShareMarket(m: MarketRef, known: boolean, on: boolean, add: typeof addStockMarket = addStockMarket): string | null {
  const [why, setWhy] = useState<{ symbol: string; text: string } | null>(null);
  const symbol = on && m.source === "alpaca" && !known ? m.symbol : null;
  useEffect(() => {
    if (!symbol) return;
    let live = true;
    add(symbol).then(
      () => {},
      (e) => live && setWhy({ symbol, text: String(e instanceof Error ? e.message : e) }),
    );
    return () => {
      live = false;
    };
  }, [symbol, add]);
  return symbol && why?.symbol === symbol ? why.text : null;
}
