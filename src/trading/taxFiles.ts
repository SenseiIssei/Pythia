// Files of coin exchanges, read into one list for the tax: what came in, what
// went out, what it cost. Nothing is worked out here that a tax tool or adviser
// decides (gains, rates in euro, what counts as income). docs/DAYTRADING.md
// names the pages the formats come from.
//
// Amounts are what really moved in the account. A fee in one of the two coins
// of a trade is already inside them (paid 505 for something that cost 500 plus
// 5), which is also what CoinTracking expects; `fee` then only names it. A fee
// in a third coin is a row of its own.

import { commaDecimals, dayOrder, guessMapping, kindOf, norm, readNumber, readSide, readTable, readTime, records, slashDates, type Mapping } from "./journalImport";

/** trade: one coin for another. in/out: moved between places. income: came in without a payment. spend: left for good. unclear: the file does not say enough. */
export type RowKind = "trade" | "in" | "out" | "income" | "spend" | "fee" | "unclear";

export interface TaxRow {
  /** ms since 1970. */
  t: number;
  kind: RowKind;
  /** The word CoinTracking knows for it; for unclear rows the exchange's own word. */
  type: string;
  got: number;
  gotCoin: string;
  gave: number;
  gaveCoin: string;
  fee: number;
  feeCoin: string;
  place: string;
  id: string;
}

/** Whose clock the times in a file are on, when the file itself does not say. */
export type Clock = "utc" | "local" | "berlin";

/** Running balances written in the file: a jump between two rows proves that rows are missing. */
export interface Chain {
  coin: string;
  /** Time of the first row. */
  from: number;
  /** Balances after each row, in hundred-millionths, as whole numbers. */
  after: Float64Array;
  /** Rows whose balance before them is in no other row of this file. */
  loose: { t: number; before: number }[];
}

export interface TaxFile {
  name: string;
  format: string;
  clock: Clock;
  rows: TaxRow[];
  /** Rows that are no date, no number or cut off. */
  unreadable: number;
  /** Moved inside the same account, by the exchange's word. */
  inside: Record<string, number>;
  chains: Record<string, Chain>;
}

export const MAX_ROWS = 200_000;

// What CoinTracking accepts in its first column (their help page 29000051869, read on 2026-12-23).
const TRADES = ["Trade", "Margin Trade", "Derivatives / Futures Trade", "Swap (non taxable)"];
const INCOMING = ["Deposit", "Income", "Income (non taxable)", "Mining", "Mining (commercial)", "Gift / Tip", "Airdrop", "Airdrop (non taxable)", "Staking", "Masternode", "Minting", "Dividends Income", "Lending Income", "Interest Income", "Reward / Bonus", "Margin Profit", "Derivatives / Futures Profit", "LP Rewards", "Other Income", "Other Income (non taxable)", "Receive Loan", "Receive Collateral", "Remove Liquidity", "Receive LP Token"];
const FEES = ["Other Fee", "Margin Fee", "Borrowing Fee", "Settlement Fee"];
const OUTGOING = [...FEES, "Withdrawal", "Spend", "Donation", "Gift", "Stolen", "Lost", "Margin Loss", "Derivatives / Futures Loss", "Other Expense", "Expense (non taxable)", "Provide Liquidity", "Return LP Token", "Send Collateral", "Repay Loan", "Liquidation"];

function kindOfType(type: string): RowKind {
  if (TRADES.includes(type)) return "trade";
  if (type === "Deposit") return "in";
  if (type === "Withdrawal") return "out";
  if (FEES.includes(type)) return "fee";
  return INCOMING.includes(type) ? "income" : OUTGOING.includes(type) ? "spend" : "unclear";
}

const FIAT = new Set("EUR USD GBP CHF JPY AUD CAD NZD TRY PLN SEK NOK DKK CZK HUF RON BGN BRL ARS MXN ZAR UAH RUB INR IDR KRW SGD HKD AED".split(" "));
export const isFiat = (coin: string) => FIAT.has(coin);

