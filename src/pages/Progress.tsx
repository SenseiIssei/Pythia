// Progress: how far Chartaurus is from real money, one column for the owner's
// phone (?page=progress&embed=1, also in the DevPanel). The readiness ladder
// (each candidate's step and what is missing next), P3's 10 EUR pump.fun
// books, paper minus live, the tsmom books' gate 7 and the newest weekly page.
// Every card names its report and how old it is; a card whose report is older
// than its schedule allows says "out of date" in red and dims its numbers. Read every 2 minutes
// while shown. Read only: nothing here trades or changes a setting.

import { useRef, useState, type ReactNode } from "react";
import { Milestone, RefreshCw } from "lucide-react";
import { Card, Chip, Notice, Page } from "../design";
import { LoadingRows } from "../pagekit";
import { useVisiblePoll } from "../pageVisible";
import {
  PROGRESS_POLL_MS,
  ageText,
  canReadProgress,
  daysToGo,
  de,
  fetchProgress,
  freshness,
  missingGate,
  pctText,
  share,
  type Gap,
  type Gate7,
  type Ladder,
  type Progress as Data,
  type Source,
  type Ten,
  type Weekly,
} from "../progress";

/** How many candidates the ladder shows before "Show all". */
const LADDER_ROWS = 8;

/** The age line under a card's title: the report, how old, and "out of date" when it is. */
export function Age({ s, nowMs }: { s: Source; nowMs: number }) {
  const f = freshness(s, nowMs);
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-muted" data-age={f}>
      {f === "stale" && <Chip tone="bad">Out of date</Chip>}
      {f === "unknown" && <Chip tone="warn">Time unknown</Chip>}
      <span className={`tabular ${f === "stale" ? "font-semibold text-down" : ""}`}>
        {f === "missing" ? "Missing" : `As of ${ageText(s.atMs, nowMs)}`}
      </span>
      <span className="break-all">{s.file}</span>
    </div>
  );
}

/** A card whose numbers dim when its report is stale. */
function Section({ title, s, nowMs, children }: { title: string; s: Source; nowMs: number; children: ReactNode }) {
  const f = freshness(s, nowMs);
  return (
    <Card title={title}>
      <Age s={s} nowMs={nowMs} />
      {f === "missing" ? (
        <p className="text-[14px] text-muted">The report is missing.</p>
      ) : (
        <div className={f === "stale" ? "opacity-60" : ""}>{children}</div>
      )}
    </Card>
  );
}

function Bar({ value, ok }: { value: number; ok: boolean }) {
  return (
    <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-surface-2" aria-hidden>
      <div className={`h-full rounded-full ${ok ? "bg-up" : "bg-accent"}`} style={{ width: `${Math.round(value * 100)}%` }} />
    </div>
  );
}

function Row({ label, value, tone }: { label: ReactNode; value: ReactNode; tone?: "good" | "bad" }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1 text-[14px]">
      <span className="min-w-0 text-muted">{label}</span>
      <span className={`tabular shrink-0 font-semibold ${tone === "good" ? "text-up" : tone === "bad" ? "text-down" : "text-ink"}`}>{value}</span>
    </div>
  );
}

export function LadderCard({ l, nowMs }: { l: Ladder; nowMs: number }) {
  const [all, setAll] = useState(false);
  const rows = all ? l.rows : l.rows.slice(0, LADDER_ROWS);
  return (
    <Section title="Ladder to real money" s={l} nowMs={nowMs}>
      <p className="text-[15px] text-ink" data-top="">
        Highest step: <b>{l.topStep ?? "n/a"}</b> {l.topName ? `(${l.topName})` : ""} of 6. Candidates: {l.rows.length}
      </p>
      {l.counts.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {l.counts.map((c) => (
            <Chip key={c.step} tone={c.n > 0 && c.step >= 3 ? "good" : "neutral"}>
              {c.step} {c.name}: {c.n}
            </Chip>
          ))}
        </div>
      )}
      <ol className="mt-3 divide-y divide-line">
        {rows.map((r) => (
          <li key={r.id || r.name} className="py-2" data-row={r.name}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 break-words text-[14px] font-semibold text-ink">{r.name}</span>
              <span className="tabular shrink-0 text-[13px] text-muted">
                Step {r.step} {r.stepName}
              </span>
            </div>
            {r.next && <p className="mt-0.5 break-words text-[13px] leading-snug text-muted">Missing next: {r.next}</p>}
            {r.tainted > 0 && <p className="text-[12px] text-warn">Numbers that cannot be trusted: {r.tainted}</p>}
          </li>
        ))}
      </ol>
      {l.rows.length > LADDER_ROWS && (
        <button type="button" onClick={() => setAll(!all)} className="mt-2 text-[13px] font-semibold text-accent">
          {all ? "Show less" : `Show all ${l.rows.length}`}
        </button>
      )}
      {l.nTrials != null && (
        <p className="mt-3 text-[12px] text-muted">
          Trials on record: {de(l.nTrials, 0)}. Luck alone reaches a Sharpe of {de(l.sr0, 2)} a year
        </p>
      )}
    </Section>
  );
}

