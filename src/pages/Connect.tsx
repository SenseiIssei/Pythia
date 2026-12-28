// Connect an account, step by step: which one, demo or real, how to make the
// key, paste it, check it. Keys go into the system's key store (desktop app)
// or come from the backend's environment; this page never shows one again.

import { lazy, Suspense, useCallback, useEffect, useState, type ReactNode } from "react";
import { invoke } from "@tauri-apps/api/core";
import { Check, CircleHelp, KeyRound, X } from "lucide-react";
import { Badge, Button, Card, Field, List, ListRow, Notice, Page, Segmented, inputCls, money } from "../design";
import { ConfirmAction, LoadingRows, Row } from "../pagekit";
import { chooseAccount, chosenAccount } from "../account";
import { clearExchangeKeys, listExchanges, liveMode, saveExchangeKeys } from "../live";
import { openPage } from "../navigate";
import { checkAccount, errorText, offerTicket, type AccountCheck } from "../ticket";
import { useAdvanced } from "../uiMode";
import { exchangeName } from "../venueNames";
import type { ExchangeId, ExchangeInfo, Venue } from "../types";

const McpServers = lazy(() => import("../components/McpServers"));
const AiPrograms = lazy(() => import("../components/AiPrograms"));

type World = "demo" | "live";

interface Account {
  id: string;
  label: string;
  venue: Venue;
  what: string;
  demo: boolean;
  demoReady: boolean;
  liveReady: boolean;
  demoHelp: string;
  liveHelp: string;
  /** Said next to the demo choice. */
  demoNote?: string;
  keyLabel: string;
  secretLabel: string;
  multiline: boolean;
  passphrase: boolean;
}

const ALPACA_HELP = {
  demo: "Sign up at alpaca.markets, choose the Paper account at the top left, and create a key under API Keys on the right. No deposit is needed.",
  live: "Log in at alpaca.markets, choose your live account at the top left, and create a key under API Keys. It is another pair than the paper one.",
};

function fromExchange(ex: ExchangeInfo): Account {
  return {
    id: ex.id,
    label: ex.label,
    venue: "crypto",
    what: "Crypto exchange",
    demo: !!ex.demoSupported,
    demoReady: !!ex.demoConfigured,
    liveReady: ex.configured,
    demoHelp: ex.demoHelp ?? "",
    liveHelp: ex.keyHelp,
    demoNote: ex.demoNote,
    keyLabel: ex.keyLabel || "API key",
    secretLabel: ex.secretLabel || "API secret",
    multiline: ex.secretMultiline,
    passphrase: ex.needsPassphrase,
  };
}

function alpaca(ready: Record<string, boolean>): Account {
  return {
    id: "alpaca",
    label: "Alpaca",
    venue: "alpaca",
    what: "US shares and crypto",
    demo: true,
    demoReady: !!ready.alpaca,
    liveReady: !!ready["alpaca-live"],
    demoHelp: ALPACA_HELP.demo,
    liveHelp: ALPACA_HELP.live,
    keyLabel: "API key id",
    secretLabel: "API secret",
    multiline: false,
    passphrase: false,
  };
}

/** Exchanges without a dollar pair for most coins. */
const EUROS_FIRST: ReadonlySet<string> = new Set<ExchangeId>(["bitvavo"]);

/** What the backend reads for an account; it takes no key over the network. */
function envNames(a: Account, world: World): string[] {
  if (a.id === "alpaca") return world === "demo" ? ["APCA_API_KEY_ID", "APCA_API_SECRET_KEY"] : ["APCA_LIVE_API_KEY_ID", "APCA_LIVE_API_SECRET_KEY"];
  const p = world === "demo" ? "PYTHIA_DEMO_EXCHANGE" : "PYTHIA_EXCHANGE";
  return [`${p}=${a.id}`, `${p}_KEY`, `${p}_SECRET`, ...(a.passphrase ? [`${p}_PASSPHRASE`] : []), ...(a.id === "okx" ? ["PYTHIA_OKX_REGION=eea"] : [])];
}