const blank = (t: number, place: string, type: string, id = ""): TaxRow => ({ t, kind: kindOfType(type), type, got: 0, gotCoin: "", gave: 0, gaveCoin: "", fee: 0, feeCoin: "", place, id });
const gain = (t: number, place: string, type: string, x: number, coin: string, id = ""): TaxRow => ({ ...blank(t, place, type, id), got: x, gotCoin: coin });
const loss = (t: number, place: string, type: string, x: number, coin: string, id = ""): TaxRow => ({ ...blank(t, place, type, id), gave: x, gaveCoin: coin });
/** A row nobody can sort without asking the person; its coins still count when the check adds up. */
const unclear = (t: number, place: string, word: string, change: number, coin: string, id = ""): TaxRow => ({ ...(change < 0 ? loss(t, place, word, -change, coin, id) : gain(t, place, word, change, coin, id)), kind: "unclear" });

/** Puts a fee where it belongs: inside the amounts, or in a row of its own when it is a third coin. */
function withFee(out: TaxRow[], r: TaxRow, fee: number, coin: string) {
  if (fee > 0 && coin && coin !== r.gotCoin && coin !== r.gaveCoin) out.push(loss(r.t, r.place, "Other Fee", fee, coin, r.id));
  else if (fee > 0) {
    if (coin === r.gaveCoin) r.gave += fee;
    else r.got -= fee;
    r.fee += fee;
    r.feeCoin = coin;
  }
}

/** Rows straight from the text, one at a time: the whole table is never in memory. Can be walked again. */
type Rows = Iterable<string[]>;

interface Reader {
  file: TaxFile;
  /** The cell in the column with this name, "" when the file has no such column. */
  cell: (row: string[], name: string) => string;
  /** The number in it; an empty cell or a dash is 0. */
  num: (row: string[], name: string) => number;
  time: (row: string[], name: string) => number;
  bad: () => void;
}

const add = (o: Record<string, number>, k: string) => (o[k] = (o[k] ?? 0) + 1);

// ── Binance: the statement ("Transaction History") ──

const BN = "Binance";
/** Purchase, sale and fee of one order are single rows with the same second. */
const BN_TRADE = new Set(["buy", "sell", "fee", "transaction related", "transaction buy", "transaction spend", "transaction sold", "transaction revenue", "transaction fee"]);
/** Exchanges of their own: the rows of one second and one word belong together. */
const BN_SWAP = new Set(["binance convert", "large otc trading", "buy crypto with card", "buy crypto with fiat", "small assets exchange bnb", "bnb fee deduction", "stablecoins auto-conversion", "eth 2.0 staking", "the easiest way to trade", "token swap - redenomination/rebranding", "asset conversion transfer"]);
const BN_INCOME: [RegExp, string][] = [
  [/^(commission|referr)/, "Reward / Bonus"],
  [/(airdrop|voucher|campaign|megadrop|launchpool earnings)/, "Airdrop"],
  [/^(savings|simple earn flexible|launchpool) (interest|distribution)$|real-time apr/, "Interest Income"],
  [/(staking|locked|auction|vault|flexible)( -)? rewards|rewards income|pos savings interest/, "Staking"],
];
const BN_INSIDE = /^(transfer[_ ]|savings (purchase|principal)|pos savings (purchase|redemption)|staking (purchase|redemption)|simple earn (flexible|locked) (subscription|redemption)|simple earn flexible - internal|launchpool subscription|asset - transfer)|transfer between/;

interface Moment {
  t: number;
  plus: Map<string, number>;
  minus: Map<string, number>;
  fees: Map<string, number>;
}
const bump = (m: Map<string, number>, k: string, x: number) => m.set(k, (m.get(k) ?? 0) + x);
const clear = (m: Moment) => m.plus.size === 1 && m.minus.size === 1 && !m.plus.has([...m.minus.keys()][0]);

