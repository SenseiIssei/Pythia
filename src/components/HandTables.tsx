// What was traded by hand, as tables: held now, waiting, and done. Under the
// chart and on the Orders page. Autopilots keep their own books.

import { Fragment, useState, type ReactNode } from "react";
import { Button, Field, Sheet, inputCls } from "../design";
import { ago } from "../design/format";
import { fmtDateTime, fmtNumber } from "../lib/intl";
import { useStore, useStorePick } from "../store";
import {
  NO_HAND,
  bookCurrency,
  cancelTicket,
  errorText,
  inMoney,
  isHandBook,
  parseNumber,
  readTargets,
  setHandLevels,
  stopPlace,
  symbolCurrency,
  type HandStatus,
  type TargetPart,
  type TargetText,
  type TicketRoute,
} from "../ticket";
import type { Order, PositionView } from "../types";
import { exchangeName } from "../venueNames";
import { SellAll } from "./OrderTicket";
import { AddTarget, TargetRows } from "./TargetRows";

/** From here on the engine refuses to buy in euros. */
const RATE_OLD_MS = 10 * 60_000;

const amount = (n: number) => fmtNumber(n, "en-US", { maximumFractionDigits: 8 });
// i18n: words
const ROUTE: Record<TicketRoute, string> = { paper: "Practice", demo: "Demo", live: "Real" };
const routeOf = (p: Pick<PositionView, "live" | "demo">): TicketRoute => (p.live ? "live" : p.demo ? "demo" : "paper");

/** The orders in the history that a person gave. */
export const byHand = (o: Order) => o.strategyId === "manual" && (o.status === "filled" || o.filledQty > 0 || o.status === "rejected");

/** How many positions and waiting orders there are. */
export function useHandCounts(): { held: number; waiting: number } {
  return useStorePick((s) => ({
    held: s.positions.filter((p) => isHandBook(p.book)).length,
    waiting: (s.hand?.held.length ?? 0) + (s.hand?.resting.length ?? 0),
  }));
}

function Table({ head, children }: { head: { label: string; left?: boolean; wide?: boolean }[]; children: ReactNode }) {
  return (
    <table className="tabular w-full border-collapse text-[13px]">
      <thead>
        <tr className="text-start text-[12px] text-muted">
          {head.map((h) => (
            <th key={h.label} scope="col" className={`whitespace-nowrap py-1.5 font-normal first:ps-0 ${h.left ? "pe-3" : "ps-3 text-end"} ${h.wide ? "max-md:hidden" : ""}`}>
              {h.label}
            </th>
          ))}
          <th scope="col">
            <span className="sr-only">Actions</span>
          </th>
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  );
}

const tr = "border-t border-line align-top";
const td = "py-2 ps-3 text-end text-ink";
const wide = `${td} max-md:hidden`;
const first = "py-2 pe-3 text-start";
const sub = "block text-[12px] text-muted";

const Problem = ({ children }: { children: string }) =>
  children && (
    <p role="alert" className="py-2 text-[13px] text-down">
      {children}
    </p>
  );
const Empty = ({ children }: { children: ReactNode }) => <p className="py-4 text-[13px] text-muted">{children}</p>;

function Market({ symbol, route, onPick }: { symbol: string; route: TicketRoute; onPick?: (symbol: string) => void }) {
  return (
    <>
      {onPick ? (
        <button type="button" onClick={() => onPick(symbol)} title="Show it on the chart" className="font-semibold text-ink hover:underline">
          {symbol}
        </button>
      ) : (
        <span className="font-semibold text-ink">{symbol}</span>
      )}
      <span className={`${sub} ${route === "live" ? "!text-down" : ""}`}>{ROUTE[route]}</span>
    </>
  );
}

/** What a holding paid in euros cost and is worth per coin, in euros. */
function inEuros(p: PositionView, hand: HandStatus): { paid: number; now: number } | null {
  const rate = hand.euro?.rate ?? 0;
  if (bookCurrency(p.book) !== "eur" || rate <= 0) return null;
  return { paid: hand.euro?.paid[p.key ?? ""] ?? p.avgPrice / rate, now: p.lastPrice / rate };
}
const pairOf = (p: PositionView) => (bookCurrency(p.book) === "eur" ? `${p.symbol.split("/")[0]}/EUR` : p.symbol);

