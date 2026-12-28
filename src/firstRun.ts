// What a person has already seen: the notice before the first start and the
// tour. Only the marks, so that the app does not carry both screens for
// everybody who is past them.

const LEGAL = "pythia.legal.ack.v1";
const TOUR = "pythia.onboarding.v1";

function read(key: string): boolean {
  try {
    return localStorage.getItem(key) === "1";
  } catch {
    return false;
  }
}

function mark(key: string): void {
  try {
    localStorage.setItem(key, "1");
  } catch {
    // Private window: it is asked again next time.
  }
}

export const hasAcceptedLegal = () => read(LEGAL);
export const acceptLegal = () => mark(LEGAL);
export const hasSeenOnboarding = () => read(TOUR);
export const finishOnboarding = () => mark(TOUR);

/** Show the tour again (Settings offers this). */
export function resetOnboarding(): void {
  try {
    localStorage.removeItem(TOUR);
  } catch {
    /* ignore */
  }
}
