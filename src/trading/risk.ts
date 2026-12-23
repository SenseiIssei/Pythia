// How big may a position be? The answer starts from what the account may lose
// if the stop is hit, with every cost inside, not from what it might win.
//
// Costs are fee plus half the spread plus slippage, in basis points of the
// traded amount (1 bp = 0.01 %). They are three figures, because a waiting
// order is cheap to get in and at the target, but a stop always sells at once.

export type Side = "long" | "short";

export interface PlanInput {
  side: Side;
  /** Account size in the quote currency. */
  account: number;
  /** Share of the account the trade may lose, in percent (1 = 1 %). */
  riskPct: number;
  entry: number;
  stop: number;
  /** Optional: without it there is no reward side. */
  target: number | null;
  /** Costs of getting in, of the stop and of the target, bps of that side's amount. */
  entryBps: number;
  stopBps: number;
  targetBps: number;
  /** The most the position may be worth as a multiple of the account; 1 means no borrowing. */
  leverage: number;
}

export interface Plan {
  ok: true;
  /** Units (coins or shares) to trade. */
  qty: number;
  /** What the position is worth at entry. */
  notional: number;
  /** What a hit stop costs in total, fees and slippage included. */
  loss: number;
  /** That loss as a share of the account, in percent. */
  lossPct: number;
  /** Costs of a round trip that ends at the stop. */
  costAtStop: number;
  /** The price where getting out at once brings the money back after costs. */
  breakEven: number;
  /** How far that is from the entry, in percent. */
  breakEvenPct: number;
  /** True when the account size, not the risk, set the position. */
  capped: boolean;
  /** Profit at the target before and after costs; null without a target. */
  gross: number | null;
  net: number | null;
  costAtTarget: number | null;
  /** Net profit per unit of net loss ("1.8 to 1"). */
  ratio: number | null;
  /** How often the trade must win to end at zero, 0 to 1; null when it cannot win. */
  winRate: number | null;
  /** Share of the gross profit that costs take, 0 to 1 and above. */
  costShare: number | null;
}

export type PlanResult = Plan | { ok: false; why: string };

const pos = (x: number) => Number.isFinite(x) && x > 0;

export function plan(p: PlanInput): PlanResult {
  if (!pos(p.account)) return { ok: false, why: "Enter the size of your account." };
  if (!pos(p.riskPct) || p.riskPct > 100) return { ok: false, why: "Enter how much of the account the trade may lose, between 0 and 100 %." };
  if (!pos(p.entry)) return { ok: false, why: "Enter the price you want to get in at." };
  if (!pos(p.stop)) return { ok: false, why: "Enter the price where you get out if it goes wrong." };
  if (!pos(p.leverage)) return { ok: false, why: "The size limit must be above 0." };
  if (![p.entryBps, p.stopBps, p.targetBps].every((b) => b >= 0 && b < 5000)) return { ok: false, why: "Costs must be between 0 and 50 % per side." };
  const dir = p.side === "long" ? 1 : -1;
  if ((p.entry - p.stop) * dir <= 0) {
    return { ok: false, why: p.side === "long" ? "For a buy the stop belongs below the entry." : "For a short the stop belongs above the entry." };
  }
  if (p.target != null && (!pos(p.target) || (p.target - p.entry) * dir <= 0)) {
    return { ok: false, why: p.side === "long" ? "For a buy the target belongs above the entry." : "For a short the target belongs below the entry." };
  }

  const cIn = p.entryBps / 10_000;
  const cStop = p.stopBps / 10_000;
  const costUnit = (exit: number, c: number) => p.entry * cIn + exit * c;
  const stopUnit = costUnit(p.stop, cStop);
  const lossUnit = Math.abs(p.entry - p.stop) + stopUnit;
  const byRisk = (p.account * p.riskPct) / 100 / lossUnit;
  const byAccount = (p.account * p.leverage) / p.entry;
  const capped = byAccount < byRisk;
  const qty = capped ? byAccount : byRisk;
  const loss = qty * lossUnit;
  // Long: x - e = in * e + out * x. Short: e - x = in * e + out * x.
  const breakEven = p.side === "long" ? (p.entry * (1 + cIn)) / (1 - cStop) : (p.entry * (1 - cIn)) / (1 + cStop);

  let gross: number | null = null;
  let net: number | null = null;
  let costAtTarget: number | null = null;
  let ratio: number | null = null;
  let winRate: number | null = null;
  let costShare: number | null = null;
  if (p.target != null) {
    gross = qty * Math.abs(p.target - p.entry);
    costAtTarget = qty * costUnit(p.target, p.targetBps / 10_000);
    net = gross - costAtTarget;
    ratio = net / loss;
    winRate = net > 0 ? loss / (loss + net) : null;
    costShare = costAtTarget / gross;
  }
  return {
    ok: true,
    qty,
    notional: qty * p.entry,
    loss,
    lossPct: (loss / p.account) * 100,
    costAtStop: qty * stopUnit,
    breakEven,
    breakEvenPct: Math.abs(breakEven / p.entry - 1) * 100,
    capped,
    gross,
    net,
    costAtTarget,
    ratio,
    winRate,
    costShare,
  };
}

/** Units rounded down to something an exchange takes: 4 significant digits, never up. */
export function roundQty(q: number): number {
  if (!pos(q)) return 0;
  const step = 10 ** (Math.floor(Math.log10(q)) - 3);
  // The tiny nudge keeps 0.3 / 0.1 = 2.9999999999999996 from losing a step.
  return Number((Math.floor(q / step + 1e-9) * step).toPrecision(4));
}

/** The same distance on the other side of the entry; null where that is no price. */
export function otherSide(entry: number, price: number): number | null {
  const x = 2 * entry - price;
  return pos(x) ? x : null;
}
