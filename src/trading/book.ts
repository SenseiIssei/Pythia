// The live order book of one market: who wants to buy and sell at which price
// right now. Read only while its panel is on screen, straight from the
// exchange like the candles.
//
//   binance      One read of the book, then its changes once a second. The read
//                ends somewhere; prices beyond that end are unknown and are
//                never shown as if nothing were there.
//   hyperliquid  The exchange sends 20 prices a side, already grouped, and then
//                packed changes about twice a second ("l2"). Its older "l2Book"
//                came only every 18 seconds when measured on 2026-12-23.

import { stepDigits } from "./chartView";
import { fetchDepth, keepLine, type MarketRef, type StreamState } from "./feeds";
import { isWorld } from "./world";

/** Price and amount in coins. */
export type Level = [price: number, size: number];

export type Grouping = "fine" | "medium" | "coarse";
export const GROUPINGS: readonly Grouping[] = ["fine", "medium", "coarse"];
const DIGITS: Record<Grouping, number> = { fine: 5, medium: 4, coarse: 3 };

/** The price step of a grouping: the fifth, fourth or third digit of the price. */
export function stepOf(g: Grouping, price: number): number {
  return Number(`1e${Math.floor(Math.log10(price)) + 1 - DIGITS[g]}`);
}

export class Book {
  /** Best first: bids fall, asks rise. */
  readonly bids: Level[] = [];
  readonly asks: Level[] = [];
  /** The last price known on each side; beyond it lies more that was not read. Null when the side is whole. */
  bidEnd: number | null = null;
  askEnd: number | null = null;

  reset(bids: Level[], asks: Level[], limit: number): void {
    this.bids.length = 0;
    this.asks.length = 0;
    for (const l of bids) this.bids.push(l);
    for (const l of asks) this.asks.push(l);
    this.bidEnd = bids.length >= limit ? bids[bids.length - 1][0] : null;
    this.askEnd = asks.length >= limit ? asks[asks.length - 1][0] : null;
  }

  /** The new amount at a price; 0 takes it away. */
  set(bid: boolean, price: number, size: number): void {
    if (!(price > 0) || !(size >= 0)) return;
    const end = bid ? this.bidEnd : this.askEnd;
    if (end != null && (bid ? price < end : price > end)) return;
    const side = bid ? this.bids : this.asks;
    let lo = 0;
    let hi = side.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (bid ? side[mid][0] > price : side[mid][0] < price) lo = mid + 1;
      else hi = mid;
    }
    const there = side[lo]?.[0] === price;
    if (size === 0) {
      if (there) side.splice(lo, 1);
    } else if (there) side[lo][1] = size;
    else side.splice(lo, 0, [price, size]);
  }

  /** Both sides there, and the best buyer below the best seller. */
  get sound(): boolean {
    return this.bids.length > 0 && this.asks.length > 0 && this.bids[0][0] < this.asks[0][0];
  }
}

export interface BookRow {
  price: number;
  size: number;
  /** Worth of this row and all better ones, in dollars. */
  sum: number;
}

/**
 * The best `rows` price steps of a side that hold orders. Buyers are rounded
 * down and sellers up, so no price looks better than it is. A step that runs
 * past what is known is left out.
 */
export function groupSide(side: readonly Level[], bid: boolean, step: number, rows: number, end: number | null): BookRow[] {
  const out: BookRow[] = [];
  const digits = stepDigits(step);
  let at = NaN;
  let sum = 0;
  for (const [p, s] of side) {
    // The nudge keeps 0.3 / 0.1 from landing a step too low.
    const k = bid ? Math.floor(p / step + 1e-6) : Math.ceil(p / step - 1e-6);
    if (k !== at) {
      const price = Number((k * step).toFixed(digits));
      if (out.length === rows || (end != null && (bid ? price < end : price > end))) break;
      out.push({ price, size: 0, sum });
      at = k;
    }
    sum += p * s;
    const row = out[out.length - 1];
    row.size += s;
    row.sum = sum;
  }
  return out;
}

/**
 * What buying or selling for `dollars` at once would cost against the middle
 * price, as a fraction, fees not counted. Null when the known orders are not enough.
 */
export function takeCost(book: Book, buy: boolean, dollars: number): number | null {
  if (!book.sound || !(dollars > 0)) return null;
  const mid = (book.bids[0][0] + book.asks[0][0]) / 2;
  let left = dollars;
  let coins = 0;
  for (const [p, s] of buy ? book.asks : book.bids) {
    const take = Math.min(left, p * s);
    coins += take / p;
    left -= take;
    if (left <= 0) {
      const avg = dollars / coins;
      return buy ? avg / mid - 1 : 1 - avg / mid;
    }
  }
  return null;
}

