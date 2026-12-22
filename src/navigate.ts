// Moving to another page from inside a page (Home's insights open Research).
// The sidebar owns the current page; pages ask for a change with an event.

import type { PageId } from "./nav";

const EVENT = "pythia:open-page";

export function openPage(id: PageId): void {
  window.dispatchEvent(new CustomEvent<PageId>(EVENT, { detail: id }));
}

// A first step that opens the Autopilot page with its "new autopilot" form
// already showing (Home's welcome card, the last onboarding screen). The page
// takes the request when it is shown, so it works whether the page is new,
// kept hidden, or built later.
let startRequested = false;

/** Ask for the new-autopilot form; `open` also switches to the Autopilot page. */
export function requestNewAutopilot(open = true): void {
  startRequested = true;
  if (open) openPage("autopilot");
}

/** True once after `requestNewAutopilot`: the Autopilot page opens its form. */
export function takeNewAutopilotRequest(): boolean {
  const asked = startRequested;
  startRequested = false;
  return asked;
}

/** Calls `fn` whenever a page asks to open another; returns the unsubscribe. */
export function onOpenPage(fn: (id: PageId) => void): () => void {
  const h = (e: Event) => fn((e as CustomEvent<PageId>).detail);
  window.addEventListener(EVENT, h);
  return () => window.removeEventListener(EVENT, h);
}
