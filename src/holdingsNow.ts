// What the connected accounts hold right now, with prices: Home and Portfolio
// read it the same way.

import { getEngine } from "./engine";
import { walletSnapshot } from "./live";
import { marketIdFor } from "./ticket";
import { coinOf, holdNow, type Now } from "./trading/portfolio";
import { pricesNow } from "./trading/portfolioPrices";

/** An engine price older than this does not value anything. */
const OLD = 10 * 60_000;

/**
 * Reads the accounts. A coin the public price list does not give (no
 * connection to it, or a coin it does not know) is valued by the engine's own
 * market when that has a fresh price from an exchange, never by a simulated one.
 */
export async function holdingsNow(): Promise<Now> {
  const { accounts } = await walletSnapshot();
  const prices = await pricesNow([...new Set(accounts.flatMap((a) => (a.practice ? [] : a.balances.map((b) => coinOf(b.asset, a)))))]);
  const engine = getEngine();
  const markets = engine.markets();
  const real = new Set(engine.barBacked());
  const watched = (coin: string) => {
    const id = marketIdFor(markets, coin);
    const m = id && real.has(id) ? markets.find((x) => x.id === id) : undefined;
    return m && m.price > 0 && Date.now() - m.updatedAt < OLD ? m.price : null;
  };
  return holdNow(accounts, (c) => prices.get(c) ?? watched(c));
}