export function Connect() {
  const mode = liveMode();
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [list, status] = await Promise.all([listExchanges(), mode === "native" ? invoke<[string, boolean][]>("venue_status") : Promise.resolve([])]);
      setAccounts([...list.filter((x) => x.canTrade).map(fromExchange), alpaca(Object.fromEntries(status))]);
      setError("");
    } catch (e) {
      setError(errorText(e));
    }
  }, [mode]);
  useEffect(() => {
    if (mode !== "none") void load();
  }, [load, mode]);

  const advanced = useAdvanced();
  const a = accounts?.find((x) => x.id === picked) ?? null;
  return (
    <Page title="Connect an account" subtitle="Trade on your own exchange or broker from Pythia. A demo account works the same way if you want to try it first.">
      {mode === "none" ? (
        <Notice tone="info">This browser version has no safe place for keys. Use the desktop app, or a backend of your own.</Notice>
      ) : a ? (
        <Guide key={a.id} a={a} native={mode === "native"} onChanged={load} onBack={() => setPicked(null)} />
      ) : (
        <Card title="Which account?">
          {error && (
            <p role="alert" className="text-sm text-down">
              Could not list the accounts: {error}
            </p>
          )}
          {!accounts && !error && <LoadingRows rows={5} label="Loading the accounts" />}
          <List>
            {accounts?.map((x) => (
              <ListRow
                key={x.id}
                ticker={x.label}
                title={x.label}
                subtitle={`${x.what} · ${x.demo ? "has a demo account" : "no demo account"}`}
                chevron
                right={
                  (x.demoReady || x.liveReady) && (
                    <span className="flex gap-1.5">
                      {x.demoReady && <Badge tone="accent">Demo ready</Badge>}
                      {x.liveReady && <Badge tone="good">Connected</Badge>}
                    </span>
                  )
                }
                onClick={() => setPicked(x.id)}
              />
            ))}
          </List>
        </Card>
      )}
      {advanced && !a && mode !== "none" && (
        <Suspense fallback={null}>
          <AiPrograms />
          <McpServers />
        </Suspense>
      )}
      <Card title="Good to know">
        <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted">
          <li>Your money stays at the exchange. Pythia only sends orders with the key you made.</li>
          <li>A key never needs the right to withdraw. Pythia refuses real orders by hand with one that has it.</li>
          <li>Connecting an account trades nothing. Real orders need one more step, typed by you.</li>
          <li>You can delete the key at the exchange at any time. That cuts the connection at once.</li>
        </ul>
      </Card>
    </Page>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <Card>
      <div className="flex gap-3">
        <span aria-hidden className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-surface-2 text-sm font-bold text-ink">
          {n}
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="mb-2 text-[17px] font-semibold text-ink">{title}</h2>
          {children}
        </div>
      </div>
    </Card>
  );
}

