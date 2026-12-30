// The top of the Real money page: is real money trading right now, what each
// part needs before it may, the most it can lose in money, and how to stop it.
// Read only: it arms, starts or lifts nothing, and its buttons only open the
// page where the existing controls live. The model is a pure function
// (realMoneyStatus), so every state is tested without an engine.

import { plural } from "../pagekit/format";
import { _t } from "../i18n/t";
import { CheckCircle2, ChevronRight, CircleDashed, XCircle } from "lucide-react";
import { Badge, Card, type ChipTone } from "../design";
import { openPage } from "../navigate";
import type { PageId } from "../nav";
import type { LiveMode } from "../live";
import { onOff, type OnchainView } from "../onchainLive";
import { ALPHA_PHASE, sol, stateLine, type PumpfunView, type SolEur } from "../pumpfunLive";
import { euro, usdToEur } from "../realMoney";
import type { AutopilotStatus, LiveConfig } from "../types";

/** Data older than this is called out as old (the services write every few seconds). */
export const STALE_MS = 3 * 60_000;

export type PartLevel = "live" | "off" | "attention" | "unknown";

export interface Check {
  label: string;
  /** true met, false open, null not known. */
  ok: boolean | null;
}

export interface Part {
  key: "engine" | "pumpfun" | "onchain" | "server";
  name: string;
  level: PartLevel;
  /** A few words: what it does right now. */
  state: string;
  detail: string;
  /** What has to hold before it trades real money; empty where the app cannot see it. */
  checks: Check[];
  /** The most it can lose, in money, in plain words; null when nothing is at stake. */
  atRisk: string | null;
  stop: { label: string; page: PageId | null };
  /** A badge word other than the level's. */
  badge?: string;
}

export interface Overview {
  level: "live" | "not" | "unknown";
  title: string;
  sub: string;
  parts: Part[];
}

export interface StatusInput {
  nowMs: number;
  engine: {
    mode: LiveMode;
    live: LiveConfig | null;
    killSwitch: boolean;
    maxDailyLossPct: number | null;
    /** The real-money autopilots that run now (not the stopped ones). */
    running: Pick<AutopilotStatus, "equity" | "floorEquity" | "config">[];
    eurUsd: SolEur | null;
  };
  pumpfun: { v: PumpfunView | null; err: string | null; rate: SolEur | null };
  onchain: { v: OnchainView | null; err: string | null };
}

const ago = (ms: number) => {
  const m = Math.round(ms / 60_000);
  return m < 60 ? `${m} min` : m < 48 * 60 ? `${Math.round(m / 60)} h` : `${Math.round(m / 1440)} days`;
};

/** Euro where a rate is known, else the native amount alone. */
function solEur(x: number | null | undefined, rate: SolEur | null): string {
  if (x == null || !Number.isFinite(x)) return "n/a";
  return rate && rate.price > 0 ? `${sol(x, false, 2)} (about ${euro(x * rate.price)})` : sol(x, false, 2);
}

function usdEur(x: number | null | undefined, eurUsd: SolEur | null): string {
  if (x == null || !Number.isFinite(x)) return "n/a";
  const e = usdToEur(x, eurUsd);
  const usd = `${x.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 })}`;
  return e == null ? usd : `${usd} (about ${euro(e)})`;
}

