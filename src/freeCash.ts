// The free money of the chosen account, for the top of the trading page and
// the order window. Practice money is known here; an exchange is asked at most
// once a minute, and only while somebody looks.

import { useEffect, useSyncExternalStore } from "react";
import { useStorePick, type Store } from "./store";
import { checkAccount, type TicketCurrency, type TicketRoute } from "./ticket";
import type { Venue } from "./types";

const KEEP_MS = 60_000;
interface Read {
  at: number;
  usd: number | null;
  eur: number | null;
}
const reads = new Map<string, Read>();
const asking = new Set<string>();
/** Counts the orders sent, so that an answer from before one is not kept. */
let orders = 0;
const subs = new Set<() => void>();
const tell = () => subs.forEach((f) => f());
const keyOf = (venue: Venue, demo: boolean) => `${venue}|${demo}`;
const subscribe = (f: () => void) => {
  subs.add(f);
  return () => void subs.delete(f);
};

async function ask(venue: Venue, demo: boolean): Promise<void> {
  const key = keyOf(venue, demo);
  if (asking.has(key) || Date.now() - (reads.get(key)?.at ?? 0) < KEEP_MS) return;
  asking.add(key);
  const before = orders;
  let got: Read = { at: Date.now(), usd: null, eur: null };
  try {
    const c = await checkAccount(venue, demo);
    if (c.ok) got = { at: Date.now(), usd: c.freeCash ?? null, eur: c.freeEuros ?? null };
  } catch {
    // Not known; asked again in a minute.
  }
  if (before !== orders) return;
  asking.delete(key);
  reads.set(key, got);
  tell();
}

/** After an order went out: what was read before no longer holds. */
export function forgetFreeCash(): void {
  orders++;
  asking.clear();
  reads.clear();
  tell();
}

/** What the free money hangs on, without the prices that move with every push. */
export function moneyFacts({ portfolio, live, hand }: Pick<Store, "portfolio" | "live" | "hand">, venue: Venue | undefined, route: TicketRoute) {
  return {
    there: route !== "paper" && !!venue && (route === "demo" ? !!live.demoVenues?.includes(venue) : live.connected.includes(venue)),
    cash: route === "paper" ? Math.max(0, portfolio.cash) : 0,
    rate: hand?.euro?.rate ?? 0,
  };
}

/** Free money in the currency of the order; null while it is not known. */
export function useFreeCash(venue: Venue | undefined, route: TicketRoute, currency: TicketCurrency): number | null {
  const demo = route === "demo";
  const { there, cash, rate } = useStorePick((s) => moneyFacts(s, venue, route));
  const read = useSyncExternalStore(subscribe, () => (there && venue ? reads.get(keyOf(venue, demo)) : undefined), () => undefined);
  const at = read?.at ?? 0;
  useEffect(() => {
    if (!there || !venue) return;
    const look = () => document.visibilityState !== "hidden" && void ask(venue, demo);
    look();
    const again = window.setInterval(look, KEEP_MS);
    document.addEventListener("visibilitychange", look);
    return () => {
      window.clearInterval(again);
      document.removeEventListener("visibilitychange", look);
    };
  }, [there, venue, demo, at === 0]);
  if (route === "paper") {
    if (currency === "usd") return cash;
    return rate > 0 ? cash / rate : null;
  }
  return (currency === "eur" ? read?.eur : read?.usd) ?? null;
}
