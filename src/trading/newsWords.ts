// Which words in a headline belong to a market. By hand on purpose: many names
// are everyday words too ("Apple", "Near", "Circle"), and a ticker alone says
// little. A market that is not here gets the general headlines only, never a guess.

import { baseOf, type MarketRef } from "./feeds";
import { companyNames, companyOf } from "./filings";

export type Wide = "crypto" | "economy";

export interface Subject {
  name: string;
  about: RegExp;
  /** The name alone is not enough: the headline must also speak of business. */
  business: boolean;
}

/** `TICKER Name=pattern`, upper and lower case count. Without a pattern the name is the pattern. */
const table = (text: string): Map<string, [string, string]> =>
  new Map(
    text.split(/[|\n]/).map((row) => {
      const [, ticker, name, pattern] = /^(\S+) ([^=]+)(?:=(.+))?$/.exec(row)!;
      return [ticker, [name, (pattern ?? name).replaceAll("/", "|")]];
    }),
  );

const COINS = `BTC Bitcoin=Bitcoin/BTC|ETH Ethereum=Ethereum/ETH|SOL Solana|XRP XRP=XRP/Ripple|DOGE Dogecoin=Dogecoin/DOGE|ZEC Zcash=Zcash/ZEC|HYPE Hyperliquid|BNB BNB|ADA Cardano|SUI Sui=Sui Network/Sui blockchain/SUI
NEAR Near=NEAR Protocol/Near Protocol|PUMP Pump.fun=[Pp]ump\\.fun|STRK Starknet|ENA Ethena|ONDO Ondo=Ondo Finance/ONDO|XMR Monero|WLD Worldcoin|TAO Bittensor|PEPE Pepe=Pepe [Cc]oin/PEPE|AAVE Aave|UNI Uniswap
WLFI World Liberty Financial|LTC Litecoin|LINK Chainlink|MON Monad|AERO Aerodrome=Aerodrome Finance|ALGO Algorand|AVAX Avalanche=AVAX|TRUMP Trump coin=TRUMP (?:coin/token/memecoin)/Trump (?:meme)?coin|TRX Tron=TRON/TRX/Justin Sun
CRV Curve=Curve Finance|ARB Arbitrum|FARTCOIN Fartcoin|HBAR Hedera|ZRO LayerZero|ICP Internet Computer|KAS Kaspa|INJ Injective|APT Aptos|BCH Bitcoin Cash|ATOM Cosmos=Cosmos Hub|APE ApeCoin|XLM Stellar=Stellar Lumens/XLM
OP Optimism=Optimism (?:network/blockchain/Foundation)|DOT Polkadot|DASH Dash=DASH|MNT Mantle=Mantle Network|POL Polygon=Polygon (?:Labs/network/blockchain)|PENGU Pudgy Penguins|FIL Filecoin|TON Toncoin|SHIB Shiba Inu=Shiba Inu (?:[Cc]oin/[Tt]oken/[Pp]rice)/SHIB
BONK Bonk=BONK|TIA Celestia=Celestia (?:blockchain/network/TIA)|JUP Jupiter=Jupiter Exchange|LDO Lido=Lido (?:DAO/Finance)|ETC Ethereum Classic|BSV Bitcoin SV|PAXG Pax Gold=PAXG/Pax Gold|USDC USDC|RENDER Render Network|IMX Immutable=Immutable X`;

