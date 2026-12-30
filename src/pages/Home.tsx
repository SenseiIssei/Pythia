import { _t } from "../i18n/t";
import { Suspense, lazy, memo, useState } from "react";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Bell,
  BookOpen,
  ChevronDown,
  FileText,
  HelpCircle,
  PauseCircle,
  Plane,
  Plug,
  Plus,
  Power,
  Repeat,
  ShieldAlert,
  ShieldCheck,
  Target,
  TriangleAlert,
  Wallet,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import {
  AreaChart,
  BigNumber,
  Button,
  Card,
  Change,
  Chip,
  Empty,
  List,
  ListRow,
  Notice,
  RangeChips,
  SectionTitle,
  Skeleton,
  changeTone,
  money,
  signedPct,
  type Range,
} from "../design";
import { IdeasCard } from "../ideas/IdeasCard";
import { REAL_VENUES, accountFor, useChosenAccount } from "../account";
import { Explain } from "../components/Explain";
import { FirstOrder } from "../components/FirstOrder";
import { getEngine } from "../engine";
import { liveMode } from "../live";
import { ShortNote, ShortTitle } from "../components/ShortHolding";
import { openPage, requestNewAutopilot } from "../navigate";
import { useStore } from "../store";
import { setUiMode, useAdvanced } from "../uiMode";
import { useAutopilotList } from "../autopilotList";
import { groupByMoney } from "../autopilot";
import { anyShort, autopilotsWords, change, combinedCurve, combinedHoldings, holdingSide, inRange, positionHoldings, usefulRanges, type Point } from "../flows/homeView";
import { totals } from "../flows/autopilotView";
import { dayKey, moneyWord, ownDay, timeOfDay, timeline, type ActivityKind } from "../flows/activity";
import { fmtDay, fmtNumber } from "../lib/intl";

// Each loaded only for who needs it: the own account, a holding that was opened, the lab where an engine runs.
const RealAccount = lazy(() => import("../components/RealAccount").then((m) => ({ default: m.RealAccount })));
const AssetSheet = lazy(() => import("../components/AssetDetail").then((m) => ({ default: m.AssetSheet })));
const InsightsCard = lazy(() => import("../components/Insights").then((m) => ({ default: m.InsightsCard })));

const RANGE_WORDS: Record<Range, string> = {
  "1D": "past day",
  "1W": "past week",
  "1M": "past month",
  "1Y": "past year",
  Max: "since the start",
};

const ACTIVITY_ICON: Record<ActivityKind, LucideIcon> = {
  buy: ArrowDownLeft,
  sell: ArrowUpRight,
  rebalance: Repeat,
  autopilot: Plane,
  alert: Bell,
  risk: ShieldAlert,
  refused: XCircle,
  summary: FileText,
};

/**
 * The default view, written for someone who has never traded.
 *
 * Whoever trades their own account sees that first, and what the autopilots do
 * with practice money below it. Then the portfolio, the way a banking app
 * shows it: one big number, the change in green or red, a chart with ranges. Then whether it is
 * running and with what money, with the stop button; what it holds; what
 * happened today; and the few things from the lab worth knowing. Every number
 * is in plain words or currency. Anything a beginner cannot act on is not here.
 */
