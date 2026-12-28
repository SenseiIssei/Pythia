// The price at the person's own exchange, beside the chart's, which comes
// from Binance. One line of asking for each market, however many charts and
// windows show it; it stops when nobody looks.

import { useEffect, useState } from "react";
import { venuePrice, type TicketCurrency, type TicketRoute, type VenuePrice } from "../ticket";

const EVERY_MS = 10_000;

export interface OwnPrice extends VenuePrice {
  bid: number;
  ask: number;
  atMs: number;
}

interface Ask {
  subs: Set<(p: OwnPrice | null) => void>;
  last: OwnPrice | null;
  timer: ReturnType<typeof setTimeout> | null;
  stop: () => void;
}
const asks = new Map<string, Ask>();

/** Tells `on` the newest price again and again, or null when there is none. Returns how to stop. */
export function watchOwnPrice(market: string, demo: boolean, currency: TicketCurrency, on: (p: OwnPrice | null) => void, read = venuePrice): () => void {
  const key = `${market}|${demo}|${currency}`;
  let a = asks.get(key);
  if (!a) {
    let gone = false;
    let busy = false;
    const made: Ask = {
      subs: new Set(),
      last: null,
      timer: null,
      stop: () => {
        gone = true;
        if (made.timer) clearTimeout(made.timer);
        document.removeEventListener("visibilitychange", run);
        asks.delete(key);
      },
    };
    const run = () => {
      if (made.timer) clearTimeout(made.timer);
      made.timer = null;
      if (gone || busy || document.visibilityState === "hidden") return;
      busy = true;
      read(market, demo, currency)
        // An old price beside a new one would be a difference that is not there.
        .then((p) => (p.bid && p.ask ? { ...p, bid: p.bid, ask: p.ask, atMs: Date.now() } : null), () => null)
        .then((p) => {
          busy = false;
          if (gone) return;
          made.last = p;
          made.subs.forEach((f) => f(p));
          made.timer = setTimeout(run, EVERY_MS);
        });
    };
    asks.set(key, made);
    a = made;
    document.addEventListener("visibilitychange", run);
    run();
  } else on(a.last);
  const mine = a;
  mine.subs.add(on);
  return () => {
    mine.subs.delete(on);
    if (mine.subs.size === 0) mine.stop();
  };
}

/** Null while it is not known. Practice money has no exchange of its own. */
export function useOwnPrice(market: string | null, route: TicketRoute, currency: TicketCurrency): OwnPrice | null {
  const [got, setGot] = useState<OwnPrice | null>(null);
  useEffect(() => {
    setGot(null);
    if (!market || route === "paper") return;
    return watchOwnPrice(market, route === "demo", currency, setGot);
  }, [market, route, currency]);
  return got;
}
