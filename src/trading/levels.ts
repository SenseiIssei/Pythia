// The prices many day traders look at first: yesterday's high, low and close,
// where this week opened, and last week's high and low. Taken from the
// exchange's own daily candles, so they are right however few candles the
// chart has loaded. Days and weeks run in UTC, like the VWAP.

import { useEffect, useState } from "react";
import type { Bar } from "./bars";
import { fetchBars, marketKey, type MarketRef } from "./feeds";

export interface Level {
  label: string;
  p: number;
}

const DAY = 86_400_000;
/** Today, the rest of this week, and all of the last one. */
const DAYS = 15;
/** The exchange needs a moment to close the day. */
const SETTLE = 5_000;

/** Monday 00:00 UTC of the week `t` lies in. 1970 began on a Thursday. */
export const weekStart = (t: number) => {
  const day = Math.floor(t / DAY);
  return (day - ((day + 3) % 7)) * DAY;
};

/** What `days` (daily candles, any order) say at `now`. What an exchange has no candle for is left out. */
export function dayLevels(days: readonly Bar[], now: number): Level[] {
  const today = Math.floor(now / DAY) * DAY;
  const monday = weekStart(now);
  const yesterday = days.find((b) => b.t === today - DAY);
  const opened = days.find((b) => b.t === monday);
  const last = days.filter((b) => b.t >= monday - 7 * DAY && b.t < monday);
  const out: Level[] = [];
  if (yesterday) out.push({ label: "Yesterday high", p: yesterday.h }, { label: "Yesterday low", p: yesterday.l }, { label: "Yesterday close", p: yesterday.c });
  if (opened) out.push({ label: "Week open", p: opened.o });
  // Half a week has no high worth the name: a market listed on Friday.
  if (last.length === 7) out.push({ label: "Last week high", p: Math.max(...last.map((b) => b.h)) }, { label: "Last week low", p: Math.min(...last.map((b) => b.l)) });
  return out;
}

export interface DayLevels {
  /** The market they belong to. */
  on: string;
  /** Null when they could not be read. */
  list: Level[] | null;
}

/** Read once when wanted, and again after each midnight UTC. */
export function useDayLevels(market: MarketRef, want: boolean): DayLevels | null {
  const [got, setGot] = useState<DayLevels | null>(null);
  const key = marketKey(market);
  useEffect(() => {
    if (!want) return;
    const ctrl = new AbortController();
    let timer = 0;
    let day = -1;
    const read = async () => {
      window.clearTimeout(timer);
      const now = Date.now();
      const today = Math.floor(now / DAY);
      let wait = (today + 1) * DAY + SETTLE - now;
      if (day !== today) {
        try {
          const list = dayLevels(await fetchBars(market, "1d", null, ctrl.signal, DAYS), now);
          if (ctrl.signal.aborted) return;
          day = today;
          setGot({ on: key, list });
        } catch {
          if (ctrl.signal.aborted) return;
          setGot((old) => (old?.on === key && old.list ? old : { on: key, list: null }));
          wait = 60_000;
        }
      }
      timer = window.setTimeout(onVisible, wait);
    };
    // Hidden, nobody looks: it is read when somebody comes back.
    const onVisible = () => document.visibilityState !== "hidden" && void read();
    onVisible();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
    // `market` is described by `key`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, want]);
  return want && got?.on === key ? got : null;
}
