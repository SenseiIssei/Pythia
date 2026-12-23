// What the position calculator remembers between visits: the account size, the
// risk per trade and the venue. On this device only; it leaves nowhere.

export interface PlanPrefs {
  account: string;
  riskPct: string;
  venue: string;
  maker: boolean;
  leverage: string;
}

const KEY = "pythia.plan";
const DEFAULTS: PlanPrefs = { account: "1000", riskPct: "1", venue: "binance", maker: false, leverage: "1" };

export function loadPlanPrefs(): PlanPrefs {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<PlanPrefs>;
    const str = (x: unknown, d: string) => (typeof x === "string" && x.length <= 20 ? x : d);
    return {
      account: str(v.account, DEFAULTS.account),
      riskPct: str(v.riskPct, DEFAULTS.riskPct),
      venue: str(v.venue, DEFAULTS.venue),
      maker: v.maker === true,
      leverage: str(v.leverage, DEFAULTS.leverage),
    };
  } catch {
    return { ...DEFAULTS };
  }
}

export function savePlanPrefs(p: PlanPrefs): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(p));
  } catch {
    // Not remembered next time; nothing else changes.
  }
}

/** Reads "1000", "1,5" and "1.234,56" or "1,234.56"; NaN for anything else. */
export function parseAmount(s: string): number {
  let x = s.trim().replace(/[\s'$€]/g, "");
  if (x === "") return NaN;
  const dot = x.lastIndexOf(".");
  const comma = x.lastIndexOf(",");
  if (dot >= 0 && comma >= 0) x = dot > comma ? x.replace(/,/g, "") : x.replace(/\./g, "").replace(",", ".");
  else if (comma >= 0) x = x.indexOf(",") === comma ? x.replace(",", ".") : x.replace(/,/g, "");
  return /^\d*\.?\d*$/.test(x) && x !== "." ? Number(x) : NaN;
}

/** How many decimals a market quotes, read off its own recent prices. */
export function quotedDigits(prices: ArrayLike<number>): number {
  let d = 0;
  for (let i = 0; i < prices.length; i++) while (d < 12 && Number(prices[i].toFixed(d)) !== prices[i]) d++;
  return d;
}

/** A price as text for an input: no thousands separators, no more decimals than the market quotes. */
export function priceText(p: number, digits = 16): string {
  if (!Number.isFinite(p)) return "";
  const x = Number(Number(p.toPrecision(7)).toFixed(digits));
  // toFixed keeps small prices out of the "1e-7" form, which nobody types.
  return x > 0 && x < 1e-6 ? x.toFixed(digits).replace(/0+$/, "") : String(x);
}
