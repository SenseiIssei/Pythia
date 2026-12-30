// What a person holds over all places, and what it brought. Two sources that
// are never mixed: the balances the connected accounts report now, and the
// history in the exchanges' files. No React and no network here.

import { _t } from "../i18n/t";
import type { WalletAccount } from "../types";
import type { TaxRow } from "./taxFiles";
import { isFiat, krakenCoin } from "./taxFiles";

export const DAY = 86_400_000;
const DOLLARS = new Set(["USD", "USDT", "USDC", "DAI", "BUSD", "FDUSD", "TUSD", "USDP", "PYUSD"]);
/** Counted as one dollar. */
export const isDollar = (coin: string): boolean => DOLLARS.has(coin);

// ── right now ──

export interface Holding {
  /** "BTC", "AAPL", or "Cash" for dollars, dollar coins and other currencies. */
  name: string;
  kind: "coin" | "share" | "cash";
  qty: number;
  /** null: nobody quotes a price for it. */
  usd: number | null;
  /** Part of everything that has a price, 0 to 1. */
  share: number;
  places: { place: string; usd: number | null }[];
}

export interface Now {
  usd: number;
  holdings: Holding[];
  /** Held, but without a price; not in the sum. */
  unpriced: string[];
  /** Accounts that did not answer; the sum is too low by them. */
  silent: WalletAccount[];
  /** Accounts with practice money; not in the sum. */
  practice: WalletAccount[];
  real: number;
}

/** The coin behind an account's own name for it: "LDBTC" (Binance Earn), "SOL03.S" (Kraken staking), "BTC/USD" (a broker's coin). */
export function coinOf(asset: string, account: Pick<WalletAccount, "provider" | "kind">): string {
  const a = asset.toUpperCase();
  if (account.kind === "broker") return a.split("/")[0];
  if (/kraken/i.test(account.provider)) return krakenCoin(a);
  if (/binance/i.test(account.provider)) return a.replace(/^LD(?=[A-Z0-9]{3,}$)/, "");
  return a;
}

/** Everything held now by name, largest first. `price` gives dollars for one coin. */
export function holdNow(accounts: readonly WalletAccount[], price: (coin: string) => number | null): Now {
  const by = new Map<string, Holding>();
  const real = accounts.filter((a) => !a.practice);
  for (const a of real) {
    if (a.error) continue;
    for (const b of a.balances) {
      if (!b.total) continue;
      const coin = coinOf(b.asset, a);
      const cash = isDollar(coin) || isFiat(coin);
      const kind = cash ? "cash" : a.kind === "broker" && !b.asset.includes("/") ? "share" : "coin";
      const name = cash ? _t("Cash") : coin;
      // A dollar is a dollar; other currencies need a rate, whatever the exchange says.
      const p = isDollar(coin) ? 1 : price(coin);
      const usd = isDollar(coin) ? b.total : kind === "share" ? (b.usdValue ?? null) : p != null ? b.total * p : cash ? null : (b.usdValue ?? null);
      const key = `${kind}|${usd == null && cash ? coin : name}`;
      const h = by.get(key) ?? { name: usd == null && cash ? coin : name, kind, qty: 0, usd: null, share: 0, places: [] };
      h.qty += b.total;
      if (usd != null) h.usd = (h.usd ?? 0) + usd;
      const at = h.places.find((x) => x.place === a.label);
      if (!at) h.places.push({ place: a.label, usd });
      else if (usd != null) at.usd = (at.usd ?? 0) + usd;
      by.set(key, h);
    }
  }
  const all = [...by.values()];
  // Borrowed cash and short positions count against the sum, not as a part of it.
  const gross = all.reduce((s, h) => s + Math.max(0, h.usd ?? 0), 0);
  for (const h of all) h.share = gross > 0 ? Math.max(0, h.usd ?? 0) / gross : 0;
  all.sort((a, b) => (b.usd ?? -Infinity) - (a.usd ?? -Infinity) || a.name.localeCompare(b.name));
  return {
    usd: all.reduce((s, h) => s + (h.usd ?? 0), 0),
    holdings: all,
    unpriced: all.filter((h) => h.usd == null).map((h) => h.name),
    silent: real.filter((a) => a.error),
    practice: accounts.filter((a) => a.practice),
    real: real.length,
  };
}

// ── one value a day, kept on this device ──

export interface DayValue {
  /** Days since 1970, in the person's own calendar. */
  day: number;
  usd: number;
}
const MAX_DAYS = 1500;
const KEY = "pythia.portfolio.days";

export const localDay = (t: number): number => Math.floor((t - new Date(t).getTimezoneOffset() * 60_000) / DAY);

export function loadDays(): DayValue[] {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    if (!Array.isArray(raw)) return [];
    return raw.flatMap((x) => (Array.isArray(x) && Number.isInteger(x[0]) && Number.isFinite(x[1]) ? [{ day: x[0] as number, usd: x[1] as number }] : [])).slice(-MAX_DAYS);
  } catch {
    return [];
  }
}

