// The order ticket and the account check: types and the bridge to the engine
// (desktop commands or the backend's HTTP routes). Every rule lives in the
// engine; this file only asks. A preview is confirmed by its token, so the
// order that goes out is exactly the one that was shown.

import { invoke } from "@tauri-apps/api/core";
import { liveMode } from "./live";
import { serverUrl } from "./engine/serverEngine";
import { money, price, type Currency } from "./design/format";
import type { Market, Side, Venue } from "./types";

export type TicketKind = "market" | "limit" | "stop";
export type TicketRoute = "paper" | "demo" | "live";
/** The money an order is paid in. Every price and amount of the order is in it. */
export type TicketCurrency = "usd" | "eur";

/** Sell this share of what is held at this price. */
export interface TargetPart {
  price: number;
  /** Percent. */
  pct: number;
}
export const MAX_TARGETS = 3;

export interface TicketRequest {
  marketId: string;
  side: Side;
  kind: TicketKind;
  route: TicketRoute;
  /** Missing means dollars. */
  currency?: TicketCurrency;
  qty?: number;
  notional?: number;
  price?: number;
  stopLoss?: number;
  takeProfit?: number;
  /** Several targets instead of `takeProfit`. */
  targets?: TargetPart[];
  acceptUncheckedKey?: boolean;
}

export interface TicketCheck {
  label: string;
  ok: boolean;
  detail: string;
}

export interface FeeElsewhere {
  exchange: string;
  /** A fraction of the order's value. */
  rate: number;
  fee: number;
  /** The exchange this order goes to. */
  this: boolean;
}

export interface TicketPreview {
  token?: string;
  expiresMs: number;
  symbol: string;
  /** Missing on a backend from before euros. */
  currency?: TicketCurrency;
  venue: string;
  qty: number;
  price: number;
  estPrice: number;
  notional: number;
  fee: number;
  /** Where the fee rate comes from. */
  feeSource?: string;
  /** The same order's fee at every exchange, worked out. No advice. */
  feeElsewhere?: FeeElsewhere[];
  slippage: number;
  total: number;
  freeCash?: number;
  atStop?: number;
  atTarget?: number;
  /** Each of several targets: what it sells, its fee and what it brings. */
  atTargets?: (TargetPart & { qty: number; fee: number; result: number })[];
  checks: TicketCheck[];
  warnings: string[];
  blocked?: string;
  needsKeyConsent: boolean;
}

export interface TicketSent {
  id: string;
  /** It waits in Chartaurus. */
  held: boolean;
  /** It goes out once the exchange has taken the stop back. */
  afterStop?: boolean;
}

export interface HeldTicket {
  id: string;
  createdMs: number;
  symbol: string;
  qty: number;
  request: TicketRequest;
  /** The order a stop sell went out as; it stays until that one filled. */
  out?: string;
  /** It only waits until the stop at the exchange is back. */
  afterStop?: number;
}

export interface RestingTicket {
  id: string;
  marketId: string;
  symbol: string;
  side: Side;
  route: TicketRoute;
  qty: number;
  filledQty: number;
  limit?: number;
  goodUntilMs: number;
  cancelling: boolean;
  /** The venue gave no clear answer; the engine is looking the order up. */
  unclear: boolean;
  /** The exchange it is at, when Chartaurus is connected to another one now. */
  elsewhere?: string;
}

/** Where the stop of a demo or real position is. */
export interface HandStop {
  /** The position. */
  key: string;
  price: number;
  qty: number;
  /** At the exchange it also works while Chartaurus is closed. */
  place: "exchange" | "moving" | "unclear" | "pythia";
  /** Its order at the exchange. */
  id?: string;
  /** The waiting stop order it belongs to, when it is not the stop-loss. */
  heldId?: string;
  untilClose: boolean;
  /** It sells down to this price, not at any. */
  limit?: number;
  /** The target that rests at the exchange with it. */
  target?: number;
  /** Why it, or its target, is not at the exchange. */
  note?: string;
}

