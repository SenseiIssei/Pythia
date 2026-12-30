// At which hours and on which days a market usually moves. Reads the past once
// when it opens; nothing runs after that.

import { getLanguage } from "../i18n/t";
import { useEffect, useMemo, useState } from "react";
import { Button, Card, Notice, Segmented, compactMoney } from "../design";
import { LoadingRows } from "../pagekit";
import { fmtDay } from "../lib/intl";
import { SOURCE_NAME, marketLabel, type MarketRef } from "../trading/feeds";
import { busyTimes, extremes, readHours, weekdayOf, type BusyTimes, type Slot } from "../trading/hours";

// i18n: words
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const two = (h: number) => String(h).padStart(2, "0");
const hourName = (h: number) => `${two(h)}:00 to ${two((h + 1) % 24)}:00`;
const dayName = (d: number) => DAYS[d];

type What = "move" | "traded";
const said = (s: Slot, what: What) => (!Number.isFinite(s[what]) ? "not enough data" : what === "move" ? `${(s.move * 100).toFixed(2)} %` : compactMoney(s.traded));

function Columns({ title, slots, what, name, short, now }: { title: string; slots: Slot[]; what: What; name: (i: number) => string; short: (i: number) => string; now: number }) {
  const [at, setAt] = useState<number | null>(null);
  const max = Math.max(...slots.map((s) => (Number.isFinite(s[what]) ? s[what] : 0)));
  const i = at ?? now;
  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h3 className="text-[14px] font-semibold text-ink">{title}</h3>
        <p className="tabular text-[13px] text-muted">
          {at == null && "Now: "}
          {name(i)}, <span className="text-ink">{said(slots[i], what)}</span>
        </p>
      </div>
      <ul className="mt-2 flex h-28 gap-0.5 border-b border-line" onPointerLeave={() => setAt(null)}>
        {slots.map((s, k) => (
          <li key={k} aria-label={`${name(k)}: ${said(s, what)}`} onPointerEnter={() => setAt(k)} onPointerDown={() => setAt(k)} className="flex h-full min-w-0 flex-1 items-end justify-center">
            <span
              aria-hidden
              className={`block w-full max-w-6 rounded-t-[4px] bg-accent ${k === i ? "" : "opacity-45"}`}
              style={{ height: max > 0 && Number.isFinite(s[what]) ? `${Math.max(1, (s[what] / max) * 100)}%` : 0 }}
            />
          </li>
        ))}
      </ul>
      <div aria-hidden className="tabular mt-1 flex gap-0.5 text-[11px] text-faint">
        {slots.map((_, k) => (
          <span key={k} className={`min-w-0 flex-1 text-center ${k === now ? "font-bold text-ink" : ""}`}>
            {short(k)}
          </span>
        ))}
      </div>
    </div>
  );
}

export default function MarketHours({ market }: { market: MarketRef }) {
  const [got, setGot] = useState<BusyTimes | null | "failed" | "young">(null);
  const [what, setWhat] = useState<What>("move");
  const [attempt, setAttempt] = useState(0);

  // The page gives this a key per market, so one read is enough.
  useEffect(() => {
    if (got && got !== "failed") return;
    const ctrl = new AbortController();
    readHours(market, ctrl.signal).then(
      (bars) => !ctrl.signal.aborted && setGot(busyTimes(bars, Date.now()) ?? "young"),
      () => !ctrl.signal.aborted && setGot("failed"),
    );
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  const [hours, days] = useMemo(() => (got && typeof got === "object" ? [extremes(got.hours, what), extremes(got.days, what)] : [null, null]), [got, what]);
  const now = new Date();
  const day = (t: number) => fmtDay(t, undefined, { day: "numeric", month: "short", year: "numeric" });

  return (
    <Card title={`When ${marketLabel(market)} usually moves`}>
      {got === null ? (
        <LoadingRows rows={3} label="Reading the last 12 weeks" />
      ) : got === "failed" ? (
        <Notice
          tone="warning"
          action={
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setGot(null);
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </Button>
          }
        >
          The past candles could not be read. Check your connection.
        </Notice>
      ) : got === "young" || (!hours && !days) ? (
        <p className="text-[14px] text-muted">This market is too young to know its usual hours.</p>
      ) : (
        <div className="space-y-4">
          <div className="max-w-sm">
            <Segmented<What>
              label="What to show"
              value={what}
              onChange={setWhat}
              options={[
                { id: "move", label: "Price range" },
                { id: "traded", label: "Traded" },
              ]}
            />
          </div>
          <p className="text-[14px] leading-relaxed text-ink">
            {hours && `Busiest from ${hourName(hours.most)}, quietest from ${hourName(hours.least)}. `}
            {days && `Busiest day ${dayName(days.most)}, quietest ${dayName(days.least)}.`}
          </p>
          <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Columns title="By hour" slots={got.hours} what={what} name={hourName} short={(h) => (h % 3 === 0 ? two(h) : "")} now={now.getHours()} />
            <Columns title="By weekday" slots={got.days} what={what} name={dayName} short={(d) => (getLanguage() === "en" ? DAYS[d].slice(0, 2) : fmtDay(Date.UTC(2024, 0, 1 + d), undefined, { weekday: "short", timeZone: "UTC" }))} now={weekdayOf(now)} />
          </div>
          <p className="text-[13px] leading-relaxed text-muted">
            {what === "move" ? "The usual distance from the lowest to the highest price within one hour." : "What is usually traded within one hour, in dollars."} The middle of all hours from {day(got.from)} to {day(got.to)}, in your local time.
            From {SOURCE_NAME[market.source]}. It shows when a market was busy, not where the price goes.
          </p>
        </div>
      )}
    </Card>
  );
}
