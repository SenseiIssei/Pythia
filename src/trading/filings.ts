// What the company behind a share market filed with the SEC lately. The SEC
// wants a contact address in the header of every program's request, which a web
// page cannot set, and does not promise that web pages may read its data. So
// the engine asks (crates/pythia-core, filings.rs): inside the desktop app, or
// on a person's own server. A plain browser gets the link to the company's page.

import { _t, lower } from "../i18n/t";
import { isTauri } from "../engine";
import { serverUrl } from "../engine/serverEngine";
import type { EventMark } from "./events";
import type { MarketRef } from "./feeds";

export interface Company {
  name: string;
  /** The SEC's number for it. */
  cik: number;
}

/**
 * Share markets on Hyperliquid and the company behind each. A list by hand on
 * purpose: "GOLD", "CL" or "SEMI" are companies at the SEC and something else
 * here. Every number was confirmed on 2026-12-23: the SEC lists the same
 * ticker under it. Funds and shares not listed in the US are missing.
 */
const COMPANIES = `AAOI 1158114 Applied Optoelectronics|AAPL 320193 Apple|ACN 1467373 Accenture|AMAT 6951 Applied Materials|AMD 2488 AMD|AMZN 1018724 Amazon|APP 1751008 AppLovin
ARM 1973239 Arm|ASML 937966 ASML|AVGO 1730168 Broadcom|BA 12927 Boeing|BABA 1577552 Alibaba|BB 1070235 BlackBerry|BE 1664703 Bloom Energy|BIRD 1653909 Smartbird
BMNR 1829311 BitMine Immersion|BX 1393818 Blackstone|CBRS 2021728 Cerebras|CIEN 936395 Ciena|CIFR 1819989 Cipher Digital|COHR 820318 Coherent|COIN 1679788 Coinbase
COST 909832 Costco|CRCL 1876042 Circle|CRDO 1807794 Credo|CRWD 1535527 CrowdStrike|CRWV 1769628 CoreWeave|CVX 93410 Chevron|DELL 1571996 Dell|DKNG 1883685 DraftKings
EBAY 1065088 eBay|GEV 1996810 GE Vernova|GLW 24741 Corning|GME 1326380 GameStop|GOOGL 1652044 Alphabet|GPRO 1500435 GoPro|HIMS 1773751 Hims & Hers|HOOD 1783879 Robinhood
IBM 51143 IBM|ICE 1571949 Intercontinental Exchange|INTC 50863 Intel|IONQ 1824920 IonQ|IREN 1878848 IREN|LITE 1633978 Lumentum|LLY 59478 Eli Lilly|LMT 936468 Lockheed Martin
LRCX 707549 Lam Research|MELI 1099590 MercadoLibre|META 1326801 Meta|MRNA 1682852 Moderna|MRVL 1835632 Marvell|MSFT 789019 Microsoft|MSTR 1050446 Strategy|MU 723125 Micron
NBIS 1513845 Nebius|NET 1477333 Cloudflare|NFLX 1065280 Netflix|NOK 924613 Nokia|NOW 1373715 ServiceNow|NU 1691493 Nu Holdings|NVDA 1045810 NVIDIA|ORCL 1341439 Oracle
PANW 1327567 Palo Alto Networks|PLTR 1321655 Palantir|QCOM 804328 Qualcomm|QNT 2110105 Quantinuum|RBLX 1315098 Roblox|RDDT 1713445 Reddit|RIVN 1874178 Rivian|RKLB 1819994 Rocket Lab
RTX 101829 RTX|SHAZ 2068385 SharonAI|SMCI 1375365 Super Micro|SNAP 1564408 Snap|SNDK 2023554 Sandisk|SNOW 1640147 Snowflake|SOFI 1818874 SoFi|SPCX 1181412 SpaceX|STRC 1050446 Strategy
STX 1137789 Seagate|TER 97210 Teradyne|TSLA 1318605 Tesla|TSM 1046179 TSMC|TTWO 946581 Take-Two|TWST 1581280 Twist Bioscience|U 1810806 Unity|UMC 1033767 United Microelectronics
USAR 1970622 USA Rare Earth|VST 1692819 Vistra|WDC 106040 Western Digital|WULF 1083301 TeraWulf|ZM 1585521 Zoom`;

let byTicker: Map<string, Company> | null = null;
const companies = (): Map<string, Company> =>
  (byTicker ??= new Map(
    COMPANIES.split(/[|\n]/).map((row) => {
      const [ticker, cik, ...name] = row.split(" ");
      return [ticker, { cik: Number(cik), name: name.join(" ") }];
    }),
  ));
export const companyNames = (): [ticker: string, name: string][] => [...companies()].map(([ticker, c]) => [ticker, c.name]);

/** The company behind a market; null for coins, funds, metals and shares without SEC reports. */
export function companyOf(m: MarketRef): Company | null {
  const at = m.symbol.indexOf(":");
  if (m.source !== "hyperliquid" || at < 0) return null;
  return companies().get(m.symbol.slice(at + 1)) ?? null;
}

/** The company's own page at the SEC, reports only. */
export const secPage = (c: Company): string =>
  `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${String(c.cik).padStart(10, "0")}&type=&dateb=&owner=exclude&count=40`;

