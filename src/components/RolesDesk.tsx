// Four roles weigh one market (docs/AI.md, "Four roles"): reasons for a rise,
// reasons against it, the risks, and one that sums up. The answer is text. The
// way to an order is the order window with its own check and confirmation.

import { useEffect, useRef, useState } from "react";
import { Sparkles } from "lucide-react";
import { Badge, Button, ConfirmSheet, Field, Notice, Segmented, inputCls } from "../design";
import { More, Section, share } from "../pagekit";
import { keepUntilSeen } from "../keepOpen";
import { fmtDay, fmtNumber } from "../lib/intl";
import { openPage } from "../navigate";
import { MAX_WISH, ROLE_DAYS, USUAL_SETUP, loadSetup, orderFor, rolesAsk, rolesClear, rolesPrice, rolesStop, rolesView, saveSetup, settleDue, type Role, type RoleDays, type RolesEntry, type RolesPrice, type RolesScore, type RolesSetup, type RolesView } from "../roles";
import { loadScripts } from "../script/store";
import { useStorePick } from "../store";
import { errorText, offerTicket } from "../ticket";
import { marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { priceIn } from "../trading/quote";
import { ModelField } from "./ModelField";
import { NumField } from "./NumField";
import type { LlmProviderInfo } from "../types";
import { CHART_KEY, useChartPrefs } from "./ChartToolbar";
import { MarketPicker } from "./MarketPicker";

// i18n: words
const TIMES: Record<RoleDays, string> = { "1": "1 day", "7": "7 days", "30": "30 days" };
const TITLE: Record<Role, string> = { pro: "For a higher price", con: "Against it", risk: "The risks" };
const ROLES: Role[] = ["pro", "con", "risk"];
// i18n: words
const WISHES: Record<"pro" | "con" | "risk" | "sum", string> = { ...TITLE, sum: "The summary" };

const inDays = (n: number) => (n === 1 ? "in 1 day" : `in ${n} days`);
const cents = (usd: number) => `$${fmtNumber(usd, "en-US", { minimumFractionDigits: 2, maximumFractionDigits: usd < 0.1 ? 3 : 2 })}`;

export function RolesDesk({ providers }: { providers: LlmProviderInfo[] }) {
  const ready = providers.filter((p) => p.configured);
  const [picked, setPicked] = useState("");
  const provider = ready.find((p) => p.id === picked) ?? ready[0];
  const [model, setModel] = useState("");
  const [chart] = useChartPrefs(CHART_KEY);
  const [own, setOwn] = useState<MarketRef | null>(null);
  const market = own ?? parseMarketKey(chart.market)!;
  const [picking, setPicking] = useState(false);
  const [days, setDays] = useState<RoleDays>("7");
  const [notes, setNotes] = useState("");
  const [setup, setSetupNow] = useState(loadSetup);
  const setSetup = (s: RolesSetup) => {
    setSetupNow(s);
    saveSetup(s);
  };
  // As the Scripts page left them; this page is made anew each time.
  const [scripts] = useState(loadScripts);
  const [script, setScript] = useState(0);
  const [price, setPrice] = useState<RolesPrice | null>(null);
  const [view, setView] = useState<RolesView | null>(null);
  const [shown, setShown] = useState<number | null>(null);
  const [steps, setSteps] = useState<Partial<Record<Role, string[]>> | null>(null);
  const [error, setError] = useState("");
  const [clearing, setClearing] = useState(false);
  const busy = steps != null;
  const stopper = useRef<AbortController | null>(null);

  useEffect(() => {
    let live = true;
    rolesView()
      .then((v) => {
        if (live) setView(v);
        return settleDue(v);
      })
      .then(
        (v) => live && setView(v),
        (e) => live && setError(errorText(e)),
      );
    return () => {
      live = false;
    };
  }, []);

  const id = provider?.id;
  const latest = useRef(0);
  useEffect(() => {
    const mine = ++latest.current;
    if (id)
      rolesPrice(id, model.trim(), setup).then(
        (p) => mine === latest.current && setPrice(p),
        () => mine === latest.current && setPrice(null),
      );
  }, [id, model, setup.maxTokens]);

  const ask = async () => {
    if (!provider) return;
    const { signal } = (stopper.current = new AbortController());
    setSteps({});
    setError("");
    setShown(null);
    try {
      const e = await keepUntilSeen(rolesAsk(provider.id, model.trim(), { market, days, notes: notes.trim(), setup, script: scripts.find((x) => x.id === script) }, (s) => setSteps((old) => old && { ...old, [s.role]: s.points }), signal));
      setShown(e.id);
      setView(await rolesView());
    } catch (e) {
      if (!signal.aborted) setError(errorText(e));
    }
    setSteps(null);
  };
  const stop = () => {
    stopper.current?.abort();
    void rolesStop();
  };

  const entry = view?.entries.find((e) => e.id === shown && e.report);
  return (
    <Section title="Four roles, one market" hint="One AI looks for reasons to buy, one for reasons against it, one for the risks, and one sums up. You get an opinion. It sends nothing.">
      {!provider ? (
        <p className="text-sm text-muted">Add a key for a provider in Settings, under AI providers, or use a local model.</p>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Market">
              <button type="button" className={`${inputCls} text-start`} disabled={busy} onClick={() => setPicking(true)}>
                {marketLabel(market)}
              </button>
            </Field>
            <Field label="Higher or lower after">
              <Segmented label="Higher or lower after" options={ROLE_DAYS.map((d) => ({ id: d, label: TIMES[d] }))} value={days} onChange={setDays} />
            </Field>
            <Field label="Provider">
              <select
                className={inputCls}
                value={provider.id}
                disabled={busy}
                onChange={(e) => {
                  setPicked(e.target.value);
                  setModel("");
                }}
              >
                {ready.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </Field>
            <ModelField provider={provider} value={model} disabled={busy} onChange={setModel} />
          </div>
          <div className="mt-4">
            <Field label="What you know yourself (optional)">
              <textarea className={`${inputCls} h-auto min-h-16 py-2.5`} value={notes} maxLength={1000} disabled={busy} placeholder="For example news the AI cannot know" onChange={(e) => setNotes(e.target.value)} />
            </Field>
          </div>
          {scripts.length > 0 && (
            <div className="mt-4">
              <Field label="One of your scripts (optional)" hint="Chartaurus runs it on daily candles and gives the roles its values.">
                <select className={inputCls} value={script} disabled={busy} onChange={(e) => setScript(Number(e.target.value))}>
                  <option value={0}>None</option>
                  {scripts.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          )}
          <div className="mt-3">
            <More title="Limits and wishes">
              <fieldset disabled={busy}>
                <Limits setup={setup} onChange={setSetup} />
              </fieldset>
            </More>
          </div>
          <p className="mt-3 text-[13px] leading-relaxed text-faint">
            {provider.local ? (
              <>The model runs on this computer and costs nothing.</>
            ) : provider.url ? (
              <>Four calls to your own server.</>
            ) : price ? (
              <>
                Four calls on your own key: usually about {cents(price.usual)}, at most {cents(price.most)}.
              </>
            ) : (
              <>Four calls on your own key. Chartaurus does not know the price of this model and does not count it.</>
            )}{" "}
            {!provider.local && <>The prices of the market and your notes go to {provider.label}.</>}
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="primary" icon={Sparkles} disabled={busy} onClick={() => void ask()}>
              {busy ? "Working" : "Ask the four roles"}
            </Button>
            {busy && (
              <Button variant="ghost" onClick={stop}>
                Stop
              </Button>
            )}
          </div>
        </>
      )}
      {error && (
        <Notice tone="danger" title="No answer" className="mt-4">
          <span className="break-words">{error}</span>
        </Notice>
      )}
      <div aria-live="polite">
        {steps && (
          <div className="mt-6">
            <Points lists={steps} waiting />
          </div>
        )}
        {entry && <Answer e={entry} />}
      </div>
      {view && view.entries.length > 0 && <Record view={view} shown={entry?.id} onShow={setShown} onClear={() => setClearing(true)} />}
      <ConfirmSheet
        open={clearing}
        danger
        title="Delete all answers?"
        body="All answers of the four roles and their score are deleted. This cannot be undone."
        confirm="Delete"
        onConfirm={() => {
          setClearing(false);
          rolesClear().then(setView, (e) => setError(errorText(e)));
        }}
        onClose={() => setClearing(false)}
      />
      <MarketPicker open={picking} onClose={() => setPicking(false)} value={market} onPick={setOwn} money="any" />
    </Section>
  );
}

/** What the user may change about the roles. What they may never do is not here. */
export function Limits({ setup, onChange }: { setup: RolesSetup; onChange: (s: RolesSetup) => void }) {
  // The number fields keep what is being typed, so they start anew.
  const [again, setAgain] = useState(0);
  return (
    <>
      <div key={again} className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <NumField label="Points per role" value={setup.points} min={2} max={8} whole onChange={(points) => onChange({ ...setup, points })} />
        <NumField label="Longest answer, in tokens" value={setup.maxTokens} min={1000} max={32_000} whole onChange={(maxTokens) => onChange({ ...setup, maxTokens })} />
        <NumField label="Time limit in minutes" hint="0 is the usual time" value={setup.minutes} min={0} max={120} whole onChange={(minutes) => onChange({ ...setup, minutes })} />
      </div>
      <p className="mb-3 mt-5 text-[13px] leading-relaxed text-muted">What should a role look at besides? The roles still see only the numbers, and they send nothing.</p>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(["pro", "con", "risk", "sum"] as const).map((r) => (
          <Field key={r} label={WISHES[r]}>
            <textarea className={`${inputCls} h-auto min-h-16 py-2.5`} value={setup[r]} maxLength={MAX_WISH} onChange={(e) => onChange({ ...setup, [r]: e.target.value })} />
          </Field>
        ))}
      </div>
      <div className="mt-3">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            onChange(USUAL_SETUP);
            setAgain((n) => n + 1);
          }}
        >
          Back to the usual settings
        </Button>
      </div>
    </>
  );
}

