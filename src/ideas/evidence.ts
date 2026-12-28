// What our own test of exactly these rules found (the lab's study ideas_rules,
// registered before its numbers). The numbers are copied from its result file;
// a test compares them (texts.test.tsx).

import type { RuleId } from "./rules";

export const EVIDENCE_FILE = "research/lab/results/ideas_rules.md";

export interface Evidence {
  /** What we tested, in one sentence. */
  tested: string;
  /** What came of it, bad results included. */
  result: string;
  /** It passed all four conditions fixed before the test. Only then an idea may lead to the order window. */
  passed: boolean;
  /** Where the numbers stand: how the row begins, and what is in it. */
  rows: [begins: string, has: string[]][];
}

const TESTED = "We tested this exact rule, stop and target on the 60 busiest coins of every hour from 2020 to June 2026, with those that vanished since, at Binance's costs.";

export const EVIDENCE: Record<RuleId, Evidence> = {
  breakout: {
    tested: TESTED,
    passed: false,
    result: "In 30,754 cases it lost 0.69 % a trade after costs. The same bet on a coin drawn by lot lost 0.45 %. That is worse than chance.",
    rows: [["| breakout | 30,754 | -69 |", ["| -45 | -24 |"]]],
  },
  level: {
    tested: TESTED,
    passed: false,
    result: "In 32,858 cases it lost 0.72 % a trade after costs. The same bet on a coin drawn by lot lost 0.55 %. That is worse than chance.",
    rows: [["| level | 32,858 | -72 |", ["| -55 | -18 |"]]],
  },
  move: {
    tested: TESTED,
    passed: false,
    result: "In 15,545 cases it lost 1.12 % a trade after costs. The same bet on a coin drawn by lot lost 0.46 %. That is worse than chance.",
    rows: [["| move | 15,545 | -112 |", ["| -46 | -66 |"]]],
  },
  volume: {
    tested: TESTED,
    passed: false,
    result: "In 26,049 cases it lost 0.94 % a trade after costs. The same bet on a coin drawn by lot lost 0.47 %. That is worse than chance.",
    rows: [["| volume | 26,049 | -94 |", ["| -47 | -47 |"]]],
  },
  trend: {
    tested: TESTED,
    passed: false,
    result: "In 16,415 cases it lost 0.37 % a trade after costs. The same bet on a coin drawn by lot lost 0.41 %. That difference can be plain luck.",
    rows: [["| trend | 16,415 | -37 |", ["| -41 | +4 |"]]],
  },
  pattern: {
    tested: TESTED,
    passed: false,
    result: "In 59,351 cases it lost 0.76 % a trade after costs. The same bet on a coin drawn by lot lost 0.54 %. That is worse than chance.",
    rows: [["| pattern | 59,351 | -76 |", ["| -54 | -22 |"]]],
  },
};

/** All rules together, chosen as this page chooses. */
export const ALL_ROW: Evidence["rows"][number] = ["| app | 63,985 | -85 |", ["| -54 | -31 |"]];

/** Stands on every idea. */
export const NO_EDGE = "Lost money in our test";
export const NO_EDGE_TEXT = "We tested these exact rules on the years 2020 to June 2026. The 63,985 ideas lost 0.85 % each on average after costs, coins drawn by lot at the same moment 0.54 %. The ideas did worse than chance. An idea is a fact about the price, not a forecast.";
