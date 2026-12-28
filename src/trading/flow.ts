// Buyers against sellers per candle. Every trade has one side that waited in
// the order book and one that was in a hurry and took the price on offer. This
// counts the ones in a hurry: what buyers took minus what sellers sold.
//
// Binance's candles carry the number, also for the past. Hyperliquid's do not,
// so its trades are counted while the chart is open, whole candles only.

import { useCallback, useEffect, useRef } from "react";
import { FONT_SANS, type Palette } from "../design/tokens";
import type { Bar, BarSeries } from "./bars";
import { shortNumber } from "./chartView";
import { TF_MS, marketKey, type MarketRef, type Timeframe } from "./feeds";
import { streamTrades, type Trade } from "./line";

/** The share of the volume that was bought at once, 0 to 1; NaN when unknown or nothing traded. */
export function boughtShare(s: BarSeries, i: number): number {
  const v = s.v[i];
  return v > 0 && i < s.b.length ? Math.min(1, s.b[i] / v) : NaN;
}

/** Bought minus sold in one candle, in coins; NaN when unknown. */
export function netFlow(s: BarSeries, i: number): number {
  return (2 * boughtShare(s, i) - 1) * s.v[i];
}

/** Adds up trades per candle. Holds two numbers a candle, for this candle and the one before. */
export class BoughtCount {
  private open = NaN;
  private sum = 0;
  private before = { t: NaN, sum: 0 };
  /** Candles that opened at or before this were not seen from their start. */
  private from = NaN;

  constructor(private readonly tfMs: number) {}

  /** The line broke or was opened anew: the candle under way is not whole. Returns its time. */
  broke(): number {
    const t = this.open;
    this.open = this.from = this.before.t = NaN;
    return t;
  }

  /** Trades in any order; calls `changed` for every candle whose number is new. */
  add(list: readonly Trade[], changed: (t: number, bought: number) => void): void {
    if (list.length === 0) return;
    // The first message can bring trades of the past; time is taken from them, not from this computer's clock.
    if (Number.isNaN(this.from)) this.from = list.reduce((m, x) => Math.max(m, x.t), 0);
    let now = false;
    let old = false;
    for (const { t, q, buy } of list) {
      const at = Math.floor(t / this.tfMs) * this.tfMs;
      if (!(at > this.from) || !(q > 0)) continue;
      if (Number.isNaN(this.open) || at > this.open) {
        if (now) changed(this.open, this.sum);
        this.before = { t: this.open, sum: this.sum };
        this.open = at;
        this.sum = 0;
      }
      if (at === this.open) {
        this.sum += buy ? q : 0;
        now = true;
      } else if (at === this.before.t) {
        this.before.sum += buy ? q : 0;
        old = true;
      }
    }
    if (old) changed(this.before.t, this.before.sum);
    if (now) changed(this.open, this.sum);
  }

  /** What was bought in the candle that opened at `t`, if it was counted whole. */
  of(t: number): number | undefined {
    return t === this.open ? this.sum : t === this.before.t ? this.before.sum : undefined;
  }
}

/**
 * Counts a Hyperliquid market's trades while `want`; nothing to do on Binance.
 * Returns what a live candle has to pass through, so that it keeps its number.
 */
export function useBought(market: MarketRef, tf: Timeframe, series: BarSeries, want: boolean, redraw: () => void): (b: Bar) => Bar {
  const count = useRef<BoughtCount | null>(null);
  const draw = useRef(redraw);
  draw.current = redraw;
  const key = marketKey(market);
  useEffect(() => {
    if (!want || market.source !== "hyperliquid") return;
    let stop: (() => void) | null = null;
    const end = () => {
      stop?.();
      stop = count.current = null;
    };
    const start = () => {
      const c = (count.current = new BoughtCount(TF_MS[tf]));
      stop = streamTrades(market.symbol, {
        state: (s) => {
          if (s === "live") return;
          series.setBought(c.broke(), NaN);
          draw.current();
        },
        trades: (list) => {
          c.add(list, (t, bought) => series.setBought(t, bought));
          draw.current();
        },
      });
    };
    const onVisible = () => {
      const c = count.current;
      if (c) series.setBought(c.broke(), NaN);
      end();
      if (document.visibilityState !== "hidden") start();
    };
    onVisible();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      end();
      document.removeEventListener("visibilitychange", onVisible);
    };
    // `market` is described by `key`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tf, series, want]);
  return useCallback((b: Bar) => (count.current && b.b == null ? { ...b, b: count.current.of(b.t) } : b), []);
}

export interface FlowArea {
  top: number;
  h: number;
  /** Where the plot ends and its scale begins, and where the canvas ends. */
  W: number;
  right: number;
  i0: number;
  i1: number;
  x: (i: number) => number;
  barW: number;
}

/** The strip under the candles: up from the middle when buyers were ahead, down when sellers were. */
export function drawFlow(ctx: CanvasRenderingContext2D, pal: Palette, s: BarSeries, a: FlowArea): void {
  const { top, h, W, i0, i1 } = a;
  const mid = Math.round(top + h / 2) + 0.5;
  let max = 0;
  for (let i = i0; i <= i1; i++) {
    const f = Math.abs(netFlow(s, i));
    if (f > max) max = f;
  }
  ctx.strokeStyle = pal["line-strong"];
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, Math.round(top) + 0.5);
  ctx.lineTo(a.right, Math.round(top) + 0.5);
  ctx.moveTo(0, mid);
  ctx.lineTo(W, mid);
  ctx.stroke();
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, top, W, h);
  ctx.clip();
  const w = Math.max(1, Math.floor(a.barW * 0.7));
  const room = h / 2 - 6;
  for (const up of [true, false]) {
    ctx.fillStyle = up ? pal.up : pal.down;
    ctx.beginPath();
    for (let i = i0; i <= i1; i++) {
      const f = netFlow(s, i);
      if (!(up ? f > 0 : f < 0)) continue;
      const len = Math.max(1, (Math.abs(f) / max) * room);
      ctx.rect(Math.round(a.x(i) - w / 2), up ? mid - len : mid, w, len);
    }
    ctx.fill();
  }
  ctx.font = `11px ${FONT_SANS}`;
  ctx.textAlign = "left";
  const text = max > 0 ? "Buyers minus sellers" : "Buyers minus sellers: not known for the candles in view";
  // Readable over the bars.
  ctx.globalAlpha = 0.85;
  ctx.fillStyle = pal.surface;
  ctx.fillRect(4, top + 6, ctx.measureText(text).width + 8, 14);
  ctx.globalAlpha = 1;
  ctx.fillStyle = pal.muted;
  ctx.fillText(text, 8, top + 13);
  ctx.restore();
  if (max === 0) return;
  ctx.textAlign = "left";
  ctx.fillStyle = pal.faint;
  ctx.fillText(`+${shortNumber(max)}`, W + 8, top + 12);
  ctx.fillText(`-${shortNumber(max)}`, W + 8, top + h - 10);
}
