import { Badge } from "../design";
import { dataStatus } from "../dataHealth";
import { dataBadge } from "../pagekit/money";
import { useStorePick } from "../store";

/** The header's one-word data indicator. Hidden where no feeds run. */
export function DataHealthBadge() {
  const s = useStorePick((x) => dataStatus(x.dataHealth));
  const badge = dataBadge(s);
  if (!s || !badge) return null;
  return (
    <span className="hidden sm:inline-flex" aria-live="polite" title={s.detail}>
      <Badge tone={badge.tone}>Prices: {badge.word.toLowerCase()}</Badge>
    </span>
  );
}