/** One line about where a stop is, in plain words. `targets`: how many the position has. */
export function stopPlace(s: HandStop, price: (n: number) => string, targets = 0): string {
  const note = s.note ? ` ${s.note[0].toUpperCase()}${s.note.slice(1)}.` : "";
  switch (s.place) {
    case "exchange":
      if (s.target != null) {
        return `The stop at ${price(s.price)} and the target at ${price(s.target)} rest at the exchange together and also work while Chartaurus is closed. What comes first cancels the other.${
          s.limit != null ? ` The stop sells down to ${price(s.limit)}.` : ""
        }${note}`;
      }
      return `The stop at ${price(s.price)} rests at the exchange and also works while Chartaurus is closed${s.untilClose ? ", until the end of the trading day" : ""}.${
        s.limit != null ? ` It sells down to ${price(s.limit)}.` : ""
      }${targets ? ` Chartaurus watches the target${targets > 1 ? "s" : ""}, only while it runs.` : ""}${note}`;
    case "moving":
      return `The stop at ${price(s.price)} is on its way to or from the exchange.`;
    case "unclear":
      return "The exchange does not say how this stop stands. Chartaurus keeps asking and sells nothing on a guess. Look at your orders there; if the stop is gone, remove it here.";
    default:
      return `Chartaurus watches the stop at ${price(s.price)}, only while it runs.${note}`;
  }
}

/** An order an AI program drafted. It sends nothing; the user opens it here or discards it. */
export interface Draft {
  id: string;
  createdMs: number;
  /** Made by Chartaurus's own assistant, not by another program. */
  own?: boolean;
  /** What the program calls itself, and why it drafts this. Both unchecked. */
  client: string;
  reason: string;
  marketId: string;
  symbol: string;
  side: Side;
  kind: TicketKind;
  notional?: number;
  qty?: number;
  price?: number;
  stopLoss?: number;
  takeProfit?: number;
}

/** A draft for the order window. It always starts with practice money, whatever account is chosen. */
export const prefillFrom = ({ marketId, side, kind, price, qty, notional, stopLoss, takeProfit }: Draft): TicketPrefill => ({
  marketId,
  side,
  kind,
  price,
  qty,
  notional,
  stopLoss,
  takeProfit,
  route: "paper",
  draft: true,
});

export interface HandLimits {
  perOrderUsd: number;
  perDayUsd: number;
}

/** Limits a person sets for a day of trading by hand. The engine holds them; they only ever stop buys. */
export interface DayRules {
  maxLossUsd?: number;
  maxBuys?: number;
}

export interface DayStatus {
  rules: DayRules;
  /** Looser rules that begin at 00:00 UTC. */
  next?: DayRules;
  accounts: { route: TicketRoute; resultUsd: number; buys: number; blocked?: string }[];
  endsMs: number;
}

export interface HandStatus {
  limits: HandLimits;
  spentTodayUsd: number;
  liveOn: Venue[];
  held: HeldTicket[];
  resting: RestingTicket[];
  /** `targets`: several, each with its share of what is held now; `takeProfit` is 0 then. */
  levels: { key: string; stopLoss: number; takeProfit: number; targets?: TargetPart[] }[];
  /** Missing on a backend from before stops could rest at the exchange. */
  stops?: HandStop[];
  /** The user keeps stops in Chartaurus. */
  stopsHere?: boolean;
  /** Dollars per euro when it was last read, and what holdings in euros cost per coin. */
  euro?: { rate: number; atMs: number; paid: Record<string, number> };
  drafts?: Draft[];
  /** Missing on a backend from before these limits. */
  day?: DayStatus;
}

export const NO_HAND: HandStatus = {
  limits: { perOrderUsd: 100, perDayUsd: 300 },
  spentTodayUsd: 0,
  liveOn: [],
  held: [],
  resting: [],
  levels: [],
};

export interface AccountCheck {
  ok: boolean;
  /** The account that was asked; Chartaurus uses one crypto exchange at a time. */
  account: string;
  message: string;
  freeCash?: number;
  freeEuros?: number;
  rights?: { trade: boolean | null; withdraw: boolean | null; ipBound: boolean | null };
}

