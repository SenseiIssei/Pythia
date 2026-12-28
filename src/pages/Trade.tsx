// Orders by hand without a chart: the order ticket, what waits or rests, what it holds, and
// the switch for real money. The rules live in the engine (SAFETY.md, 3h).

import { Suspense, lazy, useEffect, useState } from "react";
import { Badge, Button, Field, Page, inputCls, money } from "../design";
import { Meter, More, Section, SwitchRow } from "../pagekit";
import { DayLimits } from "../components/DayLimits";
import { Drafts } from "../components/Drafts";
import { HandHistory, OpenOrders, Positions } from "../components/HandTables";
import { OrderTicket, type SizerContext } from "../components/OrderTicket";
import { RealTradingSheet } from "../components/RealTradingSheet";
import { REAL_VENUES } from "../account";
import { useStore, useStorePick } from "../store";
import { openPage } from "../navigate";
import { liveMode } from "../live";
import { exchangeName } from "../venueNames";
import {
  NO_HAND,
  errorText,
  parseNumber,
  setHandLimits,
  setHandLive,
  setStopsHere,
  takeTicket,
  type TicketPrefill,
} from "../ticket";
import type { Venue } from "../types";

const SizerSheet = lazy(() => import("../components/SizerSheet"));

export function Trade() {
  const [prefill, setPrefill] = useState<TicketPrefill | null>(null);
  // What another page offered is taken once this one is on the screen, not
  // while it renders: React may drop a first render and start over, and the
  // numbers were gone with it.
  useEffect(() => {
    const p = takeTicket();
    if (p) setPrefill(p);
  }, []);
  const { cryptoCostVenue, connected } = useStorePick((s) => ({ cryptoCostVenue: s.cryptoCostVenue, connected: REAL_VENUES.some((v) => s.live.connected.includes(v)) }));
  const [sizing, setSizing] = useState<SizerContext | null>(null);

  return (
    <Page
      title="Orders"
      subtitle="Order any market without its chart, shares too, and see what you hold, what waits and which limits apply."
      right={
        !connected && (
          <Button variant="secondary" size="sm" onClick={() => openPage("connect")}>
            Connect an account
          </Button>
        )
      }
    >
      <Drafts onOpen={setPrefill} />
      <OrderTicket
        prefill={prefill}
        sizer={(ctx) =>
          ctx.side === "buy" && (
            <Button type="button" variant="ghost" size="sm" onClick={() => setSizing(ctx)}>
              Work out how much to buy
            </Button>
          )
        }
      />
      {sizing && (
        <Suspense fallback={null}>
          <SizerSheet
            ctx={sizing}
            venue={sizing.marketId.startsWith("alpaca:") ? "alpaca" : cryptoCostVenue}
            onUse={(p) => {
              setPrefill(p);
              setSizing(null);
            }}
            onClose={() => setSizing(null)}
          />
        </Suspense>
      )}
      {liveMode() !== "none" && (
        <>
          <Section title="Positions" hint="Only what you bought by hand. Autopilots keep their own books.">
            <Positions />
          </Section>
          <Section title="Open orders">
            <OpenOrders />
          </Section>
          <StopsPlace />
          <Section title="History">
            <HandHistory />
          </Section>
          <DayLimits />
          <RealMoneySwitch />
        </>
      )}
      <p className="px-1 text-[13px] leading-relaxed text-faint">
        Chartaurus is a tool, not an adviser. It does not tell you what to buy, and none of its own studies has found a strategy that earns reliably. With real money you can lose everything you put in.
      </p>
    </Page>
  );
}

function StopsPlace() {
  const hand = useStore().hand ?? NO_HAND;
  const [error, setError] = useState("");
  return (
    <div>
      <SwitchRow
        label="Stops rest at the exchange"
        hint="For demo and real money. They then also work while Chartaurus is closed. Switched off, Chartaurus watches them and has to run."
        on={!hand.stopsHere}
        onChange={(on) => {
          setError("");
          setStopsHere(!on).catch((e) => setError(errorText(e)));
        }}
      />
      {error && (
        <p role="alert" className="mt-2 text-sm text-down">
          {error}
        </p>
      )}
    </div>
  );
}