function Guide({ a, native, onChanged, onBack }: { a: Account; native: boolean; onChanged: () => Promise<void>; onBack: () => void }) {
  const [world, setWorld] = useState<World>(a.demo && chosenAccount() === "demo" ? "demo" : "live");
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<AccountCheck | null>(null);
  const demo = world === "demo";
  const ready = demo ? a.demoReady : a.liveReady;
  const slot = demo ? "alpaca" : "alpaca-live";

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      await action();
    } catch (e) {
      setError(errorText(e));
    }
    setBusy(false);
  }
  const check = async () => setResult(await checkAccount(a.venue, demo));
  const save = () =>
    run(async () => {
      if (a.id === "alpaca") await invoke("save_venue_keys", { venue: slot, fields: { keyId: vals.key ?? "", secret: vals.secret ?? "" } });
      else await saveExchangeKeys(a.id, vals, demo);
      setVals({}); // no secret stays in the page
      await onChanged();
      await check();
    });
  const remove = () =>
    run(async () => {
      if (a.id === "alpaca") await invoke("clear_venue_keys", { venue: slot });
      else await clearExchangeKeys(a.id, demo);
      await onChanged();
    });

  const needed = ["key", "secret", ...(a.passphrase ? ["passphrase"] : [])];
  const filled = needed.every((k) => (vals[k] ?? "").trim());
  const label = (k: string) => (k === "key" ? a.keyLabel : k === "secret" ? a.secretLabel : "Passphrase");
  const put = (k: string, v: string) => setVals((s) => ({ ...s, [k]: v }));

  return (
    <>
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-ink">{a.label}</h2>
        <Button variant="ghost" size="sm" onClick={onBack}>
          Other account
        </Button>
      </div>

      <Step n={1} title="Real or demo?">
        {a.demo ? (
          <Segmented<World>
            label="Real or demo"
            value={world}
            onChange={(w) => {
              setWorld(w);
              setVals({});
              setResult(null);
              setError("");
            }}
            options={[
              { id: "live", label: "Real account" },
              { id: "demo", label: "Demo account" },
            ]}
          />
        ) : (
          <Notice tone="info" title={`${a.label} has no demo account`}>
            {a.demoHelp || "Practise with Pythia's own practice money first."}
          </Notice>
        )}
        <p className="mt-2 text-[13px] leading-relaxed text-muted">
          {demo ? (a.demoNote ?? "Virtual money at the real broker. Nothing can be lost.") : "Your real account. Connecting it shows your balance and trades nothing by itself."}
        </p>
      </Step>

      <Step n={2} title="Make a key">
        <p className="text-sm leading-relaxed text-ink">{demo ? a.demoHelp : a.liveHelp}</p>
        {!demo && (
          <ul className="mt-3 space-y-1.5 text-sm text-ink">
            <Rule ok>Allow: read and trade</Rule>
            <Rule>Never allow: withdraw, transfer</Rule>
            <Rule ok>If offered: only from your own IP address</Rule>
          </ul>
        )}
      </Step>

      <Step n={3} title={native ? "Paste it here" : "Give it to the backend"}>
        {native ? (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (filled && !busy) void save();
            }}
          >
            {needed.map((k) => (
              <Field key={k} label={label(k)}>
                {k === "secret" && a.multiline ? (
                  <textarea rows={5} autoComplete="off" spellCheck={false} className={`${inputCls} font-mono text-xs`} value={vals[k] ?? ""} placeholder="-----BEGIN EC PRIVATE KEY-----" onChange={(e) => put(k, e.target.value)} />
                ) : (
                  <input type={k === "key" ? "text" : "password"} autoComplete="off" spellCheck={false} className={inputCls} value={vals[k] ?? ""} placeholder={ready ? "Saved. Paste a new one to replace it" : ""} onChange={(e) => put(k, e.target.value)} />
                )}
              </Field>
            ))}
            {a.id === "okx" && (
              <Field label="Where is your OKX account registered?" hint="Accounts from Europe use their own address at OKX.">
                <select className={inputCls} value={vals.region ?? ""} onChange={(e) => put("region", e.target.value)}>
                  <option value="">Outside Europe</option>
                  <option value="eea">Europe (EEA)</option>
                </select>
              </Field>
            )}
            {a.venue === "crypto" && !demo && <p className="text-[13px] text-muted">{a.label} then becomes the one exchange your real crypto orders go to.</p>}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" icon={KeyRound} disabled={!filled || busy}>
                Save and check
              </Button>
              {ready && (
                <ConfirmAction title="Delete the key?" question={`Pythia forgets the ${demo ? "demo" : "real"} ${a.label} key. Delete it at ${a.label} too, if you no longer need it.`} confirmLabel="Delete key" onConfirm={() => void remove()} disabled={busy}>
                  Delete key
                </ConfirmAction>
              )}
            </div>
            <p className="text-[13px] text-faint">The key goes into your system's key store. It is never shown again and never logged.</p>
          </form>
        ) : (
          <div className="space-y-2 text-sm text-muted">
            <p>A backend takes keys only from its own environment, never over the network. Set these and restart it:</p>
            <pre className="overflow-x-auto rounded-control bg-surface-2 p-3 font-code text-[13px] text-ink">{envNames(a, world).join("\n")}</pre>
          </div>
        )}
      </Step>

      <Step n={4} title="Check it">
        <Button variant="secondary" disabled={busy || (native && !ready)} onClick={() => void run(check)}>
          {busy ? "One moment" : "Check the connection"}
        </Button>
        {native && !ready && <p className="mt-2 text-[13px] text-faint">Save a key first.</p>}
        {error && (
          <p role="alert" className="mt-3 text-sm text-down">
            {error}
          </p>
        )}
        {result && <Result r={result} demo={demo} id={a.id} label={a.label} native={native} />}
      </Step>
    </>
  );
}

