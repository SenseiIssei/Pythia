// Under a plan on the chart: hand it to the order ticket. Nothing is sent
// here; the ticket has its own check and confirmation.

import { useState, type RefObject } from "react";
import { Button, Card } from "../design";
import { liveMode } from "../live";
import { ticketFromPlan } from "../planTicket";
import { useStore } from "../store";
import type { TicketPrefill } from "../ticket";
import type { MarketRef } from "../trading/feeds";
import type { LastPrice, PlanDraft } from "../trading/planState";
import { OrderTicket } from "./OrderTicket";

export default function PlanOrder({ market, draft, qty, last }: { market: MarketRef; draft: PlanDraft; qty: number | null; last: RefObject<LastPrice | null> }) {
  const { markets } = useStore();
  const [prefill, setPrefill] = useState<TicketPrefill | null>(null);
  if (liveMode() === "none") return null;
  const r = ticketFromPlan(market, draft, qty, markets);
  const take = () => {
    const now = ticketFromPlan(market, draft, qty, markets, last.current?.price);
    if ("prefill" in now) setPrefill(now.prefill);
  };
  if ("why" in r && !prefill) return <p className="px-1 text-[13px] leading-relaxed text-muted">{r.why}</p>;
  return (
    <>
      {!prefill && (
        <Card>
          <p className="mb-3 text-[13px] leading-relaxed text-muted">Fills in the order window with this plan. It starts with practice money, and nothing is sent before you confirm.</p>
          <Button full variant="secondary" onClick={take}>
            Make this an order
          </Button>
        </Card>
      )}
      {prefill && (
        <>
          <OrderTicket prefill={prefill} />
          <div className="flex gap-2">
            <Button full variant="secondary" size="sm" disabled={"why" in r} onClick={take}>
              Take the plan again
            </Button>
            <Button full variant="ghost" size="sm" onClick={() => setPrefill(null)}>
              Close
            </Button>
          </div>
          <p className="px-1 text-[13px] leading-relaxed text-faint">The chart shows Binance prices. Your exchange can differ a little; the check shows its own price.</p>
        </>
      )}
    </>
  );
}