export function TenCard({ t, nowMs }: { t: Ten; nowMs: number }) {
  return (
    <Section title="pump.fun with 10 EUR (P3)" s={t} nowMs={nowMs}>
      {!t.started ? (
        <p className="text-[15px] font-semibold text-ink" data-ten="not-started">
          Not started
        </p>
      ) : (
        <div className="space-y-4">
          {t.books.map((b) => {
            const miss = missingGate(b);
            return (
              <div key={b.book} data-book={b.book}>
                <div className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0 break-all text-[14px] font-semibold text-ink">{b.book}</span>
                  <Chip tone={b.pass ? "good" : "neutral"}>{b.pass ? "Gate open" : b.started ? "Running" : "Not started"}</Chip>
                </div>
                <Row label="Wallet" value={`${de(b.sol, 4)} SOL${b.eur != null ? ` = ${de(b.eur, 2)} EUR` : ""}`} />
                <Row label="Trades" value={de(b.trades, 0)} />
                <Row label="Average per trade" value={pctText(b.mean)} tone={b.mean == null ? undefined : b.mean > 0 ? "good" : "bad"} />
                <Row label="95 % range" value={b.band ? `${pctText(b.band[0])} to ${pctText(b.band[1])}` : "n/a"} />
                <Row label="Days" value={`${de(b.days, 1)} of ${b.needDays}`} />
                <Bar value={share(b.days, b.needDays)} ok={b.pass} />
                {!b.canPay && <p className="mt-1 text-[12px] text-down">Cannot pay for another trade</p>}
                <p className="mt-1 text-[13px] text-muted">{miss.length ? `Missing: ${miss.join(", ")}` : "Every condition is met; the owner decides."}</p>
              </div>
            );
          })}
        </div>
      )}
    </Section>
  );
}

export function GapCard({ g, nowMs }: { g: Gap; nowMs: number }) {
  const c = g.calibration;
  return (
    <Section title="Paper minus live" s={g} nowMs={nowMs}>
      {c ? (
        <>
          <p className="text-[13px] text-muted">
            Calibration {c.rule}. Pairs: {c.pairs}, from live: {c.live}, from paper: {c.paper}{c.days != null ? `, days: ${de(c.days, 1)}` : ""}
          </p>
          <Row label="Median per trade, points" value={de(c.medianPts, 1, true)} />
          <Row label="Average per trade, points" value={de(c.meanPts, 1, true)} />
          {c.verdict && <Row label="Verdict" value={c.verdict} />}
        </>
      ) : (
        <p className="text-[14px] text-muted">Calibration: no numbers.</p>
      )}
      {g.p2 && g.p2.pts != null ? (
        <Row
          label={`P2 gap in points (gate below ${de(g.p2.gatePts, 0)})`}
          value={`${de(g.p2.pts, 1, true)}, ${g.p2.pass ? "passes" : "does not pass"}`}
          tone={g.p2.pass ? "good" : "bad"}
        />
      ) : (
        <Row label="P2 gap" value="Not measured" />
      )}
    </Section>
  );
}

