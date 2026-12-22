// The research catalog: every study and paper book in plain words (research/lab/catalog/*.json, shipped with the
// app as one lazy chunk), joined with the books' live numbers from the lab job `catalog`
// (reports/catalog/latest.json, GET /api/lab/catalog, desktop: the `lab_catalog` command). Without that report
// the forward report's rows stand in, without the BTC comparison. Read only.

import { invoke } from "@tauri-apps/api/core";
import { liveMode } from "./live";
import { serverUrl } from "./engine/serverEngine";
import type { ForwardReport } from "./lab";

export type Venue = "coinbase" | "alpaca" | "hyperliquid" | "kraken" | "other";
export type CatalogStatus = "paper" | "paused" | "failed" | "stopped" | "passed_unconfirmed" | "tool";

export interface CatalogEntry {
  id: string;
  kind: "book" | "study";
  venue: Venue;
  title: string;
  what: string;
  status: CatalogStatus;
  verdict: string;
  source: string;
}

/** One book's live numbers (snake_case, as the lab job writes them). */
export interface LiveRow {
  id: string;
  label: string;
  since: string | null;
  last: string | null;
  days: number | null;
  return_pct: number | null;
  max_dd_pct?: number | null;
  btc_pct: number | null;
  status: string | null;
  sentence: string | null;
  paused: string | null;
  stale: boolean;
}

export interface CatalogReport {
  updated_ms: number;
  forward_ms: number | null;
  forward_stale: boolean;
  headline: string;
  live: LiveRow[];
  gaps: { studies: string[]; books: string[] };
}

const files = import.meta.glob<CatalogEntry[]>("../research/lab/catalog/*.json", { import: "default" });

/** Every catalog entry the app was built with, in file order. */
export async function bundledCatalog(): Promise<CatalogEntry[]> {
  const parts = await Promise.all(Object.values(files).map((load) => load().catch(() => [] as CatalogEntry[])));
  return parts.flat().filter((e) => e && typeof e.id === "string");
}

/** The live part from the lab machine; null without an engine or before the job's first run. */
export async function labCatalog(): Promise<CatalogReport | null> {
  switch (liveMode()) {
    case "native":
      return invoke<CatalogReport | null>("lab_catalog");
    case "server": {
      const r = await fetch(`${serverUrl()}/api/lab/catalog`, { cache: "no-store" });
      if (r.status === 404) return null;
      if (!r.ok) throw new Error(`backend answered ${r.status}`);
      const v = (await r.json()) as CatalogReport | null;
      return v && Array.isArray(v.live) ? v : null;
    }
    default:
      return null;
  }
}

/** The forward report is daily; older than this, its numbers are not today's. */
export const FORWARD_STALE_MS = 36 * 3_600_000;

/** The live rows: the catalog job's when it has run, else the forward report's (no BTC, no pause flag). */
export function liveRows(report: CatalogReport | null, forward: ForwardReport | null): { rows: LiveRow[]; atMs: number | null } {
  if (report && report.live.length) return { rows: report.live, atMs: report.forward_ms ?? null };
  if (!forward) return { rows: [], atMs: null };
  return {
    atMs: forward.generatedMs || null,
    rows: forward.books.map((b) => ({
      id: b.name,
      label: b.label || b.name,
      since: b.since,
      last: null,
      days: b.days,
      return_pct: b.returnPct,
      btc_pct: null,
      status: b.status,
      sentence: b.sentence || null,
      paused: null,
      stale: false,
    })),
  };
}

export interface RunningBook {
  id: string;
  title: string;
  what: string | null;
  venue: Venue | null;
  source: string | null;
  live: LiveRow;
}

/** The books on paper now (not paused), best return first; the catalog's words where it has them. */
export function runningBooks(rows: LiveRow[], entries: CatalogEntry[]): RunningBook[] {
  const by = new Map(entries.filter((e) => e.kind === "book").map((e) => [e.id, e]));
  return rows
    .filter((r) => !r.paused)
    .map((r) => {
      const e = by.get(r.id);
      return { id: r.id, title: e?.title ?? r.label, what: e?.what ?? null, venue: e?.venue ?? null, source: e?.source ?? null, live: r };
    })
    .sort((a, b) => (b.live.return_pct ?? -Infinity) - (a.live.return_pct ?? -Infinity) || a.title.localeCompare(b.title));
}