function binanceStatement(rows: Rows, r: Reader) {
  const groups = new Map<string, Moment[]>();
  const { rows: out, inside } = r.file;
  for (const row of rows) {
    const t = r.time(row, r.cell(row, "utc_time") ? "utc_time" : "time");
    const x = r.num(row, "change");
    const coin = r.cell(row, "coin").toUpperCase();
    const word = r.cell(row, "operation");
    const op = norm(word);
    if (!(t > 0) || !Number.isFinite(x) || !coin || !op) {
      r.bad();
      continue;
    }
    const account = r.cell(row, "account");
    if (/future|margin/i.test(account) && !BN_INSIDE.test(op)) out.push(unclear(t, BN, `${account}: ${word}`, x, coin));
    else if (BN_TRADE.has(op) || BN_SWAP.has(op)) {
      const name = BN_TRADE.has(op) ? "" : op;
      let list = groups.get(name);
      if (!list) groups.set(name, (list = []));
      let g = list[list.length - 1];
      // Files run in either direction; a second is never split by another one.
      if (g?.t !== t) list.push((g = { t, plus: new Map(), minus: new Map(), fees: new Map() }));
      if (op === "fee" || op === "transaction fee") bump(g.fees, coin, -x);
      else if (x > 0) bump(g.plus, coin, x);
      else if (x < 0) bump(g.minus, coin, -x);
    } else if (BN_INSIDE.test(op)) add(inside, word);
    else if (/^(deposit|fiat deposit|fiat ocbs)/.test(op)) out.push(gain(t, BN, "Deposit", x, coin));
    else if (/^(withdraw|fiat withdraw)/.test(op)) out.push(loss(t, BN, "Withdrawal", -x, coin));
    else {
      const type = x > 0 && BN_INCOME.find(([re]) => re.test(op))?.[1];
      out.push(type ? gain(t, BN, type, x, coin) : unclear(t, BN, word, x, coin));
    }
  }
  for (const [name, found] of groups) {
    const list = joinSeconds(found);
    for (const g of list) {
      if (clear(g)) {
        const [[gotCoin, got]] = g.plus;
        const [[gaveCoin, gave]] = g.minus;
        const trade: TaxRow = { ...blank(g.t, BN, "Trade"), got, gotCoin, gave, gaveCoin };
        out.push(trade);
        for (const [coin, fee] of g.fees) withFee(out, trade, fee, coin);
      } else {
        const word = name ? name : g.plus.size + g.minus.size > 2 ? "Several trades in the same second" : "Half of a trade";
        for (const [coin, x] of g.plus) out.push(unclear(g.t, BN, word, x, coin));
        for (const [coin, x] of g.minus) out.push(unclear(g.t, BN, word, -x, coin));
        for (const [coin, x] of g.fees) out.push(loss(g.t, BN, "Other Fee", x, coin));
      }
    }
  }
}

/** The two halves of an order sometimes stand one second apart. */
function joinSeconds(found: Moment[]): Moment[] {
  const byTime = new Map<number, Moment>();
  const list: Moment[] = [];
  const pour = (a: Moment, b: Moment) => {
    for (const k of ["plus", "minus", "fees"] as const) for (const [c, x] of b[k]) bump(a[k], c, x);
  };
  for (const g of found) {
    const same = byTime.get(g.t);
    if (same) pour(same, g);
    else {
      byTime.set(g.t, g);
      list.push(g);
    }
  }
  list.sort((a, b) => a.t - b.t);
  const out: Moment[] = [];
  for (const g of list) {
    const last = out[out.length - 1];
    if (last && g.t - last.t <= 1000 && !(clear(last) && clear(g))) {
      const both: Moment = { t: last.t, plus: new Map(last.plus), minus: new Map(last.minus), fees: new Map(last.fees) };
      pour(both, g);
      if (clear(both)) {
        out[out.length - 1] = both;
        continue;
      }
    }
    out.push(g);
  }
  return out;
}

// ── Binance: the list of trades ──

const QUOTES = ["USDT", "USDC", "FDUSD", "BUSD", "TUSD", "USDD", "EURI", "EUR", "USD", "GBP", "CHF", "TRY", "BRL", "AUD", "CAD", "JPY", "PLN", "DAI", "BTC", "XBT", "ETH", "BNB"];

/** "BTC/EUR", "SOL-USDC", "ETHBTC": what is traded and what it is paid in. */
export function splitPair(pair: string): [string, string] | null {
  const s = pair.toUpperCase().trim();
  const m = /^([A-Z0-9.]+)[/_-]([A-Z0-9.]+)$/.exec(s);
  if (m) return [m[1], m[2]];
  // Kraken's old spelling, XXBTZEUR.
  const old = /^X([A-Z]{3})Z([A-Z]{3})$/.exec(s);
  if (old) return [old[1], old[2]];
  const quote = QUOTES.find((q) => s.endsWith(q) && s.length > q.length + 1);
  return quote ? [s.slice(0, -quote.length), quote] : null;
}

function pushTrade(out: TaxRow[], t: number, place: string, id: string, buys: boolean, base: string, qty: number, quote: string, paid: number, fee: number, feeCoin: string) {
  const r: TaxRow = { ...blank(t, place, "Trade", id), got: buys ? qty : paid, gotCoin: buys ? base : quote, gave: buys ? paid : qty, gaveCoin: buys ? quote : base };
  out.push(r);
  withFee(out, r, fee, feeCoin);
}

