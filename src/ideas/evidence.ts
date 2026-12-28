// What our own tests found about the rule behind each idea, or about the
// closest one we tested. The numbers are copied from the lab's result files;
// a test compares them with those files (texts.test.tsx).

import type { RuleId } from "./rules";

export interface Evidence {
  /** The rule we tested, in one sentence. */
  tested: string;
  /** What came of it, bad results included. */
  result: string;
  /** Where the numbers stand: the file, how the row begins, and what is in it. */
  file: string;
  rows: [begins: string, has: string[]][];
}

export const EVIDENCE: Record<RuleId, Evidence> = {
  breakout: {
    tested: "Closest rule we tested: a close above an old high that had held several times, 1 hour candles of coins.",
    result: "In 5,099 cases the target came first 40.1 % of the time, for random entries 39.0 %. It lost 0.17 % a trade after costs.",
    file: "crates/pythia-core/src/engine/chart_pattern_stats.json",
    rows: [['{"market": "crypto", "tf": "1h", "name": "level_break", "dir": 1,', ['"n": 5099', '"hit": 0.401', '"random": 0.39', '"net_bps": -17.2']]],
  },
  level: {
    tested: "Closest rule we tested: following the first price beyond yesterday's high or low until the end of the day, on coins.",
    result: "In 3,840 trades it lost 0.22 % a trade after costs, and 0.09 % even before them.",
    file: "research/lab/results/daytrade_dt1.md",
    rows: [["| D-prev:A | 3840 |", ["| -9.0 |", "| -22.0 |"]]],
  },
  move: {
    tested: "Closest rule we tested: buying after an unusually large 1 hour candle and selling a day later, on 15 coins, while Bitcoin was above its average of 200 days.",
    result: "It made 0.57 % a trade after costs on coins that are large today. Counted with the coins that vanished since, it lost 0.13 %. It did not pass our test against luck.",
    file: "research/lab/results/fast_strategies.md",
    rows: [
      ["| vol breakout 3 sigma · stop 24 bars · 1h · BTC gate |", ["| 56.51 |"]],
      ["| vol breakout 3 sigma · stop 24 bars · 1h · BTC gate · survivorship-free top 15 |", ["| -13.07 |"]],
    ],
  },
  volume: {
    tested: "Closest rule we tested: following a sudden jump with high volume for 4 hours, on coins.",
    result: "In 13,703 trades it lost 0.09 % a trade after costs.",
    file: "research/lab/results/daytrade_dt1.md",
    rows: [["| S-own:k3:vol:cont:H240 | 13703 |", ["| 2.3 |", "| -9.4 |"]]],
  },
  trend: {
    tested: "Closest rule we tested: holding while the average of 24 hours is above that of 96 hours, on 15 coins.",
    result: "It ended at about zero after costs (0.01 % lost a trade) and did not pass our test against luck.",
    file: "research/lab/results/fast_strategies.md",
    rows: [["| EMA 24/96 · 1h |", ["| -0.81 |"]]],
  },
  pattern: {
    tested: "What we tested: 31 kinds of chart patterns on 1 hour candles of coins, with the textbook's own targets.",
    result: "Together they reached their target 42.1 % of the time, random entries 41.8 %. None made money after costs in a way that held up.",
    file: "research/lab/results/chart_patterns.md",
    rows: [["| C1 | 49 |", ["| 42.1 % |", "| 41.8 % |"]]],
  },
};

/** Stands on every idea: nothing here has a proven advantage. */
export const NO_EDGE = "No measured advantage";
export const NO_EDGE_TEXT = "The rules we tested that come closest showed no proven advantage over luck. These exact ones, with this stop and target, we have not tested yet. An idea is a fact about the price, not a forecast.";
