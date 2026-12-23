// Prices for the portfolio: coins from Binance's public market data, currencies
// from the European Central Bank's reference rates (free to use when the bank is
// named as the source). Only names of coins and dates go out, never amounts.

import { BINANCE, PAGE_BARS, fetchBars, getJson } from "./feeds";
import { DAY, isDollar, type DailyPrices } from "./portfolio";
import { isFiat } from "./taxFiles";

/** More coins than this are valued by the person's own trades. */
export const MAX_COINS = 150;
const AT_ONCE = 4;
const ECB = "https://data-api.ecb.europa.eu/service/data/EXR/";

/** Coins Binance has or had against the dollar. Asked first: its answer about an unknown market cannot be told apart from no connection in a browser. */
let known: Promise<Set<string>> | null = null;
function knownCoins(): Promise<Set<string>> {
  known ??= getJson(`${BINANCE}/ticker/price`, {}).then(
    (all) => new Set((all as { symbol: string }[]).flatMap((m) => (m.symbol.endsWith("USDT") ? [m.symbol.slice(0, -4)] : []))),
    (e) => {
      known = null;
      throw e;
    },
  );
  return known;
}

/** The bank's table of rates per euro, as dollars for one unit: coin, then day since 1970. */
export function parseRates(csv: string): Map<string, Map<number, number>> {
  const perEuro = new Map<string, Map<number, number>>();
  for (const line of csv.split(/\r?\n/)) {
    const c = line.split(",");
    const day = Date.parse(`${c[6]}T00:00:00Z`) / DAY;
    const x = Number(c[7]);
    if (c.length < 8 || !Number.isInteger(day) || !(x > 0)) continue;
    let m = perEuro.get(c[2]);
    if (!m) perEuro.set(c[2], (m = new Map()));
    m.set(day, x);
  }
  const usd = perEuro.get("USD") ?? new Map<number, number>();
  const out = new Map<string, Map<number, number>>([["EUR", usd]]);
  for (const [coin, days] of perEuro) {
    if (coin === "USD") continue;
    const m = new Map<number, number>();
    for (const [day, x] of days) {
      const u = usd.get(day);
      if (u) m.set(day, u / x);
    }
    out.set(coin, m);
  }
  return out;
}

async function rates(coins: readonly string[], from: string, signal?: AbortSignal): Promise<Map<string, Map<number, number>>> {
  const list = ["USD", ...coins.filter((c) => c !== "USD" && c !== "EUR")];
  const r = await fetch(`${ECB}D.${list.join("+")}.EUR.SP00.A?${from}&format=csvdata&detail=dataonly`, { signal });
  if (!r.ok) throw new Error(`The European Central Bank answered with ${r.status}.`);
  return parseRates(await r.text());
}

/** Dollars for one unit now, for as many as are listed. What cannot be reached is left out and shows as "no price". */
export async function pricesNow(coins: readonly string[], signal?: AbortSignal): Promise<Map<string, number>> {
  const out = new Map<string, number>();
  const want = new Set(coins.filter((c) => !isDollar(c)));
  const fiat = [...want].filter(isFiat);
  const rest = new Set([...want].filter((c) => !isFiat(c)));
  await Promise.all([
    (async () => {
      if (!fiat.length) return;
      try {
        for (const [coin, days] of await rates(fiat, "lastNObservations=1", signal)) for (const x of days.values()) out.set(coin, x);
      } catch {
        // Named as not priced.
      }
    })(),
    (async () => {
      if (!rest.size) return;
      try {
        const has = await knownCoins();
        const ask = [...rest].filter((c) => has.has(c)).slice(0, MAX_COINS);
        if (!ask.length) return;
        const symbols = encodeURIComponent(JSON.stringify(ask.map((c) => `${c}USDT`)));
        for (const m of (await getJson(`${BINANCE}/ticker/24hr?type=MINI&symbols=${symbols}`, { signal })) as { symbol: string; lastPrice: string; closeTime: number }[]) {
          // A market that was closed still gives its last price: too old to use.
          if (Date.now() - m.closeTime < DAY && Number(m.lastPrice) > 0) out.set(m.symbol.slice(0, -4), Number(m.lastPrice));
        }
      } catch {
        // Named as not priced.
      }
    })(),
  ]);
  return out;
}

async function each(list: readonly string[], run: (x: string) => Promise<void>): Promise<void> {
  let at = 0;
  await Promise.all(
    Array.from({ length: Math.min(AT_ONCE, list.length) }, async () => {
      while (at < list.length) await run(list[at++]);
    }),
  );
}

export async function pricesBetween(coins: readonly string[], first: number, now: number, signal: AbortSignal, done: (n: number, of: number) => void): Promise<DailyPrices> {
  const days = Math.floor(now / DAY) - first + 1;
  const of = new Map<string, Float64Array>();
  const fiat = coins.filter(isFiat);
  // Always there: the comparison with Bitcoin.
  let want = ["BTC", ...coins.filter((c) => c !== "BTC" && !isFiat(c)).slice(0, MAX_COINS)];
  // Ten days earlier: the bank is closed at weekends and on holidays, and the last rate before counts on.
  const start = new Date((first - 10) * DAY).toISOString().slice(0, 10);
  const money = async () => {
    for (const [coin, days_] of await rates(fiat, `startPeriod=${start}`, signal)) {
      const list = new Float64Array(days).fill(NaN);
      let x = NaN;
      for (let i = -10; i < days; i++) {
        x = days_.get(first + i) ?? x;
        if (i >= 0) list[i] = x;
      }
      of.set(coin, list);
    }
  };
  let n = 0;
  const market = async (coin: string) => {
    const list = new Float64Array(days).fill(NaN);
    let before: number | null = null;
    for (;;) {
      const bars = await fetchBars({ source: "binance", symbol: `${coin}USDT` }, "1d", before, signal);
      for (const b of bars) {
        const i = Math.floor(b.t / DAY) - first;
        if (i >= 0 && i < days && b.c > 0) list[i] = b.c;
      }
      if (bars.length < PAGE_BARS || bars[0].t <= first * DAY) break;
      before = bars[0].t;
    }
    if (list.some((x) => x > 0)) of.set(coin, list);
    done(++n, want.length);
  };
  await Promise.all([money(), knownCoins().then((has) => {
    want = want.filter((c) => has.has(c));
    return each(want, market);
  })]);
  return { first, days, of };
}
