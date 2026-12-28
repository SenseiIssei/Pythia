// The way from a fresh install to the first real order. The welcome screen and
// Home both show it, so it is written once.

const STEPS: [string, string][] = [
  ["Connect your exchange or broker", "Make a key there and paste it here. Your money stays where it is."],
  ["Switch on real trading", "One typed phrase, with your own limits per order and per day."],
  ["Place your order", "You see price, fee and possible loss first. Only your confirmation sends it."],
];

export function FirstOrder() {
  return (
    <ol className="space-y-4">
      {STEPS.map(([title, text], i) => (
        <li key={title} className="flex gap-3">
          <span aria-hidden className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent/10 text-[15px] font-bold text-accent">
            {i + 1}
          </span>
          <span className="min-w-0">
            <span className="block text-[16px] font-semibold leading-8 text-ink">{title}</span>
            <span className="block text-[14px] leading-snug text-muted">{text}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}