function binanceTrades(rows: Rows, r: Reader) {
  for (const row of rows) {
    const t = r.time(row, "date");
    const sign = readSide(r.cell(row, "side") || r.cell(row, "type")).sign;
    let pair = splitPair(r.cell(row, "pair") || r.cell(row, "market"));
    // The coin stands behind the number here. Some start with a digit (1INCH), so the pair says where the number ends.
    const amount = r.cell(row, r.cell(row, "total") ? "total" : "amount");
    const unit = /[A-Z]+$/.exec(amount)?.[0];
    const market = r.cell(row, "pair");
    if (unit && market.endsWith(unit) && market.length > unit.length) pair = [market.slice(0, -unit.length), unit];
    let done = r.cell(row, r.cell(row, "executed") ? "executed" : "amount");
    if (pair && done.endsWith(pair[0])) done = done.slice(0, -pair[0].length);
    const qty = readNumber(done, false).x;
    const paid = readNumber(amount, false).x;
    const cut = r.cell(row, "fee");
    const inBase = pair != null && cut.endsWith(pair[0]);
    const fee = readNumber(inBase && pair ? cut.slice(0, -pair[0].length) : cut, false);
    if (!(t > 0) || !sign || !pair || !(qty > 0) || !(paid >= 0)) {
      r.bad();
      continue;
    }
    pushTrade(r.file.rows, t, BN, "", sign > 0, pair[0], qty, pair[1], paid, fee.x || 0, r.cell(row, "fee coin").toUpperCase() || (inBase ? pair[0] : fee.unit));
  }
}

// ── Kraken: the ledger ──

const KR = "Kraken";
const KRAKEN_OLD = new Set("XETC XETH XLTC XMLN XREP XXBT XXDG XXLM XXMR XXRP XZEC ZARS ZAUD ZCAD ZCHF ZDKK ZEUR ZGBP ZJPY ZMXN ZPLN ZSEK ZUSD".split(" "));

/** Kraken's names: XXBT is BTC, ZEUR is EUR, and DOT28.S is staked DOT. */
export function krakenCoin(name: string): string {
  let s = name.toUpperCase().replace(/(\d\d)?\.(S|M|P|F|B|HOLD|CORE|INK)$/, "");
  if (KRAKEN_OLD.has(s)) s = s.slice(1);
  return s === "XBT" ? "BTC" : s === "XDG" ? "DOGE" : s === "ETH2" ? "ETH" : s;
}

/** Whole numbers, so that sums compare exactly. */
const whole = (x: number) => Math.round(x * 1e8);

