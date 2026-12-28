// Buy or sell the market on the chart, beside it. The order window has its own
// check and confirmation; this only fills in the market and the side.

import { useMemo, type RefObject } from "react";
import { Button } from "../design";
import { useStore } from "../store";
import { marketIdFor } from "../ticket";
import { baseOf, type MarketRef } from "../trading/feeds";
import type { LastPrice } from "../trading/planState";
import type { Side } from "../types";
import { OrderTicket } from "./OrderTicket";
import OwnHere from "./OwnHere";

export default function ChartOrder({ market, side, last, onClose }: { market: MarketRef; side: Side; last: RefObject<LastPrice | null>; onClose: () => void }) {
  const { markets } = useStore();
  const id = market.source === "binance" ? marketIdFor(markets, baseOf(market)) : null;
  const prefill = useMemo(() => (id ? { marketId: id, side } : null), [id, side]);
  return (
    <div className="space-y-2">
      {prefill ? (
        <>
          <OrderTicket prefill={prefill} />
          <OwnHere market={market} last={last} always />
        </>
      ) : (
        <p className="px-1 text-[13px] leading-relaxed text-muted">Pythia cannot place an order for this market. It trades coins at your exchange, and US shares on the Trade page.</p>
      )}
      <Button full variant="ghost" size="sm" onClick={onClose}>
        Close
      </Button>
    </div>
  );
}