function enginePart(e: StatusInput["engine"]): Part {
  const noEngine = e.mode === "none";
  const armed = !!e.live?.armed;
  const realEndpoint = !!e.live && !e.live.paper && !e.live.dryRun;
  const checks: Check[] = [
    { label: "Connected to an engine (it keeps the exchange keys you add)", ok: !noEngine },
    { label: "Live routing armed by you (on the Trade or the Live page)", ok: noEngine ? false : e.live ? armed : null },
    { label: "Real endpoint, not paper or dry run", ok: noEngine ? false : e.live ? realEndpoint : null },
    { label: "An autopilot or strategy set to Live by you", ok: noEngine ? false : e.running.length > 0 },
    { label: "Kill switch off", ok: !e.killSwitch },
  ];
  const live = !noEngine && armed && realEndpoint && !e.killSwitch && e.running.length > 0;
  const held = e.running.reduce((a, s) => a + (Number.isFinite(s.equity) ? s.equity : 0), 0);
  const toFloor = e.running.reduce((a, s) => a + (s.floorEquity != null && Number.isFinite(s.floorEquity) ? Math.max(0, s.equity - s.floorEquity) : s.equity), 0);
  const cap = e.maxDailyLossPct != null && e.maxDailyLossPct > 0 ? ` The daily loss cap stops new orders after ${e.maxDailyLossPct} % of the account in a day.` : "";
  return {
    key: "engine",
    name: "Autopilots at Kraken and Alpaca",
    level: noEngine ? "off" : live ? "live" : e.killSwitch ? "attention" : armed && realEndpoint ? "attention" : "off",
    state: noEngine
      ? "Practice only"
      : live
        ? `Trading real money (${plural(e.running.length, "autopilot")})`
        : e.killSwitch
          ? "Stopped by the kill switch"
          : armed && e.live?.dryRun
            ? "Armed in dry run: nothing is sent"
            : armed && e.live?.paper
              ? "Armed on the paper endpoint: no real money"
              : armed
                ? "Armed, but no autopilot is live"
                : "Not armed",
    detail: noEngine
      ? "This app runs without an engine that holds exchange keys, so nothing here can reach an exchange. Everything you see trades practice money."
      : live
        ? "Orders go to the exchange with your keys. Each live autopilot stops on its own loss rule."
        : "No order with real money goes out from here until every point below is met.",
    checks,
    atRisk:
      e.running.length > 0
        ? `They hold ${usdEur(held, e.eurUsd)}. Their loss rules stop them after about ${usdEur(toFloor, e.eurUsd)} more of loss and sell what they hold, unless you switched the selling off; a fast market can cost more.${cap}`
        : null,
    stop: { label: "Kill switch on the Risk page", page: "risk" },
  };
}

function pumpfunPart(p: StatusInput["pumpfun"], nowMs: number): Part {
  const v = p.v;
  const base = { key: "pumpfun" as const, name: "pump.fun bot", stop: { label: "Kill switch on the pump.fun live page", page: "pumpfun" as PageId } };
  if (!v) {
    return {
      ...base,
      level: "unknown",
      state: p.err ? "Cannot be read" : "Reading…",
      detail: p.err ? "The live service did not answer, so this app cannot say whether it trades. Its own page and Telegram still do." : "Waiting for the live service.",
      checks: [],
      atRisk: null,
    };
  }
  const s = v.status;
  const line = stateLine(v);
  const killed = v.killFile || !!s?.kill;
  const paused = !!(v.control?.paused || s?.control?.paused);
  const old = nowMs - v.nowMs > STALE_MS;
  const checks: Check[] = [
    { label: "Live service started by the owner on the server", ok: v.running && !!s },
    { label: "Owner's written confirmation in place", ok: s ? s.ack.mode != null : null },
    { label: "Kill switch off", ok: !killed },
    { label: "Not paused", ok: !paused },
    { label: "Daily loss and total budget stops not hit", ok: s ? !(s.stops.daily || s.stops.total) : null },
    { label: "Every other gate open (mainnet simulation, wallet funds)", ok: s ? s.on : null },
  ];
  const lim = s?.limits;
  const parts = [
    lim?.maxDailyLossSol != null ? `at most ${solEur(lim.maxDailyLossSol, p.rate)} lost a day` : null,
    lim?.maxTradeSol != null ? `${solEur(lim.maxTradeSol, p.rate)} a trade` : null,
  ].filter(Boolean);
  return {
    ...base,
    level: old ? "unknown" : line.level === "ok" ? "live" : line.level === "off" ? "off" : "attention",
    state: old ? `Last read ${ago(nowMs - v.nowMs)} ago` : line.label.replace(`(${ALPHA_PHASE})`, "(test)"),
    detail: old ? "The page has not heard from the live service for a while. What it showed last may no longer be true." : line.detail,
    checks,
    atRisk:
      s?.balanceSol != null && s.balanceSol > 0
        ? `The wallet holds ${solEur(s.balanceSol, p.rate)}: count all of it as at risk.${parts.length ? ` Its limits: ${parts.join(", ")}.` : ""}`
        : null,
  };
}

