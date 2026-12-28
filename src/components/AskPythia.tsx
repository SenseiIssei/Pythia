// A question to Chartaurus's own assistant (docs/CONNECT.md, section 3.7): a model
// of the user's choice that reads with Chartaurus's tools and, if the user picks
// one, the released tools of one of their MCP servers. The rules are in Rust.

import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { Button, Field, Notice, inputCls } from "../design";
import { Section, SwitchRow } from "../pagekit";
import { fmtNumber } from "../lib/intl";
import { mcpView, ownAsk, ownStop, type McpServer, type OwnReply, type OwnStep } from "../mcp";
import { errorText } from "../ticket";
import type { LlmProviderInfo } from "../types";

interface Said {
  id: number;
  question: string;
  reply: OwnReply;
}

/** The assistant itself remembers no more than six either. */
const KEEP = 6;

export function AskPythia({ providers }: { providers: LlmProviderInfo[] }) {
  const ready = providers.filter((p) => p.configured);
  const [picked, setPicked] = useState("");
  const provider = ready.find((p) => p.id === picked) ?? ready[0];
  const [model, setModel] = useState("");
  const [servers, setServers] = useState<McpServer[]>([]);
  const [server, setServer] = useState("");
  const [drafts, setDrafts] = useState(false);
  const [text, setText] = useState("");
  const [talk, setTalk] = useState<Said[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    mcpView().then(
      (v) => setServers(v.servers.filter((s) => s.released > 0)),
      () => {},
    );
  }, []);

  const ask = async () => {
    const question = text.trim();
    if (!provider || !question) return;
    setBusy(true);
    setError("");
    try {
      const reply = await ownAsk(provider.id, model.trim(), { text: question, server: server || null, drafts, fresh: talk.length === 0 });
      setTalk((t) => [...t.slice(1 - KEEP), { id: Date.now(), question, reply }]);
      setText("");
    } catch (e) {
      if (errorText(e) !== "stopped") setError(errorText(e));
    }
    // Allowed for one question only: a later answer could ask for another.
    setDrafts(false);
    setBusy(false);
  };

  return (
    <Section title="Ask Chartaurus" hint="A model reads Chartaurus's markets, backtests and your practice account to answer. It can be wrong, and it cannot place an order.">
      {!provider ? (
        <p className="text-sm text-muted">Add a key for a provider in Settings, under AI providers, or use a local model.</p>
      ) : (
        <>
          <div className="space-y-5" aria-live="polite">
            {talk.map((s) => (
              <Answer key={s.id} s={s} />
            ))}
          </div>
          <div className={`grid grid-cols-1 gap-4 md:grid-cols-3 ${talk.length ? "mt-6" : ""}`}>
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
            <Field label="Model">
              <input className={inputCls} value={model} disabled={busy} placeholder={provider.defaultModel} list="ask-models" onChange={(e) => setModel(e.target.value)} />
              <datalist id="ask-models">
                {provider.suggestedModels.map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>
            </Field>
            <Field label="Also read from">
              <select
                className={inputCls}
                value={server}
                disabled={busy}
                onChange={(e) => {
                  setServer(e.target.value);
                  setTalk([]);
                }}
              >
                <option value="">Chartaurus only</option>
                {servers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.released} released)
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <div className="mt-4">
            <Field label="Your question">
              <textarea
                className={`${inputCls} h-auto min-h-24 py-2.5`}
                value={text}
                maxLength={4000}
                disabled={busy}
                placeholder="How did my strategies do in the backtest, after costs?"
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !busy) void ask();
                }}
              />
            </Field>
          </div>
          <SwitchRow
            label="It may draft orders"
            hint="For this one question. A draft waits on the Orders page and sends nothing. You open it, see the costs and decide."
            on={drafts}
            disabled={busy}
            onChange={setDrafts}
          />
          <p className="mt-2 text-[13px] leading-relaxed text-faint">
            Your question and everything it reads go to {provider.label}
            {server && `, and what it looks up goes to ${servers.find((s) => s.id === server)?.name}`}. With another server it starts a new conversation, so that no server sees what another one said.
            {provider.id !== "anthropic" && ` The AI budget does not count or limit what ${provider.label} charges.`}
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="primary" icon={Sparkles} disabled={busy || !text.trim()} onClick={() => void ask()}>
              {busy ? "Working" : "Ask"}
            </Button>
            {busy && (
              <Button variant="ghost" onClick={() => void ownStop()}>
                Stop
              </Button>
            )}
            {!busy && talk.length > 0 && (
              <Button variant="ghost" onClick={() => setTalk([])}>
                New conversation
              </Button>
            )}
          </div>
          {error && (
            <Notice tone="danger" title="No answer" className="mt-4">
              <span className="break-words">{error}</span>
            </Notice>
          )}
        </>
      )}
    </Section>
  );
}

function Answer({ s: { question, reply } }: { s: Said }) {
  const tokens = reply.inputTokens + reply.outputTokens;
  return (
    <div>
      <p className="whitespace-pre-line break-words font-semibold text-ink">{question}</p>
      {/* Plain text on purpose: no links or pictures out of an answer. */}
      <p className="mt-2 whitespace-pre-line break-words text-[15px] leading-relaxed text-ink">{reply.text}</p>
      {reply.steps.length > 0 && (
        <details className="mt-2 text-[13px] text-muted">
          <summary className="cursor-pointer">What it looked up ({reply.steps.length})</summary>
          <div className="mt-2 space-y-3">
            {reply.steps.map((x, i) => (
              <Looked key={i} x={x} />
            ))}
          </div>
        </details>
      )}
      <p className="mt-1.5 break-words text-[13px] text-faint">
        {reply.model} · {fmtNumber(tokens, "en-US")} tokens
        {reply.costUsd != null && ` · about $${reply.costUsd.toFixed(4)}`}
      </p>
    </div>
  );
}

function Looked({ x }: { x: OwnStep }) {
  return (
    <div>
      <p className="break-words">
        <span className="font-semibold text-ink">{x.tool}</span> from {x.server ?? "Chartaurus"}
        {x.failed && <span className="text-down"> (failed)</span>}
      </p>
      <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-all rounded-control bg-surface-2 p-2 font-code text-[12px]">
        {x.arguments}
        {"\n\n"}
        {x.result}
      </pre>
    </div>
  );
}
