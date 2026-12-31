import { _t } from "../i18n/t";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { invoke } from "@tauri-apps/api/core";
import {
  Lock,
  ShieldCheck,
  Trash2,
  Bell,
  Send,
  BrainCircuit,
  Building2,
  Landmark,
  PlugZap,
  SlidersHorizontal,
  Smartphone,
  TriangleAlert,
  Eye,
  SunMoon,
  Languages,
} from "lucide-react";
import { Card, Badge, Button, Field, Notice, inputCls } from "../components/ui";
import { Page, Segmented } from "../design";
import { LanguageSelect } from "../components/LanguageSelect";
import { setThemePref, useThemePref, type ThemePref } from "../design/theme";
import { BackupCard } from "../components/BackupCard";
import { ComfortZone } from "../components/ComfortZone";
import { AiBudgetCard } from "../components/AiBudgetCard";
import { ConfirmButton } from "../components/Confirm";
import { isTauri } from "../engine";
import { setUiMode, useAdvanced, type UiMode } from "../uiMode";
import { aiMode, aiProviders, saveAiKey, saveAiModel, saveOwnServer, clearAiKey } from "../ai";
import { ModelField, forgetModels } from "../components/ModelField";
import { alpacaAccount, listExchanges, saveExchangeKeys, clearExchangeKeys } from "../live";
import { DEFAULT_PREFS, EFFORTS, TIMEFRAMES, getPrefs, savePrefs, testLlmKey, type Prefs } from "../prefs";
import type { ExchangeInfo, LlmProviderInfo } from "../types";
import { fmtNumber } from "../lib/intl";

interface VenueCfg {
  id: string;
  name: string;
  fields: { key: string; label: string; secret?: boolean }[];
  note: string;
}

const VENUES: VenueCfg[] = [
  {
    id: "alpaca",
    name: "Alpaca paper account",
    fields: [
      { key: "keyId", label: "API key id" },
      { key: "secret", label: "API secret", secret: true },
    ],
    note: "Keys from the Paper Trading account (paper-api.alpaca.markets). Real API, real order lifecycle, fake money.",
  },
  {
    id: "alpaca-live",
    name: "Alpaca live account (real money)",
    fields: [
      { key: "keyId", label: "API key id" },
      { key: "secret", label: "API secret", secret: true },
    ],
    note: "Real money. Keys from the Live account, which is a different pair from the paper ones. Storing them sends nothing: real trading is switched on under Trade, with a typed confirmation.",
  },
  {
    id: "tiingo",
    name: "Tiingo: currencies, gold and US shares",
    fields: [{ key: "key", label: "API token", secret: true }],
    note: "Prices for the chart, nothing else. Sign up for free at tiingo.com and copy your token from the account page. The free plan allows 50 reads an hour and is for your own use only.",
  },
  {
    id: "alphavantage",
    name: "Alpha Vantage: shares of other countries",
    fields: [{ key: "key", label: "API key", secret: true }],
    note: "Daily candles for the chart, for example from Frankfurt, London and Toronto. Get a free key at alphavantage.co. It allows 25 reads a day and is for your own use only.",
  },
];

/** A heading between groups of cards, so a long settings page reads in parts. */
function Group({ title, children, intro }: { title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <section className="space-y-4">
      <div className="px-1 pt-3">
        <h2 className="text-xl font-semibold tracking-tight text-ink">{title}</h2>
        {intro && <p className="mt-1 text-[15px] text-muted">{intro}</p>}
      </div>
      {children}
    </section>
  );
}

export function Settings() {
  const native = isTauri();
  const advanced = useAdvanced();
  const [status, setStatus] = useState<Record<string, boolean>>({});

  async function refresh() {
    if (!native) return;
    try {
      const rows = await invoke<[string, boolean][]>("venue_status");
      setStatus(Object.fromEntries(rows));
    } catch {
      /* daemon not ready */
    }
  }
  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <Page
      title="Settings"
      subtitle={
        advanced
          ? "View, safety limits, venue connections and AI providers. Keys are stored in the OS keychain, never in code."
          : "How much to show, how careful to be, and (only when you want it) connections to real accounts."
      }
    >
      <Group title="You">
        <ViewModeCard advanced={advanced} />
        <LanguageCard />
        <AppearanceCard />
        <ComfortZone />
        <BackupCard />
        {phoneBrowser() && <PhoneCard />}
      </Group>

      <Group
        title="Connections"
        intro={
          advanced
            ? "Broker, exchange and AI keys. None of them turns on live trading by itself."
            : "Your exchange, broker and AI keys. None of them sends an order by itself."
        }
      >
        <Notice tone="warning" icon={Lock} title="Keys never leave your machine">
          {native ? (
            <>
              Saved keys go into the <span className="text-accent">Windows Credential Manager</span> and are read back
              only by the connector that owns them. They are never shown here and never logged. <b className="text-cyber-text">Storing keys does not turn on live trading</b>; that still needs a per-strategy confirmation.
              Read <span className="text-accent">SAFETY.md</span> first.
            </>
          ) : (
            <>
              This is the <span className="text-accent">browser version</span>, which has no keychain, so keys cannot be
              stored here. The desktop app stores them safely.
              Read <span className="text-accent">SAFETY.md</span> before going live.
            </>
          )}
        </Notice>

        <div className="grid grid-cols-1 gap-4">
          {VENUES.map((v) => (
            <VenueCard key={v.id} v={v} native={native} connected={!!status[v.id]} onChanged={refresh} />
          ))}
        </div>

        {native && status["alpaca-live"] && (
          <Notice tone="danger" icon={TriangleAlert} title="Live keys are stored">
            Storing keys here sends no order. For orders by hand switch on real trading under <span className="text-accent">Trade</span>, for strategies and
            autopilots on the <span className="text-accent">Live</span> page. Both need a typed confirmation.
          </Notice>
        )}

        <ExchangesCard native={native} onChanged={refresh} />

        <AiProvidersCard />

        <AiBudgetCard />

        {native && <PreferencesCard />}

        {/* Webhooks are an integration, not a setting: nothing a first-time user
            needs in order to understand or use the app. */}
        {advanced && <AlertsCard native={native} />}
      </Group>
    </Page>
  );
}

