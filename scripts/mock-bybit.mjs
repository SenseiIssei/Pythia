// A stand-in for Bybit's demo account, to try the demo route without an
// account anywhere. It speaks the few spot calls Chartaurus uses, checks the
// request signature, keeps one wallet of virtual money in memory and fills at
// the real public price. Only a debug build with the `mock-venue` feature
// talks to it:
//
//   node scripts/mock-bybit.mjs
//   PYTHIA_MOCK_BYBIT=http://127.0.0.1:9377 PYTHIA_DEMO_EXCHANGE=bybit \
//   PYTHIA_DEMO_EXCHANGE_KEY=demo PYTHIA_DEMO_EXCHANGE_SECRET=demo \
//     cargo run -p pythia-server --features mock-venue
//
// LOSE_ANSWER=2 books the second order and then drops the connection, which
// is how a timeout at a real exchange looks. A stop (orderFilter tpslOrder)
// holds its coins, goes off at the real price and is cancelled only when asked
// for by its kind, like at the real one. POST /stand-in/price {"symbol":
// "BTCUSDT","price":1} pins a price, without a signature; 0 lets it go again.
// The wallet holds euros too, for the pairs that end in EUR.
// PARTIAL=1 fills a limit in two halves, the second PARTIAL_MS (3000) after the
// first. BUSY=2 answers
// the second order with Bybit's "too many visits" (10006) and books nothing.

import { createHmac, randomUUID } from "node:crypto";
import { createServer } from "node:http";

const PORT = Number(process.env.MOCK_PORT ?? 9377);
const LOSE = Number(process.env.LOSE_ANSWER ?? 0);
const PARTIAL = process.env.PARTIAL === "1";
const PARTIAL_MS = Number(process.env.PARTIAL_MS ?? 3000);
const BUSY = Number(process.env.BUSY ?? 0);
let tried = 0;
const FEE = 0.001;
const wallet = new Map([["USDT", 1000], ["EUR", 1000]]);
const orders = [];
let placed = 0;

const pinned = new Map();
async function price(symbol) {
  if (pinned.has(symbol)) return { bid: pinned.get(symbol), ask: pinned.get(symbol) };
  const r = await fetch(`https://api.bybit.com/v5/market/tickers?category=spot&symbol=${encodeURIComponent(symbol)}`);
  const t = (await r.json()).result?.list?.[0];
  if (!t) throw new Error(`no price for ${symbol}`);
  return { bid: Number(t.bid1Price), ask: Number(t.ask1Price) };
}

const add = (coin, n) => wallet.set(coin, (wallet.get(coin) ?? 0) + n);

/** "BTCEUR" is ["BTC", "EUR"]. */
const pair = (symbol) => /^(.+)(USDT|EUR)$/.exec(symbol).slice(1);

const isOpen = (o) => ["New", "Untriggered", "PartiallyFilled"].includes(o.orderStatus);
/** Coins that resting stops hold. */
const locked = (coin) => orders.filter((o) => o.orderStatus === "Untriggered" && pair(o.symbol)[0] === coin).reduce((n, o) => n + Number(o.qty), 0);

async function tryFill(o) {
  if (!isOpen(o)) return;
  const { bid, ask } = await price(o.symbol);
  if (o.orderStatus === "Untriggered") {
    if (bid > Number(o.triggerPrice)) return;
    o.orderStatus = "New";
  }
  const buy = o.side === "Buy";
  const at = buy ? ask : bid;
  if (o.orderType === "Limit" && (buy ? at > Number(o.price) : at < Number(o.price))) return;
  const [coin, cash] = pair(o.symbol);
  const done = Number(o.cumExecQty);
  if (done > 0 && Date.now() - o.firstFill < PARTIAL_MS) return;
  const left = Number(o.qty) - done;
  // Half now and half at the next look, on a 6-decimal step.
  const qty = PARTIAL && o.orderType === "Limit" && done === 0 ? Math.floor((left / 2) * 1e6) / 1e6 : left;
  const [pay, need] = buy ? [cash, qty * at] : [coin, qty];
  if ((wallet.get(pay) ?? 0) - locked(pay) < need * (1 - 1e-9)) {
    o.orderStatus = done > 0 ? "PartiallyFilledCanceled" : "Rejected";
    return;
  }
  add(pay, -need);
  add(buy ? coin : cash, (buy ? qty : qty * at) * (1 - FEE));
  const feeCoin = buy ? coin : cash;
  const fee = Number(o.cumFeeDetail?.[feeCoin] ?? 0) + (buy ? qty : qty * at) * FEE;
  Object.assign(o, {
    orderStatus: qty < left ? "PartiallyFilled" : "Filled",
    firstFill: o.firstFill ?? Date.now(),
    cumExecQty: String(done + qty),
    cumExecValue: String(Number(o.cumExecValue) + qty * at),
    cumFeeDetail: { [feeCoin]: String(fee) },
  });
}