/** The book of an order by hand: one per route, and one more each for what is paid in euros. */
export const handBook = (route: TicketRoute, currency: TicketCurrency) =>
  `hand${route === "live" ? "" : `-${route}`}${currency === "eur" ? "-eur" : ""}`;
const HAND_BOOKS = (["paper", "demo", "live"] as const).flatMap((r) => [handBook(r, "usd"), handBook(r, "eur")]);
export const isHandBook = (book: string | undefined) => !!book && HAND_BOOKS.includes(book);
export const bookCurrency = (book: string | undefined): TicketCurrency => (isHandBook(book) && book?.endsWith("-eur") ? "eur" : "usd");
/** An order says its currency by its pair: "BTC/EUR". */
export const symbolCurrency = (symbol: string): TicketCurrency => (symbol.endsWith("/EUR") ? "eur" : "usd");

/** How amounts and prices in this money are written. */
export const inMoney = (c: TicketCurrency) => {
  const code: Currency = c === "eur" ? "EUR" : "USD";
  return { money: (n: number) => money(n, 2, code), price: (n: number) => price(n, code) };
};

/** A rate older than this is read again before euro prices are shown. */
export const RATE_MS = 5 * 60_000;
const CURRENCY_KEY = "pythia.ticketCurrency";
export function lastCurrency(): TicketCurrency {
  try {
    return localStorage.getItem(CURRENCY_KEY) === "eur" ? "eur" : "usd";
  } catch {
    return "usd";
  }
}
export function rememberCurrency(c: TicketCurrency): void {
  try {
    localStorage.setItem(CURRENCY_KEY, c);
  } catch {
    // Private window: the choice lasts as long as the page.
  }
}

/** Typed to allow real orders by hand; the engine checks it. */
export const HAND_PHRASE = "TRADE BY HAND";
/** How long a preview can be confirmed. Counted from its arrival, so a clock that is off does not matter. */
export const PREVIEW_MS = 30_000;

/** What another page may fill in before the ticket opens. */
export interface TicketPrefill {
  marketId: string;
  /** Where the ticket starts; missing means the chosen account. Another page never names real money here. */
  route?: "paper" | "demo";
  /** Written by an AI program. */
  draft?: boolean;
  side?: Side;
  kind?: TicketKind;
  /** The money the numbers below are in; dollars when missing. */
  currency?: TicketCurrency;
  price?: number;
  qty?: number;
  notional?: number;
  stopLoss?: number;
  takeProfit?: number;
}

const UNAVAILABLE = "This needs the desktop app or a connected backend.";

/** One command of the desktop app, or the same call to a backend. */
export async function call<T>(cmd: string, args: Record<string, unknown>, path: string, body?: unknown): Promise<T> {
  switch (liveMode()) {
    case "native":
      return invoke<T>(cmd, args);
    case "server": {
      const init = body === undefined ? undefined : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) };
      const r = await fetch(`${serverUrl()}${path}`, init);
      if (!r.ok) throw new Error((await r.text()) || `HTTP ${r.status}`);
      return (await r.json()) as T;
    }
    default:
      throw new Error(UNAVAILABLE);
  }
}

