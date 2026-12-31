// What a trade costs, per venue, as a starting point for the position
// calculator. Venues Chartaurus already has a cost model for come from
// config/costs.json (the file the engine and the lab read); Hyperliquid's
// figures are the ones the lab's day trading study used (daytrade_dt1).
// Everyone can type their own numbers over these.

import { modelFor } from "../engine/costs";
import type { CostVenue } from "../types";
import type { MarketRef, Source } from "./feeds";
import { isWorld } from "./world";

export interface CostPreset {
  id: string;
  label: string;
  /** Per side, bps. */
  taker: number;
  maker: number;
  /** Half spread and slippage per side for a taker, bps. */
  slip: number;
  /** Bought outright: a short needs borrowing first. */
  spot: boolean;
}

const FROM_MODEL: { id: CostVenue; label: string }[] = [
  { id: "binance", label: "Binance spot" },
  { id: "kraken", label: "Kraken spot" },
  { id: "coinbase", label: "Coinbase Advanced" },
  { id: "bitvavo", label: "Bitvavo" },
  { id: "bybit", label: "Bybit spot" },
  { id: "okx", label: "OKX spot" },
  { id: "alpaca", label: "Alpaca (US shares)" },
];

const round = (x: number) => Math.round(x * 100) / 100;

/** The presets for one asset ("BTC"); its own spread is used where it was measured. */
export function costPresets(base: string): CostPreset[] {
  return [
    { id: "hyperliquid", label: "Hyperliquid perps", taker: 4.5, maker: 1.5, slip: 1.4, spot: false },
    ...FROM_MODEL.map(({ id, label }) => {
      const m = modelFor(id, base);
      return { id, label, taker: m.takerBps, maker: m.makerBps, slip: round(m.halfSpreadBps), spot: true };
    }),
  ];
}

/** Nobody here trades currencies or shares of other countries, so there the numbers are a start to change. */
export function presetFor(source: Source): string {
  return isWorld(source) ? "alpaca" : source;
}

// hyperliquid.gitbook.io/hyperliquid-docs/trading/fees, read 2026-12-23: whoever runs such a market sets part of its fee.
const SHARE_FEES = "On markets for shares, indices and metals the fee differs per market, lower or up to several times higher. Look it up there and type it in under My own numbers.";

const OWN_FEES = "Chartaurus does not know what your broker takes on this market. Look it up there and type it in under My own numbers.";

/** What to know about the fees of this very market; undefined when the preset fits. */
export const feeNoteFor = (m: MarketRef): string | undefined =>
  isWorld(m.source) ? OWN_FEES : m.symbol.includes(":") ? SHARE_FEES : undefined;