export function Positions({ onPick }: { onPick?: (symbol: string) => void }) {
  const { positions } = useStore();
  const hand = useStore().hand ?? NO_HAND;
  const [edit, setEdit] = useState<PositionView | null>(null);
  const [error, setError] = useState("");
  const mine = positions.filter((p) => isHandBook(p.book));
  const levels = (p: PositionView) => hand.levels.find((l) => l.key === p.key);
  if (mine.length === 0) return <Empty>Nothing held. What you buy by hand shows up here with its stop and target.</Empty>;
  return (
    <>
      <Table
        head={[
          { label: "Market", left: true },
          { label: "Amount", wide: true },
          { label: "Bought at", wide: true },
          { label: "Price now", wide: true },
          { label: "Stop-loss" },
          { label: "Target", wide: true },
          { label: "Result" },
        ]}
      >
        {mine.map((p) => {
          const l = levels(p);
          const at = hand.stops?.find((s) => s.key === p.key);
          const stop = at?.heldId ? undefined : at;
          const route = routeOf(p);
          const held = inEuros(p, hand);
          const { money, price } = inMoney(held ? "eur" : "usd");
          const [paid, now] = held ? [held.paid, held.now] : [p.avgPrice, p.lastPrice];
          const gain = held ? (held.now - held.paid) * p.qty : p.unrealized;
          const share = paid > 0 ? (now / paid - 1) * 100 : 0;
          const has = !!l && l.stopLoss > 0;
          const parts = l?.targets ?? [];
          const targets = parts.length || (l && l.takeProfit > 0 ? 1 : 0);
          // On a practice account every stop is Chartaurus's own; elsewhere it matters whether it works while Chartaurus is closed.
          const where = !has || route === "paper" ? "" : stop?.place === "exchange" ? "at the exchange" : stop?.place === "moving" ? "on its way" : stop?.place === "unclear" ? "unclear" : "in Chartaurus";
          const note =
            stop?.place === "unclear"
              ? stopPlace(stop, price, targets)
              : at?.heldId && has
                ? `Your stop order at ${price(at.price)} comes first. Until it has sold, Chartaurus watches this stop-loss, only while it runs.`
                : "";
          return (
            <Fragment key={p.key}>
              <tr className={tr}>
                <td className={first}>
                  <Market symbol={pairOf(p)} route={route} onPick={onPick} />
                </td>
                <td className={wide}>
                  {amount(p.qty)}
                  <span className={sub}>{money(p.qty * now)}</span>
                </td>
                <td className={wide}>{price(paid)}</td>
                <td className={wide}>{price(now)}</td>
                <td className={td} title={stop ? stopPlace(stop, price, targets) : undefined}>
                  {has ? price(l.stopLoss) : <span className="text-muted">none</span>}
                  {where && <span className={`${sub} ${stop?.place === "unclear" ? "!text-warn" : ""}`}>{where}</span>}
                </td>
                <td className={wide}>
                  {parts.length
                    ? parts.map((t) => (
                        <span key={t.price} className="block whitespace-nowrap">
                          {price(t.price)} <span className="text-[12px] text-muted">{share2(t.pct)} %</span>
                        </span>
                      ))
                    : targets && l
                      ? price(l.takeProfit)
                      : <span className="text-muted">none</span>}
                </td>
                <td className={`${td} whitespace-nowrap ${gain > 0 ? "!text-up" : gain < 0 ? "!text-down" : ""}`}>
                  {gain < 0 ? "\u2212" : "+"}
                  {money(Math.abs(gain))}
                  <span className="block text-[12px]">
                    {share < 0 ? "\u2212" : "+"}
                    {Math.abs(share).toFixed(2)} %
                  </span>
                </td>
                <td className="py-1.5 ps-3">
                  <span className="flex flex-wrap justify-end gap-1.5">
                    <Button variant="secondary" size="sm" onClick={() => setEdit(p)} title="Change the stop and the target" ariaLabel={`Edit stop and target for ${pairOf(p)}`}>
                      Edit
                    </Button>
                    <SellAll marketId={p.marketId} route={route} currency={bookCurrency(p.book)} />
                  </span>
                </td>
              </tr>
              {note && (
                <tr>
                  <td colSpan={8} className={`pb-2 text-[12px] ${stop?.place === "unclear" ? "text-warn" : "text-muted"}`}>
                    {note}{" "}
                    {stop?.place === "unclear" && stop.id && (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setError("");
                          cancelTicket(stop.id ?? "").catch((e) => setError(errorText(e)));
                        }}
                      >
                        Remove the stop
                      </Button>
                    )}
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </Table>
      {mine.some((p) => bookCurrency(p.book) === "eur") && hand.euro && Date.now() - hand.euro.atMs > RATE_OLD_MS && (
        <p className="py-2 text-[13px] text-warn">The euro's price in dollars was last read {ago(hand.euro.atMs)}. Until it is back, amounts in euros can be a little off.</p>
      )}
      <Problem>{error}</Problem>
      {edit?.key && <LevelsSheet key={edit.key} p={edit} now={inEuros(edit, hand)?.now ?? edit.lastPrice} here={!!hand.stopsHere} stop={levels(edit)?.stopLoss} target={levels(edit)?.takeProfit} parts={levels(edit)?.targets} onClose={() => setEdit(null)} />}
    </>
  );
}

export function OpenOrders({ onPick }: { onPick?: (symbol: string) => void }) {
  const hand = useStore().hand ?? NO_HAND;
  const [error, setError] = useState("");
  const cancel = (id: string) => {
    setError("");
    cancelTicket(id).catch((e) => setError(errorText(e)));
  };
  if (hand.held.length === 0 && hand.resting.length === 0) return <Empty>No open orders. A limit order rests at the exchange; what waits in Chartaurus only works while Chartaurus runs.</Empty>;
  return (
    <>
      <Table head={[{ label: "Market", left: true }, { label: "Order", left: true }, { label: "Price" }, { label: "Amount" }, { label: "Where", wide: true }]}>
        {hand.resting.map((o) => {
          const note = o.elsewhere
            ? `At ${exchangeName(o.elsewhere)}, and Chartaurus is connected to another exchange now. Connect ${exchangeName(o.elsewhere)} again to follow it.`
            : o.unclear
              ? "The exchange gave no clear answer. Chartaurus is looking it up and sends nothing again."
              : "";
          return (
            <Fragment key={o.id}>
              <tr className={tr}>
                <td className={first}>
                  <Market symbol={o.symbol} route={o.route} onPick={onPick} />
                </td>
                <td className={first}>
                  <span className={o.side === "buy" ? "text-up" : "text-down"}>{o.side === "buy" ? "Buy" : "Sell"}</span> {o.limit != null ? "limit" : ""}
                </td>
                <td className={td}>{o.limit != null ? inMoney(symbolCurrency(o.symbol)).price(o.limit) : "market"}</td>
                <td className={td}>
                  {amount(o.qty)}
                  {o.filledQty > 0 && <span className={sub}>{amount(o.filledQty)} filled</span>}
                </td>
                <td className={wide}>{o.route === "paper" ? "Practice book" : "at the exchange"}</td>
                <td className="py-1.5 ps-3 text-end">
                  <Button variant="secondary" size="sm" disabled={!o.elsewhere && (o.cancelling || o.unclear)} onClick={() => cancel(o.id)}>
                    {o.elsewhere ? "Forget" : o.cancelling ? "Cancelling" : "Cancel"}
                  </Button>
                </td>
              </tr>
              {note && (
                <tr>
                  <td colSpan={6} className="pb-2 text-[12px] text-warn">
                    {note}
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
        {hand.held.map(({ request: o, id, symbol, qty, out, afterStop }) => {
          const { price } = inMoney(symbolCurrency(symbol));
          // A stop sell that is its position's highest stop: at the exchange, or why not.
          const s = hand.stops?.find((x) => x.heldId === id);
          const note = s ? stopPlace(s, price) : afterStop != null ? "Goes out once your stop is back from the exchange." : out ? "Its price came, the sell order is out." : "";
          return (
            <Fragment key={id}>
              <tr className={tr}>
                <td className={first}>
                  <Market symbol={symbol} route={o.route} onPick={onPick} />
                </td>
                <td className={first}>
                  <span className={o.side === "buy" ? "text-up" : "text-down"}>{o.side === "buy" ? "Buy" : "Sell"}</span> {o.kind}
                </td>
                <td className={td}>{o.price != null ? price(o.price) : "market"}</td>
                <td className={td}>{amount(qty)}</td>
                <td className={wide}>{s?.place === "exchange" ? "at the exchange" : "in Chartaurus"}</td>
                <td className="py-1.5 ps-3 text-end">
                  <Button variant="secondary" size="sm" onClick={() => cancel(id)}>
                    Cancel
                  </Button>
                </td>
              </tr>
              {note && (
                <tr>
                  <td colSpan={6} className="pb-2 text-[12px] text-muted">
                    {note}
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </Table>
      <Problem>{error}</Problem>
    </>
  );
}

const SHOWN = 50;
const NO_PARTS: readonly TargetPart[] = [];

export function HandHistory({ onPick }: { onPick?: (symbol: string) => void }) {
  const { orders, markets } = useStore();
  const rows = orders.filter(byHand).slice(0, SHOWN);
  if (rows.length === 0) return <Empty>No orders by hand yet. Every fill shows up here with its price and fee.</Empty>;
  return (
    <Table head={[{ label: "Market", left: true }, { label: "Order", left: true }, { label: "Price" }, { label: "Amount" }, { label: "Fee", wide: true }, { label: "Time", wide: true }]}>
      {rows.map((o) => {
        const symbol = markets.find((m) => m.id === o.marketId)?.symbol ?? o.marketId;
        const { money, price } = inMoney("usd");
        return (
          <Fragment key={o.id}>
            <tr className={tr}>
              <td className={first}>
                <Market symbol={symbol} route={o.route ?? "paper"} onPick={onPick} />
              </td>
              <td className={first}>
                <span className={o.side === "buy" ? "text-up" : "text-down"}>{o.side === "buy" ? "Bought" : "Sold"}</span>
                {o.status === "rejected" && <span className={sub}>refused</span>}
              </td>
              <td className={td}>{o.avgFillPrice ? price(o.avgFillPrice) : "none"}</td>
              <td className={td}>{amount(o.filledQty || o.qty)}</td>
              <td className={wide}>{o.fee != null ? money(o.fee) : "not known"}</td>
              <td className={wide}>{fmtDateTime(o.ts)}</td>
              <td />
            </tr>
            {o.rejectReason && (
              <tr>
                <td colSpan={7} className="pb-2 text-[12px] text-muted">
                  {o.rejectReason}
                </td>
              </tr>
            )}
          </Fragment>
        );
      })}
    </Table>
  );
}

const share2 = (pct: number) => String(Number(pct.toFixed(2)));

function LevelsSheet({ p, now, here, stop, target, parts = NO_PARTS, onClose }: { p: PositionView; now: number; here: boolean; stop?: number; target?: number; parts?: readonly TargetPart[]; onClose: () => void }) {
  const euros = bookCurrency(p.book) === "eur";
  const [s, setS] = useState(stop ? String(stop) : "");
  const [t, setT] = useState(target ? String(target) : "");
  // As they were when the window opened. A share shown rounded is only sent when it was changed.
  const [was] = useState(() => parts.map((x) => ({ price: String(x.price), pct: share2(x.pct), exact: x.pct })));
  const [rows, setRows] = useState<TargetText[]>(() => was.map(({ price, pct }) => ({ price, pct })));
  const [bad, setBad] = useState<{ at: number; why: string } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function save() {
    const read = (x: string) => (x.trim() ? parseNumber(x) : undefined);
    const [a, b] = [read(s), read(t)];
    if (a === null || b === null) return setError("Enter a price, or leave the field empty.");
    setBad(null);
    const same = rows.length === was.length && rows.every((x, i) => x.price === was[i].price && x.pct === was[i].pct);
    // A target reached while this window was open would be set again.
    if (!same && (parts.length !== was.length || parts.some((x, i) => String(x.price) !== was[i].price || x.pct !== was[i].exact)))
      return setError("The targets have changed since you opened this. Close it and open it again to see them as they are now.");
    let targets: TargetPart[] = [];
    if (rows.length && !same) {
      const r = readTargets(rows);
      if ("why" in r) return setBad(r);
      targets = r.targets.map((x, i) => ({ ...x, pct: was.find((o) => o.price === rows[i].price && o.pct === rows[i].pct)?.exact ?? x.pct }));
    }
    setBusy(true);
    try {
      await setHandLevels(p.key ?? "", rows.length ? (same ? { stopLoss: a, keepTargets: true } : { stopLoss: a, targets }) : { stopLoss: a, takeProfit: b });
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
      <p className="mb-4 text-sm text-muted">Now {inMoney(euros ? "eur" : "usd").price(now)}{euros ? ". Both are in euros" : ""}. {rows.length ? "The stop sells everything that is left, each target its share of what you hold now." : "When the price reaches one of them, everything is sold."}{" "}
        {here || !(p.live || p.demo)
          ? rows.length
            ? "Chartaurus watches them itself, so they only work while Chartaurus runs."
            : "Chartaurus watches both itself, so they only work while Chartaurus runs."
          : rows.length
            ? "The stop rests at the exchange, where it also works while Chartaurus is closed. Chartaurus sells the parts itself, only while it runs, and takes the stop back for a few seconds each time."
            : "Chartaurus puts the stop at the exchange, where it also works while Chartaurus is closed. The target goes there with it if the exchange keeps both for the same coins. If not, Chartaurus watches it, only while it runs."}
      </p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Stop-loss">
          <input className={inputCls} inputMode="decimal" value={s} placeholder="None" onChange={(e) => setS(e.target.value)} />
        </Field>
        {!rows.length && (
          <Field label="Target">
            <input className={inputCls} inputMode="decimal" value={t} placeholder="None" onChange={(e) => setT(e.target.value)} />
          </Field>
        )}
      </div>
      <div className="mt-3 space-y-2.5">
        <TargetRows rows={rows} onChange={setRows} bad={bad} />
        <AddTarget rows={rows} single={t} onChange={setRows} />
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-down">
          {error}
        </p>
      )}
    </Sheet>
  );
}