export const previewTicket = (request: TicketRequest) => call<TicketPreview>("ticket_preview", { request }, "/api/ticket/preview", request);
export const confirmTicket = (token: string) => call<TicketSent>("ticket_confirm", { token }, "/api/ticket/confirm", { token });
export const cancelTicket = (id: string) => call<null>("ticket_cancel", { id }, "/api/ticket/cancel", { id });
export const dropDraft = (id: string) => call<null>("draft_drop", { id }, "/api/ticket/draft/drop", { id });
export interface Levels {
  stopLoss?: number;
  takeProfit?: number;
  /** Several targets instead of `takeProfit`. */
  targets?: TargetPart[];
  /** Only the stop changes, whatever the targets are by now. */
  keepTargets?: boolean;
}
export const setHandLevels = (key: string, { stopLoss, takeProfit, targets = [], keepTargets = false }: Levels) => {
  const body = { key, stopLoss, takeProfit, targets, keepTargets };
  return call<null>("hand_levels", body, "/api/ticket/levels", body);
};
export const setHandLive = (venue: Venue, on: boolean, phrase = "") => call<null>("hand_live", { venue, on, phrase }, "/api/ticket/live", { venue, on, phrase });
export const setHandLimits = (limits: HandLimits) => call<null>("hand_limits", { limits }, "/api/ticket/limits", limits);
/** True when all of it holds at once, false when something looser waits for the next day. */
export const setDayRules = (rules: DayRules) => call<boolean>("hand_day", { rules }, "/api/ticket/day", rules);
export const setStopsHere = (here: boolean) => call<null>("hand_stops_here", { here }, "/api/ticket/stops", { here });
/** Best bid and ask at the person's own exchange; missing when it has no such pair. */
export interface VenuePrice {
  venue: string;
  symbol: string;
  bid?: number;
  ask?: number;
}
export const venuePrice = (market: string, demo: boolean, currency: TicketCurrency) =>
  call<VenuePrice>("ticket_price", { market, demo, currency }, `/api/ticket/price?market=${encodeURIComponent(market)}&demo=${demo}&currency=${currency}`);
export const checkAccount = (venue: Venue, demo: boolean) =>
  call<AccountCheck>("account_check", { venue, demo }, `/api/account/check?venue=${venue}&demo=${demo}`);

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));

/**
 * A typed number: "1234.5" or "1234,5". "1,234" could mean either, so it is
 * refused instead of guessed; with money a wrong guess is a wrong order.
 */
export function parseNumber(text: string): number | null {
  const t = text.trim().replace(/[\s$€]/g, "");
  if (!/^\d*[.,]?\d*$/.test(t) || !/\d/.test(t) || /^[1-9]\d{0,2},\d{3}$/.test(t)) return null;
  const n = Number(t.replace(",", "."));
  return Number.isFinite(n) && n > 0 ? n : null;
}

export interface TicketForm {
  marketId: string;
  side: Side;
  kind: TicketKind;
  route: TicketRoute;
  currency: TicketCurrency;
  amount: string;
  unit: "money" | "qty";
  all: boolean;
  price: string;
  stopLoss: string;
  takeProfit: string;
  /** Several targets as typed; empty while there is one or none. */
  targets: TargetText[];
}

/** One target of several, as typed. */
export interface TargetText {
  price: string;
  pct: string;
}

/** One more target. It gets the share that is left, or all of them get the same. */
export function addTarget(list: readonly TargetText[], single = ""): TargetText[] {
  const next = [...(list.length ? list : [{ price: single, pct: "100" }]), { price: "", pct: "" }];
  const left = 100 - list.reduce((sum, t) => sum + (parseNumber(t.pct) ?? 0), 0);
  if (list.length && left > 0) return next.map((t, i) => (i === next.length - 1 ? { ...t, pct: String(Number(left.toFixed(2))) } : t));
  const share = Math.floor(100 / next.length);
  return next.map((t, i) => ({ ...t, pct: String(i === next.length - 1 ? 100 - share * i : share) }));
}

/** Several targets as typed, or the first one that does not work. */
export function readTargets(list: readonly TargetText[]): { targets: TargetPart[] } | { at: number; why: string } {
  const targets: TargetPart[] = [];
  let sum = 0;
  for (const [at, t] of list.entries()) {
    const [price, pct] = [parseNumber(t.price), parseNumber(t.pct)];
    if (price == null) return { at, why: "Enter a price, or remove this target." };
    if (pct == null) return { at, why: "Enter how much it sells, like 50." };
    sum += pct;
    if (sum > 100.01) return { at, why: `Together the targets sell ${Number(sum.toFixed(2))} %. 100 % is all you hold.` };
    targets.push({ price, pct });
  }
  return { targets };
}

const text = (n?: number) => (n != null && Number.isFinite(n) && n > 0 ? String(Number(n.toPrecision(12))) : "");

