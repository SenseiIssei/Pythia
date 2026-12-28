// The numbers of one candle for the line above the chart. They have a place of
// their own, so that a new price draws that line and not the chart around it.

import type { Bar } from "./bars";
import type { Readout } from "./chartEngine";

export interface Read {
  bar: Bar;
  prev: number | null;
  r: Readout;
}

/** Nobody reads faster than this. The price on the chart itself moves with every trade. */
export const READ_MS = 250;

export class Reading {
  private shown: Read | null = null;
  private next: Read | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private at = -Infinity;
  private readonly subs = new Set<() => void>();

  readonly get = (): Read | null => this.shown;

  readonly subscribe = (fn: () => void): (() => void) => {
    this.subs.add(fn);
    return () => void this.subs.delete(fn);
  };

  /** The candle under the pointer shows at once, the newest one at most every `READ_MS`; its last numbers always arrive. */
  set(read: Read | null): void {
    this.next = read;
    const wait = read && !read.r.picked ? this.at + READ_MS - performance.now() : 0;
    if (wait <= 0) this.show();
    else this.timer ??= setTimeout(() => this.show(), wait);
  }

  /** The chart is gone; what was read last stays for when it comes back. */
  stop(): void {
    clearTimeout(this.timer);
    this.timer = undefined;
  }

  private show(): void {
    this.stop();
    if (this.next === this.shown) return;
    this.at = performance.now();
    this.shown = this.next;
    for (const f of this.subs) f();
  }
}