// ── Binance: a read and its changes ──

const levels = (raw: unknown): Level[] => (Array.isArray(raw) ? raw.map((r): Level => [Number(r?.[0]), Number(r?.[1])]) : []);

export interface DepthEvent {
  /** First and last change number in it. */
  from: number;
  to: number;
  bids: Level[];
  asks: Level[];
}

export function parseDepth(text: string): DepthEvent | null {
  try {
    const d = JSON.parse(text) as { e?: string; U?: number; u?: number; b?: unknown; a?: unknown };
    if (d.e !== "depthUpdate" || typeof d.U !== "number" || typeof d.u !== "number") return null;
    return { from: d.U, to: d.u, bids: levels(d.b), asks: levels(d.a) };
  } catch {
    return null;
  }
}

/** Puts changes on a book in their order; false when one is missing and the book must be read again. */
export class DepthSync {
  /** The last change in the book; -1 before the first read. */
  private last = -1;
  /** Changes since the last read was asked for, and the one before. */
  private waiting: DepthEvent[] = [];
  private reading = false;

  constructor(private readonly book: Book) {}

  /** A read is on its way: keep what comes meanwhile. */
  ask(): void {
    this.reading = true;
  }

  drop(): void {
    this.reading = false;
    this.last = -1;
    this.waiting = [];
  }

  event(e: DepthEvent): boolean {
    this.waiting.push(e);
    if (!this.reading) this.waiting.splice(0, this.waiting.length - 1);
    return this.last < 0 || this.put(e);
  }

  /** The read arrived. */
  read(raw: unknown, limit: number): boolean {
    const d = raw as { lastUpdateId?: number; bids?: unknown; asks?: unknown };
    this.reading = false;
    if (typeof d?.lastUpdateId !== "number") return false;
    this.book.reset(levels(d.bids), levels(d.asks), limit);
    this.last = d.lastUpdateId;
    return this.waiting.every((e) => this.put(e));
  }

  private put(e: DepthEvent): boolean {
    if (e.to <= this.last) return true;
    if (e.from > this.last + 1) {
      this.last = -1;
      return false;
    }
    for (const [p, s] of e.bids) this.book.set(true, p, s);
    for (const [p, s] of e.asks) this.book.set(false, p, s);
    this.last = e.to;
    return true;
  }
}

// ── Hyperliquid: grouped by the exchange ──

interface HlBook {
  levels?: { px?: string; sz?: string }[][];
}
interface HlDiff {
  /** Added or changed. */
  l?: { p?: string; s?: string }[][];
  /** Places of removed prices in the book before. */
  r?: number[][];
}

/** The prices a side Hyperliquid sends. */
export const HL_LEVELS = 20;

export function hlBook(book: Book, raw: HlBook): boolean {
  const side = (i: number) => (raw.levels?.[i] ?? []).map((x): Level => [Number(x.px), Number(x.sz)]);
  book.reset(side(0), side(1), HL_LEVELS);
  // The 20 move with the price: a lower bid that comes into view must be taken.
  book.bidEnd = book.askEnd = null;
  return book.sound;
}

/** False when the change does not fit the book it should follow. */
export function hlDiff(book: Book, d: HlDiff): boolean {
  for (const i of [0, 1]) {
    const side = i === 0 ? book.bids : book.asks;
    const gone = d.r?.[i] ?? [];
    if (gone.some((k) => !(k >= 0 && k < side.length))) return false;
    for (const k of [...gone].sort((a, b) => b - a)) side.splice(k, 1);
    for (const x of d.l?.[i] ?? []) book.set(i === 0, Number(x.p), Number(x.s));
    if (side.length > HL_LEVELS) return false;
  }
  return book.sound;
}

/** Base64 of raw DEFLATE, unpacked by the browser itself. */
export async function unpack(text: string): Promise<unknown> {
  const bytes = Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).json();
}

// ── the live line ──

/** Levels a side per read: the small one covers most views, the big one the coarse view of the busiest coins. */
const SMALL = 1000;
const BIG = 5000;
/** Not more than one read in this time. */
const READ_PAUSE = 10_000;
/** Changes add prices between the known end and a price that ran away; past this it is read afresh. */
const MOST = 3 * BIG;

export interface BookLine {
  /** After every change. The book is one object that keeps changing. */
  change: (b: Book) => void;
  state: (s: StreamState) => void;
  problem: (e: unknown) => void;
}

