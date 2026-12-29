import { useRef, useState } from "react";
import { FileDown, FileUp, HardDriveDownload, Undo2 } from "lucide-react";
import { Button, Notice } from "../design";
import { ConfirmButton } from "./Confirm";
import { Card } from "./ui";
import { saveFile } from "../lib/saveFile";
import { fmtNumber } from "../lib/intl";
import { MAX_FILE, canUndo, collect, compare, forgetUndo, readFile, restore, toFile, undoRestore, type Backup } from "../trading/backup";

const NO_ROOM = "This device has no room for it, so everything stayed as it was.";
const n = (x: number) => fmtNumber(x, "en-US");

/** What a person made on this device, saved to a file and brought back. */
export function BackupCard() {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<Backup | null>(null);
  const [said, setSaid] = useState("");
  const [undo, setUndo] = useState(() => canUndo(sessionStorage));

  const save = () => {
    const data = collect(localStorage);
    if (Object.keys(data).length === 0) return setSaid("There is nothing to save yet.");
    const day = new Date();
    const name = [day.getFullYear(), day.getMonth() + 1, day.getDate()].map((x) => String(x).padStart(2, "0")).join("-");
    saveFile(`chartaurus-backup-${name}.json`, [toFile(data)], "application/json");
    setSaid("The file went to your downloads.");
  };

  const open = async (f: File | undefined) => {
    if (!f) return;
    setFile(null);
    const b = f.size > MAX_FILE ? "This file is too large for a Chartaurus backup." : await f.text().then(readFile, () => "This file cannot be read.");
    if (typeof b === "string") return setSaid(b);
    setSaid("");
    setFile(b);
  };

  // Every page reads its things once, so all of them have to start again.
  const change = (ok: boolean) => (ok ? window.location.reload() : setSaid(NO_ROOM));

  return (
    <Card title="Backup" icon={HardDriveDownload}>
      <div className="space-y-3">
        <p className="text-[15px] leading-relaxed text-muted">
          Your drawings, lists, price alerts, journal, practice and chart settings are kept only on this device. Save them to a file to have a copy or to move them to another device.
        </p>

        {undo && (
          <Notice tone="success" title="Your things from the file are back">
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" icon={Undo2} onClick={() => change(undoRestore(localStorage, sessionStorage))}>
                Undo
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  forgetUndo(sessionStorage);
                  setUndo(false);
                }}
              >
                Keep
              </Button>
            </div>
          </Notice>
        )}

        <div className="flex flex-wrap gap-2">
          <Button icon={FileDown} onClick={save}>
            Save to a file
          </Button>
          <Button variant="secondary" icon={FileUp} onClick={() => input.current?.click()}>
            Open a file
          </Button>
        </div>
        <input
          ref={input}
          type="file"
          accept=".json,application/json"
          aria-label="Backup file"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            void open(f);
          }}
        />
        <p role="status" className="text-[14px] text-ink empty:hidden">
          {said}
        </p>

        {file && <Look file={file} onRestore={() => change(restore(file, localStorage, sessionStorage))} onClose={() => setFile(null)} />}

        <p className="text-[13px] leading-relaxed text-faint">
          Not in the file: your keys, and what the engine keeps, such as orders, positions, limits and plans. The file is not encrypted, and your journal and the value of your accounts by day are in it.
        </p>
      </div>
    </Card>
  );
}

function Look({ file, onRestore, onClose }: { file: Backup; onRestore: () => void; onClose: () => void }) {
  const [lines] = useState(() => compare(file.data, collect(localStorage)));
  const less = lines.some((l) => l.file !== null && l.here !== null && l.file < l.here);
  return (
    <div className="space-y-3 border-t border-line pt-3">
      <p className="text-[15px] text-ink">{file.saved === null ? "In this file:" : `Saved on ${new Date(file.saved).toLocaleString()}:`}</p>
      <table className="w-full max-w-lg text-[14px]">
        <thead>
          <tr className="text-left text-faint">
            <th className="py-1 font-normal">What</th>
            <th className="py-1 text-right font-normal">In the file</th>
            <th className="py-1 text-right font-normal">Here now</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l) => (
            <tr key={l.id} className="border-t border-line text-ink">
              <td className="py-1.5">{l.label}</td>
              <td className="py-1.5 text-right tabular-nums">{l.file === null ? "yes" : n(l.file)}</td>
              <td className="py-1.5 text-right tabular-nums text-muted">{l.here === null ? "" : n(l.here)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-[14px] text-muted">
        What is listed gets replaced, the rest stays.{less && " Some of it is more here than in the file: save what is here first if you want to keep it."} Close other Chartaurus windows before.
      </p>
      <div className="flex flex-wrap gap-2">
        <ConfirmButton tone="cyan" question="Replace what is here with what is in the file?" confirmLabel="Replace" onConfirm={onRestore}>
          Bring it back
        </ConfirmButton>
        <Button variant="ghost" onClick={onClose}>
          Close
        </Button>
      </div>
    </div>
  );
}