function krakenLedger(rows: Rows, r: Reader) {
  const { rows: out, inside } = r.file;
  const trades = new Map<string, { t: number; coin: string; x: number; fee: number }[]>();
  const chains = new Map<string, { coin: string; earn: boolean; at: { t: number; before: number; after: number }[] }>();
  let hasWallet = false;
  for (const row of rows) {
    const id = r.cell(row, "refid");
    // A line without its own number is an announcement; the booked one follows.
    if (r.cell(row, "txid") === "") continue;
    const t = r.time(row, "time");
    const x = r.num(row, "amount");
    const fee = Math.abs(r.num(row, "fee"));
    const raw = r.cell(row, "asset");
    if (!(t > 0) || !Number.isFinite(x) || !Number.isFinite(fee) || !raw) {
      r.bad();
      continue;
    }
    if (r.cell(row, "wallet") !== "") hasWallet = true;
    const coin = krakenCoin(raw);
    const type = norm(r.cell(row, "type"));
    const sub = norm(r.cell(row, "subtype"));
    if (r.cell(row, "balance") !== "") {
      const key = `${raw}|${r.cell(row, "wallet")}`;
      let c = chains.get(key);
      if (!c) chains.set(key, (c = { coin, earn: false, at: [] }));
      const after = r.num(row, "balance");
      c.at.push({ t, before: whole(after - x + fee), after: whole(after) });
      c.earn ||= type === "earn";
    }
    if (type === "trade" || type === "spend" || type === "receive") {
      const list = trades.get(id);
      if (list) list.push({ t, coin, x, fee });
      else trades.set(id, [{ t, coin, x, fee }]);
    } else if (type === "deposit" || type === "withdrawal") {
      const net = x - fee;
      const row1 = net >= 0 ? gain(t, KR, "Deposit", net, coin, id) : loss(t, KR, "Withdrawal", -net, coin, id);
      if (fee > 0) Object.assign(row1, { fee, feeCoin: coin });
      out.push(row1);
    } else if (x > 0 && (type === "staking" || type === "reward" || (type === "earn" && (sub === "reward" || (sub === "" && fee > 0))))) out.push(gain(t, KR, "Staking", x - fee, coin, id));
    else if (x > 0 && sub === "airdrop") out.push(gain(t, KR, "Airdrop", x - fee, coin, id));
    else if (x > 0 && type === "invite bonus") out.push(gain(t, KR, "Reward / Bonus", x - fee, coin, id));
    else if (x > 0 && type === "dividend") out.push(gain(t, KR, "Dividends Income", x - fee, coin, id));
    else if ((type === "earn" && /^$|allocat|migration/.test(sub)) || (type === "transfer" && /^(spot|staking)(to|from)/.test(sub))) add(inside, sub ? `${type}, ${sub}` : type);
    else out.push(unclear(t, KR, sub ? `${type}, ${sub}` : type, x - fee, coin, id));
  }
  for (const [id, legs] of trades) {
    const moved = legs.filter((l) => l.x !== 0);
    const plus = new Set(moved.filter((l) => l.x > 0).map((l) => l.coin));
    const minus = new Set(moved.filter((l) => l.x < 0).map((l) => l.coin));
    const [gotCoin] = plus;
    const [gaveCoin] = minus;
    if (plus.size !== 1 || minus.size !== 1 || gotCoin === gaveCoin) {
      for (const l of legs) out.push(unclear(l.t, KR, "Half of a trade", l.x - l.fee, l.coin, id));
      continue;
    }
    const trade: TaxRow = { ...blank(legs[0].t, KR, "Trade", id), gotCoin, gaveCoin };
    for (const l of moved) {
      if (l.x > 0) trade.got += l.x;
      else trade.gave -= l.x;
    }
    out.push(trade);
    for (const l of legs) withFee(out, trade, l.fee, l.coin);
  }
  for (const [key, c] of chains) {
    // Without the wallet column, coins on earn and coins at hand share one name: no proof possible.
    if (!hasWallet && c.earn) continue;
    c.at.sort((a, b) => a.t - b.t);
    const seen = new Set(c.at.map((p) => p.after));
    const known = (x: number) => x === 0 || seen.has(x) || seen.has(x - 1) || seen.has(x + 1);
    r.file.chains[key] = { coin: c.coin, from: c.at[0].t, after: Float64Array.from(c.at, (p) => p.after), loose: c.at.filter((p) => !known(p.before)).map(({ t, before }) => ({ t, before })) };
  }
}

// ── Coinbase ──

const CB = "Coinbase";
const amountOf = (s: string) => Number(s.replace(/,/g, ""));

