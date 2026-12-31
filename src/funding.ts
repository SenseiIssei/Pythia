// How money gets into each account and out again, what it costs and how long it
// takes. Read by hand from the pages of the exchanges and brokers on the day in
// READ_ON; each row links to its page. Only what those pages say is a row.
// What was merely mentioned somewhere stands in `also`, as something to ask for.
//
// Chartaurus never moves money. This only saves people the search.

/** The day the pages were read. */
export const READ_ON = Date.UTC(2026, 11, 31);

/** Where the person's bank is. */
export type Bank = "eu" | "uk" | "us" | "else";

/** One way. No `fee`: the page shows it only before paying. No `bank`: works from everywhere. */
export interface Way {
  way: string;
  fee?: string;
  /** Free of charge by the exchange; the person's own bank may still take something. */
  free?: boolean;
  takes?: string;
  bank?: readonly Bank[];
  /** For one country only, as its two letters. */
  only?: string;
  page: string;
}

export interface Funding {
  id: string;
  label: string;
  in: readonly Way[];
  out: readonly Way[];
  /** Names of ways that may be offered, not confirmed by the pages. */
  also?: string;
  traps: readonly string[];
  /** The account's own page about paying in. */
  page: string;
}

// i18n: words
const T = {
  secs: "Seconds",
  day: "Up to a day",
  d12: "1 to 2 working days",
  d13: "1 to 3 working days",
  d15: "1 to 5 working days",
  d35: "3 to 5 working days",
};
const EU = ["eu"] as const;
const UK = ["uk"] as const;
const US = ["us"] as const;

const K = "https://support.kraken.com/articles/";
const K_IN = `${K}360000381846-cash-deposit-options-fees-minimums-and-processing-times-`;
const K_OUT = `${K}360000423043-cash-withdrawal-options-fees-minimums-and-processing-times-`;
const C = "https://help.coinbase.com/en/";
const C_EU = `${C}coinbase/getting-started/add-a-payment-method/payment-methods-for-european-customers`;
const C_WIRE = `${C}coinbase/trading-and-funding/depositing-or-withdrawing-fiat-money/funding-your-account-namerica-latam`;
const V = "https://support.bitvavo.com/hc/en-us/articles/";
const V_FEES = "https://bitvavo.com/en/fees";
const O = "https://www.okx.com/en-eu/help/";
const O_IN = `${O}how-do-i-deposit-eur-with-sepa-bank-transfer`;
const B = "https://www.binance.com/en/support/faq/detail/360044359251";
const A = "https://alpaca.markets/learn/fund-live-trading-account";
const A_FEES = "https://files.alpaca.markets/disclosures/library/BrokFeeSched.pdf";
const A_COIN = "https://alpaca.markets/support/crypto-wallet-faq";
const H = "https://hyperliquid.gitbook.io/hyperliquid-docs/";

const NAME = "Pay in only from an account in your own name. Money from others is held or sent back.";
const NETWORK = "Send coins only over a network the exchange names for them, with the memo or tag if it asks for one. Otherwise they can be lost.";
const LOCK = "Money from a card, PayPal or ACH can often be traded at once but not taken out for some days.";

