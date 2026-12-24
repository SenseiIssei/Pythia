// Trading by hand: the order ticket, what waits or rests, what it holds, and
// the switch for real money. The rules live in the engine (SAFETY.md, 3h).

import { Suspense, lazy, useEffect, useState } from "react";
import { ArrowLeftRight, Hourglass } from "lucide-react";
import { Badge, Button, Field, List, ListRow, Notice, Page, Sheet, inputCls, money } from "../design";
import { Meter, More, Nothing, Row, Section, SwitchRow } from "../pagekit";
import { Drafts } from "../components/Drafts";
import { OrderTicket, SellAll, type SizerContext } from "../components/OrderTicket";
import { useStore } from "../store";
import { openPage } from "../navigate";
import { setUiMode } from "../uiMode";
import { liveMode } from "../live";
import { exchangeName } from "../venueNames";
import { fmtNumber } from "../lib/intl";
import { ago } from "../design/format";
import {
  HAND_PHRASE,
  NO_HAND,
  bookCurrency,
  cancelTicket,
  errorText,
  inMoney,
  isHandBook,
  parseNumber,
  setHandLevels,
  setHandLimits,
  setHandLive,
  setStopsHere,
  stopPlace,
  symbolCurrency,
  takeTicket,
  type HandStatus,
  type TicketPrefill,
  type TicketRoute,
} from "../ticket";
import type { PositionView, Venue } from "../types";

const SizerSheet = lazy(() => import("../components/SizerSheet"));

/** From here on the engine refuses to buy in euros. */
const RATE_OLD_MS = 10 * 60_000;

const amount = (n: number) => fmtNumber(n, "en-US", { maximumFractionDigits: 8 });

function RouteBadge({ route }: { route: TicketRoute }) {
  return route === "live" ? <Badge tone="bad">Real money</Badge> : route === "demo" ? <Badge tone="accent">Demo</Badge> : <Badge tone="good">Practice</Badge>;
}

export function Trade() {
  const [prefill, setPrefill] = useState<TicketPrefill | null>(() => takeTicket());
  // The page is kept when another one opens; shown again, it takes what that page offered.
  useEffect(() => {
    const p = takeTicket();
    if (p) setPrefill(p);
  }, []);
  const { cryptoCostVenue } = useStore();
  const [sizing, setSizing] = useState<SizerContext | null>(null);

  return (
    <Page
      title="Trade"
      subtitle="Place an order yourself, with practice money, in a demo account or for real. You always see the costs first."
      right={
        <Button variant="secondary" size="sm" onClick={() => openPage("connect")}>
          Connect an account
        </Button>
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
          <OpenOrders />
          <Holdings />
          <RealMoneySwitch />
        </>
      )}
      <p className="px-1 text-[13px] leading-relaxed text-faint">
        Pythia is a tool, not an adviser. It does not tell you what to buy, and none of its own studies has found a strategy that earns reliably. With real money you can lose everything you put in.
      </p>
    </Page>
  );
}

