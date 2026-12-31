// The money a market's prices are in. Most are in dollars; coins also trade in
// euros, lira or Bitcoin, and shares of other countries in their own currency.

import { money, price } from "../design/format";
import { fmtNumber } from "../lib/intl";
import { shortNumber } from "./chartView";
import { quotePart, type MarketRef } from "./feeds";

const DOLLARS = new Set(["USD", "USDT", "USDC", "FDUSD", "USD1", "TUSD"]);

/** Alpha Vantage writes the exchange behind a dot. */
const PLACES: Record<string, string> = { DEX: "EUR", FRK: "EUR", BER: "EUR", MUN: "EUR", STU: "EUR", AMS: "EUR", PAR: "EUR", LON: "GBX", TRT: "CAD", TRV: "CAD", BSE: "INR", SHH: "CNY", SHZ: "CNY", SAO: "BRL" };

/** "USDT", "EUR", "BTC"; null where the service does not say. */
export function quoteOf(m: MarketRef): string | null {
  if (m.source === "binance") return quotePart(m.symbol) ?? null;
  if (m.source === "hyperliquid" || m.source === "alpaca") return "USD";
  if (m.symbol.startsWith("FX:")) return m.symbol.slice(6);
  const dot = m.symbol.lastIndexOf(".");
  return m.source === "tiingo" || dot < 0 ? "USD" : (PLACES[m.symbol.slice(dot + 1)] ?? null);
}

export const inDollars = (m: MarketRef): boolean => DOLLARS.has(quoteOf(m) ?? "");

/** As many decimals as the number needs to show that it moved. */
function plain(n: number): string {
  const size = n === 0 ? 0 : Math.floor(Math.log10(Math.abs(n)));
  return fmtNumber(n, "en-US", { minimumFractionDigits: 2, maximumFractionDigits: Math.max(2, Math.min(10, 5 - size)) });
}

/** A price of this market: "$1,234.50", "€1.06", "0.03214 BTC", "1.05980" for a currency pair. */
export function priceIn(m: MarketRef, n: number): string {
  if (!Number.isFinite(n)) return "n/a";
  if (m.symbol.startsWith("FX:")) {
    const dp = Math.abs(n) >= 500 ? 2 : Math.abs(n) >= 20 ? 3 : 5;
    return fmtNumber(n, "en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp });
  }
  if (inDollars(m)) return price(n);
  const q = quoteOf(m);
  return q === "EUR" ? price(n, "EUR") : q ? `${plain(n)} ${q}` : plain(n);
}

/** A sum in the money of this market, short: "$1.20B", "€3.40M", "12.00 BTC". */
export function sumIn(m: MarketRef, n: number): string {
  if (inDollars(m)) return `$${shortNumber(n)}`;
  const q = quoteOf(m);
  return q === "EUR" ? `€${shortNumber(n)}` : q ? `${shortNumber(n)} ${q}` : shortNumber(n);
}

/** The sign for a column of prices: "$", "€", "BTC". */
export const signOf = (m: MarketRef): string => (inDollars(m) ? "$" : quoteOf(m) === "EUR" ? "€" : (quoteOf(m) ?? ""));

/** A small sum to the cent, or as exact as it needs. */
export const costIn = (m: MarketRef, n: number): string => (inDollars(m) ? money(n) : quoteOf(m) === "EUR" ? money(n, 2, "EUR") : `${plain(n)} ${signOf(m)}`.trim());
