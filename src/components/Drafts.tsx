// Orders an AI program or Chartaurus's assistant drafted (docs/CONNECT.md, section 3). A draft is only
// text: opening it fills the order window, which starts with practice money,
// and from there on it is an order by hand with its preview and confirmation.

import { useState } from "react";
import { Badge, Button, Card, money, price as priceText } from "../design";
import { useStore } from "../store";
import { fmtNumber } from "../lib/intl";
import { dropDraft, errorText, prefillFrom, type Draft, type TicketPrefill } from "../ticket";

const NONE: Draft[] = [];

export function Drafts({ onOpen }: { onOpen: (p: TicketPrefill) => void }) {
  const drafts = useStore().hand?.drafts ?? NONE;
  const [error, setError] = useState("");
  const [taking, setTaking] = useState("");
  // Taken from the list first, so that one draft fills the window once.
  const take = async (d: Draft, open: boolean) => {
    setError("");
    setTaking(d.id);
    try {
      await dropDraft(d.id);
      if (open) onOpen(prefillFrom(d));
    } catch (e) {
      setError(errorText(e));
      setTaking("");
    }
  };
  if (drafts.length === 0 && !error) return null;
  return (
    <Card title="Order drafts from an AI">
      <p className="text-sm leading-relaxed text-muted">Nothing was sent. Open one to see the costs and decide yourself. Chartaurus has not checked whether the idea is any good. Drafts disappear after 30 minutes.</p>
      <div className="divide-y divide-line">
        {drafts.map((d) => (
          <DraftRow key={d.id} d={d} busy={taking === d.id} onOpen={() => void take(d, true)} onDrop={() => void take(d, false)} />
        ))}
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-down">
          {error}
        </p>
      )}
    </Card>
  );
}

const KIND = { market: "at the market price", limit: "limit", stop: "when the price reaches" };

function DraftRow({ d, busy, onOpen, onDrop }: { d: Draft; busy: boolean; onOpen: () => void; onDrop: () => void }) {
  const amount = d.notional != null ? money(d.notional) : `${fmtNumber(d.qty ?? 0, "en-US", { maximumFractionDigits: 8 })} ${d.symbol.split("/")[0]}`;
  return (
    <div className="py-3.5">
      <p className="font-semibold text-ink">
        {d.side === "buy" ? "Buy" : "Sell"} {d.symbol} for {amount} <Badge>Draft</Badge>
      </p>
      <p className="mt-0.5 text-[13px] text-muted">
        {KIND[d.kind]}
        {d.price != null && ` ${priceText(d.price)}`}
        {d.stopLoss != null && ` · stop-loss ${priceText(d.stopLoss)}`}
        {d.takeProfit != null && ` · target ${priceText(d.takeProfit)}`}
      </p>
      <blockquote className="mt-2 whitespace-pre-line break-words border-l-2 border-line pl-3 text-sm text-muted">
        {d.reason}
        <span className="mt-1 block text-[13px] text-faint">{d.own ? `From ${d.client}` : `From a program that calls itself ${d.client}`}</span>
      </blockquote>
      <div className="mt-3 flex justify-end gap-2">
        <Button variant="ghost" size="sm" disabled={busy} onClick={onDrop}>
          Discard
        </Button>
        <Button variant="secondary" size="sm" disabled={busy} onClick={onOpen}>
          Open in the order window
        </Button>
      </div>
    </div>
  );
}