export interface Filing {
  form: string;
  /** When the SEC accepted it, ms. */
  t: number;
  items: string;
  url: string;
}

/** The SEC's names for the parts of an 8-K, in fewer words. The ones left out say too little. */
const ITEMS: Record<string, string> = {
  "1.01": "New important contract",
  "1.02": "Important contract ended",
  "1.03": _t("Bankruptcy"),
  "1.05": "Cyber attack",
  "2.01": "Bought or sold a business",
  "2.02": "Quarterly results",
  "2.03": "New debt",
  "2.04": "Debt due early",
  "2.05": "Job cuts or closures",
  "2.06": "Large write-down",
  "3.01": "Trouble with the stock exchange listing",
  "3.02": "New shares sold privately",
  "3.03": "Shareholders' rights changed",
  "4.01": "New auditor",
  "4.02": "Earlier accounts no longer valid",
  "5.01": "New controlling owner",
  "5.02": "Change in management or board",
  "5.03": "Bylaws changed",
  "5.07": "Vote of the shareholders",
  "7.01": "Statement to investors",
  "8.01": "Other news",
};
/** What says the most comes first. */
const FIRST = ["1.03", "4.02", "2.02", "1.05", "5.01", "3.01", "2.04", "2.06", "2.01", "1.01", "1.02", "2.05"];
const rank = (item: string) => (FIRST.indexOf(item) + 1 || FIRST.length + Number(item));

/** "Quarterly results", "Quarterly report, corrected", "New important contract, new debt". */
export function filingTitle(f: Filing): string {
  const form = f.form.replace(/\/A$/, "");
  const again = f.form !== form ? ", corrected" : "";
  if (form === "10-Q") return `Quarterly report${again}`;
  if (form === "10-K" || form === "20-F" || form === "40-F") return `Annual report${again}`;
  // The form of companies from abroad for everything in between, monthly sales included.
  if (form !== "8-K") return `News or figures from the company${again}`;
  const words = f.items
    .split(",")
    .map((x) => x.trim())
    .filter((x) => x in ITEMS)
    .sort((a, b) => rank(a) - rank(b))
    .slice(0, 3)
    .map((x, i) => (i ? lower(ITEMS[x][0]) + ITEMS[x].slice(1) : ITEMS[x]));
  return (words.join(", ") || "News from the company") + again;
}

const isResults = (f: Filing) => f.form.startsWith("8-K") && /(^|,)\s*2\.02/.test(f.items);

/** One mark per moment on the chart, oldest first; what came within an hour shares one. */
export function filingMarks(list: readonly Filing[]): EventMark[] {
  const out: EventMark[] = [];
  for (const f of [...list].sort((a, b) => a.t - b.t)) {
    const label = isResults(f) ? _t("Results") : f.form;
    const last = out[out.length - 1];
    if (last && f.t - last.t < 3_600_000) {
      if (!last.label.split(", ").includes(label)) last.label += `, ${label}`;
    } else out.push({ t: f.t, label });
  }
  return out;
}

/** Calendar and filings on one time line. */
export const mergeMarks = (a: readonly EventMark[], b: readonly EventMark[]): readonly EventMark[] => (b.length === 0 ? a : a.length === 0 ? b : [...a, ...b].sort((x, y) => x.t - y.t));

/** Drops whatever is not a filing with a link to the SEC. */
export function cleanFilings(raw: unknown): Filing[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter(
    (f): f is Filing =>
      !!f && typeof f.form === "string" && f.form.length < 12 && Number.isFinite(f.t) && typeof f.items === "string" && typeof f.url === "string" && f.url.startsWith("https://www.sec.gov/Archives/"),
  );
}

export type Answer = { state: "ok"; list: Filing[] } | { state: "no-contact" | "refused" | "failed" };

/** Who can ask the SEC here: the desktop app with a contact typed in, a server with its own, or nobody. */
export const reader = (): "app" | "server" | null => (isTauri() ? "app" : serverUrl() ? "server" : null);

const KEY = "pythia.sec.contact";
export function loadContact(): string {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}
export function saveContact(s: string): void {
  try {
    localStorage.setItem(KEY, s);
  } catch {
    // Asked again next time.
  }
}
/** The same test as in the engine. */
export const validContact = (s: string): boolean => s.length <= 100 && /^[A-Za-z0-9._%+-]+@[A-Za-z0-9_%+-][A-Za-z0-9._%+-]*\.[A-Za-z0-9_%+-]+$/.test(s);

export async function readFilings(c: Company, contact: string, signal: AbortSignal): Promise<Answer> {
  try {
    if (isTauri()) {
      const { invoke } = await import("@tauri-apps/api/core");
      return { state: "ok", list: cleanFilings(await invoke("company_filings", { cik: c.cik, contact })) };
    }
    const r = await fetch(`${serverUrl()}/api/filings?cik=${c.cik}`, { signal });
    if (r.ok) return { state: "ok", list: cleanFilings(await r.json()) };
    return { state: r.status === 409 ? "no-contact" : r.status === 429 ? "refused" : "failed" };
  } catch (e) {
    const why = String(e);
    return { state: why.includes("no contact") ? "no-contact" : why.includes("refused") ? "refused" : "failed" };
  }
}