/** Companies whose name needs another spelling, or is a word of its own. The rest take the name from the list of reports. */
const SHARES = `ANT Anthropic|ARM Arm=Arm (?:Holdings/stock/shares)|BE Bloom Energy|BIRD Smartbird=Smartbird/Allbirds|BMNR BitMine Immersion=Bit[Mm]ine|CIFR Cipher Digital|COHR Coherent=Coherent Corp/COHR|CRCL Circle=Circle Internet/CRCL/USDC issuer
CRDO Credo=Credo Technology/CRDO|GEV GE Vernova|GOOGL Alphabet=Alphabet/Google|HIMS Hims & Hers=Hims|ICE Intercontinental Exchange=Intercontinental Exchange/NYSE owner|LLY Eli Lilly=(?:Eli )?Lilly|META Meta=Meta/Facebook|MSTR Strategy=MicroStrategy/MSTR/Michael Saylor/Saylor's Strategy
NOW ServiceNow|NVDA NVIDIA=N[Vv][Ii][Dd][Ii][Aa]/NVDA|PLTR Palantir|HOOD Robinhood|NU Nu Holdings=Nu Holdings/Nubank|QNT Quantinuum|RTX RTX=RTX Corp/Raytheon|SMCI Super Micro=Super ?[Mm]icro|SNAP Snap=Snap Inc/Snapchat|SPCX SpaceX|STRC Strategy=MicroStrategy/MSTR/Michael Saylor/Saylor's Strategy|TSM TSMC=TSMC/Taiwan Semiconductor
TWST Twist Bioscience|U Unity=Unity Software|UMC United Microelectronics|ZM Zoom=Zoom (?:Communications/Video/stock/shares)|SKHX SK Hynix=SK [Hh]ynix|SKHY SK Hynix=SK [Hh]ynix|SMSN Samsung|MINIMAX MiniMax|ZHIPU Zhipu|KIOXIA Kioxia|CXMT CXMT=CXMT/ChangXin|HYUNDAI Hyundai
SOFTBANK SoftBank|TENCENT Tencent|UNITREE Unitree|SHEIN Shein=Shein/SHEIN|MUU Micron|SNXX Sandisk=San[Dd]isk|SNDK Sandisk=San[Dd]isk|RELIANCE Reliance Industries|JIO Jio=Jio Platforms/Reliance Jio|PURRDAT Hyperliquid Strategies|IREN IREN|INTC Intel|WDC Western Digital`;

/** Not a company: the words speak for themselves. */
const REST = `GOLD Gold=[Gg]old (?:price/prices/futures/rises/falls/hits/slips/gains/edges/steadies/climbs/drops/rally)/[Ss]pot gold/[Bb]ullion|SILVER Silver=[Ss]ilver (?:price/prices/futures/rises/falls/hits/slips/gains/rally)/[Ss]pot silver
CL Oil=[Cc]rude(?! bomb)/[Oo]il prices?/WTI/OPEC\\+?|BRENTOIL Oil=[Cc]rude(?! bomb)/[Oo]il prices?/OPEC\\+?|HO Diesel=[Dd]iesel (?:price/prices/futures)|NATGAS Natural gas=[Nn]atural [Gg]as/LNG|COPPER Copper=[Cc]opper (?:price/prices/futures/rises/falls/hits/mine/tariffs?)
PLATINUM Platinum=[Pp]latinum (?:price/prices/futures/rises/falls)|PALLADIUM Palladium=[Pp]alladium|URNM Uranium=[Uu]ranium|WHEAT Wheat=[Ww]heat (?:price/prices/futures)|CORN Corn=[Cc]orn (?:price/prices/futures)
SP500 US shares=S&P 500/Wall Street/(?:US/U\\.S\\.) stocks/[Ss]tock futures|XYZ100 US tech shares=Nasdaq/[Tt]ech stocks/Wall Street|TQQQ US tech shares=Nasdaq/[Tt]ech stocks/Wall Street|MAGS Large US tech shares=Magnificent (?:Seven/7)/[Bb]ig [Tt]ech/[Tt]ech stocks
SMH Chip shares=[Cc]hip ?(?:stocks/makers/shares)/[Ss]emiconductors?|SOXL Chip shares=[Cc]hip ?(?:stocks/makers/shares)/[Ss]emiconductors?|SOXS Chip shares=[Cc]hip ?(?:stocks/makers/shares)/[Ss]emiconductors?|DRAM Memory chips=[Mm]emory (?:chips?/prices?/stocks)/DRAM
EUR Euro and ECB=ECB/European Central Bank/EUR\\/USD/[Ee]uro (?:rises/falls/slips/gains)|JPY Yen and Bank of Japan=Bank of Japan/BOJ/BoJ/[Yy]en|GBP Pound and Bank of England=Bank of England/BoE/[Ss]terling|DXY US dollar=[Dd]ollar (?:index/rises/falls/slips/gains/steadies)
TLT US government bonds=Treasur(?:y yields?/ies)/[Bb]ond yields?|JP225 Japanese shares=Nikkei|KR200 Korean shares=KOSPI/Kospi|EWY Korean shares=KOSPI/Kospi|KORU Korean shares=KOSPI/Kospi|EWJ Japanese shares=Nikkei|NIFTY Indian shares=Nifty/Sensex|XBI Biotech=[Bb]iotech (?:stocks?/shares)|XLE Energy shares=(?:[Ee]nergy/[Oo]il) (?:stocks/shares/majors)|KRE Regional banks=[Rr]egional banks?`;

