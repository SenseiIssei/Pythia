// The next quarterly numbers of a company: the day in its card, a line above
// the chart when they are near, and the list on the calendar page.

import { useEffect, useState, useSyncExternalStore } from "react";
import { CalendarClock, X } from "lucide-react";
import { Badge, Button, Card, Field, List, ListRow, Notice, inputCls } from "../design";
import { fmtDay } from "../lib/intl";
import { secPage, type Company } from "../trading/filings";
import { HIT, allExpected, expected, inNewYork, known, onKnown, setOwnDay, untilWords, type Expected } from "../trading/results";

const DAY = 86_400_000;
/** The line above the chart starts this many days before: most estimates are within a week. */
const NEAR = 7;

/** A day of New York's calendar; the same words everywhere. */
const words = (day: number) => fmtDay(day * DAY, undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const PART = { before: "before trading starts in New York", after: "after trading ends in New York" };

/** What is known, and today's day in New York. Looks again when the window comes back and every six hours. */
function useKnown() {
  const all = useSyncExternalStore(onKnown, known);
  const [today, setToday] = useState(() => inNewYork(Date.now()).day);
  useEffect(() => {
    const look = () => !document.hidden && setToday(inNewYork(Date.now()).day);
    const timer = window.setInterval(look, 6 * 3_600_000);
    look();
    document.addEventListener("visibilitychange", look);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, []);
  return { all, today };
}

/** In the company's card. `read` tells whether its filings were read. */
export function NextResults({ company, read }: { company: Company; read: boolean }) {
  const { all, today } = useKnown();
  const [open, setOpen] = useState(false);
  const mine = all.find((k) => k.cik === company.cik);
  const e = mine ? expected(mine, today) : null;
  return (
    <div className="mt-3 rounded-card bg-surface-2 px-4 py-3">
      <p className="text-[13px] font-medium text-muted">Next quarterly results</p>
      {e ? (
        <>
          <p className="text-[17px] font-semibold text-ink">
            {e.own ? "" : "Around "}
            {words(e.day)} <span className="text-[14px] font-normal text-muted">{untilWords(e.day, today)}</span>
          </p>
          <p className="text-[13px] leading-relaxed text-muted">
            {e.own ? (
              "The day you entered."
            ) : (
              <>
                An estimate, not an announcement: a year ago they came on {words(inNewYork(mine!.guess!.was).day)}
                {e.part && `, ${PART[e.part]}`}. Of {HIT.cases.toLocaleString("en-US")} such estimates since 2019, {HIT.day}% hit the day and {HIT.week}% were at most a week off. The company names the real day on its page for investors.
              </>
            )}
          </p>
        </>
      ) : (
        <p className="text-[14px] leading-relaxed text-muted">
          {read ? "No estimate: its filings do not show regular dates. That is usual for companies from abroad and for young ones." : "Not known here."} The company names the day on its page for investors.
        </p>
      )}
      {open ? (
        <OwnDay
          today={today}
          onSave={(d) => {
            setOwnDay(company, d);
            setOpen(false);
          }}
        />
      ) : (
        <div className="mt-1 flex flex-wrap gap-x-4">
          <button type="button" className="py-1.5 text-[13px] text-muted underline hover:text-ink" onClick={() => setOpen(true)}>
            {e?.own ? "Change the day" : "Enter the announced day"}
          </button>
          {e?.own && (
            <button type="button" className="py-1.5 text-[13px] text-muted underline hover:text-ink" onClick={() => setOwnDay(company, null)}>
              Remove it
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function OwnDay({ today, onSave }: { today: number; onSave: (day: number | null) => void }) {
  const [text, setText] = useState("");
  const [tried, setTried] = useState(false);
  const day = Date.parse(`${text}T00:00:00Z`) / DAY;
  const ok = Number.isInteger(day) && day >= today && day <= today + 400;
  return (
    <form
      noValidate
      className="mt-2 flex flex-wrap items-start gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        setTried(true);
        if (ok) onSave(day);
      }}
    >
      <Field label="Announced day" hint="Kept on this device." error={tried && !ok ? "Choose a day from today on, at most a year ahead." : undefined}>
        <input type="date" value={text} onChange={(e) => setText(e.target.value)} className={inputCls} />
      </Field>
      <Button variant="secondary" type="submit" className="sm:mt-[26px]">
        Save
      </Button>
    </form>
  );
}

/** Above the chart, from a week before. */
export function ResultsLine({ company }: { company: Company }) {
  const { all, today } = useKnown();
  const mine = all.find((k) => k.cik === company.cik);
  const e = mine ? expected(mine, today) : null;
  if (!e || e.day - today > NEAR) return null;
  if (e.own && e.day - today > 1)
    return (
      <p className="px-1 text-[13px] leading-relaxed text-muted">
        <CalendarClock size={14} aria-hidden className="me-1.5 inline align-[-2px]" />
        Quarterly results of <span className="font-semibold text-ink">{company.name}</span>: {words(e.day)}, {untilWords(e.day, today)}.
      </p>
    );
  return (
    <Notice tone="warning" icon={CalendarClock} title={e.own ? `${company.name}: quarterly results ${untilWords(e.day, today)}` : `${company.name}: quarterly results are due these days`}>
      {e.own ? "" : `Probably around ${words(e.day)}, an estimate that can be a week off. `}The price can jump within seconds, in either direction, and a stop can fill well past its price.
    </Notice>
  );
}

/** On the calendar page: the companies whose chart was opened, or whose day was typed in. */
export function ResultsCard() {
  const { all, today } = useKnown();
  const [rows, setRows] = useState(8);
  const ahead = allExpected(all, today);
  return (
    <Card title="Quarterly results">
      <p className="text-[14px] leading-relaxed text-muted">
        {ahead.length
          ? `Of the companies whose chart you opened. Days without a mark are estimates from last year's dates: ${HIT.day}% of such estimates hit the day, ${HIT.week}% were at most a week off.`
          : "Four times a year a company says how much it earned, and its share often jumps. Open the chart of a share market once, such as NVDA perp, and the company's next date appears here: an estimate from its past dates, or the day you enter."}
      </p>
      {ahead.length > 0 && (
        <List className="mt-1">
          {ahead.slice(0, rows).map((e) => (
            <ResultsRow key={e.cik} e={e} today={today} />
          ))}
        </List>
      )}
      {ahead.length > rows && (
        <Button variant="ghost" size="sm" onClick={() => setRows(rows + 12)}>
          Show more
        </Button>
      )}
    </Card>
  );
}

function ResultsRow({ e, today }: { e: Expected; today: number }) {
  return (
    <ListRow
      title={
        <span className="flex flex-wrap items-center gap-x-2 whitespace-normal">
          {e.name}
          {e.own && <Badge tone="good">Entered by you</Badge>}
        </span>
      }
      subtitle={
        <>
          {e.part && <span className="block">Last year {PART[e.part]}</span>}
          <a href={secPage(e)} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
            Its reports at the SEC
          </a>
          {e.own && (
            <button type="button" className="ms-3 underline hover:text-ink" onClick={() => setOwnDay(e, null)}>
              <X size={12} aria-hidden className="me-0.5 inline align-[-1px]" />
              Remove the day
            </button>
          )}
        </>
      }
      right={`${e.own ? "" : "around "}${fmtDay(e.day * DAY, undefined, { day: "numeric", month: "short", timeZone: "UTC" })}`}
      rightSub={<span className="text-muted">{untilWords(e.day, today)}</span>}
    />
  );
}