export function formFrom(p: TicketPrefill, route: TicketRoute): TicketForm {
  // Numbers from another page are in dollars unless it says otherwise. Only an
  // order without any starts in the money chosen last time.
  const priced = [p.price, p.notional, p.stopLoss, p.takeProfit].some((n) => n != null);
  const coin = !p.marketId || p.marketId.startsWith("crypto:");
  return {
    currency: p.currency ?? (priced || !coin ? "usd" : lastCurrency()),
    marketId: p.marketId,
    side: p.side ?? "buy",
    kind: p.kind ?? "market",
    route: p.route ?? route,
    amount: text(p.qty ?? p.notional),
    unit: p.qty != null ? "qty" : "money",
    // A sale without an amount means everything held.
    all: p.side === "sell" && p.qty == null && p.notional == null,
    price: text(p.price),
    stopLoss: text(p.stopLoss),
    takeProfit: text(p.takeProfit),
    targets: [],
  };
}

/** The request a form stands for, or the first field that does not read as a number. */
/** A price of the chart or the order book, in dollars, as text for a price field. `rate`: dollars per unit of the order's money. */
export function priceText(usd: number, rate: number): string {
  const n = Number((usd / rate).toPrecision(rate === 1 ? 12 : 6));
  // Below a millionth a number writes itself as 1e-7, which no price field reads.
  return n < 1e-6 ? n.toFixed(18).replace(/0+$/, "") : String(n);
}

export function toRequest(f: TicketForm): { request: TicketRequest } | { field: "market" | "amount" | "price" | "stopLoss" | "takeProfit" | "targets"; at?: number; why: string } {
  if (!f.marketId) return { field: "market", why: "Pick a market." };
  const request: TicketRequest = { marketId: f.marketId, side: f.side, kind: f.kind, route: f.route };
  if (f.currency === "eur") request.currency = "eur";
  if (!(f.side === "sell" && f.all)) {
    const n = parseNumber(f.amount);
    if (n == null) return { field: "amount", why: "Enter an amount above 0, like 25 or 0.5." };
    if (f.unit === "money") request.notional = n;
    else request.qty = n;
  }
  if (f.kind !== "market") {
    const n = parseNumber(f.price);
    if (n == null) return { field: "price", why: "Enter a price, like 1234.5." };
    request.price = n;
  }
  if (f.side === "buy") {
    for (const k of ["stopLoss", "takeProfit"] as const) {
      if (!f[k].trim() || (k === "takeProfit" && f.targets.length)) continue;
      const n = parseNumber(f[k]);
      if (n == null) return { field: k, why: "Enter a price, or leave it empty." };
      request[k] = n;
    }
    if (f.targets.length) {
      const t = readTargets(f.targets);
      if ("why" in t) return { field: "targets", ...t };
      request.targets = t.targets;
    }
  }
  return { request };
}

/** Spot markets a person can trade here. */
export const canTrade = (m: Market) => m.venue === "crypto" || m.venue === "alpaca";

/** The name in a list of markets. Coins at Alpaca say so, or BTC/USD would stand there twice. */
export const marketLabel = (m: Pick<Market, "venue" | "symbol">) => (m.venue === "alpaca" && m.symbol.includes("/") ? `${m.symbol} (Alpaca)` : m.symbol);

/** The market id of a pair on the chart, or null when Chartaurus does not follow it. */
export function marketIdFor(markets: readonly Market[], base: string, quote = "USD"): string | null {
  const q = quote === "USDT" || quote === "USDC" ? "USD" : quote;
  const symbol = `${base}/${q}`.toUpperCase();
  return markets.find((m) => m.venue === "crypto" && m.symbol.toUpperCase() === symbol)?.id ?? null;
}

// Another page hands the ticket its numbers; the Orders page takes them when it is shown.
let waiting: TicketPrefill | null = null;
export function offerTicket(p: TicketPrefill): void {
  waiting = p;
}
export function takeTicket(): TicketPrefill | null {
  const p = waiting;
  waiting = null;
  return p;
}
