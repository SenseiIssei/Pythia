// Buy or sell the market on the chart, beside it. The order window has its own
// check and confirmation; this only fills in the market and the side.

import { useEffect, useMemo, useState, type RefObject } from "react";
import { Button } from "../design";
import { useStore } from "../store";
import { marketIdFor } from "../ticket";
import { baseOf, type MarketRef } from "../trading/feeds";
import { addStockMarket } from "../trading/stocks";
import type { LastPrice } from "../trading/planState";
import type { Side } from "../types";
import { OrderTicket } from "./OrderTicket";
import OwnHere from "./OwnHere";

export default function ChartOrder({ market, side, last, onClose }: { market: MarketRef; side: Side; last: RefObject<LastPrice | null>; onClose: () => void }) {
  const { markets } = useStore();
  // A US share gets its market in the engine first, if it has none yet.
  const [share, setShare] = useState<{ symbol: string; id: string | null; why: string | null } | null>(null);
  const symbol = market.source === "alpaca" ? market.symbol : null;
  useEffect(() => {
    if (!symbol) return;
    let live = true;
    setShare({ symbol, id: null, why: null });
    addStockMarket(symbol).then(
      (id) => live && setShare({ symbol, id, why: null }),
      (e) => live && setShare({ symbol, id: null, why: String(e instanceof Error ? e.message : e) }),
    );
    return () => {
      live = false;
    };
  }, [symbol]);
  const id = market.source === "binance" ? marketIdFor(markets, baseOf(market)) : share?.symbol === symbol ? share?.id ?? null : null;
  const prefill = useMemo(() => (id ? { marketId: id, side } : null), [id, side]);
  return (
    <div className="space-y-2">
      {symbol && !prefill ? (
        <p className="px-1 text-[13px] leading-relaxed text-muted">{share?.why ?? `Getting ${symbol} ready for the order window.`}</p>
      ) : prefill ? (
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
