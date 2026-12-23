// From a plan on the chart to the order ticket. Only what the user's own
// exchange trades: spot, bought. A perp on a share is not the share.

import { baseOf, type MarketRef } from "./trading/feeds";
import { parseAmount, type PlanDraft } from "./trading/planState";
import { marketIdFor, type TicketPrefill } from "./ticket";
import type { Market } from "./types";

/** An entry this far above the price waits for the price to rise. */
const ABOVE = 1.0005;

/**
 * `chartPrice` is the last price the person sees next to the plan. It decides
 * between "now" and "when it rises": the exchange's own price is in dollars,
 * the chart's in USDT, and the two are often 0.1 % apart.
 */
export function ticketFromPlan(m: MarketRef, d: PlanDraft, qty: number | null, markets: readonly Market[], chartPrice = 0): { prefill: TicketPrefill } | { why: string } {
  if (m.source !== "binance") return { why: "Pythia places orders on spot markets only, and this chart shows a perpetual future." };
  const base = baseOf(m);
  const quote = m.symbol.slice(base.length);
  const id = quote === "USDT" || quote === "USDC" || quote === "FDUSD" ? marketIdFor(markets, base) : null;
  if (!id) return { why: "Pythia does not trade this market." };
  if (d.side === "short") return { why: "Pythia trades spot markets, so it can buy and sell again, but not go short." };
  const [entry, stop, target] = [d.entry, d.stop, d.target].map(parseAmount);
  if (!(entry > 0) || qty == null || !(qty > 0)) return { why: "The prices make no plan yet." };
  return {
    prefill: {
      marketId: id,
      side: "buy",
      kind: chartPrice > 0 && entry > chartPrice * ABOVE ? "stop" : "limit",
      price: entry,
      qty,
      stopLoss: stop > 0 ? stop : undefined,
      takeProfit: target > 0 ? target : undefined,
    },
  };
}
