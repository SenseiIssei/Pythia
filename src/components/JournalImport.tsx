// Bringing trades in from a file: Chartaurus guesses which column is what, the
// person sees the outcome before anything is kept, and can correct the guess.

import { useMemo, useRef, useState } from "react";
import { FileUp } from "lucide-react";
import { Button, Field, List, Notice, Segmented, Sheet, inputCls } from "../design";
import { More, Row, SwitchRow, plural } from "../pagekit";
import { cash, marketName, tradeWhen } from "./TradeSheet";
import type { JournalTrade } from "../trading/journal";
import { FIELDS, MAX_FILE, NEEDED, OPTIONAL, buildTrades, datesOf, guessMapping, kindOf, readTable, type DayOrder, type Field as Col, type FileKind, type Mapping, type Table } from "../trading/journalImport";

const CURRENCIES = ["USD", "EUR", "GBP", "CHF", "JPY"];

export function JournalImport({ open, onClose, onAdd }: { open: boolean; onClose: () => void; onAdd: (list: JournalTrade[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<{ name: string; table: Table } | null>(null);
  const [mapping, setMapping] = useState<Mapping>({});
  const [kind, setKind] = useState<FileKind>("fills");
  const [order, setOrder] = useState<DayOrder>("dmy");
  const [utc, setUtc] = useState(true);
  const [shorts, setShorts] = useState(false);
  const [currency, setCurrency] = useState("USD");
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    // The file can be large; nothing of it stays behind.
    setFile(null);
    setMapping({});
    setError(null);
    onClose();
  };

  const read = async (f: File | undefined) => {
    if (!f) return;
    setError(null);
    setFile(null);
    if (f.size > MAX_FILE) return setError("That file is larger than 10 MB. Export a shorter period.");
    try {
      const table = readTable(await f.text());
      if (!table || table.rows.length === 0) return setError("No table found in that file. It has to be a CSV file, not Excel or PDF.");
      const m = guessMapping(table.head);
      setFile({ name: f.name, table });
      setMapping(m);
      setKind(kindOf(m));
      setOrder(datesOf(table, m).order ?? "dmy");
    } catch {
      setError("That file could not be read.");
    }
  };

  // Entry and exit columns decide how the rows are read, so the choice of kind hides the other kind's.
  const used = useMemo<Mapping>(() => (kind === "fills" ? { ...mapping, entry: undefined, exit: undefined } : mapping), [mapping, kind]);
  const missing = NEEDED[kind].filter((f) => used[f] == null);
  const dates = useMemo(() => (file ? datesOf(file.table, used) : null), [file, used]);
  const result = useMemo(() => (file && missing.length === 0 ? buildTrades(file.table, used, { order, utc, shorts, currency }) : null), [file, used, missing.length, order, utc, shorts, currency]);
  const trades = result?.trades ?? [];

  const select = (f: Col, needed: boolean) => (
    <Field key={f} label={FIELDS[f].label} error={needed && used[f] == null ? "Needed" : undefined}>
      <select className={inputCls} value={mapping[f] ?? ""} onChange={(e) => setMapping({ ...mapping, [f]: e.target.value === "" ? undefined : Number(e.target.value) })}>
        <option value="">Not in the file</option>
        {file?.table.head.map((h, i) => (
          <option key={i} value={i}>
            {h || `Column ${i + 1}`}
          </option>
        ))}
      </select>
    </Field>
  );

  return (
    <Sheet
      open={open}
      onClose={close}
      wide
      title="Import trades"
      footer={
        file && (
          <Button
            full
            disabled={trades.length === 0}
            onClick={() => {
              onAdd(trades);
              close();
            }}
          >
            {trades.length === 0 ? "No finished trade found yet" : `Add ${plural(trades.length, "trade")}`}
          </Button>
        )
      }
    >
      <div className="space-y-4">
        <p className="text-[14px] leading-relaxed text-muted">
          Export your trade history as a CSV file at your exchange or broker and open it here. The file stays on this device. Single buys and sells are put together into trades: one trade lasts from
          the first buy until everything is sold again.
        </p>
        <Button variant={file ? "secondary" : "primary"} icon={FileUp} onClick={() => input.current?.click()}>
          {file ? "Open another file" : "Open a CSV file"}
        </Button>
        <input
          ref={input}
          type="file"
          accept=".csv,.txt,.tsv,text/csv"
          aria-label="CSV file"
          className="hidden"
          onChange={(e) => {
            void read(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        {error && <Notice tone="warning">{error}</Notice>}

        {file && (
          <>
            <p className="break-words text-[13px] text-muted">
              {file.name}: {plural(file.table.rows.length, "row")}
            </p>
            <Segmented<FileKind>
              label="What is in a row"
              value={kind}
              onChange={setKind}
              options={[
                { id: "fills", label: "Single buys and sells" },
                { id: "trades", label: "Finished trades" },
              ]}
            />
            {result && (
              <div>
                <h3 className="text-[15px] font-semibold text-ink">{trades.length ? `This would add ${plural(trades.length, "trade")}. The last ones:` : "No finished trade found with these columns."}</h3>
                <List>
                  {trades
                    .slice(-3)
                    .reverse()
                    .map((t) => (
                      <Row
                        key={t.id}
                        label={`${t.side === "long" ? "Bought" : "Short"} ${marketName(t.market)}`}
                        sub={`${tradeWhen(t.entryT)} to ${tradeWhen(t.exitT)}, ${t.qty.toPrecision(6).replace(/\.?0+$/, "")} pieces, costs ${cash(t.costs, t.cur)}`}
                        value={cash(t.net, t.cur, true)}
                        tone={t.net >= 0 ? "up" : "down"}
                        valueSub="after costs"
                      />
                    ))}
                </List>
                <ul className="mt-2 space-y-1 text-[13px] leading-snug text-muted">
                  {result.open > 0 && <li>{plural(result.open, "position")} still open at the end of the file: left out.</li>}
                  {result.unmatched > 0 && <li>{plural(result.unmatched, "sale")} without a purchase before in the file: left out. Export a longer period, or switch on selling short.</li>}
                  {result.feesUnknown > 0 && <li>{plural(result.feesUnknown, "fee")} paid in another coin: not counted, so the real result is a little lower.</li>}
                  {result.skipped > 0 && <li>{plural(result.skipped, "row")} skipped: not a trade, or not readable.</li>}
                  {used.fee == null && <li>No fee column chosen: results are shown before costs.</li>}
                </ul>
              </div>
            )}
            <h3 className="pt-2 text-[15px] font-semibold text-ink">{missing.length ? "Which column is what?" : "Chartaurus read the columns like this"}</h3>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              {NEEDED[kind].map((f) => select(f, true))}
              {OPTIONAL[kind].map((f) => select(f, false))}
              <Field label="Currency" hint="Where the market's name does not say it">
                <select className={inputCls} value={currency} onChange={(e) => setCurrency(e.target.value)}>
                  {CURRENCIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </Field>
            </div>
            {dates?.slash && dates.order == null && (
              <Segmented<DayOrder>
                label="Dates in the file"
                value={order}
                onChange={setOrder}
                options={[
                  { id: "dmy", label: "Day first, 31/12" },
                  { id: "mdy", label: "Month first, 12/31" },
                ]}
              />
            )}
            <SwitchRow label="Times in the file are UTC" hint="Most exchanges write UTC. Off means your own local time." on={utc} onChange={setUtc} />
            {kind === "fills" && <SwitchRow label="The account can sell short" hint="On for perps, futures and margin. Off for coins and shares you buy outright." on={shorts} onChange={setShorts} />}
          </>
        )}
        <More title="What it can and cannot read">
          <p className="text-[14px] leading-relaxed text-muted">
            Any CSV file with market, side, time, price and quantity works, whoever wrote it. Funding payments, dividends and share splits are not read. Check the first import against your
            account: the sums there are the ones that count.
          </p>
        </More>
      </div>
    </Sheet>
  );
}
