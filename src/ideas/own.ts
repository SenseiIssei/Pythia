// Facts about what somebody holds, and what comes out soon. They are no ideas
// to trade and are not scored: each says what is so, and the person decides.

import { bookCurrency, isHandBook, type HandStatus } from "../ticket";
import type { PageId } from "../nav";
import { HOUR, KINDS, daysAway, type MarketEvent } from "../trading/events";
import type { Holding } from "../trading/portfolio";
import { untilWords, type Expected } from "../trading/results";
import type { PositionView } from "../types";
import type { RuleId } from "./rules";
import { DOWN_WORDS, percent } from "./words";

export interface Note {
  id: string;
  tone: "warn" | "info";
  title: string;
  text: string;
  /** Where to do something about it. */
  page: PageId;
}

/** One value above this share of everything is mentioned. */
export const MUCH = 0.4;
/** Holdings below this share are too small to mention. */
const SMALL = 0.02;
const AHEAD = 24 * HOUR;
const RESULTS_DAYS = 7;

export interface MarketNow {
  usual: number;
  down: readonly RuleId[];
}

export interface OwnInput {
  positions: readonly PositionView[];
  hand: HandStatus | null;
  /** What the connected real accounts hold; null when there are none or they were not read. */
  holdings: readonly Holding[] | null;
  /** What the scanner knows of a coin, by its short name. */
  marketOf: (coin: string) => MarketNow | undefined;
}

const coinOf = (symbol: string) => symbol.split("/")[0];

export function ownNotes({ positions, hand, holdings, marketOf }: OwnInput): Note[] {
  const out: Note[] = [];
  const mine = positions.filter((p) => isHandBook(p.book) && p.qty > 0);
  for (const p of mine) {
    const coin = coinOf(p.symbol);
    const where = p.live ? "real account" : p.demo ? "demo account" : "practice account";
    const key = p.key ?? p.marketId;
    const level = hand?.levels.find((l) => l.key === p.key)?.stopLoss ?? 0;
    const at = hand?.stops?.find((s) => s.key === p.key)?.price ?? 0;
    // Of two stops the higher one sells first.
    const stop = Math.max(level, at);
    if (!(stop > 0)) {
      out.push({ id: `nostop:${key}`, tone: "warn", title: `${coin} has no stop`, text: `In your ${where}. If its price falls, nothing sells it by itself.`, page: "trade" });
      continue;
    }
    const eur = bookCurrency(p.book) === "eur";
    const rate = eur ? (hand?.euro?.rate ?? 0) : 1;
    const market = marketOf(coin);
    if (!market || !(rate > 0) || !(p.lastPrice > 0)) continue;
    const away = 1 - (stop * rate) / p.lastPrice;
    const usual = market.usual / p.lastPrice;
    if (away > 0 && away < usual) {
      out.push({
        id: `close:${key}`,
        tone: "warn",
        title: `The stop of ${coin} is very close`,
        text: `It is ${percent(away)} below the price in your ${where}. In a usual hour this coin moves ${percent(usual)}, so an ordinary swing can reach it.`,
        page: "trade",
      });
    }
  }
  for (const h of holdings ?? []) {
    if (h.kind === "cash" || h.share < MUCH) continue;
    out.push({
      id: `much:${h.name}`,
      tone: "warn",
      title: `${Math.round(h.share * 100)} % of what you own is ${h.name}`,
      text: `If ${h.name} falls by a quarter, everything together falls by about ${percent(h.share / 4, 0)}.`,
      page: "portfolio",
    });
  }
  const held = new Set([...mine.map((p) => coinOf(p.symbol)), ...(holdings ?? []).filter((h) => h.kind === "coin" && h.share >= SMALL).map((h) => h.name)]);
  for (const coin of held) {
    const down = marketOf(coin)?.down ?? [];
    if (down.length === 0) continue;
    out.push({
      id: `down:${coin}`,
      tone: "info",
      title: `You hold ${coin}, and it fell`,
      text: `In the last hour: ${down.map((r) => DOWN_WORDS[r]).join(", ")}. In our tests such signs did not say reliably what comes next.`,
      page: "chart",
    });
  }
  return out;
}

/** Releases within a day, and quarterly results within a week, those of shares one holds first. */
export function soonNotes(events: readonly MarketEvent[], results: readonly Expected[], held: ReadonlySet<string>, today: number, now: number, clock: (t: number) => string): Note[] {
  const out: Note[] = events
    .filter((e) => e.t > now && e.t <= now + AHEAD)
    .map((e) => ({
      id: e.id,
      tone: "info",
      title: `${KINDS[e.kind].title}, ${daysAway(e.t, now)} at ${clock(e.t)}`,
      text: KINDS[e.kind].big ? "Prices often jump at that moment, in both directions. A stop can then sell below its price." : KINDS[e.kind].what,
      page: "calendar",
    }));
  const near = results.filter((r) => r.day >= today && r.day <= today + RESULTS_DAYS);
  for (const r of near.sort((a, b) => Number(held.has(b.name)) - Number(held.has(a.name)) || a.day - b.day)) {
    out.push({
      id: `results:${r.cik}`,
      tone: held.has(r.name) ? "warn" : "info",
      title: `${r.name}: quarterly results ${untilWords(r.day, today)}`,
      text: `${r.own ? "The day you entered." : "An estimate from last year's date, not an announcement."} ${held.has(r.name) ? "You hold this share. " : ""}The price can jump past a stop when they come out.`,
      page: "calendar",
    });
  }
  return out;
}