function onchainPart(o: StatusInput["onchain"], nowMs: number): Part {
  const v = o.v;
  const base = { key: "onchain" as const, name: "On-chain wallet", stop: { label: "Kill switch in the Wallet tab", page: "wallet" as PageId } };
  if (!v) {
    return {
      ...base,
      level: "unknown",
      state: o.err ? "Cannot be read" : "Reading…",
      detail: o.err ? "The on-chain trader did not answer, so this app cannot say whether it trades." : "Waiting for the on-chain trader.",
      checks: [],
      atRisk: null,
    };
  }
  const s = v.status;
  const st = onOff(v);
  const killed = v.killFile || !!s?.kill;
  const old = nowMs - v.nowMs > STALE_MS;
  const checks: Check[] = [
    { label: "Trader started on the server", ok: v.running && !!s },
    { label: "Owner's written confirmation in place", ok: s ? s.ack?.mode != null : null },
    { label: "Kill switch off", ok: !killed },
    { label: "Every other gate open", ok: s ? s.on : null },
  ];
  const daily = s?.limits?.maxDailyLossUsd;
  return {
    ...base,
    level: old ? "unknown" : st.level === "ok" ? "live" : st.level === "off" ? "off" : "attention",
    state: old ? `Last read ${ago(nowMs - v.nowMs)} ago` : st.label,
    detail: old
      ? "The page has not heard from the on-chain trader for a while. What it showed last may no longer be true."
      : st.level === "ok"
        ? "It swaps coins in the wallet within its limits."
        : s?.gate[0] ?? "It does not trade.",
    checks,
    atRisk:
      s?.totalUsd != null && s.totalUsd > 0
        ? `The wallet is worth ${usdEur(s.totalUsd, v.eurUsd)}: count all of it as at risk.${daily != null ? ` At most ${usdEur(daily, v.eurUsd)} lost a day.` : ""}`
        : null,
  };
}

const SERVER: Part = {
  key: "server",
  name: "Server books (Hyperliquid, Coinbase)",
  level: "unknown",
  state: "Not shown in this app",
  badge: "On the server",
  detail:
    "These run on the lab server under the owner's own gates (a written confirmation, a key that cannot withdraw, an account cap) and post their cards to Telegram. This app cannot see or change them.",
  checks: [],
  atRisk:
    "At most the money in those accounts, which the code caps at 250 USD (Hyperliquid) and 120 USD (Coinbase). Each stops for good 20 % below its start and closes everything after an 8 % loss in a day.",
  stop: { label: "A GO_FLAT file on the server closes every position", page: null },
};

/** A server part the app cannot reach at all: no backend connected. */
function unreachable(p: Part): Part {
  return {
    ...p,
    level: "off",
    state: "Not connected",
    detail: "This app is not connected to the server where it runs, so it cannot see it or start it.",
    checks: [],
    atRisk: null,
  };
}

/** The page's answer to "is real money trading now?", from what this app can read. */
export function realMoneyStatus(i: StatusInput): Overview {
  const alone = i.engine.mode === "none";
  const pf = pumpfunPart(i.pumpfun, i.nowMs);
  const oc = onchainPart(i.onchain, i.nowMs);
  const parts = [enginePart(i.engine), alone && !i.pumpfun.v ? unreachable(pf) : pf, alone && !i.onchain.v ? unreachable(oc) : oc, SERVER];
  if (alone && !i.pumpfun.v && !i.onchain.v) {
    return {
      level: "not",
      title: "This app trades practice money only",
      sub: "It is not connected to an engine or the server, so nothing it does can reach an exchange or a wallet.",
      parts,
    };
  }
  const seen = parts.filter((p) => p.key !== "server");
  const live = seen.filter((p) => p.level === "live");
  const unknown = seen.filter((p) => p.level === "unknown");
  if (live.length) {
    return {
      level: "live",
      title: "Real money is trading now",
      sub: `${live.map((p) => p.name).join(", ")}. Each one can lose money; the limits and the way to stop it are below.`,
      parts,
    };
  }
  // Still loading is not the same as broken: only a part that answered with an error or old data "could not be read".
  const reading = [!i.pumpfun.v && !i.pumpfun.err ? pf : null, !i.onchain.v && !i.onchain.err ? oc : null].filter((p): p is Part => p !== null);
  if (unknown.length && unknown.every((p) => reading.includes(p))) {
    return {
      level: "unknown",
      title: "Checking for real money",
      sub: `Still reading: ${unknown.map((p) => p.name).join(" and ")}.`,
      parts,
    };
  }
  if (unknown.length) {
    return {
      level: "unknown",
      title: "No real money trading that this app can see",
      sub: `${unknown.map((p) => p.name).join(" and ")} could not be read just now, so this is not certain.`,
      parts,
    };
  }
  return {
    level: "not",
    title: "No real money is trading from this app",
    sub: "Everything here is practice money until every point of a part below is met.",
    parts,
  };
}

const PART_TONE: Record<PartLevel, ChipTone> = { live: "bad", attention: "warn", off: "neutral", unknown: "neutral" };
// i18n: words
const PART_WORD: Record<PartLevel, string> = { live: "Real money", attention: "Check", off: "Off", unknown: "Unknown" };

