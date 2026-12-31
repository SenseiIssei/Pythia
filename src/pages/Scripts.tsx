// Scripts: indicators and strategies in a small script language, written here
// or pasted from elsewhere. The chart follows while typing; a strategy can be
// tested on past prices. What runs them is in src/script. No order ever leaves
// this page.

import { _t } from "../i18n/t";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, FlaskConical, Play, Plus, Trash2 } from "lucide-react";
import { Button, Card, Chip, ConfirmSheet, Field, Notice, Page, Segmented, inputCls } from "../design";
import { More, Nothing, Section, SwitchRow, plural } from "../pagekit";
import { fmtNumber } from "../lib/intl";
import { CandleChart } from "../components/CandleChart";
import { HonestNote } from "../components/HonestNote";
import { MarketPicker } from "../components/MarketPicker";
import { NumField } from "../components/NumField";
import { ScriptEditor } from "../components/ScriptEditor";
import { TestResult } from "../components/TestResult";
import { check } from "../script/check";
import type { Input, InputValues, Note } from "../script/compile";
import { EMPTY, EXAMPLES, EXAMPLE_NAMES } from "../script/examples";
import { ScriptError } from "../script/parse";
import { MAX_SCRIPTS, loadScripts, newest, nextId, saveScripts, switched, type OwnScript } from "../script/store";
import { tryScript } from "../script/trial";
import { costPresets, feeNoteFor, presetFor } from "../trading/costs";
import { SOURCE_NAME, SOURCE_URL, baseOf, marketKey, marketLabel, type MarketRef, type Timeframe } from "../trading/feeds";
import { MIN_BARS, lengthsFor, loadHistory, reachesAll, type PartResult } from "../trading/realtest";
import { fingerprint, note } from "../trading/testLog";

const TFS: Timeframe[] = ["5m", "15m", "1h", "4h", "1d"];
/** After the last key, so a half written word is not called a mistake. */
const PAUSE_MS = 350;
const NOTHING = () => {};

export function Scripts() {
  const [list, setList] = useState(loadScripts);
  const [id, setId] = useState(() => list[0]?.id ?? 0);
  const [full, setFull] = useState(false);
  const [removing, setRemoving] = useState(false);
  const current = list.find((x) => x.id === id) ?? list[0];

  // Saved at once, not when React gets to it: the Trade page may be next to look.
  const kept = useRef(list);
  const change = useCallback((f: (old: OwnScript[]) => OwnScript[]) => {
    kept.current = f(kept.current);
    setFull(!saveScripts(kept.current));
    setList(kept.current);
  }, []);
  // Runs again each time this page is shown.
  useEffect(() => {
    kept.current = newest(kept.current);
    setList(kept.current);
  }, []);
  const add = (name: string, text: string) => {
    const next = nextId(list);
    change((old) => [...old, { id: next, name, text, values: {}, on: false }]);
    setId(next);
  };

  return (
    <Page wide title="Scripts" subtitle="Write an indicator or a strategy, or paste one you have. The chart follows while you type, and a strategy can be tested on past prices.">
      <div className="flex flex-wrap items-center gap-2">
        {list.map((x) => (
          <Chip key={x.id} selected={x.id === current?.id} onClick={() => setId(x.id)}>
            {x.name}
          </Chip>
        ))}
        <Button size="sm" variant="secondary" icon={Plus} disabled={list.length >= MAX_SCRIPTS} onClick={() => add("My line", EMPTY)}>
          New script
        </Button>
      </div>

      {(list.length === 0 || (current && current.text === EMPTY)) && (
        <Section title="Start from an example" hint="Simple textbook rules that show the language. None of them is a way to earn money.">
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((text, k) => (
              <Chip
                key={text}
                onClick={() => {
                  const name = EXAMPLE_NAMES[k];
                  if (current) change((old) => old.map((y) => (y.id === current.id ? { ...y, name, text, values: {} } : y)));
                  else add(name, text);
                }}
              >
                {_t(EXAMPLE_NAMES[k])}
              </Chip>
            ))}
          </div>
        </Section>
      )}

      {full && (
        <Notice tone="warning" title="Not saved">
          This browser has no room left for more scripts. Remove one you no longer need.
        </Notice>
      )}

      {current && <Workshop key={current.id} script={current} onChange={(c) => change((old) => old.map((x) => (x.id === current.id ? { ...x, ...c } : x)))} onSwitch={() => change((old) => switched(old, current.id))} onRemove={() => setRemoving(true)} />}

      <ConfirmSheet
        open={removing && !!current}
        title={`Remove ${current?.name ?? ""}?`}
        body="The script and its settings are deleted from this device."
        confirm="Remove"
        danger
        onClose={() => setRemoving(false)}
        onConfirm={() => {
          change((old) => old.filter((x) => x.id !== current?.id));
          setRemoving(false);
        }}
      />

      <Card>
        <More title="What the language knows">
          <ul className="list-disc space-y-1.5 ps-5 text-[14px] leading-relaxed text-muted">
            <li>Many scripts written in Pine Script, version 3 to 6, work unchanged. It is a part of that language, written anew for Chartaurus.</li>
            <li>Included: variables, if, switch, loops, functions of your own, inputs, more than 50 indicator functions, lines, shapes, backgrounds and orders with stop, target and trailing stop.</li>
            <li>Not included: other markets or candle lengths inside a script (request.security), lists (arrays), libraries and types. Labels, boxes and tables are left out, and a note says so.</li>
            <li>A script can only compute and draw. It cannot reach the network, your files, your accounts or your keys, and nothing here sends an order.</li>
          </ul>
          <p className="mt-3 text-[12px] leading-relaxed text-faint">Pine Script is a trademark of TradingView, Inc. Chartaurus has no connection with TradingView. Whoever wrote a script decides what you may do with it; look at its licence.</p>
        </More>
      </Card>
    </Page>
  );
}

