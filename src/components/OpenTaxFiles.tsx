// Opening the exchanges' files, shared by Tax files and Portfolio. The files
// stay in the memory of the page that opened them.

import { _t } from "../i18n/t";
import { useRef, useState, type ReactNode } from "react";
import { FileUp, Trash2 } from "lucide-react";
import { Button, List, Notice } from "../design";
import { More, Row, plural } from "../pagekit";
import { serverUrl } from "../engine/serverEngine";
import { fmtDay, fmtNumber } from "../lib/intl";
import { useKeepOpen } from "../keepOpen";
import { liveMode } from "../live";
import { MAX_FILE } from "../trading/journalImport";
import { FileProblem, MAX_ROWS, readTaxFile, type Clock, type TaxFile } from "../trading/taxFiles";

/** Chartaurus's own record, told apart from a CoinTracking file by this. */
const OWN = "Chartaurus's record";

export const day = (t: number) => fmtDay(t, undefined, { day: "numeric", month: "short", year: "numeric" });

async function ownRecord(): Promise<string> {
  if (liveMode() === "native") {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<string>("tax_export", { cointracking: true });
  }
  const r = await fetch(`${serverUrl()}/api/tax?format=cointracking`);
  if (!r.ok) throw new Error(`The server answered with ${r.status}.`);
  return r.text();
}

export interface TaxDesk {
  files: TaxFile[];
  problems: string[];
  busy: boolean;
  /** Whose clock a CoinTracking file is on, if there is one. */
  clock: Clock | undefined;
  hasOwn: boolean;
  open: (list: File[]) => Promise<void>;
  addOwn: () => Promise<void>;
  remove: (f: TaxFile) => void;
  setClock: (c: Clock) => void;
}

export function useTaxFiles(): TaxDesk {
  const [files, setFiles] = useState<TaxFile[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  useKeepOpen(busy || files.length > 0);
  const clock = files.find((f) => f.format === "CoinTracking")?.clock;

  const add = (next: TaxFile[], bad: string[]) => {
    const all = [...files];
    for (const f of next) {
      if (all.reduce((n, x) => n + x.rows.length, f.rows.length) > MAX_ROWS) bad.push(`${f.name}: more than ${fmtNumber(MAX_ROWS, "en-US")} rows together. Look at the years one after the other.`);
      else all.push(clock && f.format === "CoinTracking" ? { ...f, clock } : f);
    }
    setFiles(all);
    setProblems(bad);
  };

  return {
    files,
    problems,
    busy,
    clock,
    hasOwn: files.some((f) => f.format === OWN),
    open: async (list) => {
      if (!list.length) return;
      setBusy(true);
      const next: TaxFile[] = [];
      const bad: string[] = [];
      for (const f of list) {
        if (f.size > MAX_FILE) bad.push(`${f.name}: larger than 10 MB. Export it year by year.`);
        else {
          try {
            next.push(readTaxFile(f.name, await f.text()));
          } catch (e) {
            bad.push(`${f.name}: ${e instanceof FileProblem ? e.message : "This file could not be read."}`);
          }
        }
      }
      add(next, bad);
      setBusy(false);
    },
    addOwn: async () => {
      setBusy(true);
      try {
        add([{ ...readTaxFile("Chartaurus's own fills", await ownRecord()), format: OWN, clock: "berlin" }], []);
      } catch (e) {
        setProblems([e instanceof FileProblem ? "Chartaurus has not recorded any real fills yet. Practice trades are never in the record." : `Chartaurus's record could not be read. ${e instanceof Error ? e.message : String(e)}`]);
      }
      setBusy(false);
    },
    remove: (f) => setFiles(files.filter((x) => x !== f)),
    setClock: (c) => setFiles(files.map((f) => (f.format === "CoinTracking" ? { ...f, clock: c } : f))),
  };
}

export function OpenFiles({ desk }: { desk: TaxDesk }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <div className="flex flex-wrap gap-2">
        <Button variant={desk.files.length ? "secondary" : "primary"} icon={FileUp} disabled={desk.busy} onClick={() => input.current?.click()}>
          {desk.busy ? "Reading" : desk.files.length ? "Add more files" : "Open CSV files"}
        </Button>
        {liveMode() !== "none" && !desk.hasOwn && (
          <Button variant="secondary" disabled={desk.busy} onClick={() => void desk.addOwn()}>
            Add Chartaurus's own fills
          </Button>
        )}
      </div>
      <input
        ref={input}
        type="file"
        multiple
        accept=".csv,.txt,.tsv,text/csv"
        aria-label="CSV files"
        className="hidden"
        onChange={(e) => {
          const list = [...(e.target.files ?? [])];
          e.target.value = "";
          void desk.open(list);
        }}
      />
    </>
  );
}

export function WhichFiles() {
  const line = (who: string, what: ReactNode) => (
    <li>
      <span className="text-ink">{who}:</span> {what}
    </li>
  );
  return (
    <More title="Which files it reads">
      <ul className="list-disc space-y-1.5 ps-5 text-[14px] leading-relaxed text-muted">
        {line("Binance", "the statement called Transaction History. The list of spot trades works too, but it has no deposits and no rewards.")}
        {line("Kraken", "the ledger, not the trades. Its running balances let Chartaurus prove that rows are missing.")}
        {line("Coinbase and Bitpanda", "the transaction history.")}
        {line("CoinTracking", "its import form and its own export.")}
        {line(_t("Others"), "any list of buys and sells with market, side, time, price and quantity.")}
        <li>Futures, perps and margin are not worked out: there no coins change hands. Tokens moved by a wallet of your own are not in any exchange's file.</li>
      </ul>
    </More>
  );
}

export function FileProblems({ problems }: { problems: string[] }) {
  if (!problems.length) return null;
  return (
    <Notice tone="warning" title={problems.length === 1 ? "One file was not added" : `${problems.length} files were not added`}>
      {problems.map((p) => (
        <p key={p} className="break-words">
          {p}
        </p>
      ))}
    </Notice>
  );
}

/** The open files, each with a way to take it out. `onEmpty` runs instead when the last one goes, so the page can let go of all rows. */
export function FileList({ desk, onEmpty }: { desk: TaxDesk; onEmpty: () => void }) {
  return (
    <List>
      {desk.files.map((f, i) => (
        <Row
          key={i}
          label={<span className="break-all">{f.name}</span>}
          sub={`${f.format}, ${day(f.rows[0].t)} to ${day(f.rows[f.rows.length - 1].t)}`}
          value={
            <span className="inline-flex items-center gap-2">
              {plural(f.rows.length, "entry", "entries")}
              <button type="button" aria-label={`Remove ${f.name}`} className="grid size-10 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-ink" onClick={() => (desk.files.length === 1 ? onEmpty() : desk.remove(f))}>
                <Trash2 size={16} aria-hidden />
              </button>
            </span>
          }
        />
      ))}
    </List>
  );
}
