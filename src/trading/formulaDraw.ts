// The strip under the candles for one formula of a person's own.

import type { Palette } from "../design/tokens";
import { shortNumber } from "./chartView";
import type { FlowArea } from "./flow";

/** Dashes tell a line of one's own from the built-in ones, whatever their colours. */
export const OWN_DASH = [7, 3];

/** What the strip has to show, from the lowest to the highest number in view, never empty. */
export function spanOf(v: ArrayLike<number>, i0: number, i1: number): [number, number] | null {
  let lo = Infinity;
  let hi = -Infinity;
  for (let i = i0; i <= i1; i++) {
    if (v[i] < lo) lo = v[i];
    if (v[i] > hi) hi = v[i];
  }
  if (!(hi >= lo)) return null;
  const pad = hi > lo ? 0 : Math.abs(hi) * 0.01 || 1;
  return [lo - pad, hi + pad];
}

export function drawFormulaPane(ctx: CanvasRenderingContext2D, pal: Palette, color: string, name: string, v: Float64Array, a: FlowArea): void {
  const { top, h, W, i0, i1 } = a;
  const span = spanOf(v, i0, i1);
  const [lo, hi] = span ?? [0, 1];
  const y = (p: number) => top + 6 + (1 - (p - lo) / (hi - lo)) * (h - 12);
  const across = (at: number, to: number) => {
    ctx.beginPath();
    ctx.moveTo(0, Math.round(at) + 0.5);
    ctx.lineTo(to, Math.round(at) + 0.5);
    ctx.stroke();
  };
  ctx.lineWidth = 1;
  ctx.strokeStyle = pal["line-strong"];
  across(top, a.right);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, top, W, h);
  ctx.clip();
  // Above or below nothing is what most such lines are about.
  if (lo < 0 && hi > 0) {
    ctx.setLineDash([3, 4]);
    across(y(0), W);
    ctx.setLineDash([]);
  }
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.lineJoin = "round";
  ctx.beginPath();
  let pen = false;
  for (let i = i0; i <= i1; i++) {
    const on = !Number.isNaN(v[i]);
    if (on && pen) ctx.lineTo(a.x(i), y(v[i]));
    else if (on) ctx.moveTo(a.x(i), y(v[i]));
    pen = on;
  }
  ctx.stroke();
  ctx.lineWidth = 1;
  ctx.textAlign = "left";
  const text = span ? name : `${name}: no number for the candles in view`;
  // Readable over the line.
  ctx.globalAlpha = 0.85;
  ctx.fillStyle = pal.surface;
  ctx.fillRect(4, top + 6, ctx.measureText(text).width + 8, 14);
  ctx.globalAlpha = 1;
  ctx.fillStyle = pal.muted;
  ctx.fillText(text, 8, top + 13);
  ctx.restore();
  if (!span) return;
  ctx.textAlign = "left";
  ctx.fillStyle = pal.faint;
  ctx.fillText(ownNumber(hi), W + 8, top + 12);
  ctx.fillText(ownNumber(lo), W + 8, top + h - 10);
}

/** Any size of number in little room. */
export const ownNumber = (x: number): string => (!Number.isFinite(x) ? "n/a" : Math.abs(x) >= 10_000 ? `${x < 0 ? "-" : ""}${shortNumber(Math.abs(x))}` : String(Number(x.toPrecision(4))));