/** A phone or tablet that shows the app in a browser tab of its own: neither installed nor inside another page. */
function phoneBrowser(): boolean {
  return !isTauri() && window.top === window && window.matchMedia("(pointer: coarse)").matches && !window.matchMedia("(display-mode: standalone)").matches;
}

function PhoneCard() {
  return (
    <Card title="On your home screen" icon={Smartphone}>
      <p className="text-[15px] leading-relaxed text-muted">
        Chartaurus can open like an app, without the browser around it. iPhone: Share, then Add to Home Screen. Android: the browser's menu, then Install app or Add to home screen.
      </p>
      <p className="mt-2 text-[13px] leading-relaxed text-faint">
        On an iPhone it then keeps its own drawings, lists and sign-in, apart from Safari. Save a backup here first and open it there. It needs the same server and connection as this page.
      </p>
    </Card>
  );
}

/** Light, dark or follow the system. */
function LanguageCard() {
  return (
    <Card title="Language" icon={Languages}>
      <LanguageSelect />
      <p className="mt-2 text-[13px] text-faint">
        The window starts again in the new language. The research reports and messages from the engine or an exchange stay in English, and so do the words you type to
        confirm real money. If a translation is unclear, the English text counts.
      </p>
    </Card>
  );
}

function AppearanceCard() {
  const pref = useThemePref();
  return (
    <Card title="Appearance" icon={SunMoon}>
      <Segmented<ThemePref>
        label="Appearance"
        value={pref}
        onChange={setThemePref}
        options={[
          { id: "system", label: "System" },
          { id: "light", label: "Light" },
          { id: "dark", label: "Dark" },
        ]}
      />
      <p className="mt-2 text-[13px] text-faint">System follows your computer or phone. The choice is kept on this device.</p>
    </Card>
  );
}

/**
 * The view switch. First card on the page on purpose: it is the setting that
 * changes the most about how the app reads, and someone who feels lost needs to
 * find it without knowing what to look for.
 */
function ViewModeCard({ advanced }: { advanced: boolean }) {
  const options: { id: UiMode; label: string; body: string }[] = [
    {
      id: "simple",
      label: "Simple",
      body: "Only what you need to understand what the app is doing with your money.",
    },
    {
      id: "advanced",
      label: "Advanced",
      body: "Everything: markets, positions, strategies, backtests, the optimizer, risk limits and the full journal.",
    },
  ];
  const current: UiMode = advanced ? "advanced" : "simple";
  return (
    <Card title="How much to show" icon={Eye}>
      <div role="radiogroup" aria-label="How much to show" className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {options.map((o) => {
          const on = current === o.id;
          return (
            <button
              key={o.id}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => setUiMode(o.id)}
              className={`rounded-card border-2 p-4 text-start transition-colors ${on ? "border-ink" : "border-line hover:border-line-strong"}`}
            >
              <div className="flex items-center gap-2.5">
                <span
                  aria-hidden
                  className={`flex h-[18px] w-[18px] items-center justify-center rounded-full border-2 ${on ? "border-ink" : "border-line-strong"}`}
                >
                  {on && <span className="h-2 w-2 rounded-full bg-ink" />}
                </span>
                <span className="text-[15px] font-semibold text-ink">{o.label}</span>
              </div>
              <p className="mt-1.5 ps-7 text-[13px] leading-relaxed text-muted">{o.body}</p>
            </button>
          );
        })}
      </div>
      <p className="mt-3 text-[13px] text-faint">
        This changes only what you can see and adjust, never how the app behaves. The same switch sits at the bottom of
        the menu.
      </p>
    </Card>
  );
}

