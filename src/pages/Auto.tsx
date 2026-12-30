// Auto plans: buy on a schedule, keep a mix, trail a stop. Rules the user
// sets that predict nothing. Each order a plan makes is one hand order, with
// the same preview, checks and saving as one placed by hand (engine::auto_plan).
// Before a plan starts it shows what it costs a year and what it would have
// done on past prices, the worst of it included. Strategies that predict stay
// on the Autopilot page, behind the Strategy Passport.

import { _t } from "../i18n/t";
import { useMemo, useState } from "react";
import { Pause, Play, Plus, Repeat, Trash2 } from "lucide-react";
import { Badge, Button, Card, Empty, Field, List, ListRow, Notice, Page, Segmented, inputCls, money } from "../design";
import { ConfirmAction } from "../pagekit";
import { useStore } from "../store";
import { accountFor, useChosenAccount } from "../account";
import { loadHistory } from "../trading/realtest";
import { fmtDateTime } from "../lib/intl";
import { marketLabel, type TicketRoute } from "../ticket";
import type { Market } from "../types";
import {
  PLAN_PHRASE,
  ROUTE_WORD,
  capsFor,
  closesOf,
  createPlan,
  deletePlan,
  draftProblem,
  forecastLines,
  forecastPlan,
  pastOf,
  pausePlan,
  planWords,
  resumePlan,
  type Every,
  type PlanCaps,
  type PlanKind,
  type PlanView,
  type Series,
} from "../auto";

type Kind = PlanKind["kind"];
/** Three years of daily closes, or for shares, which rest at weekends, four for the preview. */
const PAST_DAYS = 1095;