function coinbase(rows: Rows, r: Reader) {
  const { rows: out, inside } = r.file;
  for (const row of rows) {
    const t = r.time(row, "timestamp");
    const x = r.num(row, "quantity transacted");
    const coin = r.cell(row, "asset").toUpperCase();
    const word = r.cell(row, "transaction type");
    const type = norm(word);
    const notes = r.cell(row, "notes");
    const id = r.cell(row, "id");
    if (!(t > 0) || !Number.isFinite(x) || !coin) {
      r.bad();
      continue;
    }
    const qty = Math.abs(x);
    const cur = (r.cell(row, "price currency") || r.cell(row, "spot price currency")).toUpperCase();
    const sub = Math.abs(r.num(row, "subtotal"));
    const fee = Math.abs(r.num(row, r.cell(row, "fees and/or spread") ? "fees and/or spread" : "fees")) || 0;
    if (/(^|trade )(buy|sell)$/.test(type)) {
      const buys = type.endsWith("buy");
      // "Bought 0.5 ETH for 1010 USDC on ETH-USDC at 2000 USDC/ETH": paid in another coin than the one the file counts in.
      const said = /^(?:Bought|Sold) [\d,.]+ \w+ for [£€$]?([\d,.]+) (\w+)(?:.* at ([\d,.]+))?/.exec(notes);
      if (said && said[2] !== cur) {
        const total = amountOf(said[1]);
        const plain = said[3] ? qty * amountOf(said[3]) : total;
        pushTrade(out, t, CB, id, buys, coin, qty, said[2], plain, Math.abs(plain - total), said[2]);
      } else if (cur && sub > 0) pushTrade(out, t, CB, id, buys, coin, qty, cur, sub, fee, cur);
      else out.push(unclear(t, CB, word, buys ? qty : -qty, coin, id));
    } else if (type === "convert") {
      const to = /^Converted [\d,.]+ \w+ to ([\d,.]+) (\w+)/.exec(notes);
      if (to) out.push({ ...blank(t, CB, "Trade", id), got: amountOf(to[1]), gotCoin: to[2].toUpperCase(), gave: qty, gaveCoin: coin });
      else out.push(unclear(t, CB, word, -qty, coin, id));
    } else if (type === "send" || type === "withdrawal") out.push(loss(t, CB, "Withdrawal", qty, coin, id));
    else if (type === "deposit" || (type === "receive" && !/coinbase (earn|rewards|referral)/i.test(notes))) out.push(gain(t, CB, "Deposit", qty, coin, id));
    else if (/^(coinbase earn|learning reward|receive)/.test(type)) out.push(gain(t, CB, "Reward / Bonus", qty, coin, id));
    else if (/^(rewards? income|inflation reward|staking income)$/.test(type)) out.push(gain(t, CB, "Staking", qty, coin, id));
    else if (type === "interest payout") out.push(gain(t, CB, "Interest Income", qty, coin, id));
    else if (type === "card spend") out.push(loss(t, CB, "Spend", qty, coin, id));
    else if (/^(exchange|pro|prime) (deposit|withdrawal)$|staking transfer$|^(vault withdrawal|cash to savings|savings to cash|transfer)$/.test(type)) add(inside, word);
    else out.push(unclear(t, CB, word || "No word for it", x, coin, id));
  }
}

// ── Bitpanda ──

const BP = "Bitpanda";

function bitpanda(rows: Rows, r: Reader) {
  const out = r.file.rows;
  for (const row of rows) {
    const old = r.cell(row, "created at");
    const t = r.time(row, old ? "created at" : "timestamp");
    const word = r.cell(row, old ? "type" : "transaction type");
    const type = norm(word);
    // The file is made of several tables; their headings stand in between.
    if (type === "transaction type" || type === "type" || row.length < 3) continue;
    if (old && norm(r.cell(row, "status")) !== "finished") continue;
    const fiat = r.cell(row, "fiat").toUpperCase();
    const money = r.num(row, "amount fiat");
    const qty = r.num(row, "amount asset");
    const asset = r.cell(row, "asset").toUpperCase();
    const fee = r.num(row, "fee") || 0;
    const feeCoin = (r.cell(row, "fee asset").replace("-", "") || (qty > 0 && !/^(buy|sell)$/.test(type) ? asset : fiat)).toUpperCase();
    const id = r.cell(row, old ? "id" : "transaction id");
    if (!(t > 0) || !Number.isFinite(qty) || !Number.isFinite(money) || !(qty > 0 || money > 0)) {
      r.bad();
      continue;
    }
    const [x, coin] = qty > 0 ? [qty, asset] : [money, fiat];
    if ((type === "buy" || type === "sell") && qty > 0) pushTrade(out, t, BP, id, type === "buy", asset, qty, fiat, money, fee, feeCoin);
    else if (type === "deposit") out.push({ ...gain(t, BP, "Deposit", x, coin, id), fee, feeCoin: fee ? feeCoin : "" });
    else if (type === "withdrawal") {
      const w = loss(t, BP, "Withdrawal", x, coin, id);
      out.push(w);
      withFee(out, w, fee, feeCoin);
    } else out.push(unclear(t, BP, word, /out/i.test(r.cell(row, "in/out")) ? -x : x, coin, id));
  }
}

// ── CoinTracking, which is also what Chartaurus writes ──

function coinTracking(rows: Rows, r: Reader) {
  for (const row of rows) {
    const t = r.time(row, "date");
    const type = r.cell(row, "type");
    const [got, gave, fee] = ["buy amount", "sell amount", "fee"].map((c) => Math.abs(r.num(row, c)));
    if (!(t > 0) || !type || !Number.isFinite(got + gave + fee) || got + gave === 0) {
      r.bad();
      continue;
    }
    const coin = (c: string) => r.cell(row, c).replace(/^-$/, "").toUpperCase();
    r.file.rows.push({ t, kind: kindOfType(type), type, got, gotCoin: got ? coin("buy currency") : "", gave, gaveCoin: gave ? coin("sell currency") : "", fee, feeCoin: fee ? coin("fee currency") : "", place: r.cell(row, "exchange") || "Not named", id: r.cell(row, "comment") });
  }
}