/**
 * Crypto exchanges. One is active at a time (whichever was saved last) because
 * `Venue::Crypto` routes to exactly one book, and quietly splitting orders
 * across venues would make position sizing a lie.
 */
function ExchangesCard({ native, onChanged }: { native: boolean; onChanged: () => Promise<void> }) {
  const [list, setList] = useState<ExchangeInfo[]>([]);
  const [err, setErr] = useState("");

  const refresh = useCallback(async () => {
    try {
      setList(await listExchanges());
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <Card
      title="Crypto exchanges"
      icon={Building2}
      subtitle={
        <>
          Pick the one exchange where crypto orders go. Saving keys selects it; the markets and strategies stay the same,
          so a strategy proven on one exchange can be pointed at another. <b className="text-cyber-text">The key may trade, but never withdraw</b>: then a leaked key can lose money in bad trades, but it cannot send your coins away.
        </>
      }
    >
      {!native && (
        <div className="mb-3 rounded-lg border border-accent/20 bg-accent/5 px-3 py-2 text-xs leading-relaxed text-cyber-text-dim">
          On a backend, exchange keys come from its environment: <code className="text-accent">PYTHIA_EXCHANGE</code>,{" "}
          <code className="text-accent">PYTHIA_EXCHANGE_KEY</code>, <code className="text-accent">PYTHIA_EXCHANGE_SECRET</code>{" "}
          (plus <code className="text-accent">PYTHIA_EXCHANGE_PASSPHRASE</code> for OKX). For Coinbase the key is the
          key name and the secret the private key PEM; its line breaks may be written as{" "}
          <code className="text-accent">\n</code>.
        </div>
      )}

      {list.length === 0 && !err && <div className="text-sm text-cyber-text-faint">Loading the list of exchanges.</div>}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {list.map((ex) => (
          <ExchangeRow
            key={ex.id}
            ex={ex}
            manageable={native}
            onChanged={async () => {
              await refresh();
              await onChanged();
            }}
          />
        ))}
      </div>
      {err && <div className="mt-2 text-sm text-danger">Could not list the exchanges: {err}</div>}
    </Card>
  );
}

function ExchangeRow({
  ex,
  manageable,
  onChanged,
}: {
  ex: ExchangeInfo;
  manageable: boolean;
  onChanged: () => Promise<void>;
}) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [ok, setOk] = useState<boolean | null>(null);

  const needed = ["key", "secret", ...(ex.needsPassphrase ? ["passphrase"] : [])];
  const filled = needed.every((k) => (vals[k] ?? "").trim().length > 0);

  async function save() {
    setBusy(true);
    setMsg("");
    setOk(null);
    try {
      await saveExchangeKeys(ex.id, vals);
      setVals({}); // don't keep secrets in component memory
      setMsg("Saved. This is now the exchange crypto orders go to.");
      setOk(true);
      await onChanged();
    } catch (e) {
      setMsg(`Could not save: ${e instanceof Error ? e.message : String(e)}`);
      setOk(false);
    }
    setBusy(false);
  }

  async function clear() {
    setBusy(true);
    setMsg("");
    setOk(null);
    try {
      await clearExchangeKeys(ex.id);
      setVals({});
      setMsg("Keys deleted from this computer.");
      await onChanged();
    } catch (e) {
      setMsg(`Could not delete: ${e instanceof Error ? e.message : String(e)}`);
      setOk(false);
    }
    setBusy(false);
  }

  // Labels come from the backend so each venue can name its own fields
  // (Coinbase: a key *name* and a PEM private key). Fallbacks cover an older server.
  const fieldLabel = (k: string) =>
    k === "key" ? ex.keyLabel ?? "API key" : k === "secret" ? ex.secretLabel ?? "API secret" : _t("Passphrase");
  const stored = (k: string) => (ex.configured && !vals[k] ? "•••••••• (stored)" : "");
  const onField = (k: string, v: string) => {
    setVals((s) => ({ ...s, [k]: v }));
    setMsg("");
  };

  return (
    <div className="rounded-lg border border-cyber-border bg-cyber-bg/40 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="text-sm font-semibold">{ex.label}</span>
        <Badge tone={ex.configured ? "green" : "neutral"}>
          {ex.configured ? "connected" : ex.canTrade ? "no key" : "not supported yet"}
        </Badge>
      </div>

      {!ex.canTrade ? (
        <div className="text-xs leading-snug text-cyber-text-faint">
          Listed, but Chartaurus cannot route orders to {ex.label} yet.
        </div>
      ) : !manageable ? (
        <div className="space-y-1.5">
          <div className="text-xs text-cyber-text-faint">Managed by the server's environment.</div>
          {ex.keyHelp && <div className="text-xs leading-snug text-cyber-text-dim">{ex.keyHelp}</div>}
        </div>
      ) : (
        <div className="space-y-2">
          {ex.keyHelp && <div className="text-xs leading-snug text-cyber-text-dim">{ex.keyHelp}</div>}
          {needed.map((k) => (
            <Field key={k} label={fieldLabel(k)}>
              {k === "secret" && ex.secretMultiline ? (
                // A PEM block spans several lines; a password input would
                // silently drop the line breaks. The backend re-wraps it either
                // way, but a text area shows the user they pasted all of it.
                <textarea
                  value={vals[k] ?? ""}
                  autoComplete="off"
                  spellCheck={false}
                  rows={5}
                  onChange={(e) => onField(k, e.target.value)}
                  placeholder={stored(k) || "-----BEGIN EC PRIVATE KEY-----\n...\n-----END EC PRIVATE KEY-----"}
                  className={`${inputCls} font-mono text-xs`}
                />
              ) : (
                <input
                  type={k === "key" ? "text" : "password"}
                  value={vals[k] ?? ""}
                  autoComplete="off"
                  spellCheck={false}
                  onChange={(e) => onField(k, e.target.value)}
                  placeholder={
                    stored(k) || (k === "key" && ex.id === "coinbase" ? "organizations/.../apiKeys/..." : "")
                  }
                  className={inputCls}
                />
              )}
            </Field>
          ))}
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button tone="cyan" icon={ShieldCheck} disabled={!filled || busy} onClick={save}>
              {ex.configured ? "Update keys" : "Save and use this exchange"}
            </Button>
            {ex.configured && (
              <ConfirmButton
                icon={Trash2}
                disabled={busy}
                question={`Delete the ${ex.label} keys from this computer? Chartaurus cannot get them back; you would paste them again to reconnect.`}
                confirmLabel="Delete keys"
                onConfirm={clear}
              >
                Clear
              </ConfirmButton>
            )}
          </div>
          {msg && (
            <div role="status" className={`text-xs ${ok === false ? "text-danger" : ok ? "text-success" : "text-cyber-text-dim"}`}>
              {msg}
            </div>
          )}
        </div>
      )}
      {ex.canTrade && <DemoKeys ex={ex} manageable={manageable} onChanged={onChanged} />}
    </div>
  );
}

/**
 * The exchange's DEMO keys: a separate key from the venue's demo account,
 * stored in its own slot, used only for demo orders (virtual money). Kept
 * visually apart from the live form so nobody pastes one into the other.
 */
function DemoKeys({
  ex,
  manageable,
  onChanged,
}: {
  ex: ExchangeInfo;
  manageable: boolean;
  onChanged: () => Promise<void>;
}) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [ok, setOk] = useState<boolean | null>(null);
  const needed = ["key", "secret", ...(ex.needsPassphrase ? ["passphrase"] : [])];
  const filled = needed.every((k) => (vals[k] ?? "").trim().length > 0);

  if (!ex.demoSupported) {
    return (
      <div className="mt-3 border-t border-cyber-border pt-2 text-xs leading-snug text-cyber-text-faint">
        <Badge tone="neutral">no demo</Badge> {ex.demoHelp ?? "This exchange has no demo environment."}
      </div>
    );
  }

  async function run(action: () => Promise<void>, done: string) {
    setBusy(true);
    setMsg("");
    setOk(null);
    try {
      await action();
      setVals({});
      setMsg(done);
      setOk(true);
      await onChanged();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
      setOk(false);
    }
    setBusy(false);
  }

  return (
    <div className="mt-3 space-y-2 rounded-md border border-dashed border-purple-neon/40 bg-purple-neon/5 p-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-purple-neon">Demo keys (virtual money)</span>
        <Badge tone={ex.demoConfigured ? "green" : "neutral"}>{ex.demoConfigured ? "demo ready" : "no demo key"}</Badge>
      </div>
      <div className="text-xs leading-snug text-cyber-text-dim">{ex.demoHelp}</div>
      <div className="text-xs leading-snug text-cyber-text-faint">
        {ex.demoRealPrices ? "Real market prices. " : "Own demo book: prices are not documented as real. "}
        {ex.demoNote} Orders go to <span className="font-mono">{ex.demoBase}</span>.
      </div>
      {!manageable ? (
        <div className="text-xs text-cyber-text-faint">
          Managed by the server's environment (PYTHIA_DEMO_EXCHANGE and PYTHIA_DEMO_EXCHANGE_KEY / _SECRET
          {ex.needsPassphrase ? " / _PASSPHRASE" : ""}). Or PYTHIA_DEMO_EXCHANGE=alpaca: crypto demo on the Alpaca paper
          account, with the Alpaca paper keys.
        </div>
      ) : (
        <>
          {needed.map((k) => (
            <Field key={k} label={`Demo ${k === "key" ? "API key" : k === "secret" ? "API secret" : "passphrase"}`}>
              <input
                type={k === "key" ? "text" : "password"}
                value={vals[k] ?? ""}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => {
                  setVals((s) => ({ ...s, [k]: e.target.value }));
                  setMsg("");
                }}
                placeholder={ex.demoConfigured && !vals[k] ? "•••••••• (stored)" : ""}
                className={inputCls}
              />
            </Field>
          ))}
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button
              tone="cyan"
              icon={ShieldCheck}
              disabled={!filled || busy}
              onClick={() => run(() => saveExchangeKeys(ex.id, vals, true), "Demo keys saved. Demo orders now go here.")}
            >
              {ex.demoConfigured ? "Update demo keys" : "Save demo keys"}
            </Button>
            {ex.demoConfigured && (
              <ConfirmButton
                icon={Trash2}
                disabled={busy}
                question={`Delete the ${ex.label} DEMO keys from this computer? Live keys are not touched.`}
                confirmLabel="Delete demo keys"
                onConfirm={() => run(() => clearExchangeKeys(ex.id, true), "Demo keys deleted.")}
              >
                Clear demo
              </ConfirmButton>
            )}
          </div>
        </>
      )}
      {msg && (
        <div role="status" className={`text-xs ${ok === false ? "text-danger" : ok ? "text-success" : "text-cyber-text-dim"}`}>
          {msg}
        </div>
      )}
    </div>
  );
}

