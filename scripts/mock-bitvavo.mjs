// A stand-in for Bitvavo, which has no demo account. It speaks the few spot
// calls Chartaurus uses, checks the request signature, keeps one wallet of virtual
// money in memory and fills at the real public price. Only a debug build with
// the `mock-venue` feature talks to it. Such a build sends nothing to the real
// exchange while PYTHIA_MOCK_BITVAVO is set; a build without it ignores the
// variable, so only ever use the made-up key below.
//
//   node scripts/mock-bitvavo.mjs
//   PYTHIA_MOCK_BITVAVO=http://127.0.0.1:9378 PYTHIA_EXCHANGE=bitvavo \
//   PYTHIA_EXCHANGE_KEY=demo PYTHIA_EXCHANGE_SECRET=demo \
//     cargo run -p pythia-server --features mock-venue
//
// LOSE_ANSWER=2 books the second order and then drops the connection, which is
// how a timeout at a real exchange looks. A fill gets its fee SETTLE_MS later
// (1500), as at the real one. POST /stand-in/price {"market":"BTC-EUR",
// "price":1} pins a price, without a signature; 0 lets it go again.
// PARTIAL=1 fills a limit in two halves, the second PARTIAL_MS (3000) after the
// first. BUSY=2 answers
// the second order with HTTP 429 and error 105 and books nothing.

import { createHmac, randomUUID } from "node:crypto";
import { createServer } from "node:http";

const PORT = Number(process.env.MOCK_PORT ?? 9378);
const LOSE = Number(process.env.LOSE_ANSWER ?? 0);
const SETTLE_MS = Number(process.env.SETTLE_MS ?? 1500);
const PARTIAL = process.env.PARTIAL === "1";
const PARTIAL_MS = Number(process.env.PARTIAL_MS ?? 3000);
const BUSY = Number(process.env.BUSY ?? 0);
let tried = 0;
const FEE = 0.0025;
const REAL = "https://api.bitvavo.com/v2";
const wallet = new Map([["EUR", 1000], ["USDC", 1000]]);
const orders = [];
let placed = 0;

const fail = (status, errorCode, error) => Object.assign(new Error(error), { status, errorCode });
const add = (coin, n) => wallet.set(coin, (wallet.get(coin) ?? 0) + n);
const isOpen = (o) => ["new", "awaitingTrigger", "partiallyFilled"].includes(o.status);
const filledOf = (o) => o.fills.reduce((n, f) => n + Number(f.amount), 0);

/** A public answer of the real exchange, errors included. */
async function real(path) {
  const r = await fetch(REAL + path);
  const v = await r.json();
  if (!r.ok) throw fail(r.status, v.errorCode, v.error);
  return v;
}

const pinned = new Map();
async function book(market) {
  if (!pinned.has(market)) return real(`/ticker/book?market=${encodeURIComponent(market)}`);
  const p = String(pinned.get(market));
  return { market, bid: p, bidSize: "1", ask: p, askSize: "1" };
}

const rules = new Map();
async function rule(market) {
  if (!rules.has(market)) rules.set(market, await real(`/markets?market=${encodeURIComponent(market)}`));
  return rules.get(market);
}

/** What open sales hold of a coin, and open purchases of the money. */
const held = (coin) =>
  orders
    .filter(isOpen)
    .map((o) => {
      const [base, quote] = o.market.split("-");
      const left = Number(o.amount) - filledOf(o);
      if (o.side === "sell") return base === coin ? left : 0;
      return quote === coin ? left * Number(o.price ?? 0) * (1 + FEE) : 0;
    })
    .reduce((a, b) => a + b, 0);

async function tryFill(o) {
  if (!isOpen(o)) return;
  const { bid, ask } = await book(o.market);
  if (o.status === "awaitingTrigger") {
    if (Number(bid) > Number(o.triggerAmount)) return;
    o.status = "new";
  }
  const buy = o.side === "buy";
  const at = Number(buy ? ask : bid);
  if (o.orderType === "limit" && (buy ? at > Number(o.price) : at < Number(o.price))) return;
  const [base, quote] = o.market.split("-");
  if (o.fills.length > 0 && Date.now() - o.fills[0].timestamp < PARTIAL_MS) return;
  const left = Number(o.amount) - filledOf(o);
  const m = await rule(o.market);
  const step = 10 ** m.quantityDecimals;
  const qty = PARTIAL && o.orderType === "limit" && o.fills.length === 0 ? Math.floor((left / 2) * step) / step : left;
  const value = qty * at;
  add(quote, buy ? -value * (1 + FEE) : value * (1 - FEE));
  add(base, buy ? qty : -qty);
  o.status = qty < left ? "partiallyFilled" : "filled";
  o.fills.push({ id: randomUUID(), timestamp: Date.now(), amount: String(qty), price: String(at), taker: true, settled: false });
}

/** The order as the exchange tells it: no fee before the fill is settled. */
function tell(o) {
  const quote = o.market.split("-")[1];
  for (const f of o.fills) {
    if (!f.settled && Date.now() - f.timestamp >= SETTLE_MS) Object.assign(f, { settled: true, fee: String(Number(f.amount) * Number(f.price) * FEE), feeCurrency: quote });
  }
  const sum = (by) => String(o.fills.reduce((n, f) => n + by(f), 0));
  return {
    ...o,
    filledAmount: sum((f) => Number(f.amount)),
    filledAmountQuote: sum((f) => Number(f.amount) * Number(f.price)),
    feePaid: sum((f) => Number(f.fee ?? 0)),
    feeCurrency: quote,
  };
}