function OpenOrders() {
  const hand = useStore().hand ?? NO_HAND;
  const [error, setError] = useState("");
  const cancel = (id: string) => {
    setError("");
    cancelTicket(id).catch((e) => setError(errorText(e)));
  };
  // A stop sell that is its position's highest stop: at the exchange, or why not.
  const waitText = (id: string, symbol: string) => {
    const s = hand.stops?.find((x) => x.heldId === id);
    return s && `${amount(s.qty)}. ${stopPlace(s, inMoney(symbolCurrency(symbol)).price)}`;
  };
  const none = hand.held.length === 0 && hand.resting.length === 0;
  return (
    <Section title="Open orders" hint="A limit order rests at the exchange, and so does the highest stop sell of each holding. Everything else waits in Pythia and only works while Pythia runs.">
      {none && (
        <Nothing icon={Hourglass} title="No open orders">
          An order that waits for its price shows up here.
        </Nothing>
      )}
      <List>
        {hand.resting.map((o) => (
          <ListRow
            key={o.id}
            ticker={o.symbol.split("/")[0]}
            title={
              <>
                {o.side === "buy" ? "Buy" : "Sell"} {o.symbol} <RouteBadge route={o.route} />
              </>
            }
            subtitle={
              o.elsewhere
                ? `This order is at ${exchangeName(o.elsewhere)}, and Pythia is connected to another exchange now. Connect ${exchangeName(o.elsewhere)} again to follow it.`
                : o.unclear
                ? "The exchange gave no clear answer. Pythia is looking it up and sends nothing again."
                : `${amount(o.filledQty)} of ${amount(o.qty)} filled${o.limit != null ? ` · limit ${inMoney(symbolCurrency(o.symbol)).price(o.limit)}` : ""}`
            }
            right={
              <Button variant="secondary" size="sm" disabled={!o.elsewhere && (o.cancelling || o.unclear)} onClick={() => cancel(o.id)}>
                {o.elsewhere ? "Forget" : o.cancelling ? "Cancelling" : "Cancel"}
              </Button>
            }
          />
        ))}
        {hand.held.map(({ request: o, id, symbol, qty, out, afterStop }) => (
          <ListRow
            key={id}
            ticker={symbol.split("/")[0]}
            title={
              <>
                {o.side === "buy" ? "Buy" : "Sell"} {symbol} <RouteBadge route={o.route} />
              </>
            }
            subtitle={waitText(id, symbol) ?? (afterStop != null ? `${amount(qty)}: goes out once your stop is back from the exchange` : out ? `${amount(qty)}: its price came, the sell order is out` : `${amount(qty)} when the price ${(o.kind === "stop") === (o.side === "buy") ? "rises" : "falls"} to ${inMoney(o.currency ?? "usd").price(o.price ?? 0)} · waits in Pythia`)}
            right={
              <Button variant="secondary" size="sm" onClick={() => cancel(id)}>
                Cancel
              </Button>
            }
          />
        ))}
      </List>
      {error && (
        <p role="alert" className="mt-2 text-sm text-down">
          {error}
        </p>
      )}
    </Section>
  );
}

/** What a holding paid in euros cost and is worth per coin, in euros. */
function inEuros(p: PositionView, hand: HandStatus): { paid: number; now: number } | null {
  const rate = hand.euro?.rate ?? 0;
  if (bookCurrency(p.book) !== "eur" || rate <= 0) return null;
  return { paid: hand.euro?.paid[p.key ?? ""] ?? p.avgPrice / rate, now: p.lastPrice / rate };
}
const pairOf = (p: PositionView) => (bookCurrency(p.book) === "eur" ? `${p.symbol.split("/")[0]}/EUR` : p.symbol);