/**
 * Data-feed and AI-overlay settings.
 *
 * Desktop only, and deliberately so: the backend-server build reads the same
 * settings from its environment, and having two competing sources of truth for
 * "which feed am I on" is how you end up debugging the wrong one.
 */
function PreferencesCard() {
  const [prefs, setPrefs] = useState<Prefs>(DEFAULT_PREFS);
  const [ai, setAi] = useState<LlmProviderInfo[]>([]);
  useEffect(() => {
    aiProviders().then(setAi, () => {});
  }, []);
  const asked = ai.find((p) => p.id === prefs.aiProvider);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [ok, setOk] = useState<boolean | null>(null);

  useEffect(() => {
    getPrefs()
      .then((p) => {
        setPrefs(p);
        setLoaded(true);
      })
      .catch((e) => {
        setMsg(`Could not load the preferences: ${String(e)}`);
        setOk(false);
      });
  }, []);

  function set<K extends keyof Prefs>(key: K, value: Prefs[K]) {
    setPrefs((p) => ({ ...p, [key]: value }));
    setMsg("");
  }

  async function save() {
    setBusy(true);
    setMsg("");
    setOk(null);
    try {
      // The daemon sanitizes on the way in, so adopt what it actually stored;
      // otherwise the form can keep showing a value that was corrected.
      setPrefs(await savePrefs(prefs));
      setMsg("Saved. The engine picks these up on its next pass, no restart needed.");
      setOk(true);
    } catch (e) {
      setMsg(`Could not save: ${String(e instanceof Error ? e.message : e)}`);
      setOk(false);
    }
    setBusy(false);
  }

  return (
    <Card
      title="Data and AI overlay"
      icon={SlidersHorizontal}
      subtitle="Stored beside your keys and loaded on every start. Nothing here is secret."
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <Field label="Alpaca data feed" hint="iex is the free tier; sip needs a paid subscription">
          <Select value={prefs.alpacaFeed} onChange={(v) => set("alpacaFeed", v)} options={["iex", "sip"]} />
        </Field>

        <Field label="Candle size" hint="The length of one price bar every indicator runs on">
          <Select value={prefs.barTimeframe} onChange={(v) => set("barTimeframe", v)} options={TIMEFRAMES} />
        </Field>

        <Field label="AI provider" hint="Which model the background overlay asks">
          <select value={prefs.aiProvider} onChange={(e) => setPrefs({ ...prefs, aiProvider: e.target.value, aiModel: "" })} className={inputCls}>
            {!asked && <option value={prefs.aiProvider}>{prefs.aiProvider}</option>}
            {ai.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
        </Field>

        <Field label="AI model" hint="Leave empty for that provider's default">
          <input
            value={prefs.aiModel}
            onChange={(e) => set("aiModel", e.target.value)}
            placeholder={asked?.defaultModel}
            className={inputCls}
          />
        </Field>

        <Field label="Thinking effort" hint="Low keeps the answer short and cheap">
          <Select value={prefs.aiEffort} onChange={(v) => set("aiEffort", v)} options={EFFORTS} />
        </Field>

        <Field label="Seconds between AI calls" hint="One market per call, so this is the cost dial">
          <input
            type="number"
            min={30}
            max={86400}
            value={prefs.aiIntervalSec}
            onChange={(e) => set("aiIntervalSec", Number(e.target.value))}
            className={inputCls}
          />
        </Field>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button tone="cyan" icon={ShieldCheck} disabled={busy || !loaded} onClick={save}>
          Save preferences
        </Button>
        {msg && (
          <span role="status" className={`text-xs ${ok === false ? "text-danger" : ok ? "text-success" : "text-cyber-text-dim"}`}>
            {msg}
          </span>
        )}
      </div>
      <div className="mt-2 text-xs text-cyber-text-faint">
        The overlay itself stays off until you switch it on in the AI Signals page. These settings only decide how it
        behaves once you do.
      </div>
    </Card>
  );
}

function Select({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (v: string) => void;
  options: string[];
}) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={inputCls}>
      {options.map((o) => (
        <option key={o} value={o}>
          {o}
        </option>
      ))}
    </select>
  );
}

