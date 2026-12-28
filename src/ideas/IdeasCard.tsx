// The small card for Home. Its content comes in its own small file, so the
// rules and their texts are not part of what the app loads to start.

import { Suspense, lazy } from "react";
import { Card } from "../design";

const Body = lazy(() => import("./CardBody").then((m) => ({ default: m.CardBody })));

export function IdeasCard() {
  return (
    <Card title="Ideas">
      <Suspense fallback={<div className="h-14" />}>
        <Body />
      </Suspense>
    </Card>
  );
}
