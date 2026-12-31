// "AI programs" on the Connect page: let an AI program on this computer read
// from Chartaurus over MCP, and, as a second switch, hand in order drafts.

import { useEffect, useState } from "react";
import { Copy } from "lucide-react";
import { Button, Card, Notice, Segmented, Toggle } from "../design";
import { errorText } from "../ticket";
import { deskConfig, mcpDesk, mcpDeskSet, type DeskFormat, type McpDesk } from "../mcp";

const FORMATS: Record<DeskFormat, string> = { most: "Most programs", vscode: "VS Code", codex: "Codex" };

export default function AiPrograms() {
  const [d, setD] = useState<McpDesk | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [format, setFormat] = useState<DeskFormat>("most");
  const run = async (f: () => Promise<McpDesk>) => {
    setBusy(true);
    try {
      setD(await f());
      setError("");
    } catch (e) {
      setError(errorText(e));
    }
    setBusy(false);
  };
  useEffect(() => void run(mcpDesk), []);
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setError("Could not copy. Select the text instead.");
    }
  };
  return (
    <Card title="AI programs (MCP)">
      <p className="text-sm leading-relaxed text-muted">
        An AI program on this computer can read Chartaurus's markets, backtests and your practice account. It never sees a real account or a key, and it cannot place an order. What it reads goes to the company
        that runs it.
      </p>
      {d && (
        <div className="mt-4 space-y-4">
          <Switch
            title="Let AI programs read"
            text={d.canEdit ? "Off until you switch it on." : 'A backend takes this from its own file: "assistant": {"read": true} in the file PYTHIA_MCP_FILE names.'}
            on={d.read}
            disabled={busy || !d.canEdit}
            onChange={(read) => void run(() => mcpDeskSet({ read, drafts: false }))}
          />
          {d.canDraft && (
            <Switch
              title="Let them draft orders"
              text="A draft shows up on the Orders page and sends nothing. You open it, see the costs and confirm it yourself, or discard it."
              on={d.drafts}
              disabled={busy || !d.read || !d.canEdit}
              onChange={(drafts) => void run(() => mcpDeskSet({ read: true, drafts }))}
            />
          )}
          {d.problem && <Notice tone="warning">{d.problem}</Notice>}
          {d.read && (
            <div className="space-y-2">
              <p className="text-sm text-muted">Put this into the MCP settings of your AI program, then start it again. Chartaurus has to be running while you use it.</p>
              <Segmented label="Format" options={(Object.keys(FORMATS) as DeskFormat[]).map((id) => ({ id, label: FORMATS[id] }))} value={format} onChange={(f) => (setFormat(f), setCopied(false))} />
              <pre className="whitespace-pre-wrap break-all rounded-control bg-surface-2 p-3 font-code text-[13px] text-ink">{deskConfig(d, format)}</pre>
              <Button size="sm" variant="secondary" icon={Copy} onClick={() => void copy(deskConfig(d, format))}>
                {copied ? "Copied" : "Copy"}
              </Button>
              <p className="text-[13px] text-faint">
                {d.last ? `Last used ${new Date(d.last.atMs).toLocaleString("en-GB")} by a program that calls itself ${d.last.client}.` : "Not used since Chartaurus started."}
              </p>
            </div>
          )}
        </div>
      )}
      {error && (
        <p role="alert" className="mt-3 text-sm text-down">
          {error}
        </p>
      )}
    </Card>
  );
}

function Switch({ title, text, on, disabled, onChange }: { title: string; text: string; on: boolean; disabled: boolean; onChange: (on: boolean) => void }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="font-medium text-ink">{title}</p>
        <p className="mt-0.5 break-words text-[13px] leading-relaxed text-muted">{text}</p>
      </div>
      <Toggle on={on} disabled={disabled} label={title} onChange={onChange} />
    </div>
  );
}