function AiProvidersCard() {
  const mode = aiMode();
  const [providers, setProviders] = useState<LlmProviderInfo[]>([]);
  // Picked from the list below and not set up yet.
  const [added, setAdded] = useState<string[]>([]);
  const shown = providers.filter((p) => p.configured || p.id === "custom" || added.includes(p.id));
  const more = providers.filter((p) => !shown.includes(p));
  const [err, setErr] = useState("");

  async function refresh() {
    if (mode === "none") return;
    try {
      setProviders(await aiProviders());
    } catch (e) {
      setErr(String(e));
    }
  }
  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <Card
      title="AI providers"
      icon={BrainCircuit}
      subtitle={
        <>
          Use a model on your own computer or server, or your own key for Claude, GPT, Gemini, Grok, DeepSeek, Kimi, Qwen
          and more. They are used to reason about markets and only ever give advice: <b className="text-cyber-text">they never place
          orders</b>.
        </>
      }
    >
      {mode === "none" ? (
        <div className="rounded-lg border border-warning/30 bg-warning/[0.06] px-3 py-2 text-xs leading-relaxed text-cyber-text-dim">
          The browser version cannot reach model APIs. Use the <span className="text-accent">desktop app</span> (keys in
          the keychain) or a <span className="text-accent">backend server</span> (keys in its environment).
        </div>
      ) : mode === "server" ? (
        <div className="rounded-lg border border-accent/20 bg-accent/5 px-3 py-2 text-xs leading-relaxed text-cyber-text-dim">
          Connected to a backend: provider keys live in the <span className="text-accent">server's environment</span>{" "}
          (e.g. <code className="text-accent">ANTHROPIC_API_KEY</code>, <code className="text-accent">OPENAI_API_KEY</code>,{" "}
          <code className="text-accent">XAI_API_KEY</code>). Configured providers show a green badge below.
        </div>
      ) : null}

      {providers.length > 0 && (
        <>
          <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
            {shown.map((p) => (
              <ProviderRow key={p.id} p={p} manageable={mode === "native"} onChanged={refresh} />
            ))}
          </div>
          {more.length > 0 && (
            <Field label="Add a provider" className="mt-4 max-w-sm">
              <select value="" onChange={(e) => setAdded([...added, e.target.value])} className={inputCls}>
                <option value="">Choose one</option>
                {more.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </Field>
          )}
        </>
      )}
      {err && <div className="mt-2 text-sm text-danger">Could not list the providers: {err}</div>}
    </Card>
  );
}