export function Home() {
  const { portfolio, positions, journal, strategies, markets, forecasts, forecastStats, live, limits } = useStore();
  const api = useAutopilotList();
  const advanced = useAdvanced();
  const [range, setRange] = useState<Range>("1D");
  const [scrub, setScrub] = useState<number | null>(null);
  const [asset, setAsset] = useState<string | null>(null);
  const now = Date.now();

  const realMoney = live.armed && !live.paper && !live.dryRun;
  const running = strategies.filter((s) => s.state !== "paused" && s.id !== "manual").length;
  const realPositions = positions.filter((p) => p.live).length;
  const loading = api.loading || (portfolio.equity <= 0 && markets.length === 0);

  // With autopilots the portfolio is theirs; without, it is the practice account.
  // Real money never adds into the practice total: it has its own line below.
  const byMoney = groupByMoney(api.autopilots);
  const t = totals(byMoney.practice);
  const tReal = totals(byMoney.real);
  const viaAutopilots = t.count > 0;
  const full: Point[] = combinedCurve(byMoney.practice, now);
  const ranges = usefulRanges(full, now);
  const shownRange: Range = ranges.includes(range) ? range : "Max";
  const pts = viaAutopilots ? inRange(full, shownRange, now) : [];
  const values = viaAutopilots ? pts.map((p) => p[1]) : portfolio.equityCurve;
  const value = viaAutopilots ? t.value : portfolio.equity;
  const delta = viaAutopilots ? change(pts) : { abs: portfolio.equity - portfolio.dayStartEquity, pct: portfolio.dayStartEquity > 0 ? ((portfolio.equity - portfolio.dayStartEquity) / portfolio.dayStartEquity) * 100 : null };
  const words = viaAutopilots ? RANGE_WORDS[shownRange] : _t("today");

  const shownValue = scrub != null && values[scrub] != null ? values[scrub] : value;
  const scrubWords = scrub != null && viaAutopilots && pts[scrub] ? whenWords(pts[scrub][0], shownRange) : null;
  const scrubDelta = scrub != null && values.length > 0 ? values[scrub] - values[0] : null;

  const held = viaAutopilots ? combinedHoldings(api.autopilots, positions) : positionHoldings(positions);
  // Someone with no autopilot yet gets the welcome card with the first step.
  const noAutopilot = !loading && t.count + tReal.count === 0;
  const chosen = useChosenAccount();
  const account = accountFor(chosen, live);
  const own = liveMode() !== "none" && account === "live";
  const newcomer = noAutopilot && !own;
  const day = timeline({ journal, markets }, now).find((d) => d.key === dayKey(now));
  // Next to an own account, a practice buy without a word would look like a real one.
  const today = day && own && noAutopilot ? ownDay(day) : day;
  // Practice money is shown to whoever uses it, not to somebody who has only just installed the app.
  const bare = noAutopilot && (own || (liveMode() !== "none" && chosen === null && account === "paper" && positions.length === 0));
  // A line that has not moved says nothing: a short note instead of a tall flat chart.
  const flat = values.length < 2 || Math.max(...values) - Math.min(...values) < 0.005;

  return (
    <>
    {/* Outside the spaced column, or it would leave a gap above the first card. */}
    <h1 className="sr-only">Home</h1>
    <div className="mx-auto w-full max-w-2xl space-y-6 pb-8">

      {own && (
        <Suspense fallback={<Card label="Your account"><Skeleton className="h-11 w-56" /></Card>}>
          <RealAccount connected={REAL_VENUES.some((v) => live.connected.includes(v))} />
        </Suspense>
      )}
      {newcomer && <WelcomeCard demo={liveMode() === "none" && !api.mocked} />}

      {/* The portfolio of the autopilots and the practice account; without either there is nothing to show. */}
      {!bare && <section aria-label="Portfolio" className="space-y-4">
        {own && <SectionTitle>Autopilots and practice</SectionTitle>}
        {loading ? (
          <div className="space-y-3">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-11 w-56" />
            <Skeleton className="h-4 w-40" />
            <Skeleton className="mt-4 h-[200px] w-full rounded-card" />
          </div>
        ) : (
          <>
            <BigNumber
              size="xl"
              label={
                <span className="inline-flex items-center gap-1.5">
                  {viaAutopilots ? autopilotsWords(t.count, tReal.count > 0) : realMoney ? "Your account" : "Practice balance"}
                  <Explain term="Equity" label="balance" />
                </span>
              }
              value={money(shownValue)}
              sub={
                scrubWords ? (
                  <Change usd={scrubDelta} tone={changeTone(scrubDelta)} suffix={scrubWords} />
                ) : (
                  <Change usd={delta.abs} pct={delta.pct} tone={changeTone(delta.abs)} suffix={words} />
                )
              }
            />
            <AreaChart
              data={flat ? [] : values}
              height={flat ? 72 : 200}
              label={`${viaAutopilots ? "Portfolio" : "Balance"} over the ${words}, ${delta.abs >= 0 ? "up" : "down"} ${money(Math.abs(delta.abs))}`}
              baseline={values.length > 1 ? values[0] : undefined}
              onScrub={(s) => setScrub(s ? s.index : null)}
              empty={viaAutopilots ? "The chart fills in as the autopilots trade." : "The chart fills in as new prices arrive."}
            />
            {viaAutopilots && <RangeChips value={shownRange} onChange={setRange} disabled={(["1D", "1W", "1M", "1Y"] as Range[]).filter((r) => !ranges.includes(r))} />}
          </>
        )}
      </section>}

      {/* Real money, apart from practice */}
      {!loading && tReal.count > 0 && (
        <Card title={tReal.count === 1 ? "Real money, one autopilot" : `Real money, ${tReal.count} autopilots`}>
          <BigNumber size="md" value={money(tReal.value)} sub={<Change usd={tReal.pnl} pct={tReal.pnlPct} tone={changeTone(tReal.pnl)} suffix="since start" />} />
        </Card>
      )}

      {/* Is it running, is real money at risk, how do I stop it */}
      <StatusCard
        realMoney={realMoney}
        practiceArmed={live.armed && !realMoney}
        own={own || bare}
        killed={limits.killSwitch}
        running={running}
        autopilots={t.count + tReal.count}
        loading={loading}
        realPositions={realPositions}
        blockedReason={live.armed ? live.blockedReason : undefined}
      />

      {/* What it holds */}
      {!bare && <section aria-labelledby="home-holdings" className="space-y-2">
        <SectionTitle>
          <span id="home-holdings">Holdings</span>
        </SectionTitle>
        <Card>
          {loading ? (
            <RowSkeletons n={3} />
          ) : held.length === 0 ? (
            <Empty icon={Wallet} title="All in cash" compact action={!viaAutopilots && !newcomer ? <Button size="sm" icon={Plus} onClick={() => requestNewAutopilot()}>Start an autopilot</Button> : undefined}>
              {viaAutopilots ? "The autopilots hold nothing right now and wait for a signal." : "Nothing is bought yet. An autopilot buys and sells for you."}
            </Empty>
          ) : (
            <>
              <List className="-my-2">
                {held.slice(0, 8).map((h) => {
                  const side = holdingSide(h);
                  return (
                    <ListRow
                      key={h.key ?? h.marketId}
                      ticker={h.coin}
                      title={side.short ? <ShortTitle coin={h.coin} /> : h.coin}
                      subtitle={`${side.short ? "Short " : ""}${fmtQty(side.qty)} ${h.coin.split("/")[0]}${h.byHand ? ", by hand" : ""}`}
                      right={money(side.size)}
                      rightSub={<Change pct={h.pnlPct} tone={changeTone(h.pnl)} size="sm" />}
                      onClick={() => setAsset(h.marketId)}
                    />
                  );
                })}
              </List>
              {anyShort(held.slice(0, 8)) && <ShortNote />}
            </>
          )}
        </Card>
      </section>}

      {/* What happened today */}
      <section aria-labelledby="home-today" className="space-y-2">
        <SectionTitle
          right={
            <button type="button" onClick={() => openPage("activity")} className="rounded py-0.5 text-[15px] font-semibold text-accent hover:underline">
              See all
            </button>
          }
        >
          <span id="home-today">Today</span>
        </SectionTitle>
        <Card>
          {!today || today.items.length === 0 ? (
            <p className="py-1 text-[15px] text-muted">Nothing happened yet today. Trades and alerts show up here as they happen.</p>
          ) : (
            <>
              {today.summary && <p className="mb-1 text-[13px] text-muted">{today.summary}</p>}
              <List className="-mb-2">
                {today.items.slice(0, 5).map((it) => (
                  <ListRow
                    key={it.id}
                    icon={ACTIVITY_ICON[it.kind]}
                    title={it.title}
                    subtitle={it.detail}
                    right={it.amount}
                    rightSub={
                      <span className="inline-flex items-center gap-1.5 text-muted">
                        {it.real ? <Chip tone="bad">Real</Chip> : own && moneyWord(it) && <Chip>{moneyWord(it)}</Chip>}
                        {timeOfDay(it.ts)}
                      </span>
                    }
                  />
                ))}
              </List>
            </>
          )}
        </Card>
      </section>

      <IdeasCard />

      {/* The lab's three most important things today (hidden without an engine). */}
      {liveMode() !== "none" && LAB_TODAY}

      {/* Always one step from what the research has found (the welcome card carries it for newcomers). */}
      {!newcomer && RESEARCH}

      {/* What it thinks (only where a forecaster runs) */}
      <TopPredictions forecasts={forecasts} untrusted={forecastStats.trustedSources === 0} />

      {!(own && noAutopilot) && <WeekReport practice={own && tReal.count === 0} />}

      {advanced && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <MiniStat label="Markets watched" value={markets.length} />
          <MiniStat label="Strategies running" value={running} />
          <MiniStat label="Trades made today" value={journal.filter((j) => j.kind === "fill").length} />
          <MiniStat label="Things it owns" value={positions.length} />
        </div>
      )}

      {EXPLAINER}
      {asset && (
        <Suspense fallback={null}>
          <AssetSheet marketId={asset} onClose={() => setAsset(null)} />
        </Suspense>
      )}
    </div>
    </>
  );
}

