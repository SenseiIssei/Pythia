// One place for the files of every exchange: reads them, says what does not add
// up, and writes one file for a tax tool. The reading is in trading/taxFiles.ts,
// the check in trading/taxCheck.ts. The files are never stored or sent.

import { useMemo, useRef, useState, type ReactNode } from "react";
import { FileDown, FileUp, Trash2 } from "lucide-react";
import { Button, Card, List, Notice, Page, Segmented } from "../design";
import { KeyStats, More, Row, Section, plural } from "../pagekit";
import { serverUrl } from "../engine/serverEngine";
import { fmtDay, fmtNumber } from "../lib/intl";
import { liveMode } from "../live";
import { MAX_FILE } from "../trading/journalImport";
import { checkFiles, toTaxCsv, type CoinGap, type TaxCheck } from "../trading/taxCheck";
import { FileProblem, MAX_ROWS, readTaxFile, type Clock, type TaxFile, type TaxRow } from "../trading/taxFiles";

/** Pythia's own record, told apart from a CoinTracking file by this. */
const OWN = "Pythia's record";
/** Lines shown of a long list. */
const LINES = 40;

const day = (t: number) => fmtDay(t, undefined, { day: "numeric", month: "short", year: "numeric" });
const amount = (x: number) => fmtNumber(x, "en-US", { maximumSignificantDigits: 8 });

async function ownRecord(): Promise<string> {
  if (liveMode() === "native") {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<string>("tax_export", { cointracking: true });
  }
  const r = await fetch(`${serverUrl()}/api/tax?format=cointracking`);
  if (!r.ok) throw new Error(`The server answered with ${r.status}.`);
  return r.text();
}

export function Tax() {
  // A fresh desk lets go of every row; emptying the list would keep the last one in memory.
  const [desk, setDesk] = useState(0);
  return <Desk key={desk} onClear={() => setDesk(desk + 1)} />;
}

