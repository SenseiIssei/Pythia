// One line that says how far the person's own exchange is from the chart.

import { useMemo } from "react";
import { price } from "../design";
import { fmtNumber } from "../lib/intl";
import { inMoney, type TicketCurrency, type TicketRoute } from "../ticket";
import { APART_BPS, apartBps } from "../trading/ownLines";
import { useOwnPrice, type OwnPrice } from "../trading/ownPrice";
import { exchangeName } from "../venueNames";

/** `chart` is the chart's price from the moment `own` arrived. `far`: more than a few hundredths of a percent apart. */
export function ownPriceText(own: OwnPrice, chart: number, currency: TicketCurrency, rate: number): { text: string; far: boolean } | null {
  const mid = (own.bid + own.ask) / 2;
  const apart = apartBps(chart, mid * rate);
  if (apart == null) return null;
  const there = `${exchangeName(own.venue)} is at ${inMoney(currency).price(mid)}${currency === "eur" ? ` (${price(mid * rate)})` : ""}`;
  if (Math.abs(apart) < APART_BPS) return { text: `${there}, the same as the chart.`, far: false };
  const pct = fmtNumber(Math.abs(apart) / 100, "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return { text: `${there}, ${pct} % ${apart > 0 ? "above" : "below"} the chart. Your orders, stops and targets go by that price.`, far: true };
}

export function OwnPriceLine({ market, route, currency, rate, chart }: { market: string; route: TicketRoute; currency: TicketCurrency; rate: number; chart: () => number | undefined }) {
  const own = useOwnPrice(market, route, currency);
  // Only when a price arrives: the chart's price of then, not of some later moment.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const said = useMemo(() => own && ownPriceText(own, chart() ?? 0, currency, rate), [own]);
  if (!said) return null;
  return <p className={`tabular px-1 text-[13px] leading-relaxed ${said.far ? "text-ink" : "text-faint"}`}>{said.text}</p>;
}