const when = (ms: number) => fmtDateTime(new Date(ms), "en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const num = (s: string) => (s.trim() === "" ? NaN : Number(s));

/** Spot markets a plan may use: no perps, no prediction markets. */
const spot = (m: Market) => m.venue !== "perps" && m.kind !== "prediction";

export function Auto() {
  const { auto, markets, live, limits } = useStore();
  const [creating, setCreating] = useState(false);
  const sym = useMemo(() => {
    const by = new Map(markets.map((m) => [m.id, m.symbol]));
    return (id: string) => by.get(id) ?? id;
  }, [markets]);

  if (!auto) {
    return (
      <Page title="Auto plans">
        <Card>
          <Empty icon={Repeat} title="Auto plans run in the desktop app">
            Buy on a schedule, keep a mix of coins or move a stop up behind the price. This browser version has no engine to run them.
          </Empty>
        </Card>
      </Page>
    );
  }
  const plans = auto.plans.filter((p) => p.state !== "ended");
  const ended = auto.plans.filter((p) => p.state === "ended");

  return (
    <Page
      title="Auto plans"
      subtitle="Rules you set. They predict nothing: buy on a schedule, keep your mix, move a stop up."
      right={
        !creating && (
          <Button onClick={() => setCreating(true)} icon={Plus}>
            New plan
          </Button>
        )
      }
    >
      {(auto.held || limits.killSwitch) && plans.length > 0 && (
        <Notice tone="danger" title="Kill switch is on">
          Every plan waits. Nothing is bought until you switch it off.
        </Notice>
      )}
      {creating && <NewPlan markets={markets.filter(spot)} sym={sym} liveOn={live} onDone={() => setCreating(false)} />}
      {plans.length === 0 && !creating ? (
        <Card>
          <Empty
            icon={Repeat}
            title="No plan yet"
            action={
              <Button onClick={() => setCreating(true)} icon={Plus}>
                New plan
              </Button>
            }
          >
            For example: buy $25 of BTC every week, on practice money first.
          </Empty>
        </Card>
      ) : (
        plans.map((p) => <PlanCard key={p.id} p={p} sym={sym} />)
      )}
      {ended.length > 0 && (
        <Card title="Ended">
          <List>
            {ended.map((p) => (
              <ListRow key={p.id} title={p.name} subtitle={p.note || planWords(p.kind, sym)} right={<DeleteButton id={p.id} />} />
            ))}
          </List>
        </Card>
      )}
    </Page>
  );
}

function DeleteButton({ id }: { id: string }) {
  const [err, setErr] = useState("");
  return (
    <>
      <ConfirmAction
        title="Delete plan"
        question="Delete this plan? What it bought stays held, a stop it set stays where it is."
        confirmLabel="Delete"
        icon={Trash2}
        variant="ghost"
        size="sm"
        onConfirm={() => deletePlan(id).catch((e) => setErr(errText(e)))}
      >
        Delete
      </ConfirmAction>
      {err && <span className="text-[13px] text-down">{err}</span>}
    </>
  );
}

function PlanCard({ p, sym }: { p: PlanView; sym: (id: string) => string }) {
  const [phrase, setPhrase] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const real = p.route === "live";
  const run = async (f: () => Promise<unknown>) => {
    setBusy(true);
    setMsg("");
    try {
      const r = await f();
      if (typeof r === "string") setMsg(r);
      setPhrase("");
    } catch (e) {
      setMsg(errText(e));
    } finally {
      setBusy(false);
    }
  };
  const buys = p.kind.kind !== "trail";
  return (
    <Card
      title={p.name}
      right={
        <span className="flex items-center gap-2">
          <Badge tone={real ? "bad" : p.route === "demo" ? "accent" : "neutral"}>{ROUTE_WORD[p.route]}</Badge>
          <Badge tone={p.state === "running" ? "good" : "warn"}>{p.state === "running" ? "Running" : "Paused"}</Badge>
        </span>
      }
    >
      <p className="text-[15px] text-ink">{planWords(p.kind, sym)}</p>
      <p className="mt-1 text-[13px] text-muted">
        {p.state === "running" ? (p.kind.kind === "trail" ? "Watching the price." : `Next run ${when(p.nextMs)}.`) : p.note}
      </p>
      {buys && (
        <p className="mt-1 text-[13px] text-muted tabular">
          Today {money(p.spentTodayUsd)} of {money(p.caps.perDayUsd)} · this month {money(p.spentMonthUsd)} of {money(p.caps.perMonthUsd)} · at most {money(p.caps.perOrderUsd)} an order
        </p>
      )}
      {p.runs.length > 0 && (
        <ul className="mt-3 space-y-1 text-[13px]">
          {p.runs
            .slice(-3)
            .reverse()
            .map((r, i) => (
              <li key={`${r.atMs}-${i}`} className={r.ok ? "text-muted" : "text-down"}>
                {when(r.atMs)} · {r.text}
              </li>
            ))}
        </ul>
      )}
      <div className="mt-3 flex flex-wrap items-end gap-2">
        {p.state === "running" ? (
          <Button variant="secondary" size="sm" icon={Pause} disabled={busy} onClick={() => run(() => pausePlan(p.id))}>
            Pause
          </Button>
        ) : (
          <>
            {real && (
              <input
                className={`${inputCls} max-w-xs`}
                value={phrase}
                onChange={(e) => setPhrase(e.target.value)}
                placeholder={PLAN_PHRASE}
                aria-label={`Type ${PLAN_PHRASE} to resume with real money`}
              />
            )}
            <Button size="sm" icon={Play} disabled={busy || (real && phrase.trim() !== PLAN_PHRASE)} onClick={() => run(() => resumePlan(p.id, phrase))}>
              Resume
            </Button>
          </>
        )}
        <DeleteButton id={p.id} />
      </div>
      {msg && <p className="mt-2 text-[13px] text-muted">{msg}</p>}
    </Card>
  );
}

const KINDS: { id: Kind; label: string }[] = [
  { id: "buy", label: "Buy regularly" },
  { id: "mix", label: "Keep a mix" },
  { id: "trail", label: "Trailing stop" },
];
const EVERY: { id: Every; label: string }[] = [
  { id: "day", label: "Daily" },
  { id: "week", label: "Weekly" },
  { id: "month", label: "Monthly" },
];
const ROUTES: { id: TicketRoute; label: string }[] = [
  { id: "paper", label: "Practice" },
  { id: "demo", label: "Demo" },
  { id: "live", label: "Real money" },
];

function NewPlan({ markets, sym, liveOn, onDone }: { markets: Market[]; sym: (id: string) => string; liveOn: Parameters<typeof accountFor>[1]; onDone: () => void }) {
  const chosen = useChosenAccount();
  const { hand } = useStore();
  const first = markets[0]?.id ?? "";
  const second = markets[1]?.id ?? first;
  const [kind, setKind] = useState<Kind>("buy");
  const [route, setRoute] = useState<TicketRoute>(() => accountFor(chosen, liveOn));
  const [market, setMarket] = useState(first);
  const [usd, setUsd] = useState("25");
  const [every, setEvery] = useState<Every>("week");
  const [mix, setMix] = useState<{ marketId: string; pct: string }[]>([
    { marketId: first, pct: "50" },
    { marketId: second, pct: "50" },
  ]);
  const [band, setBand] = useState("5");
  const [trail, setTrail] = useState("10");
  const [amount, setAmount] = useState("1000");
  const [caps, setCaps] = useState<{ o: string; d: string; m: string } | null>(null);
  const [name, setName] = useState("");
  const [phrase, setPhrase] = useState("");
  const [lines, setLines] = useState<string[] | null>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");

  const plan: PlanKind =
    kind === "buy"
      ? { kind, marketId: market, usd: num(usd), every }
      : kind === "mix"
        ? { kind, targets: mix.map((t) => ({ marketId: t.marketId, pct: num(t.pct) })), bandPct: num(band), every }
        : { kind, marketId: market, pct: num(trail) };
  // Caps follow the amount until the user sets them.
  const auto: PlanCaps = kind === "buy" ? capsFor(num(usd), every) : kind === "mix" ? { perOrderUsd: num(amount), perDayUsd: num(amount), perMonthUsd: num(amount) * 2 } : { perOrderUsd: 0, perDayUsd: 0, perMonthUsd: 0 };
  const planCaps: PlanCaps = caps ? { perOrderUsd: num(caps.o), perDayUsd: num(caps.d), perMonthUsd: num(caps.m) } : auto;
  const problem = draftProblem(plan, planCaps);
  const real = route === "live";
  const changed = () => setLines(null);

  const preview = async () => {
    setBusy("Loading past prices");
    setErr("");
    try {
      const ids = plan.kind === "mix" ? plan.targets.map((t) => t.marketId) : [plan.marketId];
      const ctrl = new AbortController();
      const series: Series[] = await Promise.all(
        ids.map(async (id) => {
          const bars = await loadHistory(pastOf(id, sym(id)), "1d", PAST_DAYS, ctrl.signal, () => undefined);
          return { marketId: id, closes: closesOf(bars.t, bars.c, bars.n) };
        }),
      );
      const f = await forecastPlan(plan, route, num(amount) || 0, series);
      setLines(forecastLines(f, plan));
    } catch (e) {
      setErr(`No preview: ${errText(e)}`);
    } finally {
      setBusy("");
    }
  };

  const start = async () => {
    setBusy(_t("Starting"));
    setErr("");
    try {
      await createPlan({ name, kind: plan, route, caps: planCaps, phrase: real ? phrase : "" });
      onDone();
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy("");
    }
  };

  const select = (value: string, set: (v: string) => void, label: string) => (
    <select
      className={inputCls}
      value={value}
      aria-label={label}
      onChange={(e) => {
        set(e.target.value);
        changed();
      }}
    >
      {markets.map((m) => (
        <option key={m.id} value={m.id}>
          {marketLabel(m)}
        </option>
      ))}
    </select>
  );
  const input = (value: string, set: (v: string) => void, label: string) => (
    <input
      className={inputCls}
      inputMode="decimal"
      value={value}
      aria-label={label}
      onChange={(e) => {
        set(e.target.value);
        changed();
      }}
    />
  );

  return (
    <Card title="New plan">
      <div className="space-y-4">
        <Segmented options={KINDS} value={kind} onChange={(k) => (setKind(k), setCaps(null), changed())} label="Kind of plan" />
        <Segmented options={ROUTES} value={route} onChange={(r) => (setRoute(r), changed())} label="Account" />
        {kind === "buy" && (
          <div className="grid gap-3 sm:grid-cols-[1fr_1fr_1.5fr]">
            <Field label="Coin">{select(market, setMarket, _t("Coin"))}</Field>
            <Field label="Amount in $">{input(usd, setUsd, "Amount in dollars")}</Field>
            <Field label="How often">
              <Segmented options={EVERY} value={every} onChange={(v) => (setEvery(v), changed())} label="How often" />
            </Field>
          </div>
        )}
        {kind === "mix" && (
          <div className="space-y-3">
            {mix.map((t, i) => (
              <div key={i} className="grid grid-cols-[1fr_7rem_auto] items-end gap-2">
                <Field label={i === 0 ? "Coin" : ""}>{select(t.marketId, (v) => setMix((x) => x.map((y, j) => (j === i ? { ...y, marketId: v } : y))), `Coin ${i + 1}`)}</Field>
                <Field label={i === 0 ? "Share %" : ""}>{input(t.pct, (v) => setMix((x) => x.map((y, j) => (j === i ? { ...y, pct: v } : y))), `Share of coin ${i + 1}`)}</Field>
                <Button variant="ghost" size="sm" disabled={mix.length <= 2} onClick={() => (setMix((x) => x.filter((_, j) => j !== i)), changed())}>
                  Remove
                </Button>
              </div>
            ))}
            {mix.length < 8 && (
              <Button variant="secondary" size="sm" icon={Plus} onClick={() => (setMix((x) => [...x, { marketId: first, pct: "0" }]), changed())}>
                Add coin
              </Button>
            )}
            <div className="grid gap-3 sm:grid-cols-[1fr_1.5fr_1fr]">
              <Field label="Trade back at points off">{input(band, setBand, "Trade back at points off")}</Field>
              <Field label="Check">
                <Segmented options={EVERY} value={every} onChange={(v) => (setEvery(v), changed())} label="How often to check" />
              </Field>
              <Field label="For the preview: $ in the mix">{input(amount, setAmount, "Dollars in the mix for the preview")}</Field>
            </div>
            <p className="text-[13px] text-muted">The plan trades what you already hold of these coins on this account. Buy them first.</p>
          </div>
        )}
        {kind === "trail" && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Coin you hold">{select(market, setMarket, "Coin you hold")}</Field>
            <Field label="% under the highest price">{input(trail, setTrail, "Percent under the highest price")}</Field>
            <Field label="For the preview: $ held">{input(amount, setAmount, "Dollars held for the preview")}</Field>
          </div>
        )}
        {kind !== "trail" && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Most per order $">{input(caps?.o ?? String(auto.perOrderUsd || ""), (v) => setCaps({ o: v, d: caps?.d ?? String(auto.perDayUsd), m: caps?.m ?? String(auto.perMonthUsd) }), "Most per order")}</Field>
            <Field label="Most per day $">{input(caps?.d ?? String(auto.perDayUsd || ""), (v) => setCaps({ o: caps?.o ?? String(auto.perOrderUsd), d: v, m: caps?.m ?? String(auto.perMonthUsd) }), "Most per day")}</Field>
            <Field label="Most per month $">{input(caps?.m ?? String(auto.perMonthUsd || ""), (v) => setCaps({ o: caps?.o ?? String(auto.perOrderUsd), d: caps?.d ?? String(auto.perDayUsd), m: v }), "Most per month")}</Field>
            <p className="text-[13px] text-muted sm:col-span-3">The caps count what is bought, before fees and spread.</p>
          </div>
        )}
        <Field label="Name (optional)">
          <input className={inputCls} value={name} maxLength={40} onChange={(e) => setName(e.target.value)} aria-label="Name" />
        </Field>
        {real && (
          <Notice tone="warning" title="Real money">
            Each order goes through the same preview and checks as an order by hand, inside your limits for real orders by hand
            {hand ? ` (${money(hand.limits.perOrderUsd)} an order, ${money(hand.limits.perDayUsd)} a day)` : ""}. The kill switch stops it at once. After a restart it waits until you resume it;
            buys missed meanwhile are not made up.
          </Notice>
        )}
        {lines && (
          <Card title="Before you start" padded>
            <ul className="space-y-1.5 text-[14px] text-ink">
              {lines.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          </Card>
        )}
        {real && lines && (
          <Field label={`Type ${PLAN_PHRASE} to start it with real money`}>
            <input className={inputCls} value={phrase} onChange={(e) => setPhrase(e.target.value)} placeholder={PLAN_PHRASE} aria-label="Confirmation phrase" />
          </Field>
        )}
        {(problem || err) && <p className="text-[13px] text-down" role="alert">{err || problem}</p>}
        <div className="flex flex-wrap gap-2">
          {!lines ? (
            <Button onClick={preview} disabled={!!problem || !!busy}>
              {busy || "Show what it costs"}
            </Button>
          ) : (
            <Button onClick={start} disabled={!!problem || !!busy || (real && phrase.trim() !== PLAN_PHRASE)}>
              {busy || "Start plan"}
            </Button>
          )}
          <Button variant="ghost" onClick={onDone}>
            Cancel
          </Button>
        </div>
      </div>
    </Card>
  );
}