/** A place for every day from the first to the last. A day without a look keeps the value before it and is marked. */
export function everyDay(days: readonly DayValue[]): { usd: number[]; looked: boolean[] } {
  const usd: number[] = [];
  const looked: boolean[] = [];
  for (const d of days) {
    while (usd.length < d.day - days[0].day) {
      usd.push(usd[usd.length - 1]);
      looked.push(false);
    }
    usd.push(d.usd);
    looked.push(true);
  }
  return { usd, looked };
}

/** Notes today's value; the last look of a day counts. A sum with holes would look like a loss, so it is not noted. */
export function noteDay(now: Now, t: number): DayValue[] {
  const had = loadDays();
  if (now.real === 0 || now.silent.length || now.unpriced.length) return had;
  const day = localDay(t);
  const next = [...had.filter((d) => d.day !== day), { day, usd: Math.round(now.usd * 100) / 100 }].sort((a, b) => a.day - b.day).slice(-MAX_DAYS);
  restoreDays(next);
  return next;
}

export function restoreDays(days: readonly DayValue[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(days.map((d) => [d.day, d.usd])));
  } catch {
    // Not remembered; it still shows until the page closes.
  }
}

export function clearDays(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // Nothing was kept.
  }
}

// ── what it brought, from the files ──

/** Closing prices in dollars, one per day from `first`; NaN where there is none. */
export interface DailyPrices {
  first: number;
  days: number;
  of: ReadonlyMap<string, Float64Array>;
}

export interface Brought {
  /** First day, days since 1970 (UTC). */
  first: number;
  /** Worth of everything held at the end of each day, and the money put in minus taken out up to then. */
  value: Float64Array;
  put: Float64Array;
  /** All in the chosen currency, each amount at the rate of its own day. */
  paidIn: number;
  takenOut: number;
  now: number;
  /** now + taken out - paid in: after all costs in the files. */
  result: number;
  /** Fees, and what networks kept of transfers. Already inside the result. */
  costs: number;
  /** Rewards, interest and the like. Inside the result. */
  earned: number;
  /** The same money put into Bitcoin on the same days, without costs; null when more was taken out than that would have held. */
  bitcoin: number | null;
  /** Held at the end, largest first. */
  held: { coin: string; qty: number; value: number }[];
  /** Coins sold or sent that no file shows coming in; counted as paid in that day. */
  missing: string[];
  /** Valued by the prices of the person's own trades all the time, because no market price was found. */
  ownPrice: string[];
  /** Came in, left or stayed without any price; counted as nothing. */
  noPrice: string[];
  /** Still held, but the market's last price is more than a week old. */
  oldPrice: string[];
  /** The market's price is far from what the person paid that day: perhaps another coin of the same name. */
  doubt: string[];
  unclear: number;
}

const dayOf = (t: number) => Math.floor(t / DAY);
export const firstDay = (rows: readonly TaxRow[]): number => dayOf(rows[0].t);
/** Every coin the rows touch that needs a price. */
export function coinsIn(rows: readonly TaxRow[]): string[] {
  const s = new Set<string>();
  for (const r of rows) if (r.kind !== "unclear") for (const c of [r.gotCoin, r.gaveCoin, r.feeCoin]) if (c && !isDollar(c)) s.add(c);
  return [...s];
}

/**
 * Walks through the rows day by day. `rows` are in time order, `pairs` holds
 * both ends of transfers between the person's own places with what arrived.
 */
