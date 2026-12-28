import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ListRow } from "../design";
import { HoldingRow, SellNote } from "./HoldingRow";

const buy = { marketId: "crypto:BTC/USD", side: "buy" } as const;
const sell = { marketId: "crypto:BTC/USD", side: "sell" } as const;
const row = (orders: Parameters<typeof HoldingRow>[0]["orders"]) => renderToStaticMarkup(<HoldingRow name="BTC" subtitle="Kraken" right="$10" orders={orders} />);

describe("a row of the own account", () => {
  it("offers what can be done with it, by name for a screen reader", () => {
    expect(row({ buy, sell })).toContain('aria-label="Buy more BTC"');
    expect(row({ buy, sell })).toContain('aria-label="Sell BTC"');
    expect(row({ buy, sell: null })).not.toContain("Sell BTC");
    expect(row(null)).not.toContain("<button");
  });

  it("says why something cannot be sold here, and only then", () => {
    expect(renderToStaticMarkup(<SellNote orders={[{ buy, sell: null }, null]} />)).toContain("your exchange or broker");
    expect(renderToStaticMarkup(<SellNote orders={[{ buy, sell }, null]} />)).toBe("");
  });
});

describe("a clickable row", () => {
  it("fills the list and leaves the straight hairline to the element around it", () => {
    const html = renderToStaticMarkup(<ListRow title="Kraken" onClick={() => {}} />);
    expect(html).toMatch(/^<div><button/);
    // Two widths on one element: the narrower one won, and the row ended 16 pixels early.
    expect(html).not.toMatch(/class="[^"]*\bw-full\b[^"]*w-\[calc/);
  });
});
