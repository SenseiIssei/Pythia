// What a person holds and has ordered in the market on the chart, as lines:
// the price paid, the stop, the target and every order that waits. Only the
// account chosen in the top bar and only what was traded by hand; autopilots
// keep their own books. Every number is the one the order has: at the person's
// exchange, not moved to fit the chart.

import { fmtNumber } from "../lib/intl";
import { bookCurrency, handBook, inMoney, marketIdFor, symbolCurrency, type HandStatus, type Levels, type TicketCurrency, type TicketRoute } from "../ticket";
import type { Market, PositionView } from "../types";
import { baseOf, type MarketRef } from "./feeds";

export interface OwnLine {
  id: string;
  kind: "position" | "stop" | "target" | "order";
  /** In dollars, like the chart. */
  price: number;
  label: string;
  /** The position whose stop or target this is. Such a line can be dragged. */
  key?: string;
  /** One of several targets: its price in the money of the position, and its share. */
  part?: { price: number; pct: number };
}

/** A line somebody dropped somewhere else, until the new price is confirmed or not. */
export interface Moved {
  line: OwnLine;
  /** Where the chart shows it now, in dollars. */
  price: number;
}

const DOLLARS = ["USDT", "USDC", "FDUSD"];

/** The market of an order for this chart. Null for perps, and for a pair priced in something else than dollars. */
export function tradedAs(m: MarketRef, markets: readonly Market[]): string | null {
  if (m.source !== "binance") return null;
  const base = baseOf(m);
  return DOLLARS.includes(m.symbol.slice(base.length)) ? marketIdFor(markets, base) : null;
}

/** Dollars per unit of the money a book is in; 0 while the rate is not known. */
export const rateOf = (c: TicketCurrency, hand: HandStatus | null) => (c === "eur" ? (hand?.euro?.rate ?? 0) : 1);

const amount = (n: number) => fmtNumber(n, "en-US", { maximumSignificantDigits: 4 });
const signed = (n: number, c: TicketCurrency) => `${n < 0 ? "\u2212" : "+"}${inMoney(c).money(Math.abs(n))}`;

/** What was bought by hand in this market with this account, in dollars and in euros. */
export const heldHere = (id: string, route: TicketRoute, positions: readonly PositionView[]) =>
  positions.filter((p) => p.marketId === id && p.key && (p.book === handBook(route, "usd") || p.book === handBook(route, "eur")));

/** What was paid per coin and what it brings now, in the money it was paid in. Null without a rate. */
export function resultOf(p: PositionView, hand: HandStatus | null): { paid: number; now: number; gain: number; currency: TicketCurrency; rate: number } | null {
  const currency = bookCurrency(p.book);
  const rate = rateOf(currency, hand);
  if (!(rate > 0)) return null;
  const paid = (currency === "eur" ? hand?.euro?.paid[p.key ?? ""] : undefined) ?? p.avgPrice / rate;
  const now = p.lastPrice / rate;
  return { paid, now, gain: (now - paid) * p.qty, currency, rate };
}