function Workshop({ script, onChange, onSwitch, onRemove }: { script: OwnScript; onChange: (c: Partial<OwnScript>) => void; onSwitch: () => void; onRemove: () => void }) {
  const [text, setText] = useState(script.text);
  const [market, setMarket] = useState<MarketRef>({ source: "binance", symbol: "BTCUSDT" });
  const [tf, setTf] = useState<Timeframe>("1h");
  const [picking, setPicking] = useState(false);
  /** Went wrong only while going through the candles. */
  const [late, setLate] = useState<ScriptError | null>(null);

  // An example was put in from outside.
  const known = useRef(script.text);
  if (script.text !== known.current) {
    known.current = script.text;
    if (script.text !== text) setText(script.text);
  }

  const save = useRef(NOTHING);
  save.current = () => {
    if (text === script.text) return;
    known.current = text;
    const read = check(text, script.values);
    onChange({ text, ...(read.ok ? { name: read.ok.title } : null) });
  };
  useEffect(() => {
    const t = window.setTimeout(() => save.current(), PAUSE_MS);
    return () => window.clearTimeout(t);
  }, [text]);
  // The last letters are kept when leaving the page.
  useEffect(() => () => save.current(), []);

  const checked = useMemo(() => check(script.text, script.values), [script.text, script.values]);
  // The chart keeps the last version that worked.
  const [good, setGood] = useState(() => (checked.ok ? { script, read: checked.ok } : null));
  if (checked.ok && good?.read !== checked.ok) {
    setGood({ script, read: checked.ok });
    setLate(null);
  }
  const shown = useMemo(() => (good ? [good.script] : []), [good]);
  const error = checked.error ?? late;
  const typing = text !== script.text;
  // What stands below stays while something is being typed.
  const ok = good?.read;

  return (
    <>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="min-w-0 space-y-3">
          <ScriptEditor value={text} onChange={setText} wrong={error && !typing ? error.at.line : null} label="Script" />
          <div role="status" aria-live="polite" className="min-h-5 px-1 text-[13px] leading-relaxed">
            {typing ? (
              <span className="text-faint">Reading</span>
            ) : error ? (
              <>
                <span className="text-down">
                  Line {error.at.line}: {error.message}
                </span>{" "}
                {checked.error && good && <span className="text-muted">The chart shows the last version that worked.</span>}
              </>
            ) : (
              ok && <span className="text-muted">{ok.strategy ? "Strategy, no mistakes" : "Indicator, no mistakes"}</span>
            )}
          </div>
          {ok && ok.notes.length > 0 && <Notes list={ok.notes} />}
        </div>
        <div className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="secondary" icon={ChevronDown} onClick={() => setPicking(true)}>
              {marketLabel(market)}
            </Button>
            <Segmented<Timeframe> label="Candle length" value={tf} onChange={setTf} options={TFS.map((x) => ({ id: x, label: x }))} />
          </div>
          <div className="h-[440px]">
            <CandleChart market={market} tf={tf} indicators={NO_INDICATORS} tool="cursor" onToolDone={NOTHING} plan={null} onPlan={NOTHING} drawingsRev={0} patterns={NO_PATTERNS} onLast={NOTHING} scripts={shown} onScript={setLate} />
          </div>
        </div>
      </div>

      {ok && ok.inputs.length > 0 && <Inputs list={ok.inputs} onChange={(k, v) => onChange({ values: { ...script.values, [k]: v } })} onReset={Object.keys(script.values).length ? () => onChange({ values: {} }) : undefined} />}

      <Section title="This script">
        <SwitchRow label="Show it on the Trade page" hint="It then draws on every chart there, up to four scripts at once. Only drawn, no orders." on={script.on} onChange={onSwitch} />
        <div className="mt-3">
          <Button size="sm" variant="ghost" icon={Trash2} onClick={onRemove}>
            Remove this script
          </Button>
        </div>
      </Section>

      {ok?.strategy && <TestBox script={script} title={ok.title} market={market} tf={tf} />}
      <MarketPicker open={picking} onClose={() => setPicking(false)} value={market} onPick={setMarket} />
    </>
  );
}
const NO_INDICATORS: [] = [];
const NO_PATTERNS: [] = [];

