// "Exchange tools (MCP)" on the Connect page: add a server, see its command or
// address, allow it, sign in, release single tools and try them. Whatever a server says is shown
// as plain text and does nothing else.

import { useCallback, useEffect, useState } from "react";
import { Globe, Play, Plus, Wrench } from "lucide-react";
import { Badge, Button, Card, Field, Notice, Toggle, inputCls } from "../design";
import { ConfirmAction } from "../pagekit";
import { errorText } from "../ticket";
import {
  inputFields,
  mcpAdd,
  mcpAddWeb,
  mcpCall,
  mcpRelease,
  mcpRemove,
  mcpSignIn,
  mcpSignInStop,
  mcpSignOut,
  mcpTools,
  mcpView,
  splitCommand,
  toArguments,
  type McpAnswer,
  type McpPreset,
  type McpServer,
  type McpSignIn,
  type McpTool,
  type McpTools,
  type McpView,
} from "../mcp";

const Problem = ({ text }: { text: string }) =>
  text ? (
    <p role="alert" className="mt-3 text-sm text-down">
      {text}
    </p>
  ) : null;

const Code = ({ children }: { children: string }) => (
  <pre className="whitespace-pre-wrap break-all rounded-control bg-surface-2 p-3 font-code text-[13px] text-ink">{children}</pre>
);

export default function McpServers() {
  const [view, setView] = useState<McpView | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try {
      setView(await mcpView());
      setError("");
    } catch (e) {
      setError(errorText(e));
    }
  }, []);
  useEffect(() => void load(), [load]);

  const act = async (f: () => Promise<unknown>) => {
    try {
      await f();
      await load();
    } catch (e) {
      setError(errorText(e));
    }
  };
  return (
    <Card title="Exchange tools (MCP)">
      <p className="text-sm leading-relaxed text-muted">
        Some exchanges publish a small program or a server on the web that lets other software read from your account. Chartaurus can use its reading tools, each one only after
        you release it. Orders always go through the Orders page, and tools that move money are blocked.
      </p>
      <Problem text={error} />
      {view?.servers.map((s) => (
        <Server key={s.id} s={s} canEdit={view.canEdit} onChanged={load} onRemove={() => void act(() => mcpRemove(s.id))} />
      ))}
      {view?.canEdit && <Add presets={view.presets.filter((p) => !view.servers.some((s) => s.name === p.name))} onAdd={(n, c) => act(() => mcpAdd(n, c[0], c.slice(1)))} onAddWeb={(n, u) => act(() => mcpAddWeb(n, u))} />}
      {view && !view.canEdit && view.servers.length === 0 && (
        <p className="mt-3 text-sm text-muted">
          A backend takes these programs only from its own file, never over the network. Set <code>PYTHIA_MCP_FILE</code> as described in docs/CONNECT.md.
        </p>
      )}
    </Card>
  );
}

