// From something a real account holds to an order for it. The engine sells by
// hand only what was bought by hand in Chartaurus (crates/pythia-core/src/engine/
// ticket.rs), so a coin that came from elsewhere can be bought more of here,
// but is sold at the exchange itself.

import { chooseAccount } from "./account";
import { openPage } from "./navigate";
import { bookCurrency, isHandBook, marketIdFor, offerTicket, type TicketPrefill } from "./ticket";
import type { Holding } from "./trading/portfolio";
import type { Market, PositionView } from "./types";

export interface HoldingOrders {
  buy: TicketPrefill;
  /** null: nothing of it was bought by hand here, so nothing can be sold here. */
  sell: TicketPrefill | null;
}

/** The orders one holding can start; null when Chartaurus has no market for it. */
export function ordersFor(h: Pick<Holding, "name" | "kind">, markets: readonly Market[], positions: readonly PositionView[]): HoldingOrders | null {
  if (h.kind === "cash") return null;
  const id = h.kind === "share" ? markets.find((m) => m.venue === "alpaca" && m.symbol.toUpperCase() === h.name.toUpperCase())?.id : marketIdFor(markets, h.name);
  if (!id) return null;
  // Bought in dollars and in euros are two books; the larger one goes first.
  const mine = positions.filter((p) => p.marketId === id && p.live && p.qty > 0 && isHandBook(p.book)).sort((a, b) => b.qty - a.qty)[0];
  return { buy: { marketId: id, side: "buy" }, sell: mine ? { marketId: id, side: "sell", currency: bookCurrency(mine.book) } : null };
}

/**
 * Opens the order window for a holding of a real account, filled in. It is the
 * person's click on their own real holding that picks the real account; the
 * order still needs real trading switched on, its preview and a confirmation.
 */
export function openOrder(p: TicketPrefill): void {
  chooseAccount("live");
  offerTicket(p);
  openPage("trade");
}