function Rule({ ok, children }: { ok?: boolean; children: ReactNode }) {
  return (
    <li className="flex gap-2">
      {ok ? <Check size={16} aria-hidden className="mt-0.5 shrink-0 text-up" /> : <X size={16} aria-hidden className="mt-0.5 shrink-0 text-down" />}
      {children}
    </li>
  );
}

function Result({ r, demo, id, label, native }: { r: AccountCheck; demo: boolean; id: string; label: string; native: boolean }) {
  if (r.account !== id) {
    const world = demo ? "demo" : "real";
    return (
      <Notice tone="warning" title={r.account ? `Pythia uses ${exchangeName(r.account)} right now` : `No ${world} key is saved yet`} className="mt-3">
        {r.account && `It uses one crypto exchange at a time for ${world} orders, so ${label} was not checked. `}
        {native ? `Paste the ${label} key above and save it to use ${label}.` : `Set the lines above for ${label} and restart the backend.`}
      </Notice>
    );
  }
  if (!r.ok) {
    return (
      <Notice tone="danger" title={`${label} did not accept the key`} className="mt-3">
        {r.message}
      </Notice>
    );
  }
  const w = r.rights?.withdraw;
  const yes = (v: boolean | null | undefined, good: boolean) =>
    v == null ? { value: "Not known", tone: "warn" as const } : { value: v ? "Yes" : "No", tone: v === good ? ("up" as const) : ("down" as const) };
  return (
    <div role="status" className="mt-3">
      <Notice tone="success" title="Connected">
        {r.message}
      </Notice>
      <div className="mt-2 divide-y divide-line">
        <Row label="Free for orders" value={r.freeCash != null ? money(r.freeCash) : "Not known"} sub="US dollars, USDT and USDC" />
        {r.freeEuros != null && <Row label="Free euros" value={money(r.freeEuros, 2, "EUR")} sub="For orders paid in euros" />}
        {!demo && <Row label="May trade" {...yes(r.rights?.trade, true)} />}
        {!demo && <Row label="May withdraw or transfer" {...yes(w, false)} />}
        {!demo && r.rights?.ipBound != null && <Row label="Only from your IP address" value={r.rights.ipBound ? "Yes" : "No"} tone={r.rights.ipBound ? "up" : "warn"} />}
      </div>
      {EUROS_FIRST.has(id) && <p className="mt-2 text-[13px] text-muted">{label} trades nearly every coin in euros only. Choose Euros in the order window.</p>}
      {!demo && w === true && (
        <Notice tone="danger" title="This key can move your money away" className="mt-2">
          Make a new one without the right to withdraw or transfer, then delete this one. Pythia sends no real order by hand with it.
        </Notice>
      )}
      {!demo && w == null && (
        <p className="mt-2 flex gap-2 text-[13px] text-warn">
          <CircleHelp size={15} aria-hidden className="mt-0.5 shrink-0" />
          {label} does not tell what a key may do. Look there yourself: it must not be allowed to withdraw or transfer.
        </p>
      )}
      <div className="mt-4">
        <Button
          onClick={() => {
            chooseAccount(demo ? "demo" : "live");
            offerTicket({ marketId: "", currency: EUROS_FIRST.has(id) ? "eur" : undefined });
            openPage("trade");
          }}
        >
          {demo ? "Trade in the demo account" : "Start trading"}
        </Button>
      </div>
    </div>
  );
}