/** Whether the numbers are not today's: the whole report is old, or this book had no new mark. */
export function isStale(row: LiveRow, atMs: number | null, now: number): boolean {
  return row.stale || atMs == null || now - atMs > FORWARD_STALE_MS;
}

export type ResultFilter = "all" | "paper" | "passed" | "failed" | "stopped" | "tool";
export type VenueFilter = "all" | Venue;

export const RESULT_OPTIONS: { id: ResultFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "paper", label: "On paper" },
  { id: "passed", label: "Passed, not confirmed" },
  { id: "failed", label: "Failed" },
  { id: "stopped", label: "Stopped or paused" },
  { id: "tool", label: "Tools and methods" },
];

export const VENUE_OPTIONS: { id: VenueFilter; label: string }[] = [
  { id: "all", label: "All venues" },
  { id: "coinbase", label: "Coinbase" },
  { id: "alpaca", label: "Alpaca" },
  { id: "hyperliquid", label: "Hyperliquid" },
  { id: "kraken", label: "Kraken" },
  { id: "other", label: "Other" },
];

/** The plain word and colour for a catalog status. */
export function statusBadge(s: CatalogStatus | string): { label: string; tone: "good" | "warn" | "bad" | "neutral" | "accent" } {
  switch (s) {
    case "paper":
      return { label: "on paper", tone: "accent" };
    case "passed_unconfirmed":
      return { label: "passed, not confirmed", tone: "good" };
    case "failed":
      return { label: "failed", tone: "bad" };
    case "paused":
      return { label: "paused", tone: "warn" };
    case "stopped":
      return { label: "stopped", tone: "neutral" };
    case "tool":
      return { label: "tool or method", tone: "neutral" };
    default:
      return { label: "not rated yet", tone: "neutral" };
  }
}

function resultOf(s: string): ResultFilter {
  switch (s) {
    case "paper":
      return "paper";
    case "passed_unconfirmed":
      return "passed";
    case "failed":
      return "failed";
    case "paused":
    case "stopped":
      return "stopped";
    case "tool":
      return "tool";
    default:
      return "all";
  }
}

/** The entries that match the venue, the result and every word of the search, in title order. */
export function filterCatalog(entries: CatalogEntry[], f: { venue: VenueFilter; result: ResultFilter; query: string }): CatalogEntry[] {
  const words = f.query.toLowerCase().split(/\s+/).filter(Boolean);
  return entries
    .filter((e) => f.venue === "all" || e.venue === f.venue)
    .filter((e) => f.result === "all" || resultOf(e.status) === f.result)
    .filter((e) => {
      if (!words.length) return true;
      const hay = `${e.title} ${e.what} ${e.verdict} ${e.id}`.toLowerCase();
      return words.every((w) => hay.includes(w));
    })
    .sort((a, b) => a.title.localeCompare(b.title));
}

/** How many entries each result filter would show (for the chips' counts). */
export function resultCounts(entries: CatalogEntry[]): Record<ResultFilter, number> {
  const out: Record<ResultFilter, number> = { all: entries.length, paper: 0, passed: 0, failed: 0, stopped: 0, tool: 0 };
  for (const e of entries) {
    const r = resultOf(e.status);
    if (r !== "all") out[r] += 1;
  }
  return out;
}

/** A row's key: a book and its study may share a name. */
export function entryKey(e: Pick<CatalogEntry, "kind" | "id">): string {
  return `${e.kind}-${e.id}`;
}

/** The write-up's name for an entry's source ("research/lab/results/x.md" gives "x"), or null for another kind of file. */
export function sourceStudy(source: string): string | null {
  const m = /^(?:research\/lab\/)?results\/([^/]+)\.md$/.exec(source);
  return m ? m[1] : null;
}
