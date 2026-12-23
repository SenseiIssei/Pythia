// The only part of the price alerts that is there from the start: it loads the
// rest (AlarmHost.tsx) once an alert is on. Most people never set one.

import { Suspense, lazy, useEffect, useState } from "react";

const AlarmHost = lazy(() => import("./AlarmHost").then((m) => ({ default: m.AlarmHost })));

const anyOn = () => {
  try {
    return localStorage.getItem("pythia.alarms")?.includes('"on":true') ?? false;
  } catch {
    return false;
  }
};

export function AlarmSlot() {
  // Stays once loaded, to show the alert that switched itself off last.
  const [wanted, setWanted] = useState(anyOn);
  useEffect(() => {
    if (wanted) return;
    const look = () => anyOn() && setWanted(true);
    window.addEventListener("pythia:alarms", look);
    window.addEventListener("storage", look);
    return () => {
      window.removeEventListener("pythia:alarms", look);
      window.removeEventListener("storage", look);
    };
  }, [wanted]);
  return (
    wanted && (
      <Suspense fallback={null}>
        <AlarmHost />
      </Suspense>
    )
  );
}
