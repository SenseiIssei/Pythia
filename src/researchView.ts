// What the Research page shows, worked out from the lab's own files: the
// results table in research/lab/README.md, the write-ups in
// research/lab/results/*.md, the forward report and the paper books. Pure
// functions only; the page (pages/Research.tsx) does the fetching.

import { gatePct, type ForwardReport, type ForwardRow, type PaperBook } from "./lab";
import { humanName } from "./studies";

export * from "./studies";

// ── strategy books ───────────────────────────────────────────────────────────

export interface BookInfo {
  title: string;
  /** What it does, in plain words. */
  what: string;
  /** The backtest's headline numbers, as the study reported them. */
  backtest: { label: string; value: string }[];
  /** Gates 1 to 6: what the backtest's checks said. */
  checks: string;
  /** The write-up under results/, when there is one. */
  study: string | null;
  /** Writes a signal an autopilot can run; no engine runs it on its own. */
  autopilotOnly: boolean;
  /** Failed the lab's bar and runs anyway, on paper, as a labelled
   *  experiment: never auto-picked, only where an autopilot names it. */
  experiment?: boolean;
}

const EXPERIMENT_CHECKS = "Experiment: failed the lab's deflation test. Runs on paper only; Chartaurus never picks it, an autopilot runs it only when you name it.";

/**
 * The lab's paper books in plain words. The numbers are the out-of-sample
 * backtests from research/lab/README.md and the write-ups, after costs.
 */
