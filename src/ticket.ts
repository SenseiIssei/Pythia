// The order ticket and the account check: types and the bridge to the engine
// (desktop commands or the backend's HTTP routes). Every rule lives in the
// engine; this file only asks. A preview is confirmed by its token, so the
// order that goes out is exactly the one that was shown.

import { invoke } from "@tauri-apps/api/core";
import { liveMode } from "./live";
import { serverUrl } from "./engine/serverEngine";
import type { Market, Side, Venue } from "./types";

export type TicketKind = "market" | "limit" | "stop";
export type TicketRoute = "paper" | "demo" | "live";

export interface TicketRequest {
  marketId: string;
  side: Side;
  kind: TicketKind;
  route: TicketRoute;
  qty?: number;
  notional?: number;
  price?: number;
  stopLoss?: number;
  takeProfit?: number;
  acceptUncheckedKey?: boolean;
}

export interface TicketCheck {
  label: string;
  ok: boolean;
  detail: string;
}

export interface TicketPreview {
  token?: string;
  expiresMs: number;
  symbol: string;
  venue: string;
  qty: number;
  price: number;
  estPrice: number;
  notional: number;
  fee: number;
  slippage: number;
  total: number;
  freeCash?: number;
  atStop?: number;
  atTarget?: number;
  checks: TicketCheck[];
  warnings: string[];
  blocked?: string;
  needsKeyConsent: boolean;
}

export interface HeldTicket {
  id: string;
  createdMs: number;
  symbol: string;
  qty: number;
  request: TicketRequest;
  /** The order a stop sell went out as; it stays until that one filled. */
  out?: string;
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
  /** The exchange it is at, when Pythia is connected to another one now. */
  elsewhere?: string;
}

/** An order an AI program drafted. It sends nothing; the user opens it here or discards it. */
export interface Draft {
  id: string;
  createdMs: number;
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

/** A draft for the order window. It always starts with practice money. */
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
});

export interface HandLimits {
  perOrderUsd: number;
  perDayUsd: number;
}

export interface HandStatus {
  limits: HandLimits;
  spentTodayUsd: number;
  liveOn: Venue[];
  held: HeldTicket[];
  resting: RestingTicket[];
  levels: { key: string; stopLoss: number; takeProfit: number }[];
  drafts?: Draft[];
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
  /** The account that was asked; Pythia uses one crypto exchange at a time. */
  account: string;
  message: string;
  freeCash?: number;
  rights?: { trade: boolean | null; withdraw: boolean | null; ipBound: boolean | null };
}

/** The three books of orders by hand: real money, demo and practice. */
export const isHandBook = (book: string | undefined) => book === "hand" || book === "hand-demo" || book === "hand-paper";

/** Typed to allow real orders by hand; the engine checks it. */
export const HAND_PHRASE = "TRADE BY HAND";
/** How long a preview can be confirmed. Counted from its arrival, so a clock that is off does not matter. */
export const PREVIEW_MS = 30_000;

/** What another page may fill in before the ticket opens. */
export interface TicketPrefill {
  marketId: string;
  /** Where the ticket starts. Real money is only ever chosen in the ticket itself. */
  route?: "paper" | "demo";
  side?: Side;
  kind?: TicketKind;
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
export const confirmTicket = (token: string) => call<{ id: string; held: boolean }>("ticket_confirm", { token }, "/api/ticket/confirm", { token });
export const cancelTicket = (id: string) => call<null>("ticket_cancel", { id }, "/api/ticket/cancel", { id });
export const dropDraft = (id: string) => call<null>("draft_drop", { id }, "/api/ticket/draft/drop", { id });
export const setHandLevels = (key: string, stopLoss?: number, takeProfit?: number) =>
  call<null>("hand_levels", { key, stopLoss, takeProfit }, "/api/ticket/levels", { key, stopLoss, takeProfit });
export const setHandLive = (venue: Venue, on: boolean, phrase = "") => call<null>("hand_live", { venue, on, phrase }, "/api/ticket/live", { venue, on, phrase });
export const setHandLimits = (limits: HandLimits) => call<null>("hand_limits", { limits }, "/api/ticket/limits", limits);
export const checkAccount = (venue: Venue, demo: boolean) =>
  call<AccountCheck>("account_check", { venue, demo }, `/api/account/check?venue=${venue}&demo=${demo}`);

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));

