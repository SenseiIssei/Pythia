// One idea in full: what, why, what speaks against it, the numbers after
// costs, how the rule did in our tests, and the way to the order window, which
// has its own check and confirmation. Nothing is sent from here.

import { useState } from "react";
import { Badge, Button, Sheet } from "../design";
import { Row } from "../pagekit";
import { setChartMarket } from "../components/ChartToolbar";
import { liveMode } from "../live";
import { openPage } from "../navigate";
import { marketIdFor, offerTicket, type TicketPrefill } from "../ticket";
import type { MarketEvent } from "../trading/events";
import type { Market } from "../types";
import { AskOwn } from "./AskOwn";
import { EVIDENCE, NO_EDGE } from "./evidence";
import type { Idea } from "./log";
import { stopOf, targetOf, TF } from "./rules";
import { LEVELS_TEXT, againstIt, asText, coinName, forIt, measured, numbersOf, percent, priceText, resultText, whatText } from "./words";

/** Six digits: what an exchange takes, and what fits the field. */
const short = (n: number) => Number(n.toPrecision(6));

/** The order window for an idea of a rule that passed our test, or why there is none. It waits at the idea's price and never pays more. */
export function ticketFor(x: Idea, markets: readonly Market[], price: number | null): { prefill: TicketPrefill } | { why: string } {
  if (!EVIDENCE[x.rule].passed) return { why: "No order button here: this rule lost money in our test." };
  if (liveMode() === "none") return { why: "Orders need the desktop app or a connected backend." };
  const marketId = marketIdFor(markets, coinName(x.m));
  if (!marketId) return { why: "Chartaurus does not trade this coin." };
  const [stop, target] = [stopOf(x.p, x.u), targetOf(x.p, x.u)];
  if (x.r || (price != null && (price <= stop || price >= target))) return { why: "This idea is over: the price has been at its stop or its target." };
  return { prefill: { marketId, side: "buy", kind: "limit", price: short(x.p), stopLoss: short(stop), takeProfit: short(target) } };
}

export function IdeaSheet({ idea: x, last, markets, soon, score, onClose }: { idea: Idea; last: { price: number; at: string } | null; markets: readonly Market[]; soon: readonly MarketEvent[]; score: string; onClose: () => void }) {
  const [asking, setAsking] = useState(false);
  const n = numbersOf(x);
  const m = measured(x);
  const t = ticketFor(x, markets, last?.price ?? null);
  const more = forIt(x);
  return (
    <Sheet
      open
      onClose={onClose}
      title={coinName(x.m)}
      footer={
        <div className="space-y-2">
          {"prefill" in t ? (
            <Button
              full
              onClick={() => {
                offerTicket(t.prefill);
                onClose();
                openPage("trade");
              }}
            >
              Open the order window
            </Button>
          ) : (
            <p className="text-center text-[13px] text-muted">{t.why}</p>
          )}
          <p className="text-center text-[12px] text-faint">{"prefill" in t ? "Nothing is sent before you choose an amount, see the costs and confirm." : "Not advice. You decide."}</p>
        </div>
      }
    >
      <div className="space-y-5">
        <div>
          <Badge tone="warn">{NO_EDGE}</Badge>
          <p className="mt-2 text-[17px] font-semibold leading-snug text-ink">{whatText(x)}</p>
          {more.length > 0 && <p className="mt-1 text-[14px] leading-relaxed text-muted">{more.join(" ")}</p>}
          <button
            type="button"
            className="mt-1 text-[14px] font-semibold text-accent hover:underline"
            onClick={() => {
              setChartMarket(x.m, TF);
              onClose();
              openPage("chart");
            }}
          >
            See it on the chart
          </button>
        </div>

        <div>
          <h3 className="text-[15px] font-semibold text-ink">What speaks against it</h3>
          <ul className="mt-1 list-disc space-y-1 ps-5 text-[14px] leading-relaxed text-muted">
            {againstIt(x, soon).map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </div>

        <div className="divide-y divide-line">
          <Row label="Entry" value={priceText(n.entry)} sub={last ? `At ${last.at}: ${priceText(last.price)}` : undefined} />
          <Row label="Stop-loss" value={priceText(n.stop)} valueSub={`${percent(n.atStop)} after costs`} />
          <Row label="Target" value={priceText(n.target)} valueSub={`+${percent(n.atTarget)} after costs`} />
          <Row label="Costs, both sides" value={percent(n.cost)} />
        </div>
        <p className="text-[13px] leading-relaxed text-faint">{LEVELS_TEXT}</p>

        <div>
          <h3 className="text-[15px] font-semibold text-ink">How the rule did in our tests</h3>
          <p className="mt-1 text-[14px] leading-relaxed text-muted">{m.tested}</p>
          <p className="mt-1 text-[14px] leading-relaxed text-ink">{m.result}</p>
        </div>

        <div className="rounded-card bg-surface-2 px-4 py-3 text-[13px] leading-relaxed text-muted">
          <p className="font-semibold text-ink">{resultText(x)}</p>
          <p>
            Beside it, drawn by lot: {coinName(x.twin.m)}. {resultText({ ...x, r: x.twin.r })}.
          </p>
        </div>

        {asking ? (
          <AskOwn facts={asText(x, soon, score)} />
        ) : (
          <Button variant="ghost" size="sm" onClick={() => setAsking(true)}>
            Get a second opinion from my own AI
          </Button>
        )}
      </div>
    </Sheet>
  );
}