/** Keeps the book of a market live until the returned function is called. `rows` steps a side should be known. */
export function streamBook(m: MarketRef, g: Grouping, rows: number, on: BookLine): () => void {
  // IEX alone would show a thin slice of the real book, so none is shown.
  if (m.source === "alpaca") {
    on.problem(new Error("No order book for US shares here: IEX shows only a small part of it."));
    return () => {};
  }
  if (isWorld(m.source)) {
    on.problem(new Error("There is no order book for this market here."));
    return () => {};
  }
  return m.source === "binance" ? binanceBook(m.symbol, g, rows, on) : hlLine(m.symbol, g, on);
}

function binanceBook(symbol: string, g: Grouping, rows: number, on: BookLine): () => void {
  const book = new Book();
  const sync = new DepthSync(book);
  const ctrl = new AbortController();
  let limit = SMALL;
  let busy = false;
  let ready = false;
  let next = 0;
  /** The first read did not reach far enough for this view. */
  let deep = false;
  /** How far the last read reached, per side. */
  let reach = [0, 0];

  const read = () => {
    if (busy || performance.now() < next) return;
    busy = true;
    next = performance.now() + READ_PAUSE;
    sync.ask();
    fetchDepth(symbol, limit, ctrl.signal)
      .then((raw) => {
        if (ctrl.signal.aborted) return;
        ready = sync.read(raw, limit) && book.sound;
        // Cut in between two changes: one more read, soon.
        if (!ready) next = performance.now() + 1000;
        else {
          reach = left();
          on.change(book);
          deep = deeper();
        }
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        next = performance.now() + 60_000;
        if (!ready) {
          sync.drop();
          on.problem(e);
        }
      })
      .finally(() => {
        busy = false;
        if (deep) read();
        deep = false;
      });
  };

  /** From the middle to the last known price. */
  const left = () => {
    const mid = (book.bids[0][0] + book.asks[0][0]) / 2;
    return [book.bidEnd == null ? Infinity : mid - book.bidEnd, book.askEnd == null ? Infinity : book.askEnd - mid];
  };

  const deeper = (): boolean => {
    if (book.bids.length + book.asks.length > MOST) return true;
    const need = stepOf(g, book.bids[0][0]) * (rows + 1);
    const now = left();
    if (now.every((x) => x >= need)) return false;
    if (limit === SMALL) {
      limit = BIG;
      next = 0;
      return true;
    }
    // The biggest read may not reach as far as wished; again only once the price has moved a good part of it.
    return now.some((x, i) => x < need && x < reach[i] / 2);
  };

  const line = keepLine("binance", [`${symbol.toLowerCase()}@depth@1000ms`], {
    state: on.state,
    open: (again) => {
      if (again) {
        sync.drop();
        ready = false;
        next = 0;
      }
      read();
    },
    message: (text) => {
      const e = parseDepth(text);
      if (!e) return false;
      if (!sync.event(e)) ready = false;
      if (!ready || !book.sound) read();
      else {
        on.change(book);
        if (deeper()) read();
      }
      return true;
    },
  });
  return () => {
    ctrl.abort();
    line.stop();
  };
}

function hlLine(coin: string, g: Grouping, on: BookLine): () => void {
  const book = new Book();
  let ended = false;
  let ready = false;
  /** Unpacking takes a moment; one after the other keeps the order. */
  let queue: Promise<void> = Promise.resolve();
  let epoch = 0;

  const line = keepLine("hyperliquid", [JSON.stringify({ method: "subscribe", subscription: { type: "l2", c: coin, s: DIGITS[g] } })], {
    state: on.state,
    open: () => {
      epoch++;
      ready = false;
    },
    message: (text) => {
      let d: { channel?: string; data?: { s?: HlBook; u?: HlDiff; c?: string } };
      try {
        d = JSON.parse(text);
      } catch {
        return false;
      }
      const data = d.channel === "l2" ? d.data : undefined;
      if (!data) return false;
      const mine = epoch;
      queue = queue
        .then(async () => {
          const diff = data.c ? ((await unpack(data.c)) as HlDiff) : data.u;
          if (ended || mine !== epoch) return;
          if (data.s) ready = hlBook(book, data.s);
          else if (!ready || !diff) return;
          else ready = hlDiff(book, diff);
          if (ready) on.change(book);
          // Not what should follow: a new line starts with a whole book.
          else line.restart();
        })
        .catch((e: unknown) => {
          if (!ended && mine === epoch) on.problem(e);
        });
      // A book that never holds together must not be asked for every second.
      return ready;
    },
  });
  return () => {
    ended = true;
    line.stop();
  };
}