/** Real orders by hand: off by default, switched on in one step per account, gone after a restart. */
function RealMoneySwitch() {
  const { live, cryptoCostVenue } = useStore();
  const hand = useStore().hand ?? NO_HAND;
  const [asking, setAsking] = useState<Venue | null>(null);
  const [error, setError] = useState("");
  const name = (v: Venue) => exchangeName(v === "crypto" ? cryptoCostVenue : v);
  const { perOrderUsd, perDayUsd } = hand.limits;
  return (
    <Section title="Real trading" hint="Switched on for each account. A restart of Chartaurus switches it off again.">
      {REAL_VENUES.map((v) => {
        const on = hand.liveOn.includes(v);
        const connected = live.connected.includes(v);
        return (
          <div key={v} className="flex items-center justify-between gap-3 border-b border-line py-3 last:border-0">
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[15px] font-semibold text-ink">
                {name(v)} {on ? <Badge tone="bad">On</Badge> : <Badge>Off</Badge>}
              </div>
              <div className="mt-0.5 text-[13px] text-muted">
                {on ? "Each order still needs its preview and your confirmation." : connected ? "Connected. One step is left." : "Not connected yet."}
              </div>
            </div>
            {on ? (
              <Button variant="secondary" size="sm" onClick={() => setHandLive(v, false).catch((e) => setError(errorText(e)))}>
                Switch off
              </Button>
            ) : !connected ? (
              <Button variant="secondary" size="sm" onClick={() => openPage("connect")}>
                Connect
              </Button>
            ) : (
              <Button variant="danger" size="sm" onClick={() => setAsking(v)}>
                Switch on
              </Button>
            )}
          </div>
        );
      })}
      <div className="mt-3 space-y-1.5">
        <div className="flex justify-between text-[13px] text-muted">
          <span>Bought by hand today</span>
          <span className="tabular">
            {money(hand.spentTodayUsd)} of {money(perDayUsd, 0)}
          </span>
        </div>
        <Meter label="Of your daily limit" pct={(hand.spentTodayUsd / perDayUsd) * 100} level={hand.spentTodayUsd >= perDayUsd * 0.8 ? "near" : "ok"} />
      </div>
      <More title={`Your limits: ${money(perOrderUsd, 0)} per order, ${money(perDayUsd, 0)} per day`}>
        <LimitsForm key={`${perOrderUsd}/${perDayUsd}`} perOrder={perOrderUsd} perDay={perDayUsd} />
      </More>
      {error && (
        <p role="alert" className="mt-2 text-sm text-down">
          {error}
        </p>
      )}
      {asking && <RealTradingSheet venue={asking} name={name(asking)} onClose={() => setAsking(null)} />}
    </Section>
  );
}

function LimitsForm({ perOrder, perDay }: { perOrder: number; perDay: number }) {
  const [a, setA] = useState(String(perOrder));
  const [b, setB] = useState(String(perDay));
  const [msg, setMsg] = useState("");
  async function save() {
    const [x, y] = [parseNumber(a), parseNumber(b)];
    if (x == null || y == null) return setMsg("Enter two amounts above 0.");
    try {
      await setHandLimits({ perOrderUsd: x, perDayUsd: y });
      setMsg("Saved.");
    } catch (e) {
      setMsg(errorText(e));
    }
  }
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Per order, dollars">
          <input className={inputCls} inputMode="decimal" value={a} onChange={(e) => setA(e.target.value)} />
        </Field>
        <Field label="Per day, dollars">
          <input className={inputCls} inputMode="decimal" value={b} onChange={(e) => setB(e.target.value)} />
        </Field>
      </div>
      <p className="text-[13px] text-faint">For real buys by hand. What you pay in euros counts in dollars at the rate of that moment. A higher limit switches real orders off, so you type the phrase again.</p>
      <Button variant="secondary" size="sm" onClick={() => void save()}>
        Save limits
      </Button>
      {msg && (
        <p role="status" className="text-[13px] text-muted">
          {msg}
        </p>
      )}
    </div>
  );
}