export const BOOKS: Record<string, BookInfo> = {
  breakout_top10: {
    title: "Breakout, 10 most traded coins",
    what: "Buys a coin when it closes above its highest close of the last 20 days and sells when it falls below its lowest close of the last 10. Only the 10 most traded coins of each day, long only.",
    backtest: [
      { label: "Sharpe at 15 / 41 bps", value: "1.20 / 1.08" },
      { label: "Growth a year", value: "22 %" },
      { label: "Worst dip", value: "22 %" },
      { label: "Bitcoin's worst dip", value: "53 %" },
    ],
    checks: "Every nearby setting also made money, but after counting the 100 variants tried the number could still be luck (deflated p 0.01, 0.95 needed).",
    study: "breakout_study",
    autopilotOnly: true,
  },
  tsmom_top20: {
    title: "Momentum, 20 most traded coins",
    what: "Holds each of the 20 most traded coins of the day while it is up over the last four weeks, each sized so calm and wild coins carry the same risk. Checked every day.",
    backtest: [
      { label: "Sharpe at 15 / 41 bps", value: "0.54 / 0.32" },
      { label: "Growth a year", value: "4 %" },
      { label: "Worst dip", value: "24 %" },
    ],
    checks: "Positive, but well below the bar for luck (deflated p 0.00 over 100 variants).",
    study: "family_volmom",
    autopilotOnly: true,
  },
  tsmom_tranches: {
    title: "Momentum in seven weekly slices",
    what: "The same momentum targets, but split into seven slices and only one slice is traded each day. Same idea, far fewer trades, so fees matter less.",
    backtest: [
      { label: "Sharpe at 15 / 35 bps", value: "0.58 / 0.52" },
      { label: "Worst dip", value: "23 %" },
      { label: "Turnover a year", value: "5x" },
    ],
    checks: "Below the bar for luck (deflated p 0.00 over 184 trials). Runs for forward evidence only.",
    study: "tsmom_tranches",
    autopilotOnly: true,
  },
  tsmom: {
    title: "Momentum, 20 coins",
    what: "Holds each of 20 large coins while its price is above where it was four weeks ago, sized by its volatility. The lab's first candidate.",
    backtest: [
      { label: "Sharpe", value: "0.72" },
      { label: "Worst dip", value: "25 %" },
      { label: "Coin basket's worst dip", value: "73 %" },
    ],
    checks: "Leans on survivorship: on each day's 20 most traded coins the same rule makes 0.54. Deflated p 0.82.",
    study: "family_volmom",
    autopilotOnly: false,
  },
  tsmom_regime: {
    title: "Momentum with a Bitcoin filter",
    what: "The momentum book, but only while Bitcoin trades above its 200-day average; otherwise it sits in cash.",
    backtest: [
      { label: "Sharpe", value: "1.05" },
      { label: "Worst dip", value: "19 %" },
    ],
    checks: "Deflated p 0.86 over 50 variants, short of 0.95. The filter works by sitting out bear markets; no model has beaten it.",
    study: "regime_hmm",
    autopilotOnly: false,
  },
  m4_ls: {
    title: "Model picks, long and short",
    what: "A model ranks the 100 most traded perpetual futures each day; the book buys the best 10 and sells short the worst 10. Needs perpetuals, which Chartaurus does not trade.",
    backtest: [
      { label: "Sharpe at 15 / 41 bps", value: "2.15 / 2.00" },
      { label: "Plain low-vol book", value: "1.87 / 1.80" },
      { label: "Turnover a year", value: "18x" },
    ],
    checks: "Fails the luck test (deflated p 0.39 over 100 variants). Forward evidence only.",
    study: "m4_funding",
    autopilotOnly: false,
  },
  picks_ls: {
    title: "Weekly coin ranking, long and short",
    what: "Uses the weekly coin ranking model (M2): long the coins it ranks best, short the ones it ranks worst, in equal amounts.",
    backtest: [],
    checks: "Forward evidence only; the backtest exists as weekly report rows, so its range is approximate.",
    study: null,
    autopilotOnly: false,
  },
  picks_ls_v2: {
    title: "Weekly coin ranking v2, long and short",
    what: "The same market-neutral book on the second version of the ranking model, which also sees perpetual-futures data.",
    backtest: [],
    checks: "Forward evidence only; the backtest exists as weekly report rows, so its range is approximate.",
    study: null,
    autopilotOnly: false,
  },
  memes_rotation: {
    title: "Experiment: memecoin rotation",
    what: "Holds the one memecoin Alpaca lists (DOGE, SHIB, PEPE, BONK, WIF, TRUMP) with the best four-week return, only while that return is positive and Bitcoin is above its 200-day average.",
    backtest: [
      { label: "Sharpe at 35 / 70 bps", value: "1.15 / 0.94" },
      { label: "Worst dip", value: "27 %" },
      { label: "Share of P&L from PEPE", value: "52 %" },
    ],
    checks: `Deflated p 0.01 over 427 trials. ${EXPERIMENT_CHECKS}`,
    study: "experiments",
    autopilotOnly: true,
    experiment: true,
  },
  memes_tsmom: {
    title: "Experiment: memecoin momentum",
    what: "Holds each of Alpaca's six memecoins while it is up over four weeks and Bitcoin is above its 200-day average, each sized for 40 % volatility over six slots.",
    backtest: [
      { label: "Sharpe at 35 / 70 bps", value: "0.67 / 0.50" },
      { label: "Bitcoin over the same days", value: "0.74" },
      { label: "Worst dip", value: "19 %" },
    ],
    checks: `Below Bitcoin, deflated p 0.00 over 427 trials. ${EXPERIMENT_CHECKS}`,
    study: "experiments",
    autopilotOnly: true,
    experiment: true,
  },
  trend4h_pullback: {
    title: "Experiment: 4-hour trend, pullback entries",
    what: "On 4-hour bars, holds an Alpaca coin while its fast average is above its slow one and Bitcoin is above its 200-day average. It buys only with a resting limit half a 4-hour move under the price, so it pays the maker fee; trades last about 8 days.",
    backtest: [
      { label: "Sharpe maker / taker", value: "0.71 / 0.51" },
      { label: "Worst dip", value: "44 %" },
      { label: "Entry orders that fill", value: "18 %" },
    ],
    checks: `Deflated p 0.00 over 841 trials, lost in 2025. ${EXPERIMENT_CHECKS}`,
    study: "experiments",
    autopilotOnly: true,
    experiment: true,
  },
  pumpfun_migration: {
    title: "Experiment: pump.fun, every graduation",
    what: "On paper only: $100 into every pump.fun token that completes its bonding curve with at least $10,000 of liquidity, sold after 24 hours or on a 30 % fall from its best. No wallet, no orders.",
    backtest: [],
    checks: "No backtest exists. Most of these tokens go to zero; a drained pool counts as a total loss.",
    study: "experiments",
    autopilotOnly: false,
    experiment: true,
  },
  pumpfun_filtered: {
    title: "Experiment: pump.fun, filtered graduations",
    what: "On paper only: graduations with $20,000 of liquidity, 300 holders or more, the top 10 under 30 % and no mint or freeze authority; held up to 72 hours with a 40 % trailing stop.",
    backtest: [],
    checks: "No backtest exists. Filters remove the obvious traps, not the risk.",
    study: "experiments",
    autopilotOnly: false,
    experiment: true,
  },
  pumpfun_filtered_quick: {
    title: "Experiment: pump.fun, filtered and quick",
    what: "On paper only: the filtered graduations, sold at +100 %, after 6 hours or on a 25 % trailing stop.",
    backtest: [],
    checks: "No backtest exists. Measures whether quick exits keep anything at all.",
    study: "experiments",
    autopilotOnly: false,
    experiment: true,
  },
};