function ProviderRow({ p, manageable, onChanged }: { p: LlmProviderInfo; manageable: boolean; onChanged: () => Promise<void> }) {
  const own = p.id === "custom";
  const [url, setUrl] = useState(p.url ?? "");
  const [val, setVal] = useState("");
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  // null while nothing has been asserted; true/false colours the result.
  const [ok, setOk] = useState<boolean | null>(null);

  async function run(f: () => Promise<string>, first = "") {
    setBusy(true);
    setMsg(first);
    setOk(null);
    try {
      setMsg(await f());
      setOk(true);
    } catch (e) {
      setMsg(String(e instanceof Error ? e.message : e));
      setOk(false);
    }
    setBusy(false);
  }
  const save = () =>
    run(async () => {
      if (own) setUrl(await saveOwnServer(url, val));
      else await saveAiKey(p.id, val);
      setVal("");
      forgetModels(p.id);
      await onChanged();
      return "Saved.";
    });
  const pick = () =>
    run(async () => {
      await saveAiModel(p.id, model);
      setModel("");
      await onChanged();
      return "Saved.";
    });
  const clear = () =>
    run(async () => {
      await clearAiKey(p.id);
      forgetModels(p.id);
      setUrl("");
      await onChanged();
      return own ? "Deleted from this computer." : "Key deleted from this computer.";
    });

  return (
    <div className="rounded-lg border border-cyber-border bg-cyber-bg/40 p-3">
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="text-sm font-semibold">{p.label}</span>
        <Badge tone={p.configured && (p.needsKey || own) ? "green" : "neutral"}>{p.local ? "local" : p.configured ? "connected" : own ? "not set up" : "no key"}</Badge>
      </div>
      <div className="mb-2 text-xs text-cyber-text-faint">
        {own ? (
          <>LM Studio, llama.cpp, vLLM, Jan or any other program that speaks the OpenAI format.</>
        ) : !p.needsKey ? (
          <>No key needed: it runs against your local Ollama.</>
        ) : (
          !manageable && <code className="text-cyber-text-dim">{p.envKey}</code>
        )}
        {p.defaultModel && (
          <span className="block">
            Uses <span className="break-all font-mono text-cyber-text-dim">{p.defaultModel}</span> unless you pick another one.
          </span>
        )}
      </div>
      {manageable && (
        <div className="space-y-3">
          {own && (
            <Field label="Address" hint="Without https only on this computer or in your own network.">
              <input value={url} spellCheck={false} onChange={(e) => setUrl(e.target.value)} placeholder="http://localhost:1234/v1" className={inputCls} />
            </Field>
          )}
          {(p.needsKey || own) && (
            <Field label={own ? "Key, if it needs one" : `${p.label} API key`}>
              <input
                type="password"
                value={val}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => {
                  setVal(e.target.value);
                  setMsg("");
                }}
                placeholder={own ? "" : p.configured ? "•••••••• (stored)" : "Paste the key"}
                className={inputCls}
              />
            </Field>
          )}
          {p.configured && <ModelField provider={p} value={model} disabled={busy} onChange={setModel} />}
          <div className="flex flex-wrap items-center gap-2">
            {(p.needsKey || own) && (
              <Button tone="cyan" icon={ShieldCheck} disabled={busy || (own ? !url.trim() || (url === p.url && !val.trim()) : !val.trim())} onClick={() => void save()}>
                {p.configured ? "Update" : "Save"}
              </Button>
            )}
            {p.configured && model.trim() && (
              <Button tone="cyan" disabled={busy} onClick={() => void pick()}>
                Use this model
              </Button>
            )}
            {p.configured && (
              <Button tone="purple" icon={PlugZap} disabled={busy || !p.defaultModel} onClick={() => void run(() => testLlmKey(p.id), "Testing")} title="Send one tiny request to check that it works">
                Test
              </Button>
            )}
            {p.configured && (p.needsKey || own) && (
              <ConfirmButton
                icon={Trash2}
                disabled={busy}
                question={own ? "Delete the address and the key of your own server from this computer?" : `Delete the ${p.label} key from this computer? You would paste it again to use this model.`}
                confirmLabel={own ? "Delete" : "Delete key"}
                onConfirm={clear}
              >
                Clear
              </ConfirmButton>
            )}
          </div>
          {msg && (
            <div role="status" className={`break-words text-xs ${ok === false ? "text-danger" : ok ? "text-success" : "text-cyber-text-dim"}`}>
              {msg}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function AlertsCard({ native }: { native: boolean }) {
  const [url, setUrl] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  async function save() {
    setBusy(true);
    setMsg("");
    try {
      await invoke("save_venue_keys", { venue: "alerts", fields: { webhook: url } });
      setUrl("");
      setSaved(true);
      setMsg("Webhook saved.");
    } catch (e) {
      setMsg(`Could not save: ${String(e)}`);
    }
    setBusy(false);
  }
  async function test() {
    setBusy(true);
    setMsg("");
    try {
      await invoke("test_alert");
      setMsg("Test alert sent. Check your channel.");
    } catch (e) {
      setMsg(`Could not send: ${String(e)}`);
    }
    setBusy(false);
  }
  async function clear() {
    setBusy(true);
    try {
      await invoke("clear_venue_keys", { venue: "alerts" });
      setSaved(false);
      setUrl("");
      setMsg("Webhook deleted.");
    } catch (e) {
      setMsg(`Could not delete: ${String(e)}`);
    }
    setBusy(false);
  }

  return (
    <Card title="Discord and webhook alerts" icon={Bell}>
      {!native ? (
        <div className="text-sm text-cyber-text-dim">
          Alerts work in the <span className="text-accent">desktop app</span> only: a browser is not allowed to post to
          Discord (CORS).
        </div>
      ) : (
        <>
          <p className="mb-3 text-sm text-cyber-text-dim">
            Get a message on every fill, position exit and risk trip (kill switch, drawdown breaker, cooldown). Paste a
            Discord webhook URL, or any endpoint that accepts <code className="text-accent">{"{ content }"}</code> JSON.
          </p>
          <Field label="Webhook URL" hint="Stored in the OS keychain and only sent to the host you give here.">
            <input
              type="password"
              value={url}
              autoComplete="off"
              spellCheck={false}
              onChange={(e) => {
                setUrl(e.target.value);
                setSaved(false);
              }}
              placeholder={saved ? "•••••••• (stored)" : "https://discord.com/api/webhooks/…"}
              className={inputCls}
            />
          </Field>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button tone="purple" icon={ShieldCheck} disabled={busy || url.trim().length === 0} onClick={save}>
              Save webhook
            </Button>
            <Button tone="cyan" icon={Send} disabled={busy} onClick={test}>
              Send test
            </Button>
            <ConfirmButton
              icon={Trash2}
              disabled={busy}
              question="Delete the alert webhook? Chartaurus stops sending alerts until you paste a new one."
              confirmLabel="Delete webhook"
              onConfirm={clear}
            >
              Clear
            </ConfirmButton>
            {msg && (
              <span role="status" className="text-xs text-cyber-text-dim">
                {msg}
              </span>
            )}
          </div>
        </>
      )}
    </Card>
  );
}

function VenueCard({
  v,
  native,
  connected,
  onChanged,
}: {
  v: VenueCfg;
  native: boolean;
  connected: boolean;
  onChanged: () => Promise<void>;
}) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [ok, setOk] = useState<boolean | null>(null);
  const filled = v.fields.every((f) => (vals[f.key] ?? "").trim().length > 0);

  const isAlpaca = v.id === "alpaca" || v.id === "alpaca-live";
  const isPaperSlot = v.id === "alpaca";

  /**
   * Read-only account check against **this card's own endpoint**.
   *
   * Only Alpaca has one, because it's the only venue here that routes real
   * orders, and a key that saved fine but is rejected at the broker is
   * indistinguishable from a working one until the first trade doesn't happen.
   */
  async function test() {
    setBusy(true);
    setMsg("Testing the keys");
    setOk(null);
    try {
      const a = await alpacaAccount(isPaperSlot);
      setMsg(
        `${a.status} · equity $${fmtNumber(Number(a.equity || a.portfolioValue))} · buying power $${fmtNumber(Number(
          a.buyingPower
        ))} · ${a.paper ? "paper" : "LIVE"} endpoint`
      );
      setOk(a.status === "ACTIVE");
    } catch (e) {
      setMsg(
        `${String(e instanceof Error ? e.message : e)}. A 401 here usually means ${
          isPaperSlot ? "live keys pasted into the paper slot" : "paper keys pasted into the live slot"
        }.`
      );
      setOk(false);
    }
    setBusy(false);
  }

  async function save() {
    setBusy(true);
    setMsg("");
    setOk(null);
    try {
      if (native) {
        await invoke("save_venue_keys", { venue: v.id, fields: vals });
        setVals({}); // don't keep secrets in component memory
        setMsg("Saved to the OS keychain.");
        setOk(true);
        await onChanged();
      } else {
        setMsg("Only the desktop app can store keys: the browser has no keychain.");
      }
    } catch (e) {
      setMsg(`Could not save: ${String(e)}`);
      setOk(false);
    }
    setBusy(false);
  }

  async function clear() {
    setBusy(true);
    setMsg("");
    setOk(null);
    try {
      if (native) {
        await invoke("clear_venue_keys", { venue: v.id });
        setVals({});
        setMsg("Deleted from the keychain.");
        await onChanged();
      }
    } catch (e) {
      setMsg(`Could not delete: ${String(e)}`);
      setOk(false);
    }
    setBusy(false);
  }

  const live = v.id === "alpaca-live";
  return (
    <Card
      title={v.name}
      icon={Landmark}
      className={live ? "border-danger/25" : ""}
      right={<Badge tone={connected ? "green" : "neutral"}>{connected ? "connected" : "not connected"}</Badge>}
    >
      <div className="space-y-2">
        {v.fields.map((f) => (
          <Field key={f.key} label={f.label}>
            <input
              type={f.secret ? "password" : "text"}
              value={vals[f.key] ?? ""}
              autoComplete="off"
              spellCheck={false}
              disabled={!native}
              onChange={(e) => {
                setVals((s) => ({ ...s, [f.key]: e.target.value }));
                setMsg("");
              }}
              placeholder={connected ? "•••••••• (stored)" : f.secret ? "••••••••" : ""}
              className={inputCls}
            />
          </Field>
        ))}
      </div>
      <div className={`mt-2 text-xs leading-snug ${live ? "text-danger/90" : "text-cyber-text-faint"}`}>{v.note}</div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button tone="cyan" icon={ShieldCheck} disabled={!filled || busy} onClick={save}>
          {connected ? "Update keys" : "Save to keychain"}
        </Button>
        {native && connected && isAlpaca && (
          <Button tone="purple" icon={PlugZap} disabled={busy} onClick={test} title="A read-only account check; places no order">
            Test
          </Button>
        )}
        {native && connected && (
          <ConfirmButton
            icon={Trash2}
            disabled={busy}
            question={`Delete the ${v.name} keys from this computer? Chartaurus cannot get them back; you would paste them again to reconnect.`}
            confirmLabel="Delete keys"
            onConfirm={clear}
          >
            Clear
          </ConfirmButton>
        )}
      </div>
      {msg && (
        <div role="status" className={`mt-2 text-xs ${ok === false ? "text-danger" : ok ? "text-success" : "text-cyber-text-dim"}`}>
          {msg}
        </div>
      )}
    </Card>
  );
}