function Notes({ list }: { list: readonly Note[] }) {
  return (
    <ul className="space-y-1 px-1 text-[13px] leading-relaxed text-muted">
      {list.map((n) => (
        <li key={n.text}>
          Line {n.line}: {n.text}
        </li>
      ))}
    </ul>
  );
}

function Inputs({ list, onChange, onReset }: { list: readonly Input[]; onChange: (key: string, v: InputValues[string]) => void; onReset?: () => void }) {
  return (
    <Section title="Its settings" hint="What the script lets you change without touching its text.">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
        {list.map((i) =>
          i.kind === "bool" ? (
            <label key={i.key} title={i.hint} className="flex items-center gap-2 self-center text-[14px] text-ink">
              <input type="checkbox" className="h-4 w-4 accent-current" checked={i.value === true} onChange={(e) => onChange(i.key, e.target.checked)} />
              {i.label}
            </label>
          ) : i.options ? (
            <Field key={i.key} label={i.label} hint={i.hint}>
              <select className={inputCls} value={i.options.indexOf(i.value as never)} onChange={(e) => onChange(i.key, i.options![Number(e.target.value)])}>
                {i.options.map((o, k) => (
                  <option key={k} value={k}>
                    {String(o)}
                  </option>
                ))}
              </select>
            </Field>
          ) : i.kind === "color" ? (
            <Field key={i.key} label={i.label} hint={i.hint}>
              <input
                type="color"
                className="h-9 w-full"
                value={`#${Math.floor(Number(i.value) / 256).toString(16).padStart(6, "0")}`}
                onChange={(e) => onChange(i.key, parseInt(e.target.value.slice(1), 16) * 256 + (Number(i.value) % 256))}
              />
            </Field>
          ) : i.kind === "text" ? (
            <Field key={i.key} label={i.label} hint={i.hint}>
              <input className={inputCls} value={String(i.value)} onChange={(e) => onChange(i.key, e.target.value)} />
            </Field>
          ) : (
            <NumField key={`${i.key}:${i.value}`} label={i.label} hint={i.hint ?? (i.max != null && i.min != null ? undefined : i.min != null ? `At least ${fmtNumber(i.min, "en-US")}` : i.max != null ? `At most ${fmtNumber(i.max, "en-US")}` : "")} value={Number(i.value)} min={i.min ?? -1e12} max={i.max ?? 1e12} whole={i.kind === "int"} onChange={(v) => onChange(i.key, v)} />
          ),
        )}
      </div>
      {onReset && (
        <div className="mt-3">
          <Button size="sm" variant="ghost" onClick={onReset}>
            Back to the script's own values
          </Button>
        </div>
      )}
    </Section>
  );
}

interface Done {
  print: number;
  title: string;
  first: PartResult;
  later: PartResult;
  tests: number;
  looks: number;
  looked: boolean;
}