export function ownLines(id: string | null, route: TicketRoute, positions: readonly PositionView[], hand: HandStatus | null): OwnLine[] {
  if (!id) return [];
  const out: OwnLine[] = [];
  const add = (l: OwnLine) => l.price > 0 && Number.isFinite(l.price) && out.push(l);
  for (const p of heldHere(id, route, positions)) {
    const r = resultOf(p, hand);
    if (!r) continue;
    const key = p.key!;
    add({ id: `p:${key}`, kind: "position", price: r.paid * r.rate, label: `${amount(p.qty)} held  ${signed(r.gain, r.currency)}` });
    const l = hand?.levels.find((x) => x.key === key);
    const at = hand?.stops?.find((s) => s.key === key && !s.heldId);
    // Where it is decides whether it also works while Chartaurus is closed.
    const place = (there: boolean) => (route === "paper" ? "" : there ? ", at the exchange" : ", in Chartaurus");
    if (l) {
      add({ id: `s:${key}`, kind: "stop", price: l.stopLoss * r.rate, label: `Stop${place(at?.place === "exchange")}`, key });
      add({ id: `t:${key}`, kind: "target", price: l.takeProfit * r.rate, label: `Target${place(at?.place === "exchange" && at.target != null)}`, key });
      // The price is part of the name: a target that was reached meanwhile is not mistaken for the next one.
      l.targets?.forEach((t, i) =>
        add({ id: `t:${key}:${t.price}`, kind: "target", price: t.price * r.rate, label: `Target ${i + 1}, ${amount(t.pct)} %${place(false)}`, key, part: { price: t.price, pct: t.pct } }),
      );
    }
  }
  for (const o of hand?.resting ?? []) {
    if (o.marketId !== id || o.route !== route || o.limit == null) continue;
    add({ id: `o:${o.id}`, kind: "order", price: o.limit * rateOf(symbolCurrency(o.symbol), hand), label: `${o.side === "buy" ? "Buy" : "Sell"} limit ${amount(o.qty - o.filledQty)}` });
  }
  for (const h of hand?.held ?? []) {
    const o = h.request;
    if (o.marketId !== id || o.route !== route || o.price == null) continue;
    add({ id: `o:${h.id}`, kind: "order", price: o.price * rateOf(o.currency ?? "usd", hand), label: `${o.side === "buy" ? "Buy" : "Sell"} ${o.kind} ${amount(h.qty)}` });
  }
  return out;
}

export const sameLines = (a: readonly OwnLine[], b: readonly OwnLine[]) =>
  a.length === b.length && a.every((x, i) => x.id === b[i].id && x.price === b[i].price && x.label === b[i].label);

/** From this many hundredths of a percent on, a person is told that their exchange is somewhere else than the chart. */
export const APART_BPS = 5;

/** How far the exchange's price is from the chart's, in hundredths of a percent; positive: dearer there. */
export function apartBps(chart: number, there: number): number | null {
  return chart > 0 && there > 0 ? (there / chart - 1) * 10_000 : null;
}

/**
 * The stop and target to save after a line was dropped, in the money of the
 * position. The other one stays exactly as it is now, not as it was when the
 * drag began. Null when the line is gone or the rate is not known.
 */
export function movedLevels(m: Moved, hand: HandStatus | null, rate: number): { levels: Levels; at: number; was: number; targets: number } | null {
  const l = hand?.levels.find((x) => x.key === m.line.key);
  if (!l || !(rate > 0) || !(m.price > 0) || (m.line.kind !== "stop" && m.line.kind !== "target")) return null;
  const at = Number((m.price / rate).toPrecision(6));
  const some = (n: number) => (n > 0 ? n : undefined);
  const [stopLoss, takeProfit, several] = [some(l.stopLoss), some(l.takeProfit), l.targets ?? []];
  const targets = several.length || (takeProfit ? 1 : 0);
  if (m.line.kind === "stop") return { levels: several.length ? { stopLoss: at, keepTargets: true } : { stopLoss: at, takeProfit }, at, was: l.stopLoss, targets };
  const { part } = m.line;
  if (!part) return several.length ? null : { levels: { stopLoss, takeProfit: at }, at, was: l.takeProfit, targets };
  if (!several.some((t) => t.price === part.price)) return null;
  return { levels: { stopLoss, targets: several.map((t) => (t.price === part.price ? { ...t, price: at } : t)) }, at, was: part.price, targets };
}

/** The money most of it is in here: what is held first, then what is ordered. */
export function ownCurrency(id: string, route: TicketRoute, positions: readonly PositionView[], hand: HandStatus | null): TicketCurrency {
  const p = heldHere(id, route, positions)[0];
  if (p) return bookCurrency(p.book);
  const o = hand?.resting.find((x) => x.marketId === id && x.route === route);
  if (o) return symbolCurrency(o.symbol);
  return hand?.held.find((x) => x.request.marketId === id && x.request.route === route)?.request.currency ?? "usd";
}
