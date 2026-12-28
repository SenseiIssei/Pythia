// US shares with your own Alpaca key: search, candles and live trades. The
// key stays in the program's core (the desktop app or the backend); this
// window only asks it. Prices come from IEX, one US exchange.

import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { call } from "../ticket";
import { liveMode } from "../live";
import { serverUrl } from "../engine/serverEngine";
import type { Bar } from "./bars";

/** Shown next to every US share chart. */
export const ONE_EXCHANGE = "Prices from IEX only, one US exchange with a small share of trading, through your own Alpaca key.";

export interface StockHit {
  symbol: string;
  name: string;
  exchange: string;
  fractionable: boolean;
  shortable: boolean;
}

export type LineState = "connecting" | "live" | "lost";

export type StockEvent = { kind: "tick"; symbol: string; t: number; p: number; s: number } | { kind: "state"; state: LineState; note: string | null };

/** US shares and ETFs by symbol or name, best first. */
export function searchStocks(query: string): Promise<StockHit[]> {
  const q = query.trim();
  if (!q) return Promise.resolve([]);
  return call<StockHit[]>("stock_search", { query: q }, `/api/stocks/search?${new URLSearchParams({ q })}`);
}

/**
 * A market for the order window; its id, `alpaca:SYMBOL`. For a share the
 * engine has, it only notes that it was looked at. `keep`: the markets of
 * price alarms, which never make room for a new share.
 */
export function addStockMarket(symbol: string, keep: string[] = []): Promise<string> {
  return call<string>("stock_add", { symbol, keep }, "/api/stocks/add", { symbol, keep });
}

/** Up to `count` candles before `before` (ms), oldest first. */
export function stockBars(symbol: string, tf: string, before: number | null, count: number): Promise<Bar[]> {
  const q = new URLSearchParams({ symbol, tf, count: String(count) });
  if (before != null) q.set("before", String(before));
  return call<Bar[]>("stock_bars", { symbol, tf, before, count }, `/api/stocks/bars?${q}`);
}

/**
 * Fold one trade into the candle it belongs to. A trade in a later period
 * starts a new candle; one for an older period than `bar` is dropped (null).
 */
export function foldTick(bar: Bar | null, t: number, p: number, s: number, tfMs: number): Bar | null {
  const open = Math.floor(t / tfMs) * tfMs;
  if (!bar || open > bar.t) return { t: open, o: p, h: p, l: p, c: p, v: s };
  if (open < bar.t) return null;
  return { ...bar, h: Math.max(bar.h, p), l: Math.min(bar.l, p), c: p, v: bar.v + s };
}

// ── one line for the whole page ──

interface Sub {
  symbol: string;
  take: (ev: StockEvent) => void;
}

/** How long a share nobody watches stays on the line. */
const LINGER_MS = 2000;

/**
 * All live trades of this page over one line to the core: in the desktop app
 * one set of watched shares, on a backend one socket per share (the backend
 * has one line to Alpaca for all of them).
 */
export class StockLine {
  private readonly subs = new Set<Sub>();
  private watched: string[] = [];
  private timer: ReturnType<typeof setTimeout> | undefined;
  private unlisten: (() => void) | null = null;
  private readonly sockets = new Map<string, { ws: WebSocket | null; retry: ReturnType<typeof setTimeout> | undefined; tries: number }>();
  private state: StockEvent & { kind: "state" } = { kind: "state", state: "connecting", note: null };

  constructor(
    private readonly mode: () => "native" | "server" | "none" = liveMode,
    private readonly native = { invoke: invoke as (cmd: string, args: Record<string, unknown>) => Promise<unknown>, listen: listen as unknown as (event: string, cb: (e: { payload: StockEvent }) => void) => Promise<() => void> },
  ) {}