function TestBox({ script, title, market, tf }: { script: OwnScript; title: string; market: MarketRef; tf: Timeframe }) {
  const [length, setLength] = useState(6000);
  const [venue, setVenue] = useState<string | null>(null);
  const [shortsPick, setShorts] = useState<boolean | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  const running = useRef<AbortController | null>(null);
  useEffect(() => () => running.current?.abort(), []);

  const lengths = lengthsFor(market, tf);
  const count = lengths.includes(length) ? length : lengths[lengths.length - 1];
  const presets = useMemo(() => costPresets(baseOf(market)), [market]);
  const preset = presets.find((p) => p.id === (venue ?? presetFor(market.source))) ?? presets[0];
  const costBps = preset.taker + preset.slip;
  const shorts = shortsPick ?? !preset.spot;
  const name = `script:${script.id}`;
  const print = fingerprint([marketKey(market), tf, count, costBps, shorts, script.text, script.values]);
  const feeNote = feeNoteFor(market);

  async function run() {
    running.current?.abort();
    const ctrl = new AbortController();
    running.current = ctrl;
    setBusy(0);
    setError(null);
    setDone(null);
    try {
      const bars = await loadHistory(market, tf, count, ctrl.signal, setBusy);
      const got = await tryScript(script.text, script.values, marketLabel(market), bars, tf, { costBps, shorts, market }, ctrl.signal);
      if (!got) setError(`This market has only ${plural(bars.n, "finished candle")} of this length. A test needs at least ${MIN_BARS}; choose shorter candles or another market.`);
      else {
        const log = note(name, "tests", print)[name];
        setDone({ first: got.first, later: got.later, print, title: `${title} on ${marketLabel(market)}, ${tf} candles`, tests: log.tests.length, looks: log.looks.length, looked: false });
      }
    } catch (e) {
      if (ctrl.signal.aborted) return;
      setError(e instanceof ScriptError ? `Line ${e.at.line}: ${e.message}` : e instanceof TypeError ? "The exchange cannot be reached. Check your connection." : e instanceof Error ? e.message : String(e));
    }
    if (running.current === ctrl) setBusy(null);
  }
  const look = () => done && setDone({ ...done, looked: true, looks: note(name, "looks", done.print)[name].looks.length });

  return (
    <>
      <Section title="Test it on past prices" hint="With the market and candle length chosen over the chart, and with real costs.">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="How far back">
            <select value={count} onChange={(e) => setLength(Number(e.target.value))} className={inputCls}>
              {lengths.map((n) => (
                <option key={n} value={n}>
                  {plural(n, "candle")}
                  {reachesAll(tf, n) ? ", everything there is" : ""}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Costs of" hint={`${fmtNumber((costBps * 2) / 100, "en-US", { maximumFractionDigits: 3 })} % for buying and selling again. ${feeNote ?? ""}`}>
            <select value={preset.id} onChange={(e) => setVenue(e.target.value)} className={inputCls}>
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <SwitchRow
          label="Also bet on falling prices"
          hint={preset.spot ? "On a spot market this needs borrowing first; what that costs is not counted." : "Short trades. The funding a perp pays or receives every hour is not counted."}
          on={shorts}
          onChange={setShorts}
        />
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button variant="primary" icon={Play} onClick={run} disabled={busy != null}>
            {busy != null ? "Reading prices" : "Run on real prices"}
          </Button>
          <span aria-live="polite" className="tabular text-[13px] text-muted">
            {busy != null ? `${fmtNumber(busy, "en-US")} of ${fmtNumber(count, "en-US")} candles` : done && done.print !== print ? "The script or a setting changed since this result." : ""}
          </span>
        </div>
      </Section>
      {error && (
        <Notice tone="warning" title="No test possible">
          {error}
        </Notice>
      )}
      {!done && !error && (
        <Card>
          <Nothing icon={FlaskConical} title={busy != null ? "Reading the past prices" : "No test run yet"}>
            {busy != null ? "This takes a few seconds." : "The newest 30 % of the history stay hidden until you ask for them."}
          </Nothing>
        </Card>
      )}
      {done && (
        <>
          <TestResult first={done.first} later={done.later} title={done.title} tests={done.tests} looks={done.looks} looked={done.looked} onLook={look} />
          <Card>
            <More title="How this is calculated">
              <ul className="list-disc space-y-1.5 ps-5 text-[14px] leading-relaxed text-muted">
                <li>An order given at the end of a candle is filled in the next one at the earliest, a market order at its start.</li>
                <li>When a candle touches both the stop and the target, it counts as the stop. A waiting purchase needs the price to go through it.</li>
                <li>The costs chosen here are paid on every purchase and sale; what the script says about fees is not used. Nothing is ever borrowed: an order larger than the account is cut down to it.</li>
                <li>If the script names no size, each trade uses the whole account.</li>
                <li>Random entries: the same trades, as long and as large, at random moments. If they do as well, the market made the result, not the rule.</li>
              </ul>
            </More>
          </Card>
          <HonestNote />
        </>
      )}
      <p className="px-1 text-[12px] leading-relaxed text-faint">
        Prices:{" "}
        <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
          {SOURCE_NAME[market.source]}
        </a>
        , read straight from the exchange to this device, for your personal use. Practice money only, and no advice to buy or sell anything.
      </p>
    </>
  );
}