// ── Finding out whose file it is ──

interface Format {
  id: string;
  clock?: Clock;
  /** Every one of these columns has to be there. */
  need: string[];
  read: (rows: Rows, r: Reader) => void;
}

const FORMATS: Format[] = [
  { id: "Binance statement", need: ["account", "operation", "coin", "change"], read: binanceStatement },
  { id: "Binance trades", need: ["date", "pair", "side", "price", "executed", "amount", "fee"], read: binanceTrades },
  { id: "Binance trades", need: ["date", "market", "type", "price", "amount", "total", "fee", "fee coin"], read: binanceTrades },
  { id: "Kraken ledger", need: ["txid", "refid", "time", "type", "asset", "amount", "fee", "balance"], read: krakenLedger },
  { id: "Coinbase", need: ["timestamp", "transaction type", "asset", "quantity transacted", "notes"], read: coinbase },
  { id: "Bitpanda", need: ["transaction id", "timestamp", "transaction type", "in/out", "amount fiat", "amount asset"], read: bitpanda },
  { id: "Bitpanda", need: ["id", "type", "in/out", "amount fiat", "amount asset", "created at"], read: bitpanda },
  { id: "CoinTracking", clock: "local", need: ["type", "buy amount", "buy currency", "sell amount", "sell currency", "exchange", "date"], read: coinTracking },
];

/** "Date(UTC+2)" says how far the clock of a column is ahead. */
const aheadOf = (name: string) => Number(/utc\s*([+-]\d{1,2})/i.exec(name)?.[1] ?? 0);