function Holdings() {
  const { positions } = useStore();
  const hand = useStore().hand ?? NO_HAND;
  const [edit, setEdit] = useState<PositionView | null>(null);
  const [error, setError] = useState("");
  const remove = (id: string) => {
    setError("");
    cancelTicket(id).catch((e) => setError(errorText(e)));
  };
  const mine = positions.filter((p) => isHandBook(p.book));
  const levels = (p: PositionView) => hand.levels.find((l) => l.key === p.key);
  return (
    <Section title="What you hold" hint="Only what you bought by hand. Autopilots keep their own books.">
      {mine.length === 0 && (
        <Nothing icon={ArrowLeftRight} title="Nothing yet">
          A filled buy shows up here with its stop-loss and target.
        </Nothing>
      )}
      <div className="divide-y divide-line">
        {mine.map((p) => {
          const l = levels(p);
          const top = hand.stops?.find((s) => s.key === p.key);
          const stop = top?.heldId ? undefined : top;
          const route: TicketRoute = p.live ? "live" : p.demo ? "demo" : "paper";
          const held = inEuros(p, hand);
          const { money, price: priceText } = inMoney(held ? "eur" : "usd");
          const [paid, now] = held ? [held.paid, held.now] : [p.avgPrice, p.lastPrice];
          const value = p.qty * now;
          const gain = held ? (held.now - held.paid) * p.qty : p.unrealized;
          return (
            <div key={p.key} className="py-3.5">
              <Row
                label={
                  <>
                    {pairOf(p)} <RouteBadge route={route} />
                  </>
                }
                sub={`${amount(p.qty)} bought at ${priceText(paid)}, now ${priceText(now)}`}
                value={money(gain)}
                tone={gain > 0 ? "up" : gain < 0 ? "down" : "plain"}
                valueSub={money(value)}
              />
              <p className="text-[13px] text-muted">
                {l && l.stopLoss > 0 ? `Stop-loss ${priceText(l.stopLoss)}` : "No stop-loss"} · {l && l.takeProfit > 0 ? `target ${priceText(l.takeProfit)}` : "no target"}
              </p>
              {stop && <p className={`mt-0.5 text-[13px] ${stop.place === "unclear" ? "text-warn" : "text-faint"}`}>{stopPlace(stop, priceText, !!l && l.takeProfit > 0)}</p>}
              {top?.heldId && l && l.stopLoss > 0 && (
                <p className="mt-0.5 text-[13px] text-faint">Your stop order at {priceText(top.price)} comes first. Until it has sold, Pythia watches this stop-loss, only while it runs.</p>
              )}
              <div className="mt-2 flex justify-end gap-2">
                {stop?.place === "unclear" && stop.id && (
                  <Button variant="secondary" size="sm" onClick={() => remove(stop.id ?? "")}>
                    Remove the stop
                  </Button>
                )}
                <Button variant="secondary" size="sm" onClick={() => setEdit(p)}>
                  Stop and target
                </Button>
                <SellAll marketId={p.marketId} route={route} currency={bookCurrency(p.book)} />
              </div>
            </div>
          );
        })}
      </div>
      {mine.some((p) => bookCurrency(p.book) === "eur") && hand.euro && Date.now() - hand.euro.atMs > RATE_OLD_MS && (
        <p className="py-2 text-[13px] text-warn">The euro's price in dollars was last read {ago(hand.euro.atMs)}. Until it is back, amounts in euros can be a little off.</p>
      )}
      <SwitchRow
        label="Stops rest at the exchange"
        hint="For demo and real money. They then also work while Pythia is closed. Switched off, Pythia watches them and has to run."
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
      {edit?.key && <LevelsSheet key={edit.key} p={edit} now={inEuros(edit, hand)?.now ?? edit.lastPrice} here={!!hand.stopsHere} stop={levels(edit)?.stopLoss} target={levels(edit)?.takeProfit} onClose={() => setEdit(null)} />}
    </Section>
  );
}

function LevelsSheet({ p, now, here, stop, target, onClose }: { p: PositionView; now: number; here: boolean; stop?: number; target?: number; onClose: () => void }) {
  const euros = bookCurrency(p.book) === "eur";
  const [s, setS] = useState(stop ? String(stop) : "");
  const [t, setT] = useState(target ? String(target) : "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function save() {
    const read = (x: string) => (x.trim() ? parseNumber(x) : undefined);
    const [a, b] = [read(s), read(t)];
    if (a === null || b === null) return setError("Enter a price, or leave the field empty.");
    setBusy(true);
    try {
      await setHandLevels(p.key ?? "", a, b);
      onClose();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }
  return (
    <Sheet
      open
      onClose={onClose}
      title={`Stop and target for ${pairOf(p)}`}
      footer={
        <Button full disabled={busy} onClick={() => void save()}>
          Save
        </Button>
      }
    >
      <p className="mb-4 text-sm text-muted">Now {inMoney(euros ? "eur" : "usd").price(now)}{euros ? ". Both are in euros" : ""}. When the price reaches one of them, everything is sold.{" "}
        {here || !(p.live || p.demo)
          ? "Pythia watches both itself, so they only work while Pythia runs."
          : "Pythia puts the stop at the exchange, where it also works while Pythia is closed. The target goes there with it if the exchange keeps both for the same coins. If not, Pythia watches it, only while it runs."}
      </p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Stop-loss">
          <input className={inputCls} inputMode="decimal" value={s} placeholder="None" onChange={(e) => setS(e.target.value)} />
        </Field>
        <Field label="Target">
          <input className={inputCls} inputMode="decimal" value={t} placeholder="None" onChange={(e) => setT(e.target.value)} />
        </Field>
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-down">
          {error}
        </p>
      )}
    </Sheet>
  );
}

