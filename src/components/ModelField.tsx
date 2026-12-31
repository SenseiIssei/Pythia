// The model of a provider: typed, or picked from the provider's own list. The
// list is only fetched when asked for, because that is a request with the
// user's key. A server at home names what is loaded there.

import { useState } from "react";
import { Field, inputCls } from "../design";
import { aiMode, aiModels } from "../ai";
import { fmtNumber } from "../lib/intl";
import { errorText } from "../ticket";
import type { LlmProviderInfo } from "../types";

/** Kept while the program runs, so that every page shows what one has fetched. */
const fetched = new Map<string, string[]>();

/** A changed address or key can mean other models. */
export const forgetModels = (provider: string) => void fetched.delete(provider);

export function ModelField({ provider, value, disabled, onChange }: { provider: LlmProviderInfo; value: string; disabled?: boolean; onChange: (model: string) => void }) {
  const [, redraw] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ of: string; text: string } | null>(null);
  const all = fetched.get(provider.id);
  const list = `models-${provider.id}`;
  const load = async () => {
    setBusy(true);
    setError(null);
    try {
      fetched.set(provider.id, await aiModels(provider.id));
      redraw((n) => n + 1);
    } catch (e) {
      setError({ of: provider.id, text: errorText(e) });
    }
    setBusy(false);
  };
  return (
    <div className="min-w-0">
      <Field label="Model">
        <input className={inputCls} value={value} disabled={disabled} spellCheck={false} placeholder={provider.defaultModel || "Name of the model"} list={list} onChange={(e) => onChange(e.target.value)} />
      </Field>
      <datalist id={list}>
        {(all ?? provider.suggestedModels).map((m) => (
          <option key={m} value={m} />
        ))}
      </datalist>
      {aiMode() === "native" && provider.configured && (
        <p className="mt-1.5 text-[12px] text-faint" aria-live="polite">
          {all ? (
            <>{fmtNumber(all.length, "en-US")} models to pick from. Type to search.</>
          ) : (
            <button type="button" className="underline hover:text-ink" disabled={busy} onClick={() => void load()}>
              {busy ? "Loading" : "Load all models"}
            </button>
          )}
          {error?.of === provider.id && <span className="ms-2 break-words text-down">{error.text}</span>}
        </p>
      )}
    </div>
  );
}
