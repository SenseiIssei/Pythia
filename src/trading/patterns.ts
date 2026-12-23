// Chart patterns found elsewhere and shown here. The chart only draws what it
// is handed; it does not look for patterns itself. docs/DAYTRADING.md has the
// format. Anything malformed is dropped, so a bad file cannot break the chart.

export interface PatternPoint {
  /** ms since 1970 (UTC). */
  t: number;
  p: number;
}

export interface PatternLine {
  a: PatternPoint;
  b: PatternPoint;
  /** What the line is: "neckline", "support", "resistance". */
  role: string | null;
}

export interface PatternMark {
  id: string;
  /** What a person reads: "Double bottom". */
  name: string;
  direction: "up" | "down" | "none";
  /** Complete by its own rule, or still forming (drawn dashed). */
  complete: boolean;
  start: number;
  end: number;
  /** The turning points in order; joined by a line. */
  points: PatternPoint[];
  lines: PatternLine[];
  /** How often this kind worked in the tests, with the number of cases; null when nobody measured it. */
  tested: { cases: number; hitRate: number | null; note: string | null } | null;
}

export const MAX_PATTERNS = 50;

const num = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);
const text = (x: unknown, max: number): string | null => (typeof x === "string" && x.trim() ? x.trim().slice(0, max) : null);

function point(raw: unknown): PatternPoint | null {
  const r = raw as { t?: unknown; p?: unknown } | null;
  const t = num(r?.t);
  const p = num(r?.p);
  return t != null && p != null && p > 0 ? { t, p } : null;
}

export function parsePatterns(raw: unknown): PatternMark[] {
  const list = Array.isArray(raw) ? raw : (raw as { patterns?: unknown } | null)?.patterns;
  if (!Array.isArray(list)) return [];
  const out: PatternMark[] = [];
  for (const r of list as Record<string, unknown>[]) {
    if (out.length >= MAX_PATTERNS) break;
    const name = text(r?.name, 60);
    const points = (Array.isArray(r?.points) ? r.points.slice(0, 20) : []).map(point).filter((p): p is PatternPoint => p != null);
    if (!name || points.length === 0) continue;
    const lines = (Array.isArray(r.lines) ? (r.lines as Record<string, unknown>[]).slice(0, 6) : []).flatMap((l) => {
      const a = point(l?.a);
      const b = point(l?.b);
      return a && b ? [{ a, b, role: text(l.role, 30) }] : [];
    });
    const te = r.tested as Record<string, unknown> | null | undefined;
    const cases = num(te?.cases);
    const hit = num(te?.hitRate);
    out.push({
      id: text(r.id, 80) ?? `${name}:${points[0].t}`,
      name,
      direction: r.direction === "up" || r.direction === "down" ? r.direction : "none",
      complete: r.complete === true,
      start: num(r.start) ?? points[0].t,
      end: num(r.end) ?? points[points.length - 1].t,
      points,
      lines,
      tested: cases != null ? { cases, hitRate: hit != null && hit >= 0 && hit <= 1 ? hit : null, note: text(te?.note, 200) } : null,
    });
  }
  return out;
}
