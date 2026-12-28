// Where the backend is, if this build talks to one. On its own, so that asking
// for the address does not load the client (serverClient.ts).

/**
 * The backend URL, if the app was built to talk to one. Set `VITE_PYTHIA_SERVER`
 * (e.g. `http://localhost:8787`) at build/dev time to make the browser build a
 * thin client of the standalone backend instead of running its own paper engine.
 */
export function serverUrl(): string | null {
  // Read the one variable by name: a reference to the whole `import.meta.env`
  // object makes Vite inline every exposed variable into the bundle.
  const url = (import.meta.env.VITE_PYTHIA_SERVER as string | undefined)?.trim();
  return url ? url : null;
}
