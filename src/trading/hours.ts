// When a market usually moves: the typical range and turnover of an hour, by
// hour of the day and by weekday, in the reader's own time. The middle value,
// not the average: one crash at 14:00 must not make every 14:00 look wild.

import type { Bar } from "./bars";
import { PAGE_BARS, TF_MS, fetchBars, type MarketRef } from "./feeds";

export interface Slot {
  /** Usual distance from low to high within one hour, as a fraction of the price; NaN without data. */
  move: number;
  /** Usually traded within one hour, in dollars. */
  traded: number;
  /** How many hours that is taken from. */
  n: number;
}

export interface BusyTimes {
  /** 0 to 23, local time. */
  hours: Slot[];
  /** Monday first. */
  days: Slot[];
  from: number;
  to: number;
}

/** Fewer hours than this say nothing about "usual". */
export const ENOUGH = 10;
const HOUR = TF_MS["1h"];

function middle(x: number[]): number {
  if (x.length === 0) return NaN;
  x.sort((a, b) => a - b);
  const k = x.length >> 1;
  return x.length % 2 ? x[k] : (x[k - 1] + x[k]) / 2;
}

/** Monday 0 to Sunday 6. */
export const weekdayOf = (d: Date) => (d.getDay() + 6) % 7;

/** From one hour candles, oldest first; the one still running at `now` is left out. */
export function busyTimes(bars: readonly Bar[], now: number): BusyTimes | null {
  const done = bars.filter((b) => b.t + HOUR <= now && b.o > 0);
  if (done.length === 0) return null;
  const move = Array.from({ length: 31 }, () => [] as number[]);
  const traded = Array.from({ length: 31 }, () => [] as number[]);
  for (const b of done) {
    const d = new Date(b.t);
    for (const k of [d.getHours(), 24 + weekdayOf(d)]) {
      move[k].push((b.h - b.l) / b.o);
      traded[k].push(b.v * b.c);
    }
  }
  const slots = move.map((m, k) => (m.length < ENOUGH ? { move: NaN, traded: NaN, n: m.length } : { move: middle(m), traded: middle(traded[k]), n: m.length }));
  return { hours: slots.slice(0, 24), days: slots.slice(24), from: done[0].t, to: done[done.length - 1].t + HOUR };
}

/** The last 2,000 one hour candles, 12 weeks, in two reads. */
export async function readHours(m: MarketRef, signal?: AbortSignal, read = fetchBars): Promise<Bar[]> {
  const late = await read(m, "1h", null, signal, PAGE_BARS);
  if (late.length === 0) return late;
  const early = await read(m, "1h", late[0].t, signal, PAGE_BARS);
  return early.filter((b) => b.t < late[0].t).concat(late);
}

/** The slot with the most and the one with the least of `k`; null when too few are known. */
export function extremes(slots: readonly Slot[], k: "move" | "traded"): { most: number; least: number } | null {
  const known = slots.flatMap((s, i) => (Number.isFinite(s[k]) ? [i] : []));
  if (known.length < 2) return null;
  const by = (better: (a: number, b: number) => boolean) => known.reduce((a, b) => (better(slots[b][k], slots[a][k]) ? b : a));
  return { most: by((a, b) => a > b), least: by((a, b) => a < b) };
}