/**
 * The first step, for someone with neither an account nor an autopilot. Honest
 * on purpose: nothing here has been shown to make money.
 */
function WelcomeCard({ demo }: { demo: boolean }) {
  return (
    <Card label="Welcome">
      <h2 className="mb-4 text-[22px] font-bold leading-tight tracking-tight text-ink">{demo ? "Trade your own account" : "Three steps to your first order"}</h2>
      {demo ? <p className="text-[15px] leading-relaxed text-muted">This browser version is a demo with practice money. Your own account needs the Chartaurus desktop app.</p> : <FirstOrder />}
      <div className="mt-5 flex flex-wrap gap-2">
        {!demo && (
          <Button icon={Plug} onClick={() => openPage("connect")}>
            Connect an account
          </Button>
        )}
        <Button variant={demo ? "primary" : "ghost"} onClick={() => requestNewAutopilot()}>
          Start a practice autopilot
        </Button>
      </div>
      <p className="mt-3 text-[13px] leading-relaxed text-faint">Chartaurus gives no advice, and no strategy in it has been shown to make money.</p>
    </Card>
  );
}

function whenWords(ts: number, range: Range): string {
  const d = new Date(ts);
  if (range === "1D") return `at ${timeOfDay(ts)}`;
  const day = fmtDay(d, "en-GB", { day: "numeric", month: "short", ...(range === "1Y" || range === "Max" ? { year: "numeric" } : {}) });
  return range === "1W" ? `on ${day}, ${timeOfDay(ts)}` : `on ${day}`;
}