/**
 * A typed number: "1234.5" or "1234,5". "1,234" could mean either, so it is
 * refused instead of guessed; with money a wrong guess is a wrong order.
 */
export function parseNumber(text: string): number | null {
  const t = text.trim().replace(/[\s$]/g, "");
  if (!/^\d*[.,]?\d*$/.test(t) || !/\d/.test(t) || /^[1-9]\d{0,2},\d{3}$/.test(t)) return null;
  const n = Number(t.replace(",", "."));
  return Number.isFinite(n) && n > 0 ? n : null;
}

export interface TicketForm {
  marketId: string;
  side: Side;
  kind: TicketKind;
  route: TicketRoute;
  amount: string;
  unit: "usd" | "qty";
  all: boolean;
  price: string;
  stopLoss: string;
  takeProfit: string;
}

const text = (n?: number) => (n != null && Number.isFinite(n) && n > 0 ? String(Number(n.toPrecision(12))) : "");

export function formFrom(p: TicketPrefill, route: TicketRoute): TicketForm {
  return {
    marketId: p.marketId,
    side: p.side ?? "buy",
    kind: p.kind ?? "market",
    route: p.route ?? route,
    amount: text(p.qty ?? p.notional),
    unit: p.qty != null ? "qty" : "usd",
    all: false,
    price: text(p.price),
    stopLoss: text(p.stopLoss),
    takeProfit: text(p.takeProfit),
  };
}

/** The request a form stands for, or the first field that does not read as a number. */
export function toRequest(f: TicketForm): { request: TicketRequest } | { field: "market" | "amount" | "price" | "stopLoss" | "takeProfit"; why: string } {
  if (!f.marketId) return { field: "market", why: "Pick a market." };
  const request: TicketRequest = { marketId: f.marketId, side: f.side, kind: f.kind, route: f.route };
  if (!(f.side === "sell" && f.all)) {
    const n = parseNumber(f.amount);
    if (n == null) return { field: "amount", why: "Enter an amount above 0, like 25 or 0.5." };
    if (f.unit === "usd") request.notional = n;
    else request.qty = n;
  }
  if (f.kind !== "market") {
    const n = parseNumber(f.price);
    if (n == null) return { field: "price", why: "Enter a price, like 1234.5." };
    request.price = n;
  }
  if (f.side === "buy") {
    for (const k of ["stopLoss", "takeProfit"] as const) {
      if (!f[k].trim()) continue;
      const n = parseNumber(f[k]);
      if (n == null) return { field: k, why: "Enter a price, or leave it empty." };
      request[k] = n;
    }
  }
  return { request };
}

/** Spot markets a person can trade here. */
export const canTrade = (m: Market) => m.venue === "crypto" || m.venue === "alpaca";

/** The market id of a pair on the chart, or null when Pythia does not follow it. */
export function marketIdFor(markets: readonly Market[], base: string, quote = "USD"): string | null {
  const q = quote === "USDT" || quote === "USDC" ? "USD" : quote;
  const symbol = `${base}/${q}`.toUpperCase();
  return markets.find((m) => m.venue === "crypto" && m.symbol.toUpperCase() === symbol)?.id ?? null;
}

// Another page hands the ticket its numbers; the Trade page takes them when it is shown.
let waiting: TicketPrefill | null = null;
export function offerTicket(p: TicketPrefill): void {
  waiting = p;
}
export function takeTicket(): TicketPrefill | null {
  const p = waiting;
  waiting = null;
  return p;
}