export interface BookView {
  name: string;
  title: string;
  info: BookInfo | null;
  forward: ForwardRow | null;
  paper: PaperBook | null;
  /** Autopilots that run this book, by their label. */
  autopilots: string[];
}

/**
 * Every strategy book worth showing: the forward report's books first (in its
 * order), then paper books it does not cover, then the rest of the catalogue.
 */
export function buildBooks(forward: ForwardReport | null, paper: PaperBook[], catalogue = BOOKS): BookView[] {
  const order: string[] = [];
  const add = (n: string) => {
    if (n && !order.includes(n)) order.push(n);
  };
  forward?.books.forEach((b) => add(b.name));
  paper.forEach((b) => add(b.name));
  Object.keys(catalogue).forEach(add);
  return order.map((name) => {
    const info = catalogue[name] ?? null;
    const fwd = forward?.books.find((b) => b.name === name) ?? null;
    return {
      name,
      title: info?.title ?? fwd?.label ?? humanName(name),
      info,
      forward: fwd,
      paper: paper.find((b) => b.name === name) ?? null,
      autopilots: (forward?.autopilots ?? []).filter((a) => a.labBook === name).map((a) => a.label || a.name),
    };
  });
}

/** Whether an autopilot uses the book, in one sentence. */
export function autopilotLine(b: BookView): string {
  if (b.autopilots.length === 1) return `Used by the autopilot "${b.autopilots[0]}".`;
  if (b.autopilots.length > 1) return `Used by ${b.autopilots.length} autopilots: ${b.autopilots.join(", ")}.`;
  if (b.info?.autopilotOnly) return "An autopilot can run it; none does right now.";
  return "No autopilot uses it; it runs in the lab only.";
}

/** Gate 7 (30 days and 30 trades on paper before real money), in one sentence. */
export function gateLine(b: BookView): { text: string; pct: number; ready: boolean } {
  const g = b.forward?.gate7;
  if (g && (g.daysNeeded > 0 || g.tradesNeeded > 0)) {
    const pct = gatePct(g);
    if (g.ready) return { text: "Passed the paper test: enough days and trades to judge it.", pct: 100, ready: true };
    return {
      text: `Paper test: ${Math.min(g.days, g.daysNeeded)} of ${g.daysNeeded} days, ${Math.min(g.trades, g.tradesNeeded)} of ${g.tradesNeeded} ${g.tradesLabel || "trades"}.`,
      pct,
      ready: false,
    };
  }
  if (b.paper) {
    const days = Math.min(b.paper.days, 30);
    return { text: `Paper test: ${days} of 30 days.`, pct: Math.round((days / 30) * 100), ready: days >= 30 };
  }
  return { text: "No paper test running.", pct: 0, ready: false };
}