/** What a headline on a company needs beside the name, so "Apple" the singer and phones for sale stay out. */
export const BUSINESS =
  /\b(stocks?|shares?|shareholders?|investors?|analysts?|earnings|revenues?|sales|profits?|loss(?:es)?|quarter(?:ly)?|results|guidance|forecasts?|outlook|dividends?|buybacks?|valuation|market (?:cap|value|share)|downgrades?d?|upgrades?d?|price target|ratings?|credit|debt|bonds?|IPO|Nasdaq|Wall Street|S&P|CEO|CFO|chairman|layoffs?|job cuts|cuts jobs|strikes?|deal|deals|merger|acqui\w+|takeover|buys|stake|invest(?:s|ment|ments|ing)?|billion|trillion|million|\$\d|lawsuits?|sue[sd]?|sued|court|judge|settle\w*|fine[sd]|probe[sd]?|investigat\w+|antitrust|regulators?|SEC|FTC|FDA|DOJ|EU|tariffs?|export|exports|ban|bans|banned|restrict\w*|recall\w*|approv\w+|contracts?|orders?|suppl(?:y|ies|iers?)|demand|production|factory|plants?|chips?|partnership|bankruptcy|hack\w*|breach|outage)\b/i;

export const WIDE: Record<Wide, { name: string; about: RegExp }> = {
  crypto: { name: "Crypto in general", about: /\b(?:[Cc]rypto(?:currenc(?:y|ies))?|[Ss]tablecoins?|Coinbase|Binance|Tether|[Bb]itcoin|Ethereum|DeFi|[Bb]lockchain)\b/ },
  economy: {
    name: "Shares and economy",
    about: /\b(?:Wall Street|S&P 500|Nasdaq(?!:)|Dow Jones|Federal Reserve|Fed (?:rates?|chair|cuts?|holds?|raises?|officials?|minutes)|the Fed|[Ii]nterest rates?|[Rr]ate (?:cuts?|hikes?)|[Ii]nflation|[Tt]reasury yields?|[Tt]ariffs?|[Jj]obless claims|[Pp]ayrolls|GDP|ECB|OPEC)\b/,
  },
};

let coins: Map<string, [string, string]> | null = null;
let shares: Map<string, [string, string]> | null = null;
let rest: Map<string, [string, string]> | null = null;
const words = (pattern: string) => new RegExp(`(?<![\\w-])(?:${pattern})(?!\\w)`);
const plain = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Coins trade on Binance and on Hyperliquid's own list; everything else there has the name of a list before it. */
export const wideOf = (m: MarketRef): Wide => (m.source === "alpaca" ? "economy" : m.source === "binance" || !m.symbol.includes(":") ? "crypto" : "economy");

let any: RegExp | null = null;
/** Whether a headline can matter to any market here; the rest is not kept. */
export function matters(title: string): boolean {
  if (!any) {
    coins ??= table(COINS);
    shares ??= table(SHARES);
    rest ??= table(REST);
    const own = shares;
    const names = companyNames().flatMap(([ticker, name]) => (own.has(ticker) ? [] : [plain(name)]));
    any = words([...new Set([...[coins, shares, rest].flatMap((m) => [...m.values()].map((v) => v[1])), ...names])].join("|"));
  }
  return any.test(title) || WIDE.crypto.about.test(title) || WIDE.economy.about.test(title);
}

export function subjectOf(m: MarketRef): Subject | null {
  const base = baseOf(m);
  if (wideOf(m) === "crypto") {
    coins ??= table(COINS);
    // "kPEPE" and "1000SHIB" are bundles of a thousand.
    const hit = coins.get(base) ?? coins.get(base.replace(/^(?:k|1000)(?=[A-Z])/, ""));
    return hit ? { name: hit[0], about: words(hit[1]), business: false } : null;
  }
  shares ??= table(SHARES);
  rest ??= table(REST);
  const known = rest.get(base);
  if (known) return { name: known[0], about: words(known[1]), business: false };
  const own = shares.get(base);
  if (own) return { name: own[0], about: words(own[1]), business: true };
  const company = companyOf(m);
  return company ? { name: company.name, about: words(plain(company.name)), business: true } : null;
}