function Add({ presets, onAdd, onAddWeb }: { presets: McpPreset[]; onAdd: (name: string, command: string[]) => Promise<void>; onAddWeb: (name: string, url: string) => Promise<void> }) {
  const [own, setOwn] = useState<"" | "program" | "web">("");
  const [name, setName] = useState("");
  const [line, setLine] = useState("");
  const command = splitCommand(line);
  return (
    <div className="mt-4 space-y-3">
      {presets.map((p) => (
        <div key={p.id} className="space-y-3 rounded-control border border-line p-4">
          <div className="flex items-center justify-between gap-3">
            <p className="font-semibold text-ink">{p.name}</p>
            <Button size="sm" icon={Plus} onClick={() => void onAdd(p.name, [p.command, ...p.args])}>
              Add
            </Button>
          </div>
          <p className="text-sm text-muted">Needs {p.needs}. Run this once in a terminal of your own; the second line signs you in at {p.name}. Chartaurus never sees that sign-in.</p>
          <Code>{p.setup.join("\n")}</Code>
          <p className="break-all text-[13px] text-faint">From the exchange itself: {p.source}</p>
        </div>
      ))}
      {!own ? (
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" size="sm" icon={Wrench} onClick={() => setOwn("program")}>
            Add another program
          </Button>
          <Button variant="ghost" size="sm" icon={Globe} onClick={() => setOwn("web")}>
            Add a server on the web
          </Button>
        </div>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!name.trim() || !command.length) return;
            void (own === "web" ? onAddWeb(name, line) : onAdd(name, command)).then(() => {
              setOwn("");
              setName("");
              setLine("");
            });
          }}
        >
          <Notice tone="warning">
            {own === "web"
              ? "Only add a server the exchange itself names in its documents. Its operator sees what you ask there. Put no key or password into the address."
              : "A program you add here runs on this computer with your rights. Only add one you trust, and put no key or password into the command."}
          </Notice>
          <Field label="Name">
            <input className={inputCls} value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label={own === "web" ? "Address" : "Command"}>
            <input className={`${inputCls} font-code`} value={line} spellCheck={false} autoComplete="off" placeholder={own === "web" ? "https://" : "program mcp"} onChange={(e) => setLine(e.target.value)} />
          </Field>
          <div className="flex gap-2">
            <Button type="submit" disabled={!name.trim() || !command.length}>
              Add
            </Button>
            <Button variant="ghost" onClick={() => setOwn("")}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

function Server({ s, canEdit, onChanged, onRemove }: { s: McpServer; canEdit: boolean; onChanged: () => Promise<void>; onRemove: () => void }) {
  const [list, setList] = useState<McpTools | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(f: () => Promise<unknown>, thenList = true) {
    setBusy(true);
    setError("");
    try {
      await f();
      if (thenList) setList(await mcpTools(s.id, s.commandLine));
      await onChanged();
    } catch (e) {
      setError(errorText(e));
    }
    setBusy(false);
  }
  const readable = list?.tools.filter((t) => t.kind === "read") ?? [];
  const rest = list?.tools.filter((t) => t.kind !== "read") ?? [];
  return (
    <div className="mt-4 space-y-3 rounded-control border border-line p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold text-ink">
          {s.name} <Badge tone={s.released ? "good" : "neutral"}>{s.released ? `${s.released} released` : "Nothing released"}</Badge>
        </p>
        {canEdit && (
          <ConfirmAction title={`Remove ${s.name}?`} question={s.remote ? "Chartaurus forgets the server, your sign-in there and what you released." : "Chartaurus forgets the program and what you released. The program itself stays installed."} confirmLabel="Remove" onConfirm={onRemove} disabled={busy}>
            Remove
          </ConfirmAction>
        )}
      </div>
      {!s.allowed && (
        <p className="text-sm text-muted">{s.remote ? "This is the address Chartaurus will talk to. Its operator sees what you ask there:" : "This is the whole command. It runs on this computer with your rights:"}</p>
      )}
      <Code>{s.commandLine}</Code>
      {!s.remote && <p className="break-all text-[13px] text-faint">{s.program ? `Starts ${s.program}` : "This program is not installed yet, or not in the PATH."}</p>}
      {s.signedIn && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-muted">Signed in at {s.signedIn.at}.</p>
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await mcpSignOut(s.id);
                setList(null);
              }, false)
            }
          >
            Sign out
          </Button>
        </div>
      )}
      {s.signedIn?.wide && (
        <Notice tone="warning">This sign-in may do more than read, although Chartaurus did not ask for that. Chartaurus does not use it, but look at what you allowed there.</Notice>
      )}
      <Button size="sm" variant={list ? "ghost" : "primary"} disabled={busy} onClick={() => void run(async () => {})}>
        {busy ? "Working…" : list ? "Read the tools again" : s.allowed ? "Show the tools" : "Allow and show the tools"}
      </Button>
      <Problem text={error} />
      {list?.signIn && <SignIn ask={list.signIn} busy={busy} onSignIn={(client) => void run(() => mcpSignIn(s.id, list.signIn!.issuer, client))} />}
      {list && !list.signIn && (
        <>
          <div className="divide-y divide-line">
            {readable.map((t) => (
              <Tool key={t.name} server={s.id} t={t} busy={busy} onRelease={(on) => void run(() => mcpRelease(s.id, t.name, t.fingerprint, on))} />
            ))}
          </div>
          <p className="text-[13px] text-faint">
            {readable.length === 1 ? "One tool reads." : `${readable.length} tools read.`} {rest.length > 0 && `Not usable here, because they place orders or change something: ${rest.map((t) => t.name).join(", ")}. `}
            {list.locked > 0 && `${list.locked} more are blocked, because they move money or handle keys.`}
          </p>
        </>
      )}
    </div>
  );
}