export const FUNDING: readonly Funding[] = [
  {
    id: "kraken",
    label: "Kraken",
    page: K_IN,
    in: [
      { way: "SEPA bank transfer", free: true, takes: T.d13, bank: EU, page: K_IN },
      { way: "iDEAL", free: true, takes: T.secs, bank: EU, only: "NL", page: K_IN },
      { way: "Faster Payments", free: true, takes: T.day, bank: UK, page: K_IN },
      { way: "ACH", free: true, takes: T.secs, bank: US, page: K_IN },
      { way: "Fedwire", free: true, takes: T.day, bank: US, page: K_IN },
      { way: "Debit card", fee: "3.75% + 0.25", takes: T.secs, bank: ["eu", "uk", "us"], page: K_IN },
      { way: "PayPal", takes: T.secs, bank: ["eu", "uk", "us"], page: `${K}fund-your-kraken-account-with-paypal` },
      { way: "International wire (SWIFT)", fee: "€3 / £3 / $3", takes: T.d15, page: K_IN },
    ],
    out: [
      { way: "SEPA bank transfer", fee: "€1", takes: T.d15, bank: EU, page: K_OUT },
      { way: "Faster Payments", fee: "£1.95", takes: T.secs, bank: UK, page: K_OUT },
      { way: "ACH", free: true, takes: T.d12, bank: US, page: K_OUT },
      { way: "Fedwire", fee: "$4", takes: T.day, bank: US, page: K_OUT },
      { way: "International wire (SWIFT)", fee: "€5 / £13 / $14", takes: T.d15, page: K_OUT },
    ],
    also: "Apple Pay, Google Pay",
    traps: [NAME, LOCK, NETWORK],
  },
  {
    id: "coinbase",
    label: "Coinbase",
    page: C_EU,
    in: [
      { way: "SEPA bank transfer", free: true, takes: T.d13, bank: EU, page: C_EU },
      { way: "ACH", free: true, takes: T.d35, bank: US, page: `${C}exchange/funding/depositing-with-ach` },
      { way: "Bank wire", fee: "$10", takes: T.d13, bank: US, page: C_WIRE },
    ],
    out: [
      { way: "SEPA bank transfer", free: true, takes: T.d13, bank: EU, page: C_EU },
      { way: "Debit card", fee: "2%, min. €0.55 / £0.55", takes: T.secs, bank: ["eu", "uk"], page: `${C}coinbase/getting-started/add-a-payment-method/instant-cashout` },
      { way: "ACH", free: true, takes: T.d35, bank: US, page: `${C}exchange/funding/withdrawing-with-ach` },
      { way: "Bank wire", fee: "$25", takes: T.d13, bank: US, page: C_WIRE },
    ],
    also: "Visa, Mastercard, Apple Pay, Google Pay, PayPal, Trustly, Faster Payments",
    traps: [NAME, "Copy the reference exactly as shown into the transfer, and nothing else.", "Not more than three SEPA transfers in 24 hours: the fourth is sent back.", NETWORK],
  },
  {
    id: "okx",
    label: "OKX",
    page: O_IN,
    in: [
      { way: "SEPA Instant", free: true, takes: T.secs, bank: EU, page: O_IN },
      { way: "SEPA bank transfer", free: true, takes: T.d12, bank: EU, page: O_IN },
    ],
    out: [{ way: "SEPA bank transfer", free: true, takes: T.d12, bank: EU, page: `${O}how-do-i-withdraw-eur-with-sepa-bank-transfer` }],
    also: "Visa, Mastercard, PayPal",
    traps: [NAME, "Money goes back only to a bank account you have paid in from.", NETWORK],
  },
  {
    id: "bitvavo",
    label: "Bitvavo",
    page: `${V}4405194732561-SEPA-deposits-bank-transfers`,
    in: [
      { way: "SEPA bank transfer", free: true, takes: T.d12, bank: EU, page: `${V}4405194732561-SEPA-deposits-bank-transfers` },
      { way: "iDEAL / Wero", free: true, takes: T.secs, bank: EU, only: "NL", page: `${V}4405188401937-How-can-I-transfer-funds-using-iDEAL-Wero` },
      { way: "Bancontact", free: true, takes: T.secs, bank: EU, only: "BE", page: `${V}4405194796817-How-can-I-transfer-funds-using-Bancontact` },
      { way: "Credit or debit card", fee: "1%", takes: T.secs, bank: EU, page: V_FEES },
      { way: "Apple Pay, Google Pay", fee: "1%", takes: T.secs, bank: EU, page: V_FEES },
      { way: "PayPal", fee: "1%", takes: T.secs, bank: EU, page: V_FEES },
    ],
    out: [{ way: "SEPA bank transfer", free: true, takes: T.d13, bank: EU, page: `${V}4405188690065-How-do-I-withdraw-euros-to-my-bank-account` }],
    traps: [NAME, "Copy the reference exactly as shown into the transfer, and nothing else.", "Pay in by SEPA once before you want to take money out: a card or PayPal does not confirm your bank account.", NETWORK],
  },
  {
    id: "binance",
    label: "Binance",
    page: B,
    in: [
      { way: "SEPA Instant", fee: "€1", takes: T.day, bank: EU, page: B },
      { way: "SEPA bank transfer", fee: "€1", takes: T.d13, bank: EU, page: B },
    ],
    out: [{ way: "SEPA bank transfer", fee: "€1", takes: T.d13, bank: EU, page: B }],
    also: "Visa, Mastercard, Apple Pay, Google Pay",
    traps: ["Whether Binance takes new customers from Europe differs by country and changes. Look at its own page first.", NAME, "Money goes back only to a bank account you have paid in from.", NETWORK],
  },
  {
    id: "bybit",
    label: "Bybit",
    page: "https://www.bybit.eu/en-EU/fiat/trade/deposit/home/EUR",
    in: [],
    out: [],
    also: "SEPA, Visa, Mastercard, Apple Pay, Google Pay, PayPal",
    traps: ["People in Europe have their account at bybit.eu, not bybit.com.", "Money goes back only to a bank account you have paid in from.", NETWORK],
  },
  {
    id: "alpaca",
    label: "Alpaca",
    page: A,
    in: [
      { way: "ACH", free: true, takes: T.d13, bank: US, page: A },
      { way: "Transfer in your own currency", fee: "1.5%, max. $40", takes: T.d15, bank: ["eu", "uk", "else"], page: A },
      { way: "International wire (SWIFT), dollars only", takes: T.d15, bank: ["eu", "uk", "else"], page: A },
    ],
    out: [
      { way: "ACH", free: true, takes: T.d13, bank: US, page: "https://alpaca.markets/support/alpaca-brokerage-fees" },
      { way: "Bank wire", fee: "$15", bank: US, page: A_FEES },
      { way: "Transfer in your own currency", fee: "1.5%, max. $40", bank: ["eu", "uk", "else"], page: A_FEES },
      { way: "International wire (SWIFT), dollars only", fee: "$35", bank: ["eu", "uk", "else"], page: A_FEES },
      { way: "BTC, ETH, USDC", fee: "0.5% + gas", page: A_COIN },
    ],
    traps: ["Alpaca does not list every country it takes customers from. Ask there before you plan with it. The paper account works everywhere.", NAME],
  },
  {
    id: "hyperliquid",
    label: "Hyperliquid",
    page: `${H}onboarding/how-to-start-trading`,
    in: [{ way: "USDC over Arbitrum", fee: "ETH gas", takes: T.secs, page: `${H}for-developers/api/bridge2` }],
    out: [{ way: "USDC to your wallet", fee: "1 USDC", takes: "3 to 5 minutes", page: `${H}for-developers/api/exchange-endpoint` }],
    traps: ["It takes no money from a bank. Buy USDC at an exchange first and send it from there to your wallet.", "Never send less than 5 USDC: smaller amounts can be lost.", "Not open to people in the United States and Ontario."],
  },
];

/** The ways that work with a bank there, free ones first. */
export const waysFor = (list: readonly Way[], bank: Bank): Way[] => list.filter((w) => !w.bank || w.bank.includes(bank)).sort((a, b) => Number(!!b.free) - Number(!!a.free));

/** A first guess from the clock of the device; the person can change it. */
export function guessBank(zone = Intl.DateTimeFormat().resolvedOptions().timeZone ?? ""): Bank {
  if (zone === "Europe/London") return "uk";
  // Not all of Europe is in SEPA, but the list says "bank transfer in euros" and the person sees it.
  if (/^Europe\/(?!Moscow|Kyiv|Kiev|Minsk|Istanbul|Samara|Volgograd|Saratov|Kaliningrad)/.test(zone)) return "eu";
  return /^(US\/|America\/(New_York|Chicago|Denver|Los_Angeles|Phoenix|Detroit|Boise|Anchorage|Indiana|Kentucky)|Pacific\/Honolulu)/.test(zone) ? "us" : "else";
}
