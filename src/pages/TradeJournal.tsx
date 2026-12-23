import { useLayoutEffect, useMemo, useState } from "react";
import { FileDown, FileUp, NotebookPen } from "lucide-react";
import { AreaChart, Button, Card, ConfirmSheet, List, ListRow, Notice, Page, Segmented } from "../design";
import { FilterChips, KeyStats, More, Nothing, Section, plural, useUndoNote } from "../pagekit";
import { HonestNote } from "../components/HonestNote";
import { JournalImport } from "../components/JournalImport";
import { TradeSheet, cash, marketName, marketTicker, tradeWhen, type TradeWords } from "../components/TradeSheet";
import { openPage } from "../navigate";
import { ENOUGH, MAX_TRADES, groupTrades, loadTrades, mergeTrades, saveTrades, statsOf, toCsv, type Book, type GroupBy, type JournalTrade } from "../trading/journal";

const GROUPS: { id: GroupBy; label: string }[] = [
  { id: "hour", label: "Time of day" },
  { id: "weekday", label: "Weekday" },
  { id: "setup", label: "Setup" },
  { id: "mistake", label: "Mistake" },
  { id: "market", label: "Market" },
  { id: "side", label: "Direction" },
  { id: "held", label: "How long" },
];

/** Rows drawn at first and added by each "Show more". */
const STEP = 30;
const FULL = "The journal could not be saved: this device has no room for it or does not allow it.";

const share = (a: number, b: number) => `${Math.round((100 * a) / b)} %`;