export function whatItBrought(rows: readonly TaxRow[], pairs: ReadonlyMap<TaxRow, number>, prices: DailyPrices, unit: "USD" | "EUR"): Brought {
  const { first, days } = prices;
  const value = new Float64Array(days);
  const put = new Float64Array(days);
  const held = new Map<string, number>();
  const peak = new Map<string, number>();
  const own = new Map<string, number>();
  const last = new Map<string, number>();
  const lastDay = new Map<string, number>();
  const doubt = new Set<string>();
  const missing = new Set<string>();
  const ownPrice = new Set<string>();
  const noPrice = new Set<string>();
  const btc = prices.of.get("BTC");
  const eur = prices.of.get("EUR");
  let paidIn = 0;
  let takenOut = 0;
  let costs = 0;
  let earned = 0;
  let unclear = 0;
  let units = 0;
  let lowest = 0;
  let d = 0;
  let rate = 1;

  /** Dollars for one coin today: the day's close, the last known one, or the price of the person's own last trade. */
  const usd = (coin: string): number | null => {
    if (isDollar(coin)) return 1;
    const close = prices.of.get(coin)?.[d];
    if (close != null && close > 0) return close;
    const before = last.get(coin);
    if (before != null) return before;
    const mine = own.get(coin);
    if (mine != null) ownPrice.add(coin);
    return mine ?? null;
  };
  const worth = (coin: string, qty: number): number => {
    if (!qty || !coin) return 0;
    const p = usd(coin);
    if (p == null) noPrice.add(coin);
    return p == null ? 0 : (qty * p) / rate;
  };
  const flow = (x: number) => {
    if (x > 0) paidIn += x;
    else takenOut -= x;
    const b = btc?.[d];
    if (b && b > 0) units += (x * rate) / b;
    else if (x) units = NaN;
    lowest = Math.min(lowest, units);
  };
  const add = (coin: string, x: number) => {
    if (!coin || !x) return;
    const now = (held.get(coin) ?? 0) + x;
    if (x > 0) peak.set(coin, Math.max(peak.get(coin) ?? 0, now));
    // Crumbs come from rounding in the files.
    if (now < 0 && -now > Math.max(1e-8, (peak.get(coin) ?? 0) * 1e-6)) {
      // Money straight from a card or bank has no deposit in many files. A coin has to come from somewhere.
      if (!isFiat(coin)) missing.add(coin);
      flow(worth(coin, -now));
    }
    held.set(coin, Math.max(0, now));
  };
  /** The two sides of a trade are worth the same: that gives a price where no market does. */
  const learn = (r: TaxRow) => {
    if (r.kind !== "trade" || !(r.got > 0) || !(r.gave > 0)) return;
    const known = (c: string) => (isDollar(c) ? 1 : prices.of.get(c)?.[d] || last.get(c) || null);
    const g = known(r.gaveCoin);
    const h = known(r.gotCoin);
    if (g && !h) own.set(r.gotCoin, (r.gave * g) / r.got);
    else if (h && !g) own.set(r.gaveCoin, (r.got * h) / r.gave);
    else if (g && h) {
      const ratio = (r.got * h) / (r.gave * g);
      if (ratio > 3 || ratio < 1 / 3) for (const c of [r.gotCoin, r.gaveCoin]) if (!isDollar(c) && !isFiat(c) && c !== "BTC") doubt.add(c);
    }
  };

  let i = 0;
  for (d = 0; d < days; d++) {
    for (const [coin, list] of prices.of) {
      if (!(list[d] > 0)) continue;
      last.set(coin, list[d]);
      lastDay.set(coin, d);
    }
    if (unit === "EUR") rate = eur?.[d] || last.get("EUR") || NaN;
    while (i < rows.length && dayOf(rows[i].t) <= first + d) {
      let j = i;
      while (j < rows.length && rows[j].t === rows[i].t) j++;
      // Within one second the file's order says nothing: first what came in.
      for (let k = i; k < j; k++) {
        const r = rows[k];
        if (r.kind === "unclear") {
          unclear++;
          continue;
        }
        learn(r);
        if (r.kind === "in" && !pairs.has(r)) flow(worth(r.gotCoin, r.got));
        if (r.kind === "income") earned += worth(r.gotCoin, r.got);
        if (!pairs.has(r)) add(r.gotCoin, r.got);
      }
      for (let k = i; k < j; k++) {
        const r = rows[k];
        if (r.kind === "unclear") continue;
        if (r.fee > 0 && r.kind !== "fee") costs += worth(r.feeCoin, r.fee);
        if (r.kind === "fee") costs += worth(r.gaveCoin, r.gave);
        const arrived = r.kind === "out" ? pairs.get(r) : undefined;
        if (arrived != null) {
          const kept = Math.max(0, r.gave - arrived);
          // The fee named beside the transfer is a part of what did not arrive.
          costs += worth(r.gaveCoin, Math.max(0, kept - (r.feeCoin === r.gaveCoin ? r.fee : 0)));
          add(r.gaveCoin, -kept);
          continue;
        }
        add(r.gaveCoin, -r.gave);
        if (r.kind === "out" || r.kind === "spend") flow(-worth(r.gaveCoin, r.gave));
      }
      i = j;
    }
    let sum = 0;
    for (const [coin, qty] of held) if (qty > 0) sum += worth(coin, qty);
    value[d] = sum;
    put[d] = paidIn - takenOut;
  }
  d = days - 1;
  const now = value[d] ?? 0;
  const end = [...held].map(([coin, qty]) => ({ coin, qty, value: worth(coin, qty) })).filter((h) => h.qty > (peak.get(h.coin) ?? 0) * 1e-6);
  const b = btc?.[d] || last.get("BTC");
  return {
    first,
    value,
    put,
    paidIn,
    takenOut,
    now,
    result: now + takenOut - paidIn,
    costs,
    earned,
    bitcoin: b && Number.isFinite(units) && lowest > -1e-9 ? (units * b) / rate + takenOut - paidIn : null,
    held: end.sort((x, y) => y.value - x.value),
    missing: [...missing],
    ownPrice: [...ownPrice].filter((c) => !last.has(c)),
    noPrice: [...noPrice],
    oldPrice: end.filter((h) => d - (lastDay.get(h.coin) ?? d) > 7).map((h) => h.coin),
    doubt: [...doubt],
    unclear,
  };
}
