// Volume by price: how much was traded at which height, counted from the
// candles in view. A candle says how much was traded between its low and its
// high, not where in between, so its volume is spread evenly over that range:
// a good picture of the busy and the quiet prices, not a count of single trades.

import type { BarSeries } from "./bars";

export interface VolumeProfile {
  /** Volume per price step, the lowest first. */
  vol: Float64Array;
  /** The step with the most; -1 when nothing was traded. */
  top: number;
  /** First and last step of the range around it that holds 70 % of the volume. */
  from: number;
  to: number;
}

export const SHARE = 0.7;

/** Fills `vol` with the candles i0 to i1 between the prices `lo` and `hi`. */
export function volumeProfile(s: BarSeries, i0: number, i1: number, lo: number, hi: number, vol: Float64Array): VolumeProfile {
  const n = vol.length;
  vol.fill(0);
  const step = (hi - lo) / n;
  if (!(step > 0)) return { vol, top: -1, from: 0, to: -1 };
  let all = 0;
  for (let i = Math.max(0, i0); i <= i1 && i < s.n; i++) {
    const v = s.v[i];
    if (!(v > 0)) continue;
    const a = (s.l[i] - lo) / step;
    const b = (s.h[i] - lo) / step;
    const k0 = Math.max(0, Math.min(n - 1, Math.floor(a)));
    const k1 = Math.max(0, Math.min(n - 1, Math.floor(b)));
    all += v;
    if (k0 === k1) vol[k0] += v;
    else for (let k = k0; k <= k1; k++) vol[k] += (v * (Math.min(b, k + 1) - Math.max(a, k))) / (b - a);
  }
  if (all === 0) return { vol, top: -1, from: 0, to: -1 };
  let top = 0;
  for (let k = 1; k < n; k++) if (vol[k] > vol[top]) top = k;
  // From the busiest step outwards, always to the busier neighbour.
  let from = top;
  let to = top;
  let sum = vol[top];
  while (sum < SHARE * all && (from > 0 || to < n - 1)) {
    const down = from > 0 ? vol[from - 1] : -1;
    const up = to < n - 1 ? vol[to + 1] : -1;
    if (up >= down) sum += vol[++to];
    else sum += vol[--from];
  }
  return { vol, top, from, to };
}