function Desk({ onClear }: { onClear: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<TaxFile[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const check = useMemo(() => (files.length ? checkFiles(files) : null), [files]);
  const clock = files.find((f) => f.format === "CoinTracking")?.clock;
  const hasOwn = files.some((f) => f.format === OWN);

  const add = (next: TaxFile[], bad: string[]) => {
    const all = [...files];
    for (const f of next) {
      if (all.reduce((n, x) => n + x.rows.length, f.rows.length) > MAX_ROWS) bad.push(`${f.name}: more than ${fmtNumber(MAX_ROWS, "en-US")} rows together. Look at the years one after the other.`);
      else all.push(clock && f.format === "CoinTracking" ? { ...f, clock } : f);
    }
    setFiles(all);
    setProblems(bad);
  };

  const open = async (list: File[]) => {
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
  };

  const addOwn = async () => {
    setBusy(true);
    try {
      add([{ ...readTaxFile("Pythia's own fills", await ownRecord()), format: OWN, clock: "berlin" }], []);
    } catch (e) {
      setProblems([e instanceof FileProblem ? "Pythia has not recorded any real fills yet. Practice trades are never in the record." : `Pythia's record could not be read. ${e instanceof Error ? e.message : String(e)}`]);
    }
    setBusy(false);
  };

  const save = (rows: TaxRow[]) => {
    const url = URL.createObjectURL(new Blob([toTaxCsv(rows)], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "pythia-tax-utc.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  };

  return (
    <Page title="Tax files" subtitle="Put the files of all your exchanges together, see what is missing, and save one file for your tax tool or adviser.">
      <Card>
        <div className="space-y-3">
          <p className="text-[15px] leading-relaxed text-muted">
            Export the full history as a CSV file at every exchange you ever used, from the first day on, and open the files here together. They stay on this device and are forgotten when you close Pythia.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button variant={files.length ? "secondary" : "primary"} icon={FileUp} disabled={busy} onClick={() => input.current?.click()}>
              {busy ? "Reading" : files.length ? "Add more files" : "Open CSV files"}
            </Button>
            {liveMode() !== "none" && !hasOwn && (
              <Button variant="secondary" disabled={busy} onClick={() => void addOwn()}>
                Add Pythia's own fills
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
              void open(list);
            }}
          />
          <More title="Which files it reads">
            <ul className="list-disc space-y-1.5 pl-5 text-[14px] leading-relaxed text-muted">
              <li>
                <span className="text-ink">Binance:</span> the statement called Transaction History. The list of spot trades works too, but it has no deposits and no rewards.
              </li>
              <li>
                <span className="text-ink">Kraken:</span> the ledger, not the trades. Its running balances let Pythia prove that rows are missing.
              </li>
              <li>
                <span className="text-ink">Coinbase and Bitpanda:</span> the transaction history.
              </li>
              <li>
                <span className="text-ink">CoinTracking:</span> its import form and its own export.
              </li>
              <li>
                <span className="text-ink">Others:</span> any list of buys and sells with market, side, time, price and quantity.
              </li>
              <li>Futures, perps and margin are not worked out: there no coins change hands. Tokens moved by a wallet of your own are not in any exchange's file.</li>
            </ul>
          </More>
        </div>
      </Card>

      {problems.length > 0 && (
        <Notice tone="warning" title={problems.length === 1 ? "One file was not added" : `${problems.length} files were not added`}>
          {problems.map((p) => (
            <p key={p} className="break-words">
              {p}
            </p>
          ))}
        </Notice>
      )}

      {check && (
        <>
          <Result check={check} files={files} />
          <Section title="Files" right={<Button variant="secondary" size="sm" onClick={onClear}>Remove all</Button>}>
            <List>
              {files.map((f, i) => (
                <Row
                  key={i}
                  label={<span className="break-all">{f.name}</span>}
                  sub={`${f.format}, ${day(f.rows[0].t)} to ${day(f.rows[f.rows.length - 1].t)}`}
                  value={
                    <span className="inline-flex items-center gap-2">
                      {plural(f.rows.length, "entry", "entries")}
                      <button type="button" aria-label={`Remove ${f.name}`} className="grid size-10 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-ink" onClick={() => (files.length === 1 ? onClear() : setFiles(files.filter((x) => x !== f)))}>
                        <Trash2 size={16} aria-hidden />
                      </button>
                    </span>
                  }
                />
              ))}
            </List>
            {clock && (
              <div className="mt-3 space-y-2">
                <p className="text-[14px] text-muted">The CoinTracking file does not say whose clock its times are on:</p>
                <Segmented<Clock>
                  label="Times in the CoinTracking file"
                  value={clock}
                  onChange={(c) => setFiles(files.map((f) => (f.format === "CoinTracking" ? { ...f, clock: c } : f)))}
                  options={[
                    { id: "local", label: "My local time" },
                    { id: "utc", label: "UTC" },
                  ]}
                />
              </div>
            )}
          </Section>
          <Section title="One file for your tax tool">
            <div className="space-y-3">
              <p className="text-[15px] leading-relaxed text-muted">
                {plural(check.rows.length - check.unclear.length, "entry", "entries")} in the form CoinTracking reads.
                {check.unclear.length > 0 && ` ${plural(check.unclear.length, "unclear entry", "unclear entries")} not in it: add them by hand there.`} All times are UTC: choose UTC when the tool asks for the time zone.
              </p>
              <Button icon={FileDown} disabled={check.rows.length === check.unclear.length} onClick={() => save(check.rows)}>
                Save the CSV file
              </Button>
            </div>
          </Section>
        </>
      )}

      <Card>
        <More title="What this page does not do">
          <div className="space-y-2.5 text-[14px] leading-relaxed text-muted">
            <p>It works out no gains and no tax, and it gives no tax advice. Rules differ by country and change; a tax tool or an adviser does that part, with the price in your currency at the time of each trade.</p>
            <p>A check without findings means that the files fit together. It cannot know about an exchange whose file you did not open. Compare what is left of each coin with your accounts.</p>
            <p>The words for income in the file (staking, interest, bonus) are only a sorting by what the exchange called it. Look over them in your tax tool.</p>
          </div>
        </More>
      </Card>
    </Page>
  );
}

function Finding({ title, children, lines, note }: { title: string; children: ReactNode; lines?: string[]; note?: boolean }) {
  return (
    <Notice tone={note ? "info" : "warning"} title={title}>
      <p>{children}</p>
      {lines && lines.length > 0 && (
        <More title={lines.length > LINES ? `The first ${LINES} of ${lines.length}` : "Show them"}>
          <ul className="space-y-1 text-[14px] leading-snug">
            {lines.slice(0, LINES).map((l, i) => (
              <li key={i} className="break-words">
                {l}
              </li>
            ))}
          </ul>
        </More>
      )}
    </Notice>
  );
}

const gapLine = (what: string) => (g: CoinGap) => `${amount(g.amount)} ${g.coin} ${what}, ${plural(g.count, "time")}, first on ${day(g.first)} at ${g.places.join(", ")}`;

function Result({ check: c, files }: { check: TaxCheck; files: TaxFile[] }) {
  const unreadable = files.reduce((n, f) => n + f.unreadable, 0);
  const starts = c.jumps.filter((j) => j.start);
  const holes = c.jumps.filter((j) => !j.start);
  const inside = files.reduce((n, f) => n + Object.values(f.inside).reduce((a, b) => a + b, 0), 0);
  const open = [c.doubled, c.short, starts, holes, c.unclear, c.arrived].filter((l) => l.length > 0).length + (unreadable > 0 ? 1 : 0);
  const from = c.rows[0].t;
  const to = c.rows[c.rows.length - 1].t;
  return (
    <>
      <KeyStats
        items={[
          { label: "To look at", value: open === 0 ? "Nothing found" : plural(open, "point"), tone: open ? "warn" : "plain", sub: open ? "Each one is explained below" : "The files fit together. That does not prove they are complete" },
          { label: "Entries", value: fmtNumber(c.rows.length, "en-US"), sub: `${day(from)} to ${day(to)}` },
          { label: "Places", value: String(c.places.length), sub: c.places.map((p) => p.place).slice(0, 4).join(", ") },
        ]}
      />
      {c.doubled.length > 0 && (
        <Finding title="Trades are counted twice" lines={c.doubled.map((d) => `${d.place}: ${d.formats.join(" and ")}`)}>
          Two different kinds of files cover the same time at the same exchange. Keep only one of them, the one with deposits and rewards in it.
        </Finding>
      )}
      {c.short.length > 0 && (
        <Finding title={`Purchases are missing for ${plural(c.short.length, "coin")}`} lines={c.short.map(gapLine("too much left"))}>
          More was sold or sent away than these files ever show coming in. Usually a file of an earlier year or of another exchange is missing. Without the purchase a tax tool may count the whole sale as gain.
        </Finding>
      )}
      {starts.length > 0 && (
        <Finding title="The Kraken file does not start at the beginning" lines={starts.map((j) => `${j.coin}, ${day(j.t)}`)}>
          There was already something in the account before the first row. Export the ledger from the day the account was opened.
        </Finding>
      )}
      {holes.length > 0 && (
        <Finding title="Rows are missing inside the Kraken file" lines={holes.map((j) => `${j.coin}, before ${day(j.t)}`)}>
          The balance changes without a row that explains it. Export that time again.
        </Finding>
      )}
      {c.arrived.length > 0 && (
        <Finding title={`Coins came from somewhere else: ${c.arrived.slice(0, 5).map((g) => g.coin).join(", ")}${c.arrived.length > 5 ? " and more" : ""}`} lines={c.arrived.map(gapLine("came in"))}>
          These files show the deposit, but not where the coins were bought. Open the file of that place too, or note the purchase in your tax tool.
        </Finding>
      )}
      {c.unclear.length > 0 && (
        <Finding title={`${plural(c.unclear.length, "entry is", "entries are")} unclear`} lines={c.unclear.map((r) => `${day(r.t)}, ${r.place}: ${r.type}, ${r.got > 0 ? `${amount(r.got)} ${r.gotCoin} in` : `${amount(r.gave)} ${r.gaveCoin} out`}`)}>
          The file does not say enough about them, so Pythia does not guess. They are not in the saved file and have to be added by hand.
        </Finding>
      )}
      {unreadable > 0 && (
        <Finding title={`${plural(unreadable, "row")} could not be read`} lines={files.filter((f) => f.unreadable > 0).map((f) => `${f.name}: ${plural(f.unreadable, "row")}`)}>
          No date, no amount, or cut off. Look into the file if you did not expect that.
        </Finding>
      )}
      {c.left.length > 0 && (
        <Finding note title="Coins were sent away" lines={c.left.map(gapLine("sent"))}>
          No opened file shows them arriving. If that was a wallet of your own, nothing is wrong; tell your tax tool so. If you paid or gave something away, it has to know that as well.
        </Finding>
      )}
      {c.quiet.length > 0 && (
        <Finding note title="Long quiet stretches" lines={c.quiet.map((q) => `${q.place}: nothing from ${day(q.from)} to ${day(q.to)}`)}>
          More than 90 days without any entry. That is fine if you did nothing then.
        </Finding>
      )}
      {(c.twice > 0 || c.matched > 0 || inside > 0) && (
        <p className="px-1 text-[14px] leading-relaxed text-muted">
          {c.twice > 0 && `${plural(c.twice, "row")} stood in two files and count once. `}
          {c.matched > 0 && `${plural(c.matched, "transfer")} between your exchanges found on both sides. `}
          {inside > 0 && `${plural(inside, "row")} only moved coins inside one account and are left out.`}
        </p>
      )}
    </>
  );
}
