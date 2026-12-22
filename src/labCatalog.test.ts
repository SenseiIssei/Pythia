import { describe, expect, it } from "vitest";
import {
  bundledCatalog,
  filterCatalog,
  isStale,
  liveRows,
  resultCounts,
  runningBooks,
  sourceStudy,
  statusBadge,
  FORWARD_STALE_MS,
  type CatalogEntry,
  type CatalogReport,
  type LiveRow,
} from "./labCatalog";
import type { ForwardReport } from "./lab";

const NOW = 1_800_000_000_000;

function entry(over: Partial<CatalogEntry>): CatalogEntry {
  return {
    id: "x",
    kind: "study",
    venue: "other",
    title: "X",
    what: "What x asked.",
    status: "failed",
    verdict: "No: 2 to 9 bps against 50 bps of fees.",
    source: "research/lab/results/x.md",
    ...over,
  };
}

function live(over: Partial<LiveRow>): LiveRow {
  return {
    id: "b",
    label: "b",
    since: "2026-12-01",
    last: "2026-12-21",
    days: 20,
    return_pct: 1,
    btc_pct: 5,
    status: "on_track",
    sentence: null,
    paused: null,
    stale: false,
    ...over,
  };
}

describe("the bundled catalog", () => {
  it("ships every entry with the fields the page needs", async () => {
    const all = await bundledCatalog();
    expect(all.length).toBeGreaterThan(50);
    for (const e of all) {
      expect(e.title.length).toBeLessThanOrEqual(40);
      expect(e.what.length).toBeLessThanOrEqual(160);
      expect(["coinbase", "alpaca", "hyperliquid", "kraken", "other"]).toContain(e.venue);
    }
    expect(new Set(all.map((e) => `${e.kind}:${e.id}`)).size).toBe(all.length);
  });
});

describe("liveRows", () => {
  const report: CatalogReport = {
    updated_ms: NOW,
    forward_ms: NOW - 1000,
    forward_stale: false,
    headline: "",
    live: [live({ id: "tsmom" })],
    gaps: { studies: [], books: [] },
  };
  it("takes the catalog job's rows when it has run", () => {
    expect(liveRows(report, null)).toEqual({ rows: report.live, atMs: NOW - 1000 });
  });
  it("falls back to the forward report without the BTC comparison", () => {
    const fwd = {
      generated: "",
      generatedMs: NOW - 5,
      verdict: "",
      autopilots: [],
      engine: null,
      books: [{ name: "hlp", label: "HLP vault", since: "2026-12-01", days: 21, returnPct: 0.4, status: "unknown", sentence: "s" }],
    } as unknown as ForwardReport;
    const r = liveRows(null, fwd);
    expect(r.atMs).toBe(NOW - 5);
    expect(r.rows[0]).toMatchObject({ id: "hlp", label: "HLP vault", return_pct: 0.4, btc_pct: null, paused: null, stale: false });
    expect(liveRows(null, null)).toEqual({ rows: [], atMs: null });
  });
});

describe("runningBooks", () => {
  it("leaves paused books out, uses the catalog's words and puts the best return first", () => {
    const rows = [live({ id: "a", return_pct: -2 }), live({ id: "b", return_pct: 7 }), live({ id: "c", paused: "2026-12-01" }), live({ id: "d", return_pct: null })];
    const r = runningBooks(rows, [entry({ id: "a", kind: "book", title: "Book A", venue: "coinbase" }), entry({ id: "b", title: "A study named b" })]);
    expect(r.map((x) => x.id)).toEqual(["b", "a", "d"]);
    expect(r[1]).toMatchObject({ title: "Book A", venue: "coinbase", source: "research/lab/results/x.md" });
    expect(r[0]).toMatchObject({ title: "b", venue: null, what: null });
  });
});

describe("isStale", () => {
  it("marks a book without a new mark, an old report and no report", () => {
    expect(isStale(live({}), NOW - 1000, NOW)).toBe(false);
    expect(isStale(live({ stale: true }), NOW - 1000, NOW)).toBe(true);
    expect(isStale(live({}), NOW - FORWARD_STALE_MS - 1, NOW)).toBe(true);
    expect(isStale(live({}), null, NOW)).toBe(true);
  });
});

describe("filterCatalog", () => {
  const all = [
    entry({ id: "a", title: "Spread", venue: "kraken", status: "failed", verdict: "No edge, 9 bps." }),
    entry({ id: "b", title: "Momentum", venue: "coinbase", status: "paper" }),
    entry({ id: "c", title: "Funding carry", venue: "hyperliquid", status: "passed_unconfirmed", what: "Collect perp funding." }),
    entry({ id: "d", title: "Audit", venue: "other", status: "tool" }),
    entry({ id: "e", title: "Old idea", venue: "other", status: "paused" }),
  ];
  it("filters by venue, result and every search word, in title order", () => {
    const f = (venue: string, result: string, query = "") => filterCatalog(all, { venue: venue as never, result: result as never, query }).map((e) => e.id);
    expect(f("all", "all")).toEqual(["d", "c", "b", "e", "a"]);
    expect(f("kraken", "all")).toEqual(["a"]);
    expect(f("all", "failed")).toEqual(["a"]);
    expect(f("all", "passed")).toEqual(["c"]);
    expect(f("all", "stopped")).toEqual(["e"]);
    expect(f("all", "all", "perp FUNDING")).toEqual(["c"]);
    expect(f("all", "all", "funding spread")).toEqual([]);
  });
  it("counts each result", () => {
    expect(resultCounts(all)).toEqual({ all: 5, paper: 1, passed: 1, failed: 1, stopped: 1, tool: 1 });
  });
});

describe("small helpers", () => {
  it("names the write-up and the badge", () => {
    expect(sourceStudy("research/lab/results/m4l.md")).toBe("m4l");
    expect(sourceStudy("research/lab/results/x.json")).toBeNull();
    expect(sourceStudy("results/x.json")).toBeNull();
    expect(statusBadge("failed")).toEqual({ label: "failed", tone: "bad" });
    expect(statusBadge("passed_unconfirmed").tone).toBe("good");
    expect(statusBadge("odd").label).toBe("not rated yet");
  });
});
