// Under the chart and under an order window: where the person's own exchange
// stands. Under the chart only while something is held or ordered here, so
// just looking asks no exchange.

import type { RefObject } from "react";
import { accountFor, useChosenAccount } from "../account";
import { useStore } from "../store";
import { lastCurrency, type TicketCurrency } from "../ticket";
import type { MarketRef } from "../trading/feeds";
import { ownCurrency, ownLines, rateOf, tradedAs } from "../trading/ownLines";
import type { LastPrice } from "../trading/planState";
import { OwnPriceLine } from "./OwnPriceLine";

export default function OwnHere({ market, last, always }: { market: MarketRef; last: RefObject<LastPrice | null>; always?: boolean }) {
  const { markets, positions, live, hand } = useStore();
  const route = accountFor(useChosenAccount(), live);
  const id = tradedAs(market, markets);
  if (!id) return null;
  const lines = ownLines(id, route, positions, hand);
  if (!always && lines.length === 0) return null;
  const currency: TicketCurrency = lines.length ? ownCurrency(id, route, positions, hand) : lastCurrency();
  return (
    <>
      {always && <p className="px-1 text-[13px] leading-relaxed text-faint">The chart shows Binance prices. The check shows the price of your own exchange.</p>}
      <OwnPriceLine market={id} route={route} currency={currency} rate={rateOf(currency, hand)} chart={() => last.current?.price} />
      {!always && lines.some((l) => l.key) && <p className="px-1 text-[13px] leading-relaxed text-muted">Drag your stop or target to a new price. Nothing changes before you confirm it.</p>}
    </>
  );
}