function CheckRow({ c }: { c: Check }) {
  const Icon = c.ok === true ? CheckCircle2 : c.ok === false ? XCircle : CircleDashed;
  return (
    <li className={`flex items-start gap-2 text-[13px] leading-snug ${c.ok ? "text-ink" : "text-muted"}`}>
      <Icon size={15} aria-hidden className={`mt-px shrink-0 ${c.ok ? "text-up" : "text-faint"}`} />
      <span className="min-w-0">{c.label}</span>
      <span className="sr-only">{c.ok === true ? _t(": met") : c.ok === false ? _t(": open") : _t(": not known")}</span>
    </li>
  );
}

function PartRow({ p }: { p: Part }) {
  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="min-w-0 flex-1 text-[15px] font-semibold text-ink">{p.name}</h3>
        <Badge tone={PART_TONE[p.level]}>{p.badge ?? PART_WORD[p.level]}</Badge>
      </div>
      <p className="mt-0.5 text-[13px] font-medium text-ink">{p.state}</p>
      <p className="mt-0.5 text-[13px] leading-relaxed text-muted">{p.detail}</p>
      {p.checks.length > 0 && (
        <div className="mt-2">
          <p className="text-[12px] font-semibold uppercase tracking-wide text-faint">Needed before it trades real money</p>
          <ul className="mt-1.5 space-y-1">
            {p.checks.map((c) => (
              <CheckRow key={c.label} c={c} />
            ))}
          </ul>
        </div>
      )}
      {p.atRisk && (
        <p className="mt-2 text-[13px] leading-relaxed text-ink">
          <span className="font-semibold">Most it can lose: </span>
          {p.atRisk}
        </p>
      )}
      <p className="mt-2 text-[13px]">
        <span className="font-semibold text-ink">To stop it: </span>
        {p.stop.page ? (
          <button type="button" onClick={() => openPage(p.stop.page as PageId)} className="inline-flex items-center gap-0.5 font-semibold text-accent hover:underline">
            {p.stop.label} <ChevronRight size={13} aria-hidden />
          </button>
        ) : (
          <span className="text-muted">{p.stop.label} (the owner, on the server).</span>
        )}
      </p>
    </li>
  );
}

/** The status card itself. */
export function RealMoneyStatusCard({ o }: { o: Overview }) {
  const look = {
    live: { box: "border-down/40 bg-down/[0.06]", dot: "bg-down", title: "text-down" },
    not: { box: "border-line bg-surface", dot: "bg-up", title: "text-ink" },
    unknown: { box: "border-warn/40 bg-warn/[0.06]", dot: "bg-warn", title: "text-ink" },
  }[o.level];
  return (
    <section aria-label="Is real money trading now" className={`rounded-card border p-4 ${look.box}`}>
      <div className="flex items-start gap-3">
        <span aria-hidden className={`mt-2 h-2.5 w-2.5 shrink-0 rounded-full ${look.dot}`} />
        <div className="min-w-0">
          <h2 className={`text-[20px] font-bold leading-tight tracking-tight ${look.title}`} data-testid="realmoney-status">
            {o.title}
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-muted">{o.sub}</p>
        </div>
      </div>
      <ul className="mt-4 divide-y divide-line">
        {o.parts.map((p) => (
          <PartRow key={p.key} p={p} />
        ))}
      </ul>
    </section>
  );
}

/** Plain words for what this page says. */
export const WORDS: [string, string][] = [
  ["Real money", "Money in an exchange account or wallet that is yours. A loss here is a real loss."],
  ["Practice money (paper)", "Simulated money. Orders are only pretended, nothing leaves Chartaurus."],
  ["Paper endpoint", "The exchange's own test account (Alpaca paper): real orders, play money."],
  ["Dry run", "Orders are worked out and written down but never sent."],
  ["Arm live", "Your switch that lets orders reach a real exchange. You type a phrase to set it, on the Orders page for orders by hand or on the Live page; disarming stops new orders but closes nothing."],
  ["Kill switch", "Stops all new buying at once. The engine leaves open positions to you and their rules; the pump.fun bot also sells what it holds."],
  ["Loss rule (floor)", "The value at which an autopilot stops and sells everything, unless you switched the selling off."],
  [_t("Fill"), "An order that actually went through at the exchange, at the price shown."],
  ["P&L", "Profit and loss: what was made or lost, after fees."],
  ["GO_FLAT", "A file the owner puts on the server: the server books close every position and open nothing new."],
];

export function WordsCard() {
  return (
    <Card title="Words on this page">
      <dl className="divide-y divide-line">
        {WORDS.map(([w, d]) => (
          <div key={w} className="grid gap-0.5 py-2.5 first:pt-0 last:pb-0 sm:grid-cols-[11rem_1fr] sm:gap-4">
            <dt className="text-[13px] font-semibold text-ink">{w}</dt>
            <dd className="text-[13px] leading-relaxed text-muted">{d}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
