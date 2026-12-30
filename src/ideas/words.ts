// What a person reads: every idea in plain sentences, what speaks for it and
// what against it. Facts and measured numbers only. No "buy now", no promise.

import { _t } from "../i18n/t";
import { money, price } from "../design/format";
import { baseOf, parseMarketKey } from "../trading/feeds";
import { eventNames, type MarketEvent } from "../trading/events";
import { LOOKBACK } from "../trading/scan";
import { EVIDENCE, NO_EDGE_TEXT } from "./evidence";
import type { Idea, Score } from "./log";
import { HOLD, HOUR, STOP, TARGET, costShare, netOf, stopOf, targetOf, type RuleId } from "./rules";

export const percent = (x: number, dp = 2) => `${(x * 100).toFixed(dp).replace("-", "\u2212")} %`;

/** Small coins need more digits than a cent, or stop and target look the same. */
export function priceText(n: number): string {
  if (!(n > 0) || n >= 1) return price(n);
  return money(n, Math.min(12, 3 - Math.floor(Math.log10(n))));
}

export const coinName = (key: string) => {
  const m = parseMarketKey(key);
  return m ? baseOf(m) : key;
};

export const RULE_NAME: Record<RuleId, string> = {
  pattern: "Chart pattern",
  breakout: _t("Breakout"),
  level: "Above yesterday's high",
  move: "Big move",
  volume: "Unusual volume",
  trend: "Trend turned up",
};

const UP_WORDS: Record<RuleId, string> = {
  pattern: "completed a chart pattern",
  breakout: `closed above the high of the last ${LOOKBACK} hours`,
  level: "closed above yesterday's high for the first time today",
  move: "rose far more in one hour than it usually does",
  volume: "rose with at least five times the usual volume",
  trend: "its average of 24 hours went above that of 96 hours",
};

export const DOWN_WORDS: Record<RuleId, string> = {
  pattern: "completed a chart pattern that points down",
  breakout: `closed below the low of the last ${LOOKBACK} hours`,
  level: "closed below yesterday's low for the first time today",
  move: "fell far more than in a usual hour",
  volume: "fell with at least five times the usual volume",
  trend: "its average of 24 hours went below that of 96 hours",
};

/** What happened, in one sentence. */
export function whatText(x: Idea): string {
  const coin = coinName(x.m);
  if (x.rule === "pattern") return `${coin} ${x.name ? `confirmed a chart pattern: ${x.name}` : UP_WORDS.pattern}.`;
  return x.rule === "trend" ? `${coin}: ${UP_WORDS.trend}.` : `${coin} ${UP_WORDS[x.rule]}.`;
}

/** What speaks for it, besides the rule itself. */
export function forIt(x: Idea): string[] {
  const out = x.also.map((r) => (r === "trend" ? `Also, ${UP_WORDS.trend}.` : `It also ${UP_WORDS[r]}.`));
  if (x.up && x.rule !== "trend" && !x.also.includes("trend")) out.push("The trend of the last days points up.");
  if (x.vol >= 1.5 && x.rule !== "volume" && !x.also.includes("volume")) out.push(`More was traded than usual: ${x.vol.toFixed(1)} times.`);
  return out;
}

/** A loss at the stop above this is said once more in words. */
const WILD = 0.08;

/** What speaks against it. Never empty: the measured result always does. */
export function againstIt(x: Idea, soon: readonly MarketEvent[]): string[] {
  const out = ["In our test this rule lost money after costs."];
  const share = costShare(x);
  out.push(`Fees and spread take ${percent(share, 0)} of the gain at the target, and they are paid when it loses too.`);
  const loss = -netOf(x.p, stopOf(x.p, x.u), x.c);
  if (loss > WILD) out.push(`This coin swings a lot: at the stop ${percent(loss, 0)} of the amount is gone.`);
  if (x.up === false) out.push("The trend of the last days points down.");
  if (x.vol > 0 && x.vol < 1) out.push("Less was traded than usual, so fewer people took part in the move.");
  if (x.day > (STOP * x.u) / x.p) out.push(`It already rose ${percent(x.day, 1)} in the last 24 hours.`);
  const inTime = soon.filter((e) => e.t > x.at && e.t <= x.at + 24 * HOUR);
  if (inTime.length > 0) out.push(`${eventNames(inTime)} ${inTime.length > 1 ? "come" : "comes"} out within a day. Prices often jump then.`);
  return out;
}

