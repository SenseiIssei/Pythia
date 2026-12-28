// The map of a market: every market a tile, its area what was traded in 24
// hours, its colour the change. Tiles are laid out so that they stay close to
// squares ("squarified", Bruls, Huizing and van Wijk, 2000).

import type { MarketRow } from "./feeds";
import type { Group } from "./scanner";

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** One rectangle per value, in their order. `values` must be sorted, the largest first, and above 0. */
export function squarify(values: readonly number[], width: number, height: number): Rect[] {
  const out: Rect[] = [];
  let rest = values.reduce((a, b) => a + b, 0);
  let x = 0;
  let y = 0;
  let w = width;
  let h = height;
  let i = 0;
  while (i < values.length && rest > 0 && w > 0 && h > 0) {
    const side = Math.min(w, h);
    const scale = (w * h) / rest;
    // The least square tile of a row with this sum, its largest and its smallest value.
    const worst = (sum: number, big: number, small: number) => {
      const thick = (sum * scale) / side;
      return Math.max((big * scale) / (thick * thick), (thick * thick) / (small * scale));
    };
    let sum = values[i];
    let end = i + 1;
    while (end < values.length && worst(sum + values[end], values[i], values[end]) <= worst(sum, values[i], values[end - 1])) sum += values[end++];
    const thick = end === values.length ? Math.max(w, h) : (sum * scale) / side;
    let at = 0;
    for (; i < end; i++) {
      const len = (values[i] / sum) * side;
      out.push(w >= h ? { x, y: y + at, w: thick, h: len } : { x: x + at, y, w: len, h: thick });
      at += len;
    }
    if (w >= h) {
      x += thick;
      w -= thick;
    } else {
      y += thick;
      h -= thick;
    }
    rest -= sum;
  }
  return out;
}

/** The group's markets with a known change, the most traded first. */
export function mapRows(rows: readonly MarketRow[], group: Group, count: number): MarketRow[] {
  return rows
    .filter((r) => r.change != null && r.volume > 0 && (group === "coins" || r.symbol.includes(":") === (group === "shares")))
    .sort((a, b) => b.volume - a.volume)
    .slice(0, count);
}

/** The change at which a tile has its full colour. Shares move less than coins. */
export const FULL_COLOUR: Record<Group, number> = { coins: 0.06, perps: 0.06, shares: 0.03 };
/** The most a tile takes of the colour, so that the text on it stays readable. */
const MOST = 0.45;

const parts = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** From the plain tile over to green or red; `full` is the change with all of it. */
export function tileColour(change: number, full: number, pal: { "surface-2": string; up: string; down: string }): string {
  const k = Math.min(1, Math.abs(change) / full) * MOST;
  const to = parts(change < 0 ? pal.down : pal.up);
  return `#${parts(pal["surface-2"])
    .map((a, i) => Math.round(a + (to[i] - a) * k).toString(16).padStart(2, "0"))
    .join("")}`;
}

/** How many rose and fell, and the change of the one in the middle. */
export function breadth(rows: readonly MarketRow[]): { up: number; down: number; middle: number } {
  const c = rows.map((r) => r.change ?? 0).sort((a, b) => a - b);
  const k = c.length >> 1;
  return { up: c.filter((x) => x > 0).length, down: c.filter((x) => x < 0).length, middle: c.length === 0 ? 0 : c.length % 2 ? c[k] : (c[k - 1] + c[k]) / 2 };
}