export function TradeJournal() {
  const [book, setBook] = useState<Book>("practice");
  const [all, setAll] = useState<JournalTrade[]>([]);
  const [cur, setCur] = useState("USD");
  const [by, setBy] = useState<GroupBy>("hour");
  const [shown, setShown] = useState(STEP);
  const [openId, setOpenId] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [note, setNote] = useState<{ tone: "info" | "warning"; text: string } | null>(null);
  const [undoNote, offerUndo] = useUndoNote(15_000);

  // Read whenever the page is shown: practice trades arrive while it is hidden.
  useLayoutEffect(() => setAll(loadTrades(book)), [book]);

  const change = (next: JournalTrade[]) => {
    setAll(next);
    if (!saveTrades(book, next)) setNote({ tone: "warning", text: FULL });
  };

  const curs = useMemo(() => [...new Set(all.map((t) => t.cur))].sort(), [all]);
  const unit = curs.includes(cur) ? cur : (curs[0] ?? "USD");
  const list = useMemo(() => all.filter((t) => t.cur === unit), [all, unit]);
  const s = useMemo(() => statsOf(list), [list]);
  const curve = useMemo(() => list.reduce<number[]>((a, t) => (a.push(a[a.length - 1] + t.net), a), [0]), [list]);
  const groups = useMemo(() => groupTrades(list, by), [list, by]);
  const words = useMemo(() => ({ setups: [...new Set(all.map((t) => t.setup).filter(Boolean))], mistakes: [...new Set(all.flatMap((t) => t.mistakes))] }), [all]);
  const open = openId ? (all.find((t) => t.id === openId) ?? null) : null;
  const c = (n: number, signed = false) => cash(n, unit, signed);

  const pick = (b: Book) => {
    setBook(b);
    setShown(STEP);
    setNote(null);
  };

  const add = (more: JournalTrade[]) => {
    // Only a file saved here can hold practice trades, and then it holds nothing else.
    const to = more[0].book;
    const old = loadTrades(to);
    const r = mergeTrades(old, more);
    if (!saveTrades(to, r.list)) return setNote({ tone: "warning", text: FULL });
    setBook(to);
    setAll(r.list);
    setCur(more[more.length - 1].cur);
    setShown(STEP);
    const text = [`${plural(r.added, "trade")} added.`, r.known > 0 && `${plural(r.known, "trade")} already in the journal.`, r.left > 0 && `The journal holds ${plural(MAX_TRADES, "trade")}, so the oldest were left out: ${r.left}.`].filter(Boolean).join(" ");
    if (r.added === 0) return setNote({ tone: "info", text });
    setNote(null);
    offerUndo(text, () => {
      saveTrades(to, old);
      setBook(to);
      setAll(old);
    });
  };

  const save = (id: string, w: TradeWords) => change(all.map((t) => (t.id === id ? { ...t, ...w } : t)));
  const remove = (id: string) => {
    const gone = all.find((t) => t.id === id);
    if (!gone) return;
    change(all.filter((t) => t.id !== id));
    offerUndo("Trade deleted.", () => {
      const back = mergeTrades(loadTrades(gone.book), [gone]).list;
      saveTrades(gone.book, back);
      setBook(gone.book);
      setAll(back);
    });
  };

  const download = () => {
    const url = URL.createObjectURL(new Blob(["\ufeff", toCsv(all)], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `pythia-journal-${book}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  };

  return (
    <Page
      title="Trading journal"
      subtitle="Every finished trade, what it brought after costs and what you wrote about it. Kept on this device only."
      right={
        <Button variant="secondary" size="sm" icon={FileUp} onClick={() => setImporting(true)}>
          Import
        </Button>
      }
    >
      <Segmented<Book>
        label="Which trades"
        value={book}
        onChange={pick}
        options={[
          { id: "practice", label: "Practice" },
          { id: "own", label: "My trades" },
        ]}
      />
      {note && <Notice tone={note.tone}>{note.text}</Notice>}
      {undoNote}
      {curs.length > 1 && <FilterChips label="Currency" value={unit} onChange={setCur} options={curs.map((x) => ({ id: x, label: x }))} />}

      {list.length === 0 ? (
        <Card>
          {book === "practice" ? (
            <Nothing icon={NotebookPen} title="No practice trades yet" action={<Button size="sm" onClick={() => openPage("replay")}>Open Practice trading</Button>}>
              Trades you finish there appear here by themselves.
            </Nothing>
          ) : (
            <Nothing icon={NotebookPen} title="No trades yet" action={<Button size="sm" icon={FileUp} onClick={() => setImporting(true)}>Import a CSV file</Button>}>
              Bring in the trade history of your exchange or broker. It stays on this device.
            </Nothing>
          )}
        </Card>
      ) : (
        <>
          <KeyStats
            items={[
              { label: "After costs", value: c(s.net, true), tone: s.net >= 0 ? "up" : "down", sub: `${plural(s.n, "trade")}. ${c(s.gross, true)} before costs, ${c(s.costs)} costs.`, help: "The sum of all trades listed here, fees included." },
              { label: "Average trade", value: c(s.avg, true), tone: s.avg >= 0 ? "up" : "down", sub: s.avgR != null ? `${s.avgR.toFixed(2).replace("-", "\u2212")} times the risk` : undefined, help: "What one trade brought on average, after costs." },
              {
                label: "Won",
                value: share(s.wins, s.n),
                sub: [s.avgWin != null && `${c(s.avgWin, true)} a win`, s.avgLoss != null && `${c(s.avgLoss, true)} a loss`].filter(Boolean).join(", "),
                help: "How many trades ended above zero after costs. On its own it says little: many small wins can lose to a few large losses.",
              },
            ]}
          />
          <Notice tone="info">
            {s.range == null
              ? `With fewer than ${ENOUGH} trades this is mostly luck, good or bad.`
              : s.range[0] <= 0 && s.range[1] >= 0
                ? `Luck alone can explain this result: with ${plural(s.n, "trade")} the true average may lie anywhere from ${c(s.range[0], true)} to ${c(s.range[1], true)} a trade.`
                : `With ${plural(s.n, "trade")} the true average most likely lies between ${c(s.range[0], true)} and ${c(s.range[1], true)} a trade, if the market stays as it was.`}
          </Notice>

          <Section title="Over time" hint={s.drop > 0 ? `The sum after costs, trade by trade. Its deepest fall was ${c(s.drop)}.` : "The sum after costs, trade by trade."}>
            <AreaChart data={curve} baseline={0} height={160} label="Sum of all trades after costs" renderTip={(i) => (i === 0 ? "Start" : `Trade ${i}: ${c(curve[i], true)}`)} />
          </Section>

          <Section title="Compare" hint="Where the money came from and where it went. Among many groups one always looks good by chance, so look for the large ones.">
            <FilterChips label="Group by" value={by} onChange={setBy} options={GROUPS} />
            <div className="mt-2">
              <List>
                {groups.map((g) => (
                  <ListRow
                    key={g.key}
                    title={by === "market" ? marketName(g.key) : g.key}
                    subtitle={`${plural(g.n, "trade")}, ${share(g.wins, g.n)} won${g.n < ENOUGH ? ", too few to judge" : ""}`}
                    right={<span className={g.net >= 0 ? "text-up" : "text-down"}>{c(g.net, true)}</span>}
                    rightSub={<span className="text-muted">{c(g.avg, true)} each</span>}
                  />
                ))}
              </List>
              {by === "mistake" && <p className="mt-2 text-[13px] text-muted">A trade with two mistakes counts in both.</p>}
              {(by === "hour" || by === "weekday") && <p className="mt-2 text-[13px] text-muted">When the trade was opened, in your local time.</p>}
            </div>
          </Section>

          <Section title="Trades" hint="Open one to note its setup and mistakes.">
            <List>
              {list
                .slice(-shown)
                .reverse()
                .map((t) => (
                  <ListRow
                    key={t.id}
                    ticker={marketTicker(t.market)}
                    title={`${t.side === "long" ? "Bought" : "Short"} ${marketName(t.market)}`}
                    subtitle={
                      <>
                        {tradeWhen(t.entryT)}
                        {(t.setup || t.mistakes.length > 0) && <span className="block text-ink">{[t.setup, ...t.mistakes].filter(Boolean).join(", ")}</span>}
                      </>
                    }
                    onClick={() => setOpenId(t.id)}
                    right={<span className={t.net >= 0 ? "text-up" : "text-down"}>{c(t.net, true)}</span>}
                    rightSub={t.risk ? <span className="text-muted">{(t.net / t.risk).toFixed(1).replace("-", "\u2212")} x risk</span> : undefined}
                  />
                ))}
            </List>
            {list.length > shown && (
              <Button variant="ghost" size="sm" onClick={() => setShown((n) => n + STEP)}>
                Show more
              </Button>
            )}
          </Section>

          <Card>
            <More title="Save or clear this journal">
              <p className="text-[14px] leading-relaxed text-muted">
                The journal holds {plural(MAX_TRADES, "trade")} of each kind; then the oldest drop out. It is only on this device, so save a file now and then. It can be imported again, words included.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button variant="secondary" size="sm" icon={FileDown} onClick={download}>
                  Save as CSV
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setClearing(true)}>
                  Delete all
                </Button>
              </div>
            </More>
          </Card>
        </>
      )}
      <HonestNote />

      <TradeSheet trade={open} setups={words.setups} mistakes={words.mistakes} onSave={save} onDelete={remove} onClose={() => setOpenId(null)} />
      <JournalImport open={importing} onClose={() => setImporting(false)} onAdd={add} />
      <ConfirmSheet
        open={clearing}
        danger
        title={book === "practice" ? "Delete all practice trades from the journal?" : "Delete all your trades from the journal?"}
        body={`${plural(all.length, "trade")} and what you wrote about them are deleted. This cannot be undone.`}
        confirm="Delete all"
        onConfirm={() => {
          change([]);
          setClearing(false);
        }}
        onClose={() => setClearing(false)}
      />
    </Page>
  );
}
