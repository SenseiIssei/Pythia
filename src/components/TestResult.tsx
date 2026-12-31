// What a test on real past prices came to: the first part, and the newest
// stretch that stays hidden until somebody asks for it.

import { Eye } from "lucide-react";
import { AreaChart, Button, List, Notice, changeTone, money, signedPct } from "../design";
import { CostLines, KeyStats, More, Row, Section, pct, plural, share } from "../pagekit";
import { fmtDateTime, fmtDay, fmtNumber } from "../lib/intl";
import { breakdown } from "../engine/costs";
import { priceDigits } from "../trading/chartView";
import { MIN_TRADES, verdictOf, type PartResult } from "../trading/realtest";

const START = 10_000;
const day = (ms: number) => fmtDay(ms, undefined, { day: "numeric", month: "short", year: "numeric" });
const when = (ms: number) => fmtDateTime(ms, undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const priceOf = (p: number) => fmtNumber(p, "en-US", { maximumFractionDigits: priceDigits(p) });

interface TestResultProps {
  first: PartResult;
  later: PartResult;
  title: string;
  /** How many settings were tried, and with how many the later part was looked at. */
  tests: number;
  looks: number;
  looked: boolean;
  onLook: () => void;
}

export function TestResult({ first, later, title, tests, looks, looked, onLook }: TestResultProps) {
  return (
    <>
      <Part r={first} title="First part" sub={title} tests={tests} later={false} />

      {looked ? (
        <Part r={later} title="Later part" sub="The stretch kept back, starting with nothing open" tests={looks} later />
      ) : (
        <Section title="Later part, kept back" hint={`${day(later.from)} to ${day(later.to)}, the newest 30 %.`}>
          <p className="text-[14px] leading-relaxed text-muted">
            A rule adjusted until it fits the past almost always looks good on that past. This stretch has not been shown yet, so it is the honest check. Settle on your settings with the first
            part, then look once.{" "}
            {looks > 0 && (
              <span className="text-ink">
                You have already looked at this kind of check with {plural(looks, "setting")} of this strategy. Each further look makes a lucky result more likely.
              </span>
            )}
          </p>
          <div className="mt-4">
            <Button variant="secondary" icon={Eye} onClick={onLook}>
              Show the later part
            </Button>
          </div>
        </Section>
      )}
    </>
  );
}

function Part({ r, title, sub, tests, later }: { r: PartResult; title: string; sub: string; tests: number; later: boolean }) {
  const v = verdictOf(r, tests, later);
  const pnl = breakdown(r.gross * START, (r.gross - r.net) * START);
  return (
    <section aria-label={title} className="space-y-4">
      <div className="px-1 pt-3">
        <h2 className="text-xl font-semibold tracking-tight text-ink">{title}</h2>
        <p className="mt-0.5 text-sm leading-relaxed text-muted">
          {sub}. {day(r.from)} to {day(r.to)}, {plural(r.bars, "candle")}.
        </p>
      </div>
      <Notice tone={v.tone} title={v.title}>
        {v.text}
      </Notice>
      <KeyStats
        items={[
          { label: "After costs", value: signedPct(r.net * 100, 1), tone: changeTone(r.net), sub: "What this rule made of the account" },
          { label: "Just holding", value: signedPct(r.hold * 100, 1), tone: changeTone(r.hold), sub: "Buying at the start and selling at the end" },
          {
            label: "Random entries",
            value: r.random ? signedPct(r.random.median * 100, 1) : "n/a",
            tone: r.random ? changeTone(r.random.median) : "plain",
            sub: r.random ? `The middle of ${r.random.runs} runs` : "Needs at least one trade",
          },
        ]}
      />
      {r.trades > 0 && (
        <Section title="Before and after costs" hint={`The same trades with ${money(START, 0)} at the start.`}>
          <CostLines pnl={pnl} />
          <div className="mt-3">
            <AreaChart
              data={r.curve}
              height={180}
              baseline={1}
              tone={changeTone(r.net)}
              label={`Account value over the ${title.toLowerCase()}`}
              renderTip={(i) => money(r.curve[i] * START, 0)}
            />
          </div>
          <List className="mt-3">
            <Row label="Trades" value={fmtNumber(r.trades, "en-US")} valueSub={r.trades < MIN_TRADES ? "too few to judge" : undefined} />
            <Row label="Won" value={share(r.wins / r.trades)} valueSub={r.random ? `random entries ${share(r.random.winRate)}` : undefined} help="How many trades made money after costs. It says nothing alone: many small wins can hide a few large losses." />
            <Row label="Average trade before costs" value={signedPct(r.perTrade * 100, 2)} tone={changeTone(r.perTrade)} valueSub={`one trade costs ${pct(r.costPerTrade * 100, 2)}`} />
            <Row label="Deepest fall" value={pct(r.maxFall * 100, 1)} valueSub="from a high of the account" />
            <Row label="Longest losing run" value={plural(r.losingRun, "trade")} />
          </List>
          <More title={r.list.length < r.trades ? `The last ${r.list.length} trades` : "All trades"}>
            <List>
              {[...r.list].reverse().map((t) => (
                <Row
                  key={t.entryT}
                  label={`${t.side === "long" ? "Buy" : "Short"} at ${priceOf(t.entry)}, out at ${priceOf(t.exit)}`}
                  sub={`${when(t.entryT)} to ${when(t.exitT)}, ${t.how === "end" ? "closed at the end" : t.how === "signal" ? "closed by the rule" : t.how}`}
                  value={signedPct(t.net * 100, 2)}
                  tone={changeTone(t.net)}
                />
              ))}
            </List>
          </More>
        </Section>
      )}
    </section>
  );
}
