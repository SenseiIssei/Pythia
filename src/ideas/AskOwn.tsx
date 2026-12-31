// Only when asked: the user's own model weighs one idea. It gets the numbers
// on the screen and Chartaurus's reading tools, may not draft an order, and its
// calls go through the same budget as every other (mcp/own.rs, ai_budget.rs).
// For any other AI program the same text can be copied.

import { useState } from "react";
import { Copy, Sparkles } from "lucide-react";
import { Button, Notice } from "../design";
import { aiMode, aiProviders } from "../ai";
import { ownAsk, ownStop, type OwnReply } from "../mcp";
import { openPage } from "../navigate";
import { errorText } from "../ticket";
import type { LlmProviderInfo } from "../types";
import { askText } from "./words";

export function AskOwn({ facts }: { facts: string }) {
  const [providers, setProviders] = useState<LlmProviderInfo[] | null>(null);
  const [picked, setPicked] = useState("");
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<OwnReply | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const here = aiMode() === "native";
  const provider = providers?.find((p) => p.id === picked) ?? providers?.[0];

  const open = async () => {
    setError("");
    try {
      setProviders((await aiProviders()).filter((p) => p.configured));
    } catch (e) {
      setError(errorText(e));
    }
  };
  const ask = async (p: LlmProviderInfo) => {
    setBusy(true);
    setError("");
    try {
      setReply(await ownAsk(p.id, "", { text: askText(facts), server: null, drafts: false, fresh: true }));
    } catch (e) {
      if (errorText(e) !== "stopped") setError(errorText(e));
    }
    setBusy(false);
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(askText(facts));
      setCopied(true);
    } catch {
      setError("The text could not be copied.");
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {here && !providers && (
          <Button variant="secondary" size="sm" icon={Sparkles} onClick={() => void open()}>
            Ask my AI model
          </Button>
        )}
        <Button variant="ghost" size="sm" icon={Copy} onClick={() => void copy()}>
          {copied ? "Copied" : "Copy for my AI"}
        </Button>
      </div>
      {providers && !provider && (
        <p className="text-[13px] text-muted">
          No AI model is set up.{" "}
          <button type="button" className="underline hover:text-ink" onClick={() => openPage("settings")}>
            Add a key in Settings
          </button>
        </p>
      )}
      {provider && !reply && (
        <div className="space-y-2">
          {providers!.length > 1 && (
            <select className="h-9 rounded-control bg-surface-2 px-3 text-[14px] text-ink" aria-label="AI model" value={provider.id} disabled={busy} onChange={(e) => setPicked(e.target.value)}>
              {providers!.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          )}
          <p className="text-[13px] leading-relaxed text-faint">
            {provider.local ? "The model runs on this computer and costs nothing." : `The numbers above, and what it looks up in Chartaurus, go to ${provider.label}.`}
            {provider.needsKey && " It costs a little on your key."}
            {provider.needsKey && provider.id !== "anthropic" && " The AI budget in Settings does not limit this provider."}
          </p>
          <Button size="sm" disabled={busy} onClick={() => void ask(provider)}>
            {busy ? "Working" : `Ask ${provider.label}`}
          </Button>
          {busy && (
            <Button size="sm" variant="ghost" onClick={() => void ownStop()}>
              Stop
            </Button>
          )}
        </div>
      )}
      {reply && (
        <div className="rounded-card bg-surface-2 px-4 py-3" aria-live="polite">
          {/* Plain text on purpose: no links or pictures out of an answer. */}
          <p className="whitespace-pre-line break-words text-[14px] leading-relaxed text-ink">{reply.text}</p>
          <p className="mt-2 text-[13px] text-faint">
            {reply.model}
            {reply.costUsd != null && `, about $${reply.costUsd.toFixed(4)}`}. An opinion of a language model. It can be wrong, and nobody measured whether it helps.
          </p>
        </div>
      )}
      {error && (
        <Notice tone="danger" title="No answer">
          <span className="break-words">{error}</span>
        </Notice>
      )}
    </div>
  );
}