/** Where the sign-in happens and what it will allow, before the browser opens. */
function SignIn({ ask, busy, onSignIn }: { ask: McpSignIn; busy: boolean; onSignIn: (client: string) => void }) {
  const [client, setClient] = useState("");
  return (
    <div className="space-y-3 rounded-control bg-surface-2 p-4">
      <p className="text-sm leading-relaxed text-ink">
        This server wants you to sign in at <strong className="break-all">{ask.at}</strong>. The page opens in your own browser. Chartaurus never sees your password.
      </p>
      {ask.also.length > 0 && (
        <Notice tone="warning">These places get to see the sign-in too: {ask.also.join(", ")}. Go on only if you know that they belong together.</Notice>
      )}
      <p className="break-words text-[13px] text-muted">
        {ask.asks.length > 0 ? `Chartaurus asks for: ${ask.asks.join(", ")}. ` : "The server does not say which rights it gives. Read its page before you agree. "}
        {ask.leftOut.length > 0 && `Not asked for, because it does more than read or does not say so: ${ask.leftOut.join(", ")}.`}
      </p>
      {ask.needsClient && (
        <Field label="Client ID">
          <input className={`${inputCls} font-code`} value={client} spellCheck={false} autoComplete="off" onChange={(e) => setClient(e.target.value)} />
          <p className="mt-1 break-all text-[13px] text-faint">This service takes only programs you register there yourself. Use {ask.needsClient} as the redirect address. Never enter a secret here.</p>
        </Field>
      )}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" icon={Globe} disabled={busy || (!!ask.needsClient && !client.trim())} onClick={() => onSignIn(client.trim())}>
          {busy ? "Waiting for your browser…" : `Sign in at ${ask.at}`}
        </Button>
        {busy && (
          <Button size="sm" variant="ghost" onClick={() => void mcpSignInStop()}>
            Stop
          </Button>
        )}
      </div>
    </div>
  );
}

function Tool({ server, t, busy, onRelease }: { server: string; t: McpTool; busy: boolean; onRelease: (on: boolean) => void }) {
  const fields = inputFields(t.schema);
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [asking, setAsking] = useState(false);
  const [answer, setAnswer] = useState<McpAnswer | null>(null);
  const [error, setError] = useState("");
  async function ask() {
    setAsking(true);
    setError("");
    setAnswer(null);
    try {
      setAnswer(await mcpCall(server, t.name, toArguments(fields, typed)));
    } catch (e) {
      setError(errorText(e));
    }
    setAsking(false);
  }
  const put = (k: string, v: string) => setTyped((s) => ({ ...s, [k]: v }));
  return (
    <div className="py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="break-words font-medium text-ink">
            {t.title || t.name}
            {t.title && <span className="ml-2 font-code text-[13px] font-normal text-faint">{t.name}</span>} {t.changed && <Badge tone="warn">Changed, look again</Badge>}
          </p>
          <p className="mt-0.5 whitespace-pre-line break-words text-[13px] leading-relaxed text-muted">{t.description || "The server gives no description."}</p>
        </div>
        <Toggle on={t.released} disabled={busy} label={`Release ${t.name}`} onChange={onRelease} />
      </div>
      {t.released && (
        <details className="mt-2">
          <summary className="cursor-pointer text-sm font-medium text-ink">Try it</summary>
          <div className="mt-2 space-y-3">
            {fields.map((f) => (
              <Field key={f.name} label={f.required ? f.name : `${f.name} (optional)`}>
                {f.options || f.type === "yesno" ? (
                  <select className={inputCls} value={typed[f.name] ?? ""} onChange={(e) => put(f.name, e.target.value)}>
                    <option value="">Not set</option>
                    {(f.options ?? ["true", "false"]).map((o) => (
                      <option key={o}>{o}</option>
                    ))}
                  </select>
                ) : (
                  <input className={inputCls} value={typed[f.name] ?? ""} spellCheck={false} autoComplete="off" placeholder={f.type === "json" ? "JSON" : undefined} onChange={(e) => put(f.name, e.target.value)} />
                )}
              </Field>
            ))}
            <Button size="sm" icon={Play} disabled={asking} onClick={() => void ask()}>
              {asking ? "Asking…" : "Ask"}
            </Button>
            <Problem text={error} />
            {answer && (
              <div>
                <p className="mb-1 text-[13px] text-faint">
                  {answer.failed ? "The tool reports a failure. " : ""}Answer of the server, unchecked{answer.cut ? ", cut because it is long" : ""}:
                </p>
                <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-control bg-surface-2 p-3 font-code text-[13px] text-ink">{answer.text || "(empty)"}</pre>
              </div>
            )}
          </div>
        </details>
      )}
    </div>
  );
}