export interface Numbers {
  entry: number;
  stop: number;
  target: number;
  /** After costs, as fractions of the amount. */
  atStop: number;
  atTarget: number;
  /** Both sides together. */
  cost: number;
}

export function numbersOf(x: Idea): Numbers {
  const [stop, target] = [stopOf(x.p, x.u), targetOf(x.p, x.u)];
  return { entry: x.p, stop, target, atStop: netOf(x.p, stop, x.c), atTarget: netOf(x.p, target, x.c), cost: (2 * x.c) / 10_000 };
}

export const LEVELS_TEXT = `The stop is ${STOP} usual hours of movement away, the target ${TARGET}. That distance is a fixed rule, the same for every idea, not a forecast. After ${HOLD / 24} days an idea is over.`;

/** How the rule did in our tests, bad results included. */
export function measured(x: Idea): { tested: string; result: string } {
  const e = EVIDENCE[x.rule];
  return x.stats ? { tested: `${e.tested} ${e.result}`, result: `This one pattern: ${x.stats}` } : e;
}

export function resultText(x: Idea): string {
  if (!x.r) return "Still open";
  const how = { target: "Reached the target", stop: "Hit the stop", time: "Time ran out" }[x.r.how];
  return `${how}, ${x.r.net < 0 ? "lost" : "made"} ${percent(Math.abs(x.r.net))} after costs`;
}

const signed = (x: number) => `${x < 0 ? "lost" : "made"} ${percent(Math.abs(x))}`;

/** How the ideas did next to the same bets on coins drawn by lot, good or bad. */
export function scoreText(s: Score | null): string {
  if (!s) return `None is finished yet. Each one counts when its ${HOLD / 24} days are over.`;
  const rates = `${s.n} finished. Target reached first: ${percent(s.hit, 0)}, random entries ${percent(s.twinHit, 0)}. After costs an idea ${signed(s.net)} on average, a random entry ${signed(s.twinNet)}.`;
  if (!s.lead) return `${rates} That is too few to say anything.`;
  const [low, high] = s.lead;
  const verdict = low > 0 ? "So far better than random. That says nothing certain about the next ones." : high < 0 ? "So far worse than random." : "That difference can be plain luck.";
  return `${rates} ${verdict}`;
}

/** Everything about an idea as plain text: for one's own AI, or to copy. Numbers and our own words only, no text from outside. */
export function asText(x: Idea, soon: readonly MarketEvent[], score: string): string {
  const n = numbersOf(x);
  const m = measured(x);
  return [
    `Market: ${coinName(x.m)} against the dollar, spot, 1 hour candles.`,
    `What happened: ${whatText(x)}`,
    `For it: ${forIt(x).join(" ") || "nothing else."}`,
    `Against it: ${againstIt(x, soon).join(" ")}`,
    `Entry ${priceText(n.entry)}, stop ${priceText(n.stop)}, target ${priceText(n.target)}, over after ${HOLD} hours.`,
    `After costs: ${percent(n.atStop)} at the stop, +${percent(n.atTarget)} at the target. Costs of both sides ${percent(n.cost)}.`,
    `Last 24 hours: ${percent(x.day, 1)}. Volume of the last hour: ${x.vol.toFixed(1)} times the usual.`,
    `Our tests: ${m.tested} ${m.result}`,
    `Ideas so far: ${score}`,
    NO_EDGE_TEXT,
  ].join("\n");
}

/** The question to the user's own model. It gets no tools that order, and may not draft one. */
export const askText = (facts: string) =>
  `Weigh the trading idea below for a careful beginner. It was made by a fixed rule, not by a person. Use only these facts and what you look up in Chartaurus.
Answer in plain English, at most 130 words, in four short parts: the strongest point for it, the strongest point against it, what would prove it wrong, and how convincing the facts are from 1 (not at all) to 5 (very).
Do not tell the reader to buy or sell, promise nothing, and do not invent numbers. Say so if the facts are too thin.

${facts}`;
