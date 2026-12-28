// Home's first card for somebody who trades their own account: what it is
// worth, what is in it, and the way to an order. Reads only.

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeftRight, ChartPie, Plug, RefreshCw } from "lucide-react";
import { BigNumber, Button, Card, IconButton, List, Notice, Skeleton, money } from "../design";
import { ordersFor } from "../holdingOrder";
import { holdingsNow } from "../holdingsNow";
import { openPage } from "../navigate";
import { errorText } from "../ticket";
import { fmtClock } from "../lib/intl";
import type { Now } from "../trading/portfolio";
import { useStorePick } from "../store";
import { HoldingRow, SellNote } from "./HoldingRow";

const FRESH = 60_000;
/** While the page is open, the accounts are read again this often. */
const EVERY = 3 * 60_000;
const LINES = 5;

export function RealAccount({ connected }: { connected: boolean }) {
  const [now, setNow] = useState<{ v: Now; at: number } | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const held = now?.v.holdings.slice(0, LINES) ?? [];
  const orders = useStorePick((s) => held.map((h) => ordersFor(h, s.markets, s.positions)));
  const at = useRef(0);

  const read = useCallback(async () => {
    setBusy(true);
    try {
      const v = await holdingsNow();
      at.current = Date.now();
      setNow({ v, at: at.current });
      setErr("");
    } catch (e) {
      setErr(errorText(e));
    }
    setBusy(false);
  }, []);
  useEffect(() => {
    if (!connected) return;
    if (Date.now() - at.current > FRESH) void read();
    const t = setInterval(() => void read(), EVERY);
    return () => clearInterval(t);
  }, [connected, read]);

  if (!connected) {
    return (
      <Card label="Your account">
        <h2 className="text-[22px] font-bold leading-tight tracking-tight text-ink">Connect your exchange or broker</h2>
        <p className="mt-2 text-[15px] leading-relaxed text-muted">
          Then you see your balance here and trade from Chartaurus: orders with stop and target, charts, a scanner and a journal. Your money stays where it is.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button icon={Plug} onClick={() => openPage("connect")}>
            Connect an account
          </Button>
          <Button variant="secondary" icon={ArrowLeftRight} onClick={() => openPage("trade")}>
            See the order window
          </Button>
        </div>
      </Card>
    );
  }
  const v = now?.v;
  return (
    <Card label="Your account" title="Your account" right={<IconButton icon={RefreshCw} label="Read the account again" onClick={() => !busy && void read()} />}>
      {!v && !err && <Skeleton className="h-11 w-56" />}
      {v && (
        <>
          <BigNumber size="xl" value={money(v.usd)} sub={<span className="text-[14px] text-muted">{`${v.real === 1 ? "One account" : `${v.real} accounts`}, read at ${fmtClock(new Date(now.at))}`}</span>} />
          {(v.silent.length > 0 || v.unpriced.length > 0) && (
            <p className="mt-2 text-[13px] text-warn">
              {v.silent.length > 0 && `${v.silent.map((a) => a.label).join(", ")} did not answer, so the sum is too low. `}
              {v.unpriced.length > 0 && `No price for ${v.unpriced.slice(0, 5).join(", ")}${v.unpriced.length > 5 ? ` and ${v.unpriced.length - 5} more` : ""}.`}
            </p>
          )}
          <List className="mt-3">
            {held.map((h, i) => (
              <HoldingRow key={`${h.kind}${h.name}`} name={h.name} subtitle={h.places.map((p) => p.place).join(", ")} right={h.usd != null ? money(h.usd) : "No price"} rightSub={<span className="text-muted">{Math.round(h.share * 100)}%</span>} orders={orders[i]} />
            ))}
          </List>
          <SellNote orders={orders} />
        </>
      )}
      {err && (
        <Notice tone="warning" title="The account could not be read" className="mt-2">
          {err}
          {now ? ` The numbers are from ${fmtClock(new Date(now.at))}.` : ""}
        </Notice>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button icon={ArrowLeftRight} onClick={() => openPage("trade")}>
          Trade
        </Button>
        <Button variant="secondary" icon={ChartPie} onClick={() => openPage("portfolio")}>
          Everything you hold
        </Button>
      </div>
    </Card>
  );
}