const routes = {
  "GET /v5/account/wallet-balance": () => ({ list: [{ coin: [...wallet].map(([coin, n]) => ({ coin, walletBalance: String(n), usdValue: coin === "USDT" ? String(n) : "" })) }] }),
  "GET /v5/account/fee-rate": (_, q) => ({ list: [{ symbol: q.get("symbol"), takerFeeRate: String(FEE), makerFeeRate: String(FEE) }] }),
  "GET /v5/user/query-api": () => ({ readOnly: 0, permissions: { Spot: ["SpotTrade"], Wallet: [] }, ips: ["127.0.0.1"] }),
  "POST /v5/order/create": async (b) => {
    const o = { ...b, orderId: randomUUID(), orderStatus: "New", cumExecQty: "0", cumExecValue: "0" };
    if (b.orderFilter === "tpslOrder") {
      const [coin] = pair(b.symbol);
      if (Number(b.triggerPrice) >= (await price(b.symbol)).bid) throw new Error("the trigger is not below the price");
      if ((wallet.get(coin) ?? 0) - locked(coin) < Number(b.qty)) throw new Error("Insufficient balance.");
      Object.assign(o, { orderStatus: "Untriggered", stopOrderType: "tpslOrder" });
    }
    orders.push(o);
    if (orders.length > 200) orders.shift();
    await tryFill(o);
    return { orderId: o.orderId, orderLinkId: o.orderLinkId };
  },
  "POST /v5/order/cancel": (b) => {
    const o = orders.find((x) => x.orderId === b.orderId);
    // Without its kind Bybit does not find a stop.
    if (!o || !isOpen(o) || (o.stopOrderType ?? "Order") !== (b.orderFilter ?? "Order")) throw Object.assign(new Error("Order does not exist."), { code: 170213 });
    o.orderStatus = o.orderStatus === "Untriggered" ? "Deactivated" : "Cancelled";
    return { orderId: b.orderId };
  },
};
const find = async (q, open) => {
  const o = orders.find((x) => (q.get("orderId") ? x.orderId === q.get("orderId") : x.orderLinkId === q.get("orderLinkId")));
  if (o) await tryFill(o);
  if (!o || isOpen(o) !== open) return { list: [] };
  // The history leaves these out unless it is asked for them.
  const ended = ["Cancelled", "Rejected", "Deactivated"].includes(o.orderStatus);
  return { list: open || (q.get("orderStatus") ?? "").includes(o.orderStatus) === ended ? [o] : [] };
};
routes["GET /v5/market/tickers"] = async (_, q) => {
  try {
    const { bid, ask } = await price(q.get("symbol"));
    return { category: "spot", list: [{ symbol: q.get("symbol"), bid1Price: String(bid), ask1Price: String(ask) }] };
  } catch (e) {
    throw String(e.message).startsWith("no price") ? Object.assign(new Error("Not supported symbols"), { code: 10001 }) : e;
  }
};
routes["GET /v5/market/instruments-info"] = () => ({ category: "spot", list: [{ lotSizeFilter: { basePrecision: "0.000001" }, priceFilter: { tickSize: "0.01" } }] });
routes["GET /v5/order/realtime"] = (_, q) => find(q, true);
routes["GET /v5/order/history"] = (_, q) => find(q, false);

createServer(async (req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  let raw = "";
  for await (const part of req) raw += part;
  const h = req.headers;
  const payload = req.method === "GET" ? url.search.slice(1) : raw;
  const sign = createHmac("sha256", "demo").update(`${h["x-bapi-timestamp"]}demo${h["x-bapi-recv-window"]}${payload}`).digest("hex");
  const say = (retCode, retMsg, result = {}) => res.setHeader("content-type", "application/json").end(JSON.stringify({ retCode, retMsg, result }));
  const name = `${req.method} ${url.pathname}`;
  if (name === "POST /stand-in/price") {
    const { symbol, price: at } = JSON.parse(raw);
    if (at > 0) pinned.set(symbol, at);
    else pinned.delete(symbol);
    return say(0, "OK");
  }
  if (!url.pathname.startsWith("/v5/market/") && sign !== h["x-bapi-sign"]) return say(10004, "error sign! (the stand-in wants the key demo and the secret demo)");
  if (!routes[name]) return say(10001, `the stand-in does not know ${name}`);
  if (name.endsWith("/create") && ++tried === BUSY) {
    console.log(name, "busy: 10006");
    return say(10006, "Too many visits. Exceeded the API Rate Limit.");
  }
  try {
    const result = await routes[name](raw ? JSON.parse(raw) : null, url.searchParams);
    console.log(name, payload.slice(0, 160));
    if (name.endsWith("/create") && ++placed === LOSE) return req.socket.destroy();
    say(0, "OK", result);
  } catch (e) {
    say(e.code ?? 10016, String(e.message ?? e));
  }
}).listen(PORT, "127.0.0.1", () => console.log(`stand-in for Bybit demo on http://127.0.0.1:${PORT}`));
