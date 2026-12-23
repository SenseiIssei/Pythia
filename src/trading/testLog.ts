// How many settings of a strategy were tried on real candles, and how many of
// them were also held against the part kept back. Whoever tries fifty settings
// finds a lucky one, so the result page counts along. Only short fingerprints
// are kept, on this device.

const KEY = "pythia.backtest.tests.v1";
const STRATEGIES = 40;
const TESTS = 300;

interface Entry {
  tests: number[];
  looks: number[];
}
export type TestLog = Record<string, Entry>;

/** FNV-1a, 32 bit. */
export function fingerprint(settings: unknown): number {
  const text = JSON.stringify(settings);
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

const numbers = (v: unknown): number[] => (Array.isArray(v) ? v.filter((x): x is number => Number.isFinite(x)).slice(-TESTS) : []);

export function cleanLog(raw: unknown): TestLog {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
  return Object.fromEntries(
    Object.entries(raw)
      .slice(-STRATEGIES)
      .map(([id, e]) => [id, { tests: numbers(e?.tests), looks: numbers(e?.looks) }]),
  );
}

export function loadLog(): TestLog {
  try {
    return cleanLog(JSON.parse(localStorage.getItem(KEY) ?? "{}"));
  } catch {
    return {};
  }
}

/** Notes one test or one look; the same settings again count once. Returns the new log. */
export function note(strategy: string, kind: keyof Entry, print: number): TestLog {
  const { [strategy]: was = { tests: [], looks: [] }, ...rest } = loadLog();
  const entry = was[kind].includes(print) ? was : { ...was, [kind]: [...was[kind], print] };
  // The one used last goes to the end, so the oldest falls out first.
  const log = cleanLog({ ...rest, [strategy]: entry });
  try {
    localStorage.setItem(KEY, JSON.stringify(log));
  } catch {
    // Full or blocked: it counts for this visit only.
  }
  return log;
}