const onStep = (v, step) => Math.abs(Number(v) / step - Math.round(Number(v) / step)) < 1e-6;

const routes = {
  "GET /v2/balance": () =>
    [...wallet].filter(([, n]) => n > 1e-9).map(([symbol, n]) => ({ symbol, available: String(Math.max(0, n - held(symbol))), inOrder: String(held(symbol)) })),
  "GET /v2/account": () => ({ fees: { taker: String(FEE), maker: "0.0015", volume: "0.00" }, capabilities: ["buy", "sell"] }),
  "GET /v2/account/fees": () => ({ tier: 0, volume: "0.00", taker: String(FEE), maker: "0.0015" }),
  "GET /v2/markets": (_, q) => real(`/markets?market=${encodeURIComponent(q.get("market"))}`),
  "GET /v2/ticker/book": (_, q) => book(q.get("market")),
  "POST /v2/order": async (b) => {
    const m = await rule(b.market);
    if (!Number.isInteger(b.operatorId)) throw fail(400, 203, "operatorId parameter is required.");
    if (b.clientOrderId && !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(b.clientOrderId)) throw fail(400, 205, "clientOrderId parameter is invalid.");
    if (orders.some((o) => isOpen(o) && b.clientOrderId && o.clientOrderId === b.clientOrderId)) throw fail(400, 220, "clientOrderId already used.");
    if (typeof b.amount !== "string" || !onStep(b.amount, 10 ** -m.quantityDecimals)) throw fail(400, 429, "amount has too many decimals.");
    for (const p of [b.price, b.triggerAmount]) if (p != null && !onStep(p, Number(m.tickSize))) throw fail(400, 422, "price is not on the tick size.");
    const { bid, ask } = await book(b.market);
    if (Number(b.amount) < Number(m.minOrderInBaseAsset) || Number(b.amount) * Number(b.price ?? bid) < Number(m.minOrderInQuoteAsset)) throw fail(400, 217, "minimum order size in quote currency is 5 EUR or 0.001 BTC.");
    if (b.orderType === "stopLoss" && Number(b.triggerAmount) >= Number(bid)) throw fail(400, 205, "triggerAmount parameter is invalid.");
    const [base, quote] = b.market.split("-");
    const [pay, need] = b.side === "buy" ? [quote, Number(b.amount) * Number(b.price ?? ask) * (1 + FEE)] : [base, Number(b.amount)];
    if ((wallet.get(pay) ?? 0) - held(pay) < need * (1 - 1e-9)) throw fail(400, 216, "You do not have sufficient balance to complete this operation.");
    const o = { ...b, orderId: randomUUID(), created: Date.now(), status: b.orderType === "stopLoss" ? "awaitingTrigger" : "new", fills: [] };
    orders.push(o);
    if (orders.length > 200) orders.shift();
    await tryFill(o);
    return tell(o);
  },
  "GET /v2/order": async (_, q) => {
    const o = find(q);
    if (!o) throw fail(404, 240, "No order found. Please be aware that simultaneously updating the same order may return this error.");
    await tryFill(o);
    return tell(o);
  },
  "DELETE /v2/order": (_, q) => {
    const o = find(q);
    if (!o || !isOpen(o)) throw fail(404, 240, "No active order found. Please be aware that simultaneously updating the same order may return this error.");
    if (!q.get("operatorId")) throw fail(400, 203, "operatorId parameter is required.");
    o.status = "canceled";
    return { orderId: o.orderId, clientOrderId: o.clientOrderId, operatorId: o.operatorId };
  },
};
const find = (q) => orders.findLast((o) => o.market === q.get("market") && (q.get("orderId") ? o.orderId === q.get("orderId") : o.clientOrderId === q.get("clientOrderId")));

createServer(async (req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  let raw = "";
  for await (const part of req) raw += part;
  const say = (status, body) => {
    res.statusCode = status;
    res.setHeader("content-type", "application/json").end(JSON.stringify(body));
  };
  const name = `${req.method} ${url.pathname}`;
  if (name === "POST /stand-in/price") {
    const { market, price } = JSON.parse(raw);
    if (price > 0) pinned.set(market, price);
    else pinned.delete(market);
    return say(200, {});
  }
  const h = req.headers;
  const open = ["/v2/markets", "/v2/ticker/book"].includes(url.pathname);
  const sign = createHmac("sha256", "demo").update(`${h["bitvavo-access-timestamp"]}${req.method}${req.url}${raw}`).digest("hex");
  if (!open && (h["bitvavo-access-key"] !== "demo" || sign !== h["bitvavo-access-signature"])) return say(403, { errorCode: 309, error: "The signature is invalid. (the stand-in wants the key demo and the secret demo)" });
  if (!routes[name]) return say(404, { errorCode: 110, error: `the stand-in does not know ${name}` });
  if (name === "POST /v2/order" && ++tried === BUSY) {
    console.log(name, "busy: 105");
    return say(429, { errorCode: 105, error: "Your account has been temporarily banned due to too many requests." });
  }
  try {
    const result = await routes[name](raw ? JSON.parse(raw) : null, url.searchParams);
    if (!open) console.log(name, (raw || url.search).slice(0, 330));
    if (name === "POST /v2/order" && ++placed === LOSE) return req.socket.destroy();
    say(200, result);
  } catch (e) {
    console.log(name, "refused:", e.errorCode ?? "", e.message);
    say(e.status ?? 503, { errorCode: e.errorCode ?? 109, error: String(e.message ?? e) });
  }
}).listen(PORT, "127.0.0.1", () => console.log(`stand-in for Bitvavo on http://127.0.0.1:${PORT}`));
