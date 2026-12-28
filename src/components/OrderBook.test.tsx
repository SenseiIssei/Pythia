import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { parseNumber, priceText } from "../ticket";
import type { Book } from "../trading/book";
import { Rows } from "./OrderBook";

const book = { bids: [[48_732.5, 1], [48_600, 2]], asks: [[48_733.25, 1], [48_900, 2]], bidEnd: null, askEnd: null, sound: true } as unknown as Book;
const html = (onPrice?: (usd: number) => void) => renderToStaticMarkup(<Rows b={book} step="fine" market={{ source: "binance", symbol: "BTCUSDT" }} exact live onPrice={onPrice} />);

it("offers a limit order at a price only where orders can be placed", () => {
  expect(html()).not.toContain("<button");
  const on = html(() => {});
  expect(on.match(/aria-label="Limit order at /g)).toHaveLength(4);
  expect(on).toContain("Nothing is sent");
});

it("puts the very price of the book into the order", () => {
  expect(priceText(48_732.55, 1)).toBe("48732.55");
  expect(priceText(0.00001234, 1)).toBe("0.00001234");
  expect(parseNumber(priceText(0.00000012, 1))).toBe(0.00000012);
  // Through the euro rate there is no exact one: six digits are enough.
  expect(priceText(48_732.55, 1.1)).toBe("44302.3");
});
