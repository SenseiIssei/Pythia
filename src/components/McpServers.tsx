// "Exchange tools (MCP)" on the Connect page: add a server, see its command,
// allow it, release single tools and try them. Whatever a server says is shown
// as plain text and does nothing else.

import { useCallback, useEffect, useState } from "react";
import { Play, Plus, Wrench } from "lucide-react";
import { Badge, Button, Card, Field, Notice, Toggle, inputCls } from "../design";
import { ConfirmAction } from "../pagekit";
import { errorText } from "../ticket";
import {
  inputFields,
  mcpAdd,
  mcpCall,
  mcpRelease,
  mcpRemove,
  mcpTools,
  mcpView,
  splitCommand,
  toArguments,
  type McpAnswer,
  type McpPreset,
  type McpServer,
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
        Some exchanges publish a small program that lets other software read from your account. Pythia can use its reading tools, each one only after you release it. Orders
        always go through the Trade page, and tools that move money are blocked.
      </p>
      <Problem text={error} />
      {view?.servers.map((s) => (
        <Server key={s.id} s={s} canEdit={view.canEdit} onChanged={load} onRemove={() => void act(() => mcpRemove(s.id))} />
      ))}
      {view?.canEdit && <Add presets={view.presets.filter((p) => !view.servers.some((s) => s.name === p.name))} onAdd={(n, c) => act(() => mcpAdd(n, c[0], c.slice(1)))} />}
      {view && !view.canEdit && view.servers.length === 0 && (
        <p className="mt-3 text-sm text-muted">
          A backend takes these programs only from its own file, never over the network. Set <code>PYTHIA_MCP_FILE</code> as described in docs/CONNECT.md.
        </p>
      )}
    </Card>
  );
}

function Add({ presets, onAdd }: { presets: McpPreset[]; onAdd: (name: string, command: string[]) => Promise<void> }) {
  const [own, setOwn] = useState(false);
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
          <p className="text-sm text-muted">Needs {p.needs}. Run this once in a terminal of your own; the second line signs you in at {p.name}. Pythia never sees that sign-in.</p>
          <Code>{p.setup.join("\n")}</Code>
          <p className="break-all text-[13px] text-faint">From the exchange itself: {p.source}</p>
        </div>
      ))}
      {!own ? (
        <Button variant="ghost" size="sm" icon={Wrench} onClick={() => setOwn(true)}>
          Add another program
        </Button>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!name.trim() || !command.length) return;
            void onAdd(name, command).then(() => {
              setOwn(false);
              setName("");
              setLine("");
            });
          }}
        >
          <Notice tone="warning">A program you add here runs on this computer with your rights. Only add one you trust, and put no key or password into the command.</Notice>
          <Field label="Name">
            <input className={inputCls} value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Command">
            <input className={`${inputCls} font-code`} value={line} spellCheck={false} autoComplete="off" placeholder="program mcp" onChange={(e) => setLine(e.target.value)} />
          </Field>
          <Button type="submit" disabled={!name.trim() || !command.length}>
            Add
          </Button>
        </form>
      )}
    </div>
  );
}

function Server({ s, canEdit, onChanged, onRemove }: { s: McpServer; canEdit: boolean; onChanged: () => Promise<void>; onRemove: () => void }) {
  const [list, setList] = useState<McpTools | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(f: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await f();
      setList(await mcpTools(s.id, s.commandLine));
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
          <ConfirmAction title={`Remove ${s.name}?`} question="Pythia forgets the program and what you released. The program itself stays installed." confirmLabel="Remove" onConfirm={onRemove} disabled={busy}>
            Remove
          </ConfirmAction>
        )}
      </div>
      {!s.allowed && <p className="text-sm text-muted">This is the whole command. It runs on this computer with your rights:</p>}
      <Code>{s.commandLine}</Code>
      <p className="break-all text-[13px] text-faint">{s.program ? `Starts ${s.program}` : "This program is not installed yet, or not in the PATH."}</p>
      <Button size="sm" variant={list ? "ghost" : "primary"} disabled={busy} onClick={() => void run(async () => {})}>
        {busy ? "Working…" : list ? "Read the tools again" : s.allowed ? "Show the tools" : "Allow and show the tools"}
      </Button>
      <Problem text={error} />
      {list && (
        <>
          <div className="divide-y divide-line">
            {readable.map((t) => (
              <Tool key={t.name} server={s.id} t={t} busy={busy} onRelease={(on) => void run(() => mcpRelease(s.id, t.name, t.fingerprint, on))} />
            ))}
          </div>
          <p className="text-[13px] text-faint">
            {readable.length} tools read. {rest.length > 0 && `Not usable here, because they place orders or change something: ${rest.map((t) => t.name).join(", ")}. `}
            {list.locked > 0 && `${list.locked} more are blocked, because they move money or handle keys.`}
          </p>
        </>
      )}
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