const REAL: Venue[] = ["crypto", "alpaca"];

/** The way to real orders by hand: off by default, per venue, gone after a restart. */
function RealMoneySwitch() {
  const { live, cryptoCostVenue } = useStore();
  const hand = useStore().hand ?? NO_HAND;
  const [asking, setAsking] = useState<Venue | null>(null);
  const [error, setError] = useState("");
  const name = (v: Venue) => exchangeName(v === "crypto" ? cryptoCostVenue : v);
  const { perOrderUsd, perDayUsd } = hand.limits;
  return (
    <Section title="Real money" hint="Off until you switch it on, for each account. A restart switches it off again.">
      {REAL.map((v) => {
        const on = hand.liveOn.includes(v);
        const connected = live.connected.includes(v);
        const armed = live.armed && !live.paper && !live.dryRun && live.venues.includes(v);
        return (
          <div key={v} className="flex items-center justify-between gap-3 border-b border-line py-3 last:border-0">
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[15px] font-semibold text-ink">
                {name(v)} {on ? <Badge tone="bad">On</Badge> : <Badge>Off</Badge>}
              </div>
              <div className="mt-0.5 text-[13px] text-muted">
                {on
                  ? "Each order still needs its preview and your confirmation."
                  : !connected
                    ? "Step 1 of 3: connect the account."
                    : !armed
                      ? "Step 2 of 3: arm live trading on the Live page."
                      : "Step 3 of 3: allow orders by hand."}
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
            ) : !armed ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  // The Live page only exists in the advanced view.
                  setUiMode("advanced");
                  openPage("live");
                }}
              >
                Open Live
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
      {asking && <PhraseSheet venue={asking} name={name(asking)} perOrder={perOrderUsd} perDay={perDayUsd} onClose={() => setAsking(null)} />}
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

function PhraseSheet({ venue, name, perOrder, perDay, onClose }: { venue: Venue; name: string; perOrder: number; perDay: number; onClose: () => void }) {
  const [phrase, setPhrase] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function go() {
    setBusy(true);
    try {
      await setHandLive(venue, true, phrase);
      onClose();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }
  return (
    <Sheet
      open
      onClose={onClose}
      title={`Real orders by hand on ${name}`}
      footer={
        <div className="grid grid-cols-2 gap-2">
          <Button variant="secondary" full onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" full disabled={busy || phrase.trim() !== HAND_PHRASE} onClick={() => void go()}>
            Switch on
          </Button>
        </div>
      }
    >
      <Notice tone="danger" title="This is your own money">
        After this, an order you confirm here is bought or sold for real on {name}: at most {money(perOrder, 0)} per order and {money(perDay, 0)} per day. You can lose all of it.
      </Notice>
      <Field label={`Type ${HAND_PHRASE}`} className="mt-4">
        <input className={inputCls} autoComplete="off" spellCheck={false} value={phrase} onChange={(e) => setPhrase(e.target.value)} />
      </Field>
      {error && (
        <p role="alert" className="mt-3 text-sm text-down">
          {error}
        </p>
      )}
    </Sheet>
  );
}