export function Gate7Card({ g, nowMs }: { g: Gate7; nowMs: number }) {
  return (
    <Section title="tsmom books: gate 7" s={g} nowMs={nowMs}>
      {g.books.length === 0 && <p className="text-[14px] text-muted">No books in the report.</p>}
      <div className="space-y-3">
        {g.books.map((b) => (
          <div key={b.book} data-gate7={b.book}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 break-all text-[14px] font-semibold text-ink">{b.book}</span>
              <Chip tone={b.ready ? "good" : "neutral"}>{b.ready ? "Ready for a verdict" : `Days to go: ${daysToGo(b.days, b.needDays)}`}</Chip>
            </div>
            <Row label="Days" value={`${b.days} of ${b.needDays}`} />
            <Bar value={share(b.days, b.needDays)} ok={b.ready} />
            <Row label="Rebalances" value={`${b.rebalances} of ${b.needRebalances}`} />
            <Row label="Paper against backtest" value={`${de(b.paperPct, 1, true)} % against ${de(b.backtestPct, 1, true)} %`} />
          </div>
        ))}
      </div>
    </Section>
  );
}

export function WeeklyCard({ w, nowMs }: { w: Weekly; nowMs: number }) {
  if (!w.found) {
    return (
      <Card title="Weekly page">
        <Age s={w} nowMs={nowMs} />
        <p className="text-[14px] text-muted">No weekly page yet (Sundays, 18:00 UTC).</p>
      </Card>
    );
  }
  return (
    <Section title="Weekly page" s={w} nowMs={nowMs}>
      <div className="space-y-1 text-[13px] leading-snug text-ink">
        {w.lines.map((ln, i) => (
          <p key={i} className={`break-words ${ln.startsWith("#") ? "font-semibold" : ""}`}>
            {ln.replace(/^#+\s*/, "")}
          </p>
        ))}
      </div>
    </Section>
  );
}

/** The whole page from the data, at `nowMs`; also what the tests render. */
export function ProgressBody({ d, nowMs }: { d: Data; nowMs: number }) {
  if (!d.found) {
    return (
      <Notice tone="info" title="No data yet" icon={Milestone}>
        The lab job "progress" has not written anything yet.
      </Notice>
    );
  }
  return (
    <div className="space-y-4">
      {d.updatedMs != null && nowMs - d.updatedMs > 3_600_000 && (
        <Notice tone="warning" title="This page itself is old">
          Last built {ageText(d.updatedMs, nowMs)}: the job "progress" is not running.
        </Notice>
      )}
      <LadderCard l={d.ladder} nowMs={nowMs} />
      <TenCard t={d.ten} nowMs={nowMs} />
      <GapCard g={d.gap} nowMs={nowMs} />
      <Gate7Card g={d.gate7} nowMs={nowMs} />
      <WeeklyCard w={d.weekly} nowMs={nowMs} />
    </div>
  );
}

export function Progress() {
  const ref = useRef<HTMLDivElement>(null);
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const read = () =>
    canReadProgress()
      ? fetchProgress()
          .then((d) => {
            setData(d);
            setErr(null);
          })
          .catch((e) => setErr(e instanceof Error ? e.message : String(e)))
      : undefined;
  const [, refresh] = useVisiblePoll(ref, read, PROGRESS_POLL_MS);
  const nowMs = Date.now();
  return (
    <div ref={ref}>
      <Page
        title="Progress"
        subtitle="How far Chartaurus is from real money. Every number with its age."
        right={
          <button type="button" onClick={() => void refresh()} aria-label="Refresh" className="rounded-control p-1.5 text-muted hover:bg-surface-2 hover:text-ink">
            <RefreshCw size={15} aria-hidden />
          </button>
        }
      >
        {!canReadProgress() ? (
          <Notice tone="info" title="Needs the server" icon={Milestone}>
            The numbers come from the connected lab server.
          </Notice>
        ) : err && !data ? (
          <Notice tone="warning" title="The progress could not be read">
            {err}
          </Notice>
        ) : !data ? (
          <LoadingRows rows={6} label="Loading the progress" />
        ) : (
          <>
            {err && (
              <Notice tone="warning" title="Refresh failed">
                {err} The numbers below are from the last time; each card shows their age.
              </Notice>
            )}
            <ProgressBody d={data} nowMs={nowMs} />
          </>
        )}
      </Page>
    </div>
  );
}
