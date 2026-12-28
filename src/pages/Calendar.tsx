import { useEffect, useMemo, useState } from "react";
import { CalendarDays } from "lucide-react";
import { Badge, Button, Card, List, ListRow, Page } from "../design";
import { FilterChips, More, Nothing } from "../pagekit";
import { HonestNote } from "../components/HonestNote";
import { ResultsCard } from "../components/NextResults";
import { fmtClock, fmtDay } from "../lib/intl";
import { AFTER, CHECKED, KINDS, allEvents, daysAway, type EventKind, type MarketEvent } from "../trading/events";

type Show = "all" | "big" | "banks";
const SHOWS: Record<Show, (k: EventKind) => boolean> = {
  all: () => true,
  big: (k) => KINDS[k].big,
  banks: (k) => k === "fed" || k === "ecb",
};
const STEP = 12;

const OFFICES = [
  { name: "US Bureau of Labor Statistics", what: "inflation, jobs, producer prices", url: "https://www.bls.gov/schedule/" },
  { name: "Federal Reserve", what: "interest rates", url: "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm" },
  { name: "US Bureau of Economic Analysis", what: "growth, PCE inflation", url: "https://www.bea.gov/news/schedule" },
  { name: "European Central Bank", what: "interest rates", url: "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html" },
];

const clock = (t: number) => fmtClock(t, undefined, { hour: "2-digit", minute: "2-digit" });
const day = (t: number) => fmtDay(t, undefined, { weekday: "short", day: "numeric", month: "short" });

export function Calendar() {
  const [show, setShow] = useState<Show>("all");
  const [rows, setRows] = useState(STEP);
  const [now, setNow] = useState(Date.now);
  // Shown again: a day may have passed.
  useEffect(() => {
    const look = () => !document.hidden && setNow(Date.now());
    look();
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, []);

  const ahead = useMemo(() => allEvents().filter((e) => e.t + AFTER > now && SHOWS[show](e.kind)), [show, now]);

  return (
    <Page title="Economic calendar" subtitle="When official numbers and interest rate decisions come out. Prices often jump at these moments. Times are your local time.">
      <Card>
        <FilterChips<Show>
          label="What to show"
          value={show}
          onChange={(s) => {
            setShow(s);
            setRows(STEP);
          }}
          options={[
            { id: "all", label: "All" },
            { id: "big", label: "The big three", help: "US inflation, US jobs and the Fed" },
            { id: "banks", label: "Central banks" },
          ]}
        />
        <div className="mt-2">
          {ahead.length === 0 ? (
            <Nothing icon={CalendarDays} title="No more dates known">
              This version of Chartaurus knows no later dates. The offices&apos; own pages are linked below.
            </Nothing>
          ) : (
            <List>
              {ahead.slice(0, rows).map((e) => (
                <EventRow key={e.id} e={e} now={now} />
              ))}
            </List>
          )}
        </div>
        {ahead.length > rows && (
          <Button variant="ghost" size="sm" onClick={() => setRows((n) => n + STEP)}>
            Show more
          </Button>
        )}
      </Card>

      <ResultsCard />

      <Card title="What such a moment does">
        <div className="space-y-2 text-[14px] leading-relaxed text-muted">
          <p>
            In the half hour after US inflation numbers, Bitcoin&apos;s highest and lowest price were <span className="text-ink">1.24 %</span> apart in the middle case, against 0.46 % at the same time on other days. After Fed decisions it was{" "}
            <span className="text-ink">1.14 %</span>. We counted 47 and 32 of them since 2023.
          </p>
          <p>
            Which way it goes, no calendar knows. We tested buying US shares ahead of Fed decisions: from 2016 on, nothing was left after costs. What does help: know the time, trade smaller or wait, and remember that a stop can fill well past its price.
          </p>
        </div>
      </Card>

      <Card>
        <More title="Where the dates come from">
          <ul className="list-disc space-y-1.5 pl-5 text-[14px] leading-relaxed text-muted">
            {OFFICES.map((o) => (
              <li key={o.url}>
                <a href={o.url} target="_blank" rel="noreferrer noopener" className="text-ink underline">
                  {o.name}
                </a>
                : {o.what}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[14px] leading-relaxed text-muted">
            The dates are part of the app and were compared with these pages on {fmtDay(CHECKED, undefined, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}. An office can still move a release, and unplanned decisions are in no
            calendar. The results stand on the offices&apos; pages. Forecasts are missing because they are sold, not free. The chart marks the same moments.
          </p>
        </More>
      </Card>
      <HonestNote />
    </Page>
  );
}

function EventRow({ e, now }: { e: MarketEvent; now: number }) {
  const k = KINDS[e.kind];
  return (
    <ListRow
      ticker={k.region}
      title={
        <span className="flex flex-wrap items-center gap-x-2 whitespace-normal">
          {k.title}
          {k.big && <Badge tone="warn">Big</Badge>}
        </span>
      }
      subtitle={
        <>
          {e.note && <span className="block text-ink">{e.note}</span>}
          <span className="block whitespace-normal">{k.what}</span>
        </>
      }
      right={day(e.t)}
      rightSub={
        <span className="text-muted">
          {clock(e.t)}
          <span className="block">{e.t <= now ? "just out" : daysAway(e.t, now)}</span>
        </span>
      }
    />
  );
}
