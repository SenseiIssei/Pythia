// Under the chart and under an order window: where the person's own exchange
// stands. Under the chart only while something is held or ordered here, so
// just looking asks no exchange.

import type { RefObject } from "react";
import { accountFor, useChosenAccount } from "../account";
import { useStorePick, type Store } from "../store";
import { lastCurrency, type TicketCurrency, type TicketRoute } from "../ticket";
import type { MarketRef } from "../trading/feeds";
import { ownCurrency, ownLines, rateOf, tradedAs } from "../trading/ownLines";
import type { LastPrice } from "../trading/planState";
import { OwnPriceLine } from "./OwnPriceLine";

/** What is held moves with every price; whether something is held does not. */
export function hereFacts({ markets, positions, live, hand }: Pick<Store, "markets" | "positions" | "live" | "hand">, picked: TicketRoute | null, market: MarketRef) {
  const route = accountFor(picked, live);
  const id = tradedAs(market, markets);
  const lines = id ? ownLines(id, route, positions, hand) : [];
  const currency: TicketCurrency = id && lines.length ? ownCurrency(id, route, positions, hand) : lastCurrency();
  return { id, route, count: lines.length, drag: lines.some((l) => l.key), currency, rate: rateOf(currency, hand) };
}

export default function OwnHere({ market, last, always }: { market: MarketRef; last: RefObject<LastPrice | null>; always?: boolean }) {
  const picked = useChosenAccount();
  const { id, route, count, drag, currency, rate } = useStorePick((s) => hereFacts(s, picked, market));
  if (!id || (!always && count === 0)) return null;
  return (
    <>
      {always && <p className="px-1 text-[13px] leading-relaxed text-faint">The chart shows Binance prices. The check shows the price of your own exchange.</p>}
      <OwnPriceLine market={id} route={route} currency={currency} rate={rate} chart={() => last.current?.price} />
      {!always && drag && <p className="px-1 text-[13px] leading-relaxed text-muted">Drag your stop or target to a new price. Nothing changes before you confirm it.</p>}
    </>
  );
}
