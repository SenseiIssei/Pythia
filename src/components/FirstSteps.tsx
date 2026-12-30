// For somebody who never traded: four steps that cost nothing,
// and what the words around a chart mean. The steps go away for good when
// closed; the words stay at the end of the page.

import { _t } from "../i18n/t";
import { useState } from "react";
import { X } from "lucide-react";
import { Card, IconButton } from "../design";
import { openPage } from "../navigate";
import { More } from "../pagekit";
import { useAdvanced } from "../uiMode";
import { INDICATORS } from "./ChartToolbar";

const KEY = "pythia.firstSteps";
const WORDS = "chart-words";

/** The person closed the first steps. */
export const stepsClosed = () => {
  try {
    return localStorage.getItem(KEY) === "closed";
  } catch {
    return false;
  }
};

export function FirstSteps() {
  const advanced = useAdvanced();
  const [gone, setGone] = useState(stepsClosed);
  // Whoever switched to the advanced view has found the way.
  if (gone || advanced) return null;
  const step = (n: number, title: string, subtitle: string, run: () => void) => (
    <button type="button" onClick={run} className="flex items-start gap-3 rounded-control p-2 text-start hover:bg-surface-2">
      <span aria-hidden className="tabular flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-line text-[14px] font-semibold text-ink">
        {n}
      </span>
      <span className="min-w-0">
        <span className="block text-[15px] font-semibold text-ink">{title}</span>
        <span className="block text-[13px] leading-snug text-muted">{subtitle}</span>
      </span>
    </button>
  );
  return (
    <Card
      title="New to trading? Four steps"
      right={
        <IconButton
          icon={X}
          label="Close these steps"
          onClick={() => {
            setGone(true);
            try {
              localStorage.setItem(KEY, "closed");
            } catch {
              // They come back next time.
            }
          }}
        />
      }
    >
      <div className="-mx-2 grid gap-1 sm:grid-cols-2">
        {step(1, "Read the chart", "What a candle is and what the lines mean, in plain words.", () => {
          const el = document.getElementById(WORDS);
          el?.scrollIntoView({ block: "start" });
          const b = el?.querySelector("button");
          if (b?.getAttribute("aria-expanded") === "false") b.click();
          b?.focus({ preventScroll: true });
        })}
        {step(2, "Practise on a past day", "Real prices, practice money, real costs. Nobody can lose anything there.", () => openPage("replay"))}
        {step(3, "Work out how much to buy", "So that a wrong trade costs only what you decided before.", () => openPage("position"))}
        {step(4, "Look back", "The journal shows what your trades brought after costs, and whether it was more than luck.", () => openPage("tradelog"))}
      </div>
    </Card>
  );
}

const BASICS: [string, string][] = [
  [_t("Candle"), "What the price did in one stretch of time, such as five minutes. The body runs from the first price to the last one, the thin lines to the highest and the lowest. Hollow and green: it ended higher. Filled and red: it ended lower."],
  ["Spot and perp", "Spot means buying the coin itself. A perp is a contract that follows a price, of a coin or a share, without owning it. It can also be bought with borrowed money, and then a small move against you can cost everything you put in."],
  ["Buy and short", "A buy earns when the price rises. A short earns when it falls and loses when it rises, in theory without an end."],
  ["Entry, stop, target", "Where you get in, where you give up so that the loss stays small, and where you take the profit. Decide all three before the trade."],
  [_t("Costs"), "The exchange takes a fee when you get in and when you get out, and buyers pay a little more than sellers get. This is due on every trade, won or lost."],
];

const EXTRAS: [string, string][] = [
  [_t("Events"), "Dotted lines where official numbers such as inflation or jobs come out. Prices often jump there."],
  ["Day levels", "Yesterday's high, low and close, this week's open and last week's high and low."],
  [_t("Patterns"), "Shapes from the textbooks. In our tests they reached their target about as often as random entries."],
];

/** `chart` false: practice mode, which has no events, levels or patterns. */
export function ChartWords({ chart = true }: { chart?: boolean }) {
  const advanced = useAdvanced();
  const words = [...BASICS, ...INDICATORS.filter((i) => advanced || i.simple).map((i): [string, string] => [i.label, i.help]), ...(chart ? EXTRAS : [])];
  return (
    <div id={chart ? WORDS : undefined} className="scroll-mt-4">
      <Card>
        <More title="What the words mean">
          <dl className="space-y-2.5 text-[14px] leading-relaxed">
            {words.map(([word, what]) => (
              <div key={word}>
                <dt className="font-semibold text-ink">{word}</dt>
                <dd className="text-muted">{what}</dd>
              </div>
            ))}
          </dl>
        </More>
      </Card>
    </div>
  );
}