function fmtQty(q: number): string {
  const a = Math.abs(q);
  const dp = a >= 100 ? 2 : a >= 1 ? 4 : 6;
  return fmtNumber(Number(q.toFixed(dp)), "en-US", { maximumFractionDigits: dp });
}

function RowSkeletons({ n }: { n: number }) {
  return (
    <div>
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="flex items-center gap-3 py-3">
          <Skeleton className="h-10 w-10 rounded-full" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-1/3" />
            <Skeleton className="h-3 w-1/2" />
          </div>
          <Skeleton className="h-4 w-16" />
        </div>
      ))}
    </div>
  );
}

function MiniStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="min-w-0 rounded-card bg-surface-2 px-4 py-3">
      <div className="flex items-center gap-1 text-[12px] text-muted">
        <span className="truncate">{label}</span>
        <Explain term={label} label={label} />
      </div>
      <div className="tabular text-xl font-bold text-ink">{value}</div>
    </div>
  );
}

/**
 * Whether it is running and with what money, the stop button beside it, and
 * anything that needs attention spelled out.
 */
const StatusCard = memo(function StatusCard({
  realMoney,
  practiceArmed,
  own,
  killed,
  running,
  autopilots,
  loading,
  realPositions,
  blockedReason,
}: {
  realMoney: boolean;
  practiceArmed: boolean;
  /** The person trades their own account, or has not started with anything yet. */
  own: boolean;
  killed: boolean;
  running: number;
  autopilots: number;
  loading: boolean;
  realPositions: number;
  blockedReason?: string;
}) {
  const problems: string[] = [];
  if (realPositions > 0 && !realMoney) {
    problems.push(`${realPositions} position${realPositions > 1 ? "s were" : " was"} bought for real earlier and ${realPositions > 1 ? "are" : "is"} still open at the broker.`);
  }
  if (blockedReason) problems.push(`New trades are on hold: ${blockedReason}`);

  let headline: string;
  let detail: string;
  let tint: string;
  let Icon: LucideIcon;
  if (killed) {
    headline = "Stopped by you";
    detail = "It is not opening anything new. It can still close what it already owns.";
    tint = "bg-down/10 text-down";
    Icon = Power;
  } else if (realMoney) {
    headline = "Real trading is on";
    detail = "Orders go to your real account and can lose real money. Stop new ones at any time with the button.";
    tint = "bg-down text-on-down";
    Icon = TriangleAlert;
  } else if (own) {
    headline = "Real trading is off";
    detail = "No real order can go out until you switch it on under Trade.";
    tint = "bg-surface-2 text-muted";
    Icon = PauseCircle;
  } else if (!loading && running === 0 && autopilots === 0) {
    headline = "Paused: nothing is switched on";
    detail = "This balance is practice money. It will not trade until a strategy or an autopilot runs.";
    tint = "bg-warn/10 text-warn";
    Icon = PauseCircle;
  } else {
    headline = "Running in practice mode";
    detail = practiceArmed
      ? "Fake money on real prices. A test connection to a broker is switched on, but on its practice account."
      : "This balance is practice money on real prices. Its trades are simulated and never reach a broker.";
    tint = "bg-up/10 text-up";
    Icon = ShieldCheck;
  }

  return (
    <Card label="Status">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="flex min-w-0 flex-1 basis-60 items-start gap-3">
          <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${tint}`} aria-hidden>
            <Icon size={19} />
          </span>
          <div className="min-w-0">
            <div className="text-[15px] font-semibold leading-snug text-ink">{headline}</div>
            <p className="mt-0.5 text-[13px] leading-relaxed text-muted">{detail}</p>
          </div>
        </div>
        <Button variant={killed ? "primary" : "secondary"} size="sm" icon={Power} onClick={() => getEngine().setKill(!killed)}>
          {killed ? "Let it trade again" : "Stop everything"}
        </Button>
      </div>
      {problems.length > 0 && (
        <div className="mt-4 space-y-2">
          {problems.map((p) => (
            <Notice key={p} tone="warning">
              {p}
            </Notice>
          ))}
        </div>
      )}
    </Card>
  );
});

const WEEK_KEY = "pythia.weekStart.v1";

interface Week {
  week: number;
  equity: number;
  since: number;
}
/** Read from the store once; the page draws every time a price moves. */
let kept: Week | null | undefined;

/** Monday 00:00 UTC of the current week, in ms. */
function weekStartMs(now: number): number {
  const d = new Date(now);
  const day = (d.getUTCDay() + 6) % 7; // Monday = 0
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - day);
}

/**
 * This week in plain words: trades made, up or down, and whether its
 * predictions have earned any trust yet. The balance at the start of the week
 * is remembered in this browser the first time the page opens that week.
 */
function WeekReport({ practice }: { practice: boolean }) {
  const { portfolio, journal, forecastStats } = useStore();
  const now = Date.now();
  const start = weekStartMs(now);

  if (kept === undefined) {
    try {
      kept = JSON.parse(localStorage.getItem(WEEK_KEY) ?? "null") as Week | null;
    } catch {
      kept = null;
    }
  }
  let base = kept;
  // Only a real balance may become the week's starting point: on the first
  // render the engine has not answered yet and equity reads 0.
  const loaded = portfolio.equity > 0;
  if (!base || base.week !== start || !(base.equity > 0)) {
    base = loaded ? { week: start, equity: portfolio.equity, since: now } : null;
    if (base) {
      kept = base;
      try {
        localStorage.setItem(WEEK_KEY, JSON.stringify(base));
      } catch {
        /* the report still works for this visit */
      }
    }
  }
  if (!base) return null;

  const fills = journal.filter((j) => j.kind === "fill" && j.ts >= start).length;
  const oldest = journal.length ? Math.min(...journal.map((j) => j.ts)) : now;
  const atLeast = oldest > start && journal.length > 0; // the journal keeps only recent entries
  const delta = portfolio.equity - base.equity;
  const sinceMonday = base.since - start < 6 * 3_600_000;
  const sinceWords = sinceMonday ? "since Monday" : `since you first opened it this week (${fmtDay(new Date(base.since), "en", { weekday: "long" })})`;

  const checked = forecastStats.resolved;
  const trusted = forecastStats.trustedSources;
  const moved = Math.abs(delta) >= 0.005;

  return (
    <Card title={practice ? "This week, practice money" : "This week"}>
      <p className="text-[15px] leading-relaxed text-muted">
        {fills === 0 ? (
          <>Chartaurus has not made any trades yet</>
        ) : (
          <>
            Chartaurus made{" "}
            <b className="font-semibold text-ink">
              {atLeast ? "at least " : ""}
              {fills}
            </b>{" "}
            trade{fills === 1 ? "" : "s"}
          </>
        )}{" "}
        and is{" "}
        {moved ? (
          <b className={`font-semibold ${delta >= 0 ? "text-up" : "text-down"}`}>
            {delta >= 0 ? "up" : "down"} {money(Math.abs(delta))}
          </b>
        ) : (
          <b className="font-semibold text-ink">exactly where it started</b>
        )}{" "}
        {sinceWords}.{" "}
        {checked === 0
          ? "None of its predictions has been checked against reality yet."
          : trusted === 0
            ? `Its predictions have been checked ${fmtNumber(checked)} times and none of its sources beats the market yet, so it is not betting on them.`
            : `Its predictions have been checked ${fmtNumber(checked)} times, and ${trusted} source${trusted === 1 ? " has" : "s have"} earned enough trust to be acted on.`}
      </p>
    </Card>
  );
}

/**
 * The three markets it currently has the strongest view on, in words.
 *
 * A beginner does not need the pooled log-odds; they need to know whether the
 * app disagrees with the market, by how much, and whether it has any business
 * disagreeing yet. Left out where no forecaster runs (the browser demo).
 */
function TopPredictions({ forecasts, untrusted }: { forecasts: ReturnType<typeof useStore>["forecasts"]; untrusted: boolean }) {
  if (liveMode() === "none") return null;
  const top = [...forecasts]
    .filter((f) => f.kind === "outcome")
    .sort((a, b) => Math.abs(b.edge) - Math.abs(a.edge))
    .slice(0, 3);

  return (
    <section aria-labelledby="home-thinks" className="space-y-2">
      <SectionTitle>
        <span id="home-thinks">What it thinks</span>
      </SectionTitle>
      <Card>
        {untrusted && (
          <Notice tone="info" title="It is still learning" className="mb-3">
            Every prediction is written down and checked against what happened. Until its guesses beat the market's own price, it does not act on them.
          </Notice>
        )}
        {top.length === 0 ? (
          <Empty icon={Target} title="No prediction markets yet" compact>
            They usually arrive within a few seconds of starting.
          </Empty>
        ) : (
          <List className="-my-2">
            {top.map((f) => {
              const mine = Math.round(f.ensembleP * 100);
              const mkt = Math.round(f.marketP * 100);
              const diff = mine - mkt;
              return (
                <ListRow
                  key={f.marketId}
                  icon={Target}
                  title={f.symbol}
                  subtitle={
                    <>
                      Market {mkt}%, Chartaurus {mine}%.{" "}
                      {Math.abs(diff) < 1 ? "It agrees." : `It thinks that is ${Math.abs(diff)} point${Math.abs(diff) === 1 ? "" : "s"} too ${diff > 0 ? "low" : "high"}.`}
                      {f.action === "hold" && ` Not acting: ${plainReason(f.reason)}`}
                    </>
                  }
                  right={`${mine}%`}
                  rightSub={<span className={diff > 0 ? "text-up" : diff < 0 ? "text-down" : "text-muted"}>{signedPct(diff, 0).replace("%", " pts")}</span>}
                />
              );
            })}
          </List>
        )}
      </Card>
    </section>
  );
}

/** Translate the engine's reason string out of trading vocabulary. */
function plainReason(reason: string): string {
  if (reason.includes("track record")) return "it has not proven itself yet.";
  if (reason.includes("round-trip cost")) return "the fees would eat the whole difference.";
  if (reason.includes("below the")) return "the difference is too small to be worth the fees.";
  if (reason.includes("no forecaster")) return "nothing has an opinion on this one.";
  return reason;
}

function Explainer() {
  const [open, setOpen] = useState(false);
  return (
    <Card>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls="home-explainer"
        className="flex w-full items-center gap-3 rounded-control text-left text-[15px] font-semibold text-ink"
      >
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-surface-2" aria-hidden>
          <HelpCircle size={18} />
        </span>
        What is this app actually doing?
        <ChevronDown size={18} aria-hidden className={`ml-auto shrink-0 text-faint transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div id="home-explainer" className="mt-4 space-y-3 text-[15px] leading-relaxed text-muted">
          <p>
            You trade your own account at an exchange or broker from here: every order shows its costs first, and only your confirmation sends it. Next to that, Chartaurus
            watches crypto, shares and prediction markets, and autopilots can trade by fixed rules.
          </p>
          <p>
            <b className="font-semibold text-ink">Real money moves only when you say so.</b> Real trading is off until you connect an account and type a confirmation. The
            autopilots start with practice money on real prices, where nothing can be lost.
          </p>
          <p>
            <b className="font-semibold text-ink">It has to earn your trust, literally.</b> Every prediction is written down and later checked against what really
            happened. Until a source of predictions beats the market's own price over a real track record, Chartaurus refuses to act on it. That is why a fresh install
            mostly agrees with the market and trades very little.
          </p>
          <p>
            <b className="font-semibold text-ink">Nobody can promise you profit.</b> Not this app, not anyone. Most automated trading loses money to fees. Only ever use
            money you can afford to lose entirely.
          </p>
          <p className="text-faint">
            Want the full instrument panel with charts, strategies, backtests and risk limits?{" "}
            <button type="button" onClick={() => setUiMode("advanced")} className="font-semibold text-accent underline underline-offset-2">
              Switch on advanced view
            </button>
            . You can switch back any time at the bottom of the menu or in Settings.
          </p>
        </div>
      )}
    </Card>
  );
}

// The same elements on every draw of the page, so that a new price does not draw them again.
const EXPLAINER = <Explainer />;
const LAB_TODAY = (
  <Suspense fallback={null}>
    <InsightsCard />
  </Suspense>
);
const RESEARCH = (
  <Card>
    <List className="-my-2">
      <ListRow icon={BookOpen} title="Research" subtitle="What the lab has tested so far, including what did not work." onClick={() => openPage("research")} />
    </List>
  </Card>
);
