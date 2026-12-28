// Buy or sell the market on the chart, beside it. The order window has its own
// check and confirmation; this only fills in the market and the side.

import { useMemo } from "react";
import { Button } from "../design";
import { useStore } from "../store";
import { marketIdFor } from "../ticket";
import { baseOf, type MarketRef } from "../trading/feeds";
import type { Side } from "../types";
import { OrderTicket } from "./OrderTicket";

export default function ChartOrder({ market, side, onClose }: { market: MarketRef; side: Side; onClose: () => void }) {
  const { markets } = useStore();
  const id = market.source === "binance" ? marketIdFor(markets, baseOf(market)) : null;
  const prefill = useMemo(() => (id ? { marketId: id, side } : null), [id, side]);
  return (
    <div className="space-y-2">
      {prefill ? (
        <>
          <OrderTicket prefill={prefill} />
          <p className="px-1 text-[13px] leading-relaxed text-faint">The chart shows Binance prices. Your exchange can differ a little; the check shows its own price.</p>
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