/** Plain text on purpose: no links or pictures out of an answer. */
function Points({ lists, waiting }: { lists: Partial<Record<Role, string[]>>; waiting?: boolean }) {
  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 md:grid-cols-2">
      {ROLES.map((r) => (
        <div key={r} className={r === "risk" ? "md:col-span-2" : ""}>
          <h3 className="text-sm font-semibold text-ink">{TITLE[r]}</h3>
          {lists[r] ? (
            <ul className="mt-1.5 list-disc space-y-1.5 ps-4 text-[14px] leading-relaxed text-ink marker:text-faint">
              {lists[r].map((p, i) => (
                <li key={i} className="break-words">
                  {p}
                </li>
              ))}
            </ul>
          ) : (
            waiting && <p className="mt-1.5 text-[14px] text-faint">{r === "risk" && !(lists.pro && lists.con) ? "Waits for both sides" : "Thinking"}</p>
          )}
        </div>
      ))}
    </div>
  );
}

export function Answer({ e }: { e: RolesEntry }) {
  const markets = useStorePick((s) => s.markets);
  const r = e.report!;
  const m = parseMarketKey(e.market);
  const price = (n: number) => (m ? priceIn(m, n) : fmtNumber(n, "en-US"));
  const order = orderFor(e, markets);
  return (
    <div className="mt-6 border-t border-line pt-5">
      <p className="text-[13px] text-muted">
        {e.name}, {price(e.price)}
      </p>
      <p className="mt-0.5 text-[17px] font-semibold leading-snug text-ink">
        {share(e.p)} that the price is higher {inDays(e.days)}
      </p>
      <p className="mt-0.5 text-[13px] text-muted">For comparison, without AI: in the past it was higher after this time in {share(e.base)} of cases.</p>
      <p className="mt-3 whitespace-pre-line break-words text-[15px] leading-relaxed text-ink">{r.summary}</p>
      {r.changeMind && (
        <p className="mt-2 break-words text-[14px] leading-relaxed text-muted">
          <span className="font-semibold">What would change this view:</span> {r.changeMind}
        </p>
      )}
      <div className="mt-5">
        <Points lists={{ pro: r.pro, con: r.con, risk: r.risks }} />
      </div>
      <div className="mt-5">
        {"prefill" in order ? (
          <>
            <Button
              variant="secondary"
              onClick={() => {
                offerTicket(order.prefill);
                openPage("trade");
              }}
            >
              Open the order window
            </Button>
            <p className="mt-2 text-[13px] text-muted">
              With stop-loss {price(r.stop!)} and target {price(r.target!)}, set to practice money. Nothing is sent before you choose an amount, see the costs and confirm.
            </p>
          </>
        ) : (
          <p className="text-[13px] text-muted">{order.why}</p>
        )}
      </div>
      <div className="mt-4">
        <More title="What the roles were told">
          <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-control bg-surface-2 p-3 font-code text-[12px] text-muted" dir="ltr">
            {r.facts}
          </pre>
        </More>
      </div>
      <p className="mt-3 break-words text-[13px] text-faint">
        {e.model} · {fmtNumber(r.inputTokens + r.outputTokens, "en-US")} tokens
        {r.costUsd != null && ` · about $${r.costUsd.toFixed(4)}`}. Opinions of a language model that knows no news. They can be wrong, and they are no advice.
      </p>
    </div>
  );
}

