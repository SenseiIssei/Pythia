// Whether the desktop app may close this page while it is in the tray, to give
// its memory back (src-tauri/src/rest.rs). It is opened again where it was, but
// what only lives in its memory is gone then. So whoever watches something or
// holds something of the person's keeps it open. In the browser this does nothing.

import { useEffect } from "react";
import { isTauri } from "./engine/client";

let holds = 0;
let ready = false;

function tell(): void {
  if (!ready || !isTauri()) return;
  // Counted when it is sent, so that two quick turns cannot arrive the wrong way round.
  void import("@tauri-apps/api/core").then(({ invoke }) => invoke("page_free", { free: holds === 0 })).catch(() => undefined);
}

/** The app is up: from here on the desktop app may close the page when nothing holds it. */
export function pageReady(): void {
  ready = true;
  tell();
}

/** Keeps the page open until the returned function is called. */
export function keepOpen(): () => void {
  if (++holds === 1) tell();
  let held = true;
  return () => {
    if (!held) return;
    held = false;
    if (--holds === 0) tell();
  };
}

export function useKeepOpen(on: boolean): void {
  useEffect(() => (on ? keepOpen() : undefined), [on]);
}

/** Keeps the page open while `work` runs and until the person has been back to see what came of it. */
export function keepUntilSeen<T>(work: Promise<T>): Promise<T> {
  const done = keepOpen();
  const seen = () => {
    if (document.hidden) return;
    document.removeEventListener("visibilitychange", seen);
    done();
  };
  const over = () => {
    document.addEventListener("visibilitychange", seen);
    seen();
  };
  work.then(over, over);
  return work;
}