  add(symbol: string, take: (ev: StockEvent) => void): () => void {
    const sub = { symbol, take };
    this.subs.add(sub);
    take(this.state);
    this.sync();
    return () => {
      this.subs.delete(sub);
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.sync(), LINGER_MS);
    };
  }

  private deliver(ev: StockEvent): void {
    if (ev.kind === "state") this.state = ev;
    for (const s of this.subs) if (ev.kind === "state" || ev.symbol === s.symbol) s.take(ev);
  }

  private sync(): void {
    const want = [...new Set([...this.subs].map((s) => s.symbol))].sort();
    if (want.join() === this.watched.join()) return;
    this.watched = want;
    const mode = this.mode();
    if (mode === "native") {
      if (want.length > 0 && !this.unlisten) {
        let wanted = true;
        this.unlisten = () => (wanted = false);
        void this.native.listen("stocks://event", (e) => this.deliver(e.payload)).then((u) => {
          if (wanted) this.unlisten = u;
          else u();
        });
      }
      if (want.length === 0) {
        this.unlisten?.();
        this.unlisten = null;
      }
      this.native.invoke("stock_live", { symbols: want }).catch((e) => this.deliver({ kind: "state", state: "lost", note: String(e) }));
    } else if (mode === "server") {
      for (const [sym, s] of this.sockets) {
        if (want.includes(sym)) continue;
        clearTimeout(s.retry);
        if (s.ws) {
          s.ws.onclose = null;
          s.ws.close();
        }
        this.sockets.delete(sym);
      }
      for (const sym of want) if (!this.sockets.has(sym)) this.openSocket(sym);
    } else if (want.length > 0) {
      this.deliver({ kind: "state", state: "lost", note: "US shares need the desktop app or a connected backend." });
    }
  }

  private openSocket(symbol: string): void {
    const s = this.sockets.get(symbol) ?? { ws: null, retry: undefined, tries: 0 };
    this.sockets.set(symbol, s);
    const ws = new WebSocket(`${serverUrl()!.replace(/^http/, "ws")}/api/stocks/live?${new URLSearchParams({ symbol })}`);
    s.ws = ws;
    ws.onmessage = (e) => {
      try {
        const ev = JSON.parse(String(e.data)) as StockEvent;
        if (ev.kind === "tick") s.tries = 0;
        this.deliver(ev);
      } catch {
        // not one of ours
      }
    };
    ws.onclose = () => {
      this.deliver({ kind: "state", state: "lost", note: null });
      s.retry = setTimeout(() => this.sockets.get(symbol) === s && this.openSocket(symbol), Math.min(60_000, 1000 * 2 ** s.tries++));
    };
  }
}

let shared: StockLine | null = null;
const line = () => (shared ??= new StockLine());

/**
 * The live candle of one share, from its trades: starts from the newest
 * candle read, so the high and low so far are kept. `gap` fires when the
 * line came back after a break, so the caller can read what was missed.
 */
export function streamStockBars(
  symbol: string,
  tf: string,
  tfMs: number,
  on: { bar: (b: Bar) => void; state: (s: LineState) => void; gap: () => void },
  read: typeof stockBars = stockBars,
  l: StockLine = line(),
): () => void {
  let bar: Bar | null = null;
  let ended = false;
  let was: LineState = "connecting";
  let early: { t: number; p: number; s: number }[] = [];
  let seeded = false;
  const seed = () => {
    seeded = false;
    // Without the newest candle the trades so far still make one: its high
    // and low are then those of the trades alone until the next read.
    const go = (bars: Bar[]) => {
      if (ended) return;
      bar = bars.at(-1) ?? null;
      seeded = true;
      for (const x of early) fold(x.t, x.p, x.s);
      early = [];
    };
    read(symbol, tf, null, 2).then(go, () => go(bar ? [bar] : []));
  };
  const fold = (t: number, p: number, s: number) => {
    const next = foldTick(bar, t, p, s, tfMs);
    if (next) {
      bar = next;
      on.bar(next);
    }
  };
  seed();
  const end = l.add(symbol, (ev) => {
    if (ev.kind === "state") {
      if (ev.state === "live" && was === "lost") {
        on.gap();
        seed();
      }
      was = ev.state;
      on.state(ev.state);
      return;
    }
    if (!seeded) early.push({ t: ev.t, p: ev.p, s: ev.s });
    else fold(ev.t, ev.p, ev.s);
  });
  return () => {
    ended = true;
    end();
  };
}

/** Price and change since the last close, from the trades. */
export function streamStockDay(symbol: string, push: (d: { price: number; change: number | null }) => void, read: typeof stockBars = stockBars, l: StockLine = line()): () => void {
  let prev = 0;
  let ended = false;
  read(symbol, "1d", null, 2).then(
    (bars) => {
      if (ended || bars.length === 0) return;
      const today = new Date().toISOString().slice(0, 10) === new Date(bars.at(-1)!.t).toISOString().slice(0, 10);
      const before = today ? bars.at(-2) : bars.at(-1);
      prev = before?.c ?? 0;
      const last = bars.at(-1)!;
      push({ price: last.c, change: prev > 0 && today ? last.c / prev - 1 : null });
    },
    () => {},
  );
  const end = l.add(symbol, (ev) => {
    if (ev.kind === "tick") push({ price: ev.p, change: prev > 0 ? ev.p / prev - 1 : null });
  });
  return () => {
    ended = true;
    end();
  };
}