export function verdictText(s: RolesScore, enough: number): string {
  switch (s.verdict) {
    case "better":
      return "So far better than the rule without AI. That can change.";
    case "worse":
      return "So far worse than the rule without AI. Do not rely on it.";
    case "same":
      return "So far no better than the rule without AI.";
    default:
      return `${s.scored} of at least ${enough} answers are over. Too early to say anything.`;
  }
}

function Record({ view, shown, onShow, onClear }: { view: RolesView; shown?: number; onShow: (id: number) => void; onClear: () => void }) {
  return (
    <div className="mt-6 border-t border-line pt-5">
      <h3 className="text-sm font-semibold text-ink">How often they were right</h3>
      {view.scores.length === 0 && <p className="mt-1 text-[13px] leading-relaxed text-muted">Each answer is checked against the price once its time is over. None is over yet.</p>}
      {view.scores.map((s) => (
        <div key={s.model} className="mt-2 text-[14px] leading-relaxed text-ink">
          <p className="break-words">
            {s.model}: right {s.right} of {s.leaned} times. The rule without AI: {s.ruleRight} of {s.ruleLeaned}.
          </p>
          <p className="text-[13px] text-muted">{verdictText(s, view.enough)}</p>
        </div>
      ))}
      <div className="mt-3">
        <More title="Earlier answers">
          <ul className="divide-y divide-line">
            {view.entries.slice(0, 30).map((e) => (
              <Line key={e.id} e={e} on={e.id === shown} onShow={() => onShow(e.id)} />
            ))}
          </ul>
          <div className="mt-3">
            <Button variant="ghost" size="sm" onClick={onClear}>
              Delete all answers
            </Button>
          </div>
        </More>
      </div>
    </div>
  );
}

function Line({ e, on, onShow }: { e: RolesEntry; on: boolean; onShow: () => void }) {
  const right = e.end == null || e.end === e.price || e.p === 0.5 ? null : e.end > e.price === e.p > 0.5;
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5 text-[14px]">
      <span className="min-w-0 text-ink">
        {e.name} <span className="text-muted">{fmtDay(e.at, "en-US", { day: "numeric", month: "short" })}</span>
        <span className="block text-[13px] text-muted">
          {share(e.p)} that the price is higher {inDays(e.days)}
        </span>
      </span>
      <span className="flex items-center gap-2">
        {!e.counts ? <Badge>Not counted</Badge> : right != null ? <Badge tone={right ? "good" : "bad"}>{right ? "Was right" : "Was wrong"}</Badge> : <Badge>{e.end == null ? "Open" : "No answer"}</Badge>}
        {e.report && !on && (
          <Button variant="ghost" size="sm" onClick={onShow}>
            Show
          </Button>
        )}
      </span>
    </li>
  );
}
