// The lab's write-ups: the list as it was when the app was built, newer copies
// from the engine on top (GET /api/lab/studies), and the text of one study when
// somebody opens it (scripts/studies-plugin.ts makes the files).

import { buildStudies, studyFacts, type StudyFacts, type StudyIndex, type StudyView } from "./studies";

export interface StudyDesk {
  studies: StudyView[];
  has: (name: string) => boolean;
}

/** The engine's copies change once a day at most; read again no sooner. */
const SERVED_MS = 10 * 60_000;

const bundled = (): Promise<StudyIndex> => import("virtual:study-index").then((m) => m.default);

let served = new Map<string, { markdown: string; facts: StudyFacts }>();
let askedAt = 0;
let desk: StudyDesk | null = null;

/**
 * Every study. `ask` reads the engine's copies; without `now` it is asked again
 * only after ten minutes. The same object comes back while nothing changed, so
 * a page that polls does not draw again.
 */
export async function studyDesk(ask?: () => Promise<{ name: string; markdown: string }[]>, now = false): Promise<StudyDesk> {
  if (ask && (now || !askedAt || Date.now() - askedAt >= SERVED_MS)) {
    const list = await ask().catch(() => null);
    if (list) {
      askedAt = Date.now();
      const next = new Map<string, { markdown: string; facts: StudyFacts }>();
      for (const { name, markdown } of list) {
        if (!markdown.trim()) continue;
        const old = served.get(name);
        next.set(name, old?.markdown === markdown ? old : { markdown, facts: studyFacts(markdown, name) });
      }
      if (next.size !== served.size || [...next].some(([n, s]) => served.get(n) !== s)) {
        served = next;
        desk = null;
      }
    }
  }
  if (!desk) {
    const index = await bundled();
    const facts = { ...index.facts };
    for (const [name, s] of served) facts[name] = s.facts;
    desk = { studies: buildStudies(index.table, facts), has: (name) => name in facts };
  }
  return desk;
}

/** The text of one write-up. */
export async function studyText(name: string): Promise<string> {
  const own = served.get(name);
  if (own) return own.markdown;
  const index = await bundled();
  const file = index.files[index.inPack[name]];
  if (!file) throw new Error("There is no write-up with this name.");
  const r = await fetch(`${import.meta.env.BASE_URL}${file}`);
  if (!r.ok) throw new Error("The write-up could not be read.");
  return ((await r.json()) as Record<string, string>)[name] ?? "";
}