/** Column names without what stands in brackets; CoinTracking's own export calls three columns "Cur.". */
function headNames(head: string[]): string[] {
  const names = head.map((h) => norm(h).replace(/^date\s*\(.*$/, "date").replace(/^total \(.*$/, "total").replace(/ \(optional\)$/, ""));
  if (!names.includes("cur.")) return names;
  let last = "";
  return names.map((n) => {
    if (n === "cur.") return `${last} currency`;
    last = n;
    return n === "buy" || n === "sell" ? `${n} amount` : n;
  });
}

export class FileProblem extends Error {}
const TOO_LONG = `That file has more than ${MAX_ROWS.toLocaleString("en-US")} rows. Export it year by year.`;

/** Cells cut out of a file keep the whole text of it in memory. These copies do not. */
function letGo(file: TaxFile): TaxFile {
  const words = new Map<string, string>();
  const copy = (s: string) => (s.length < 13 ? s : s.split("").join(""));
  const once = (s: string) => words.get(s) ?? (words.set(copy(s), copy(s)), words.get(s) as string);
  for (const r of file.rows) {
    r.id = copy(r.id);
    r.type = once(r.type);
    r.place = once(r.place);
  }
  file.rows.sort((a, b) => a.t - b.t);
  return file;
}

/** Reads one file. Throws a FileProblem with words for the person when it is of no use. */
export function readTaxFile(name: string, text: string): TaxFile {
  for (const delimiter of [",", ";", "\t"]) {
    let at = 0;
    for (const row of records(text.slice(0, 20_000), delimiter)) {
      if (at++ >= 30) break;
      const names = headNames(row);
      // Old Coinbase files put the currency into the column names: "EUR Subtotal".
      const cur = /^(\w{3}) spot price at/.exec(names[names.findIndex((n) => / spot price at/.test(n))] ?? "")?.[1];
      if (cur) names.forEach((n, i) => (names[i] = n.startsWith(`${cur} `) ? n.slice(4) : n));
      const format = FORMATS.find((f) => f.need.every((n) => names.includes(n)));
      if (!format) continue;
      const rows: Rows = {
        *[Symbol.iterator]() {
          let k = 0;
          for (const cells of records(text, delimiter)) {
            if (k++ < at) continue;
            if (k - at > MAX_ROWS) throw new FileProblem(TOO_LONG);
            yield cells;
          }
        },
      };
      return build(name, format, row, names, rows, delimiter, cur?.toUpperCase());
    }
  }
  return general(name, text);
}

function build(name: string, format: Format, head: string[], names: string[], rows: Rows, delimiter: string, cur?: string): TaxFile {
  const file: TaxFile = { name, format: format.id, clock: format.clock ?? "utc", rows: [], unreadable: 0, inside: {}, chains: {} };
  const col = new Map<string, number>();
  names.forEach((n, i) => col.has(n) || col.set(n, i));
  const cell = (row: string[], n: string) => (n.endsWith("price currency") && cur) || (row[col.get(n) ?? -1] ?? "");
  const amounts = ["change", "amount", "balance", "quantity transacted", "amount asset", "buy amount", "sell amount", "executed"].filter((n) => col.has(n));
  const comma = commaDecimals(
    (function* () {
      for (const row of rows) for (const n of amounts) yield cell(row, n);
    })(),
    delimiter,
  );
  format.read(rows, {
    file,
    cell,
    num: (row, n) => {
      const s = cell(row, n);
      return s === "" || s === "-" ? 0 : readNumber(s, comma).x;
    },
    time: (row, n) => {
      const i = col.get(n) ?? -1;
      // Newer Binance files write the year with two digits.
      const s = (row[i] ?? "").replace(/^(\d\d-\d\d-\d\d )/, "20$1");
      return readTime(s, "mdy", true) - aheadOf(head[i] ?? "") * 3_600_000;
    },
    bad: () => file.unreadable++,
  });
  if (file.rows.length === 0) throw new FileProblem("The columns are known, but there is no usable row in that file.");
  return letGo(file);
}

/** Any other list of buys and sells, by the names of its columns. */
function general(name: string, text: string): TaxFile {
  const table = readTable(text);
  if (!table || table.rows.length === 0) throw new FileProblem("No table found in that file. It has to be a CSV file, not Excel or PDF.");
  const head = table.head.map(norm);
  if (head.some((h) => /realized|realised|p&l|^pnl|closed pnl|leverage|funding/.test(h))) throw new FileProblem("That looks like a file of futures or perps. There no coins change hands, so this check does not fit. Such files need a tax tool that reads them.");
  const m: Mapping = guessMapping(table.head);
  const have = m.market != null && m.side != null && m.time != null && m.price != null && m.qty != null;
  if (!have || kindOf(m) !== "fills") throw new FileProblem("Chartaurus does not know this kind of file. It reads the exports listed under Which files it reads, and any list with market, buy or sell, time, price and quantity.");
  if (table.rows.length > MAX_ROWS) throw new FileProblem(TOO_LONG);
  const kraken = head.includes("ordertxid");
  const place = kraken ? KR : name.replace(/\.[^.]*$/, "").slice(0, 40);
  const file: TaxFile = { name, format: kraken ? "Kraken trades" : "List of trades", clock: "utc", rows: [], unreadable: 0, inside: {}, chains: {} };
  const at = (row: string[], f: keyof Mapping) => row[m[f] ?? -1] ?? "";
  const comma = commaDecimals(
    (function* () {
      for (const row of table.rows) yield* [at(row, "price"), at(row, "qty")];
    })(),
    table.delimiter,
  );
  const times = table.rows.map((row) => at(row, "time"));
  const order = dayOrder(times);
  if (!order && slashDates(times)) throw new FileProblem("The dates in that file could be day first or month first, and no row settles it. Export a longer period, or another date format.");
  for (const row of table.rows) {
    const pair = splitPair(at(row, "market"));
    const side = readSide(at(row, "side"));
    const t = readTime(at(row, "time"), order ?? "dmy", true) - aheadOf(table.head[m.time ?? -1] ?? "") * 3_600_000;
    const qty = Math.abs(readNumber(at(row, "qty"), comma).x);
    const price = readNumber(at(row, "price"), comma).x;
    const fee = readNumber(at(row, "fee"), comma);
    if (!pair || !side.sign || side.short || !(t > 0) || !(qty > 0) || !(price >= 0)) {
      file.unreadable++;
      continue;
    }
    const [base, quote] = kraken ? pair.map(krakenCoin) : pair;
    pushTrade(file.rows, t, place, at(row, "id"), side.sign > 0, base, qty, quote, qty * price, Math.abs(fee.x || 0), (at(row, "feeUnit") || fee.unit.replace(/^[^A-Z]+$/, "") || quote).toUpperCase());
  }
  if (file.rows.length === 0) throw new FileProblem("The columns are known, but there is no usable row in that file.");
  return letGo(file);
}
