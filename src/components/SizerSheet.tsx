// The position calculator for the order ticket: how much to buy so that the
// stop costs only what was decided before.

import { useState } from "react";
import { Button, Sheet } from "../design";
import type { TicketPrefill } from "../ticket";
import { parseAmount, priceText, type PlanDraft } from "../trading/planState";
import type { SizerContext } from "./OrderTicket";
import { PositionCalc } from "./PositionCalc";

export default function SizerSheet({ ctx, venue, onUse, onClose }: { ctx: SizerContext; venue: string; onUse: (p: TicketPrefill) => void; onClose: () => void }) {
  const text = (n: number | null) => (n ? priceText(n) : "");
  const [draft, setDraft] = useState<PlanDraft>({ side: "long", entry: text(ctx.entry), stop: text(ctx.stopLoss), target: text(ctx.takeProfit) });
  const [qty, setQty] = useState<number | null>(null);
  const short = draft.side === "short";
  function use() {
    if (!qty) return;
    const [stop, target] = [parseAmount(draft.stop), parseAmount(draft.target)];
    onUse({
      marketId: ctx.marketId,
      side: "buy",
      kind: ctx.kind,
      currency: ctx.currency,
      price: ctx.kind === "market" ? undefined : parseAmount(draft.entry),
      qty,
      stopLoss: stop > 0 ? stop : undefined,
      takeProfit: target > 0 ? target : undefined,
    });
  }
  return (
    <Sheet
      open
      onClose={onClose}
      title="How much to buy"
      footer={
        <Button full disabled={!qty || short} onClick={use}>
          {short ? "Only buying is possible here" : "Use this amount"}
        </Button>
      }
    >
      <PositionCalc draft={draft} onChange={setDraft} base={ctx.marketId.split(":")[1]?.split("/")[0] ?? null} venue={venue} account={ctx.freeCash ?? undefined} onQty={setQty} currency={ctx.currency === "eur" ? "EUR" : "USD"} />
    </Sheet>
  );
}
