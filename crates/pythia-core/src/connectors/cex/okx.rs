//! OKX v5 spot (`https://www.okx.com`).
//!
//! Signature is `base64(HMAC-SHA256(secret, timestamp + METHOD + requestPath + body))`
//! with an ISO-8601 millisecond timestamp — not epoch millis, which is the
//! mistake OKX's `50113 Invalid Sign` usually means. `requestPath` includes the
//! query string.
//!
//! OKX also needs the API **passphrase** you chose when creating the key, in
//! addition to key and secret.
//!
//! Like Bybit, a spot market **buy** sizes in the quote currency by default;
//! `tgtCcy=base_ccy` pins it to the coin.
//!
//! Demo trading uses the same host with `x-simulated-trading: 1` and a demo
//! key and passphrase (see [`simulated_header`]).

use super::super::{
    num_or0, sign, Balance, BrokerOrder, BrokerOrderStatus, ConnectorError, KeyRights, OrderRequest, OrderType,
};
use super::{is_fiat, normalize_asset, CexConnector, FeeSplit};
use serde_json::Value;

const BASE: &str = super::OKX_HOST;

/// OKX's demo world is the production host plus this header, with a key
/// created under Demo Trading
/// (<https://www.okx.com/docs-v5/en/#overview-demo-trading-services>).
/// `1` is demo, `0` production. Sent explicitly in both worlds, so a demo key
/// on a live connector (or the reverse) is refused by OKX with 50101 rather
/// than guessed at.
fn simulated_header(c: &CexConnector) -> (&'static str, &'static str) {
    ("x-simulated-trading", if c.env.is_demo() { "1" } else { "0" })
}

/// OKX wants `2020-12-08T09:08:57.715Z`, to the millisecond.
fn iso_timestamp() -> String {
    chrono::Utc::now().format("%Y-%m-%dT%H:%M:%S%.3fZ").to_string()
}

async fn request(
    c: &CexConnector,
    method: reqwest::Method,
    request_path: &str,
    body: &str,
) -> Result<Value, ConnectorError> {
    let ts = iso_timestamp();
    let signature = sign::hmac_sha256_b64(
        c.secret.trim(),
        &format!("{ts}{}{request_path}{body}", method.as_str()),
    );

    let (sim_k, sim_v) = simulated_header(c);
    let mut rb = c
        .http
        .request(method, format!("{}{request_path}", c.base(BASE)))
        .header(sim_k, sim_v)
        .header("OK-ACCESS-KEY", c.key.trim())
        .header("OK-ACCESS-SIGN", signature)
        .header("OK-ACCESS-TIMESTAMP", ts)
        .header("OK-ACCESS-PASSPHRASE", c.passphrase.trim())
        .header("content-type", "application/json");
    if !body.is_empty() {
        rb = rb.body(body.to_string());
    }

    let v = c.send(rb, request_path).await?;
    check_error(&v, request_path)?;
    Ok(v.get("data").cloned().unwrap_or(Value::Null))
}

/// OKX answers 200 with a string `code`; "0" is success. Per-order failures also
/// appear inside `data[0].sCode`, which is what an insufficient balance looks
/// like — a top-level code of "1" with the real reason one level down.
fn check_error(v: &Value, what: &str) -> Result<(), ConnectorError> {
    let code = v.get("code").and_then(Value::as_str).unwrap_or("0");
    if code == "0" {
        return Ok(());
    }
    let inner = v
        .get("data")
        .and_then(Value::as_array)
        .and_then(|a| a.first())
        .and_then(|d| d.get("sMsg"))
        .and_then(Value::as_str);
    let msg = inner
        .or_else(|| v.get("msg").and_then(Value::as_str))
        .unwrap_or("unknown error");
    Err(match code {
        _ if super::not_sent(super::Exchange::Okx, v) => ConnectorError::NotSent(format!("OKX {what}: {msg} ({code})")),
        // 50111/50113 bad key or signature, 50114 bad passphrase, 50101 a
        // demo key on the live world or a live key on the demo one.
        "50101" | "50111" | "50113" | "50114" | "50100" => ConnectorError::Auth(format!("OKX: {msg}")),
        _ if super::unsure(super::Exchange::Okx, v) => ConnectorError::Network(format!("OKX {what}: {msg} ({code})")),
        _ => ConnectorError::Rejected(format!("OKX {what}: {msg} ({code})")),
    })
}

fn map_status(s: &str) -> BrokerOrderStatus {
    match s {
        "filled" => BrokerOrderStatus::Filled,
        "partially_filled" => BrokerOrderStatus::PartiallyFilled,
        "canceled" | "mmp_canceled" => BrokerOrderStatus::Canceled,
        _ => BrokerOrderStatus::Working, // live
    }
}

/// Parse one order of `GET /api/v5/trade/order`
/// (<https://www.okx.com/docs-v5/en/#order-book-trading-trade-get-order-details>).
///
/// The fee comes as `fee` plus `feeCcy`. OKX: `feeCcy` is the "currency in
/// which fees are charged" (the quote currency only for maker sells), and
/// its own example is a spot buy of BTC-USDT with `"fee": "-0.00000192834",
/// "feeCcy": "BTC"`: a buy pays in the coin bought. `fee` is negative for a
/// fee paid and positive for a net rebate, and is already net of the rebate,
/// so `rebate` is not added again.
fn parse_order(v: &Value, base: &str, quote: &str) -> Result<BrokerOrder, ConnectorError> {
    let id = v
        .get("ordId")
        .and_then(Value::as_str)
        .ok_or_else(|| ConnectorError::Network("OKX order response has no ordId".into()))?
        .to_string();
    let raw = v.get("state").and_then(Value::as_str).unwrap_or("live").to_string();
    let filled = num_or0(v.get("accFillSz"));
    let mut order = BrokerOrder {
        id,
        client_order_id: v.get("clOrdId").and_then(Value::as_str).filter(|s| !s.is_empty()).map(str::to_string),
        status: map_status(&raw),
        filled_qty: filled,
        // avgPx is blank until something fills.
        avg_price: Some(num_or0(v.get("avgPx"))).filter(|p| *p > 0.0),
        fee: 0.0,
        fee_base: 0.0,
        fee_unpriced: Vec::new(),
        raw_status: raw,
    };
    // Paid is negative at OKX; Chartaurus counts a fee paid as positive. A net
    // rebate is not booked as income: the engine never lets a fee go below zero.
    let paid = (-num_or0(v.get("fee"))).max(0.0);
    // No feeCcy (an older answer): the quote currency, as Chartaurus always assumed.
    let ccy = v.get("feeCcy").and_then(Value::as_str).filter(|s| !s.is_empty()).unwrap_or(quote);
    FeeSplit::fold([(ccy, paid)], base, quote).apply(&mut order);
    Ok(order)
}

/// Marks the id of an algo order. OKX keeps stops apart from orders, with
/// paths of their own to ask for and to cancel one.
const STOP_ID: &str = "algo:";

/// A stop: a one-way conditional order that sells at the market once the last
/// price is at `slTriggerPx`
/// (<https://www.okx.com/docs-v5/en/#order-book-trading-algo-trading-post-place-algo-order>).
/// OKX does not hold the coins for it.
fn stop_body(inst: &str, req: &OrderRequest, stop: f64) -> Value {
    let mut order = serde_json::json!({
        "instId": inst,
        "tdMode": "cash",
        "side": req.side.as_str(),
        "ordType": "conditional",
        "sz": sign::trim_decimals(req.qty, 8),
        "slTriggerPx": super::price_text(stop),
        "slOrdPx": "-1",                        // at the market
    });
    if let Some(clean) = req.client_order_id.as_deref().map(cl_ord_id).filter(|s| !s.is_empty()) {
        order["algoClOrdId"] = serde_json::json!(clean);
    }
    // Both at once is `oco`; with `conditional` OKX would drop the target.
    if let Some(target) = req.target_price {
        order["ordType"] = serde_json::json!("oco");
        order["tpTriggerPx"] = serde_json::json!(super::price_text(target));
        order["tpOrdPx"] = serde_json::json!("-1");
    }
    order
}

async fn submit_stop(c: &CexConnector, req: OrderRequest, stop: f64) -> Result<BrokerOrder, ConnectorError> {
    let body = stop_body(&c.exchange.symbol(&req.symbol), &req, stop).to_string();
    let data = request(c, reqwest::Method::POST, "/api/v5/trade/order-algo", &body).await?;
    let id = data
        .get(0)
        .and_then(|d| d.get("algoId"))
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| ConnectorError::Network("OKX accepted the stop but returned no algoId".into()))?;
    Ok(BrokerOrder::acknowledged(format!("{STOP_ID}{id}"), req.client_order_id))
}

/// The orders a stop became, from its own answer.
fn stop_children(v: &Value) -> Vec<String> {
    let mut ids: Vec<String> =
        v.get("ordIdList").and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str).map(str::to_string).collect();
    if ids.is_empty() {
        ids.extend(v.get("ordId").and_then(Value::as_str).map(str::to_string));
    }
    ids.retain(|s| !s.is_empty() && s != "0");
    ids
}

/// One view of a stop and the orders it became. `state` is the stop's own:
/// `effective` only says that it went off, what it sold is with its orders.
fn stop_view(v: &Value, children: &[BrokerOrder]) -> Result<BrokerOrder, ConnectorError> {
    let id = v
        .get("algoId")
        .and_then(Value::as_str)
        .ok_or_else(|| ConnectorError::Network("OKX stop response has no algoId".into()))?;
    let state = v.get("state").and_then(Value::as_str).unwrap_or("live");
    let mut o = BrokerOrder::acknowledged(
        format!("{STOP_ID}{id}"),
        v.get("algoClOrdId").and_then(Value::as_str).filter(|s| !s.is_empty()).map(str::to_string),
    );
    o.filled_qty = children.iter().map(|c| c.filled_qty).sum();
    let value: f64 = children.iter().map(|c| c.filled_qty * c.avg_price.unwrap_or(0.0)).sum();
    o.avg_price = (o.filled_qty > 0.0 && value > 0.0).then(|| value / o.filled_qty);
    o.fee = children.iter().map(|c| c.fee).sum();
    o.fee_base = children.iter().map(|c| c.fee_base).sum();
    o.fee_unpriced = children.iter().flat_map(|c| c.fee_unpriced.clone()).collect();
    let done = children.iter().all(|c| c.status.is_terminal());
    o.status = match state {
        "canceled" if done => BrokerOrderStatus::Canceled,
        "order_failed" | "partially_failed" if done && o.filled_qty > 0.0 => BrokerOrderStatus::Canceled,
        "order_failed" | "partially_failed" if done => BrokerOrderStatus::Rejected,
        "effective" if done && !children.is_empty() => {
            if children.iter().all(|c| c.status == BrokerOrderStatus::Filled) {
                BrokerOrderStatus::Filled
            } else {
                BrokerOrderStatus::Canceled
            }
        }
        _ if o.filled_qty > 0.0 => BrokerOrderStatus::PartiallyFilled,
        // `live`, or gone off and its order not listed yet.
        _ => BrokerOrderStatus::Working,
    };
    let code = v.get("failCode").and_then(Value::as_str).filter(|c| !c.is_empty() && *c != "0");
    o.raw_status = code.map_or_else(|| state.to_string(), |c| format!("{state}, code {c}"));
    Ok(o)
}

/// Read a stop by `algoId` or `algoClOrdId`
/// (<https://www.okx.com/docs-v5/en/#order-book-trading-algo-trading-get-algo-order-details>).
async fn stop_status(c: &CexConnector, key: &str, symbol: &str, base: &str, quote: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
    let data = match request(c, reqwest::Method::GET, &format!("/api/v5/trade/order-algo?{key}"), "").await {
        Ok(d) => d,
        Err(e) if is_no_such_order(&e) => return Ok(None),
        Err(e) => return Err(e),
    };
    let Some(v) = data.get(0) else { return Ok(None) };
    let mut children = Vec::new();
    for id in stop_children(v) {
        children.push(status(c, &id, symbol, base, quote).await?);
    }
    stop_view(v, &children).map(Some)
}

/// <https://www.okx.com/docs-v5/en/#order-book-trading-market-data-get-ticker>
pub(super) fn quote_url(c: &CexConnector, symbol: &str) -> String {
    format!("{}/api/v5/market/ticker?instId={symbol}", c.base(BASE))
}

pub(super) fn instrument_url(c: &CexConnector, symbol: &str) -> String {
    format!("{}/api/v5/public/instruments?instType=SPOT&instId={symbol}", c.base(BASE))
}

pub(super) async fn submit(c: &CexConnector, req: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
    if let Some(stop) = req.stop_price {
        return submit_stop(c, req, stop).await;
    }
    let order = order_body(c.exchange.symbol(&req.symbol), &req);
    let body = serde_json::to_string(&serde_json::json!([order]))
        .map_err(|e| ConnectorError::Network(e.to_string()))?;
    let data = request(c, reqwest::Method::POST, "/api/v5/trade/order", &body).await?;
    let first = data
        .as_array()
        .and_then(|a| a.first())
        .ok_or_else(|| ConnectorError::Network("OKX returned no order data".into()))?;
    let id = first
        .get("ordId")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| ConnectorError::Network("OKX accepted the order but returned no ordId".into()))?;

    Ok(BrokerOrder::acknowledged(id, req.client_order_id))
}

/// The body of a new order that is no stop.
fn order_body(inst_id: String, req: &OrderRequest) -> Value {
    let mut order = serde_json::json!({
        "instId": inst_id,
        "tdMode": "cash",                       // spot, no margin
        "side": req.side.as_str(),
        "ordType": if req.order_type == OrderType::Limit { "limit" } else { "market" },
        "sz": sign::trim_decimals(req.qty, 8),
        // Without this a market BUY sizes in USDT, not in the coin.
        "tgtCcy": "base_ccy",
    });
    if let (OrderType::Limit, Some(p)) = (req.order_type, req.limit_price) {
        order["px"] = serde_json::json!(super::price_text(p));
    }
    if let Some(clean) = req.client_order_id.as_deref().map(cl_ord_id).filter(|s| !s.is_empty()) {
        order["clOrdId"] = serde_json::json!(clean);
    }
    order
}

pub(super) async fn status(
    c: &CexConnector,
    order_id: &str,
    symbol: &str,
    base: &str,
    quote: &str,
) -> Result<BrokerOrder, ConnectorError> {
    if let Some(id) = order_id.strip_prefix(STOP_ID) {
        return Box::pin(stop_status(c, &format!("algoId={id}"), symbol, base, quote))
            .await?
            .ok_or_else(|| ConnectorError::Rejected(format!("OKX has no stop {id}")));
    }
    let path = format!("/api/v5/trade/order?instId={symbol}&ordId={order_id}");
    let data = request(c, reqwest::Method::GET, &path, "").await?;
    let o = data
        .as_array()
        .and_then(|a| a.first())
        .ok_or_else(|| ConnectorError::Rejected(format!("OKX has no order {order_id}")))?;
    parse_order(o, base, quote)
}

/// The `clOrdId` an engine client id is sent as: OKX takes 1 to 32
/// alphanumeric characters, so the dashes go.
fn cl_ord_id(cid: &str) -> String {
    cid.chars().filter(char::is_ascii_alphanumeric).take(32).collect()
}

/// Look an order up by the client id it was sent under. Get order details
/// takes `clOrdId` instead of `ordId`, and answers 51603 "Order does not
/// exist" for one it never received
/// (<https://www.okx.com/docs-v5/en/#order-book-trading-trade-get-order-details>).
pub(super) async fn by_client_id(
    c: &CexConnector,
    cid: &str,
    symbol: &str,
    base: &str,
    quote: &str,
) -> Result<Option<BrokerOrder>, ConnectorError> {
    let id = cl_ord_id(cid);
    if id.is_empty() {
        return Ok(None); // nothing was sent under it
    }
    // The engine ends the id of a stop with an `s`; those have their own list.
    if id.ends_with('s') || super::is_pair_cid(&id) {
        return stop_status(c, &format!("algoClOrdId={id}"), symbol, base, quote).await;
    }
    let path = format!("/api/v5/trade/order?instId={symbol}&clOrdId={id}");
    match request(c, reqwest::Method::GET, &path, "").await {
        Ok(data) => match data.as_array().and_then(|a| a.first()) {
            Some(o) => parse_order(o, base, quote).map(Some),
            None => Ok(None),
        },
        Err(e) if is_no_such_order(&e) => Ok(None),
        Err(e) => Err(e),
    }
}

/// The account's fees on one spot pair (`GET /api/v5/account/trade-fee`,
/// read-only). `inst` is URL-encoded already.
pub(super) async fn trade_fee(c: &CexConnector, inst: &str) -> Result<Value, ConnectorError> {
    request(c, reqwest::Method::GET, &format!("/api/v5/account/trade-fee?instType=SPOT&instId={inst}"), "").await
}

/// `perm` and `ip` of `GET /api/v5/account/config`
/// (<https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-account-configuration>).
pub(super) async fn key_rights(c: &CexConnector) -> Result<KeyRights, ConnectorError> {
    let data = request(c, reqwest::Method::GET, "/api/v5/account/config", "").await?;
    Ok(data.as_array().and_then(|a| a.first()).map(super::rights::okx).unwrap_or_default())
}

fn is_no_such_order(e: &ConnectorError) -> bool {
    matches!(e, ConnectorError::Rejected(m) if m.contains("(51603)"))
}

pub(super) async fn cancel(c: &CexConnector, order_id: &str, symbol: &str) -> Result<(), ConnectorError> {
    let (path, body) = match order_id.strip_prefix(STOP_ID) {
        Some(id) => ("/api/v5/trade/cancel-algos", serde_json::json!([{ "instId": symbol, "algoId": id }])),
        None => ("/api/v5/trade/cancel-order", serde_json::json!({ "instId": symbol, "ordId": order_id })),
    };
    match request(c, reqwest::Method::POST, path, &body.to_string()).await {
        Ok(_) => Ok(()),
        // 51400/51401 — order already cancelled or does not exist.
        Err(ConnectorError::Rejected(m)) if m.contains("51400") || m.contains("51401") || m.contains("51603") => Ok(()),
        Err(e) => Err(e),
    }
}

/// What of a currency is free to trade. An `availBal` of 0 is 0: the money is
/// held by orders. Only a blank one falls back to the cash less what is
/// frozen (<https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-balance>).
fn free_of(d: &Value, total: f64) -> f64 {
    let num = |k: &str| super::super::num(d.get(k));
    num("availBal")
        .unwrap_or_else(|| num("cashBal").unwrap_or(total) - num("frozenBal").unwrap_or(0.0))
        .clamp(0.0, total)
}

pub(super) async fn balances(c: &CexConnector) -> Result<Vec<Balance>, ConnectorError> {
    let data = request(c, reqwest::Method::GET, "/api/v5/account/balance", "").await?;
    let Some(details) = data
        .as_array()
        .and_then(|a| a.first())
        .and_then(|d| d.get("details"))
        .and_then(Value::as_array)
    else {
        return Ok(vec![]);
    };

    let mut out = Vec::new();
    for d in details {
        let total = num_or0(d.get("eq")).max(num_or0(d.get("cashBal")));
        if total <= 0.0 {
            continue;
        }
        let Some(asset) = d.get("ccy").and_then(Value::as_str).map(normalize_asset) else { continue };
        let free = free_of(d, total);
        let usd = match num_or0(d.get("eqUsd")) {
            u if u > 0.0 => Some(u),
            _ => is_fiat(&asset).then_some(total),
        };
        out.push(Balance { asset, free, total, usd_value: usd });
    }
    out.sort_by(|a, b| a.asset.cmp(&b.asset));
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_limit_on_a_fine_tick_is_not_rounded_up() {
        let mut r = OrderRequest::market("PEPE/USD", super::super::super::Side::Buy, 1_000_000.0);
        r.order_type = OrderType::Limit;
        r.limit_price = Some(0.000_012_345_67);
        assert_eq!(order_body("PEPE-USDT".into(), &r)["px"], "0.00001234567");
    }

    #[test]
    fn nothing_free_is_nothing_free() {
        let d = |v: serde_json::Value| free_of(&v, 10.0);
        assert_eq!(d(serde_json::json!({"availBal": "0", "cashBal": "10", "frozenBal": "10"})), 0.0, "all held by orders");
        assert_eq!(d(serde_json::json!({"availBal": "4", "cashBal": "10"})), 4.0);
        assert_eq!(d(serde_json::json!({"availBal": "", "cashBal": "10", "frozenBal": "3"})), 7.0, "blank: cash less frozen");
        assert_eq!(d(serde_json::json!({"cashBal": "10"})), 10.0);
    }

    #[test]
    fn the_real_reason_is_pulled_out_of_the_nested_scode() {
        // OKX's top-level msg is empty here; the useful text is in data[0].sMsg.
        let v: Value = serde_json::json!({
            "code": "1", "msg": "",
            "data": [{"sCode": "51008", "sMsg": "Order placement failed due to insufficient balance"}]
        });
        let e = check_error(&v, "/trade/order").unwrap_err();
        assert!(e.to_string().contains("insufficient balance"), "{e}");
    }

    #[test]
    fn a_stop_sells_at_the_market_and_has_no_buy_side_fields() {
        let mut r = OrderRequest::market("BTC/USD", super::super::super::Side::Sell, 0.01);
        r.client_order_id = Some("pythia-ab12-7".into());
        let b = stop_body("BTC-USDT", &r, 49_000.5);
        assert_eq!((&b["ordType"], &b["slTriggerPx"], &b["slOrdPx"]), (&"conditional".into(), &"49000.5".into(), &"-1".into()));
        assert_eq!((&b["side"], &b["sz"], &b["algoClOrdId"]), (&"sell".into(), &"0.01".into(), &"pythiaab127".into()));
    }

    #[test]
    fn a_stop_that_went_off_is_what_its_orders_sold() {
        let stop = |state: &str, ids: Value| serde_json::json!({"algoId": "9", "algoClOrdId": "x", "state": state, "ordId": "", "ordIdList": ids, "failCode": ""});
        let child = |st: &str, qty: &str| {
            let v = serde_json::json!({"ordId": "1", "state": st, "accFillSz": qty, "avgPx": "49000", "fee": "-0.5", "feeCcy": "USDT"});
            parse_order(&v, "BTC", "USDT").unwrap()
        };
        let live = stop_view(&stop("live", serde_json::json!([])), &[]).unwrap();
        assert_eq!((live.id.as_str(), live.status), ("algo:9", BrokerOrderStatus::Working));
        assert_eq!(stop_children(&stop("effective", serde_json::json!(["1", "2"]))), ["1", "2"]);

        let v = stop("effective", serde_json::json!(["1"]));
        assert_eq!(stop_view(&v, &[]).unwrap().status, BrokerOrderStatus::Working, "went off, order not listed yet: keep asking");
        let half = stop_view(&v, &[child("partially_filled", "0.004")]).unwrap();
        assert_eq!((half.status, half.filled_qty), (BrokerOrderStatus::PartiallyFilled, 0.004));
        let all = stop_view(&v, &[child("filled", "0.004"), child("filled", "0.006")]).unwrap();
        assert_eq!((all.status, all.avg_price, all.fee), (BrokerOrderStatus::Filled, Some(49_000.0), 1.0));
        assert!((all.filled_qty - 0.01).abs() < 1e-12);
        let cut = stop_view(&v, &[child("canceled", "0.004")]).unwrap();
        assert_eq!((cut.status, cut.filled_qty), (BrokerOrderStatus::Canceled, 0.004), "the rest was not sold");

        assert_eq!(stop_view(&stop("canceled", serde_json::json!([])), &[]).unwrap().status, BrokerOrderStatus::Canceled);
        let mut failed = stop("order_failed", serde_json::json!([]));
        failed["failCode"] = "51008".into();
        let f = stop_view(&failed, &[]).unwrap();
        assert!(f.status == BrokerOrderStatus::Rejected && f.raw_status.contains("51008"), "{f:?}");
    }

    #[test]
    fn code_zero_is_success_and_auth_codes_map_to_auth() {
        assert!(check_error(&serde_json::json!({"code": "0"}), "/x").is_ok());
        assert!(check_error(&serde_json::json!({"code": "50114", "msg": "Invalid passphrase"}), "/x")
            .is_err_and(|e| matches!(e, ConnectorError::Auth(_))));
    }

    #[test]
    fn fees_are_reported_positive_even_though_okx_sends_them_negative() {
        let v: Value = serde_json::json!({
            "ordId": "312269865356374016", "state": "filled",
            "accFillSz": "2", "avgPx": "31500", "fee": "-0.01", "feeCcy": "USDT"
        });
        let o = parse_order(&v, "BTC", "USDT").unwrap();
        assert_eq!(o.fee, 0.01);
        assert_eq!(o.fee_base, 0.0);
        assert_eq!(o.avg_price, Some(31500.0));
        assert_eq!(o.status, BrokerOrderStatus::Filled);
    }

    /// OKX's own example for Get order details: a spot market buy on
    /// BTC-USDT whose fee is charged in BTC.
    #[test]
    fn the_documented_spot_buy_pays_its_fee_in_btc() {
        let v: Value = serde_json::json!({
            "accFillSz": "0.00192834", "avgPx": "51858", "fee": "-0.00000192834", "feeCcy": "BTC",
            "instId": "BTC-USDT", "instType": "SPOT", "ordId": "680800019749904384", "ordType": "market",
            "rebate": "0", "rebateCcy": "USDT", "side": "buy", "state": "filled", "clOrdId": ""
        });
        let o = parse_order(&v, "BTC", "USDT").unwrap();
        assert_eq!(o.filled_qty, 0.00192834);
        assert!((o.fee_base - 0.00000192834).abs() < 1e-18, "the coins OKX kept: {}", o.fee_base);
        assert!((o.fee - 0.00000192834 * 51858.0).abs() < 1e-9, "valued at the fill: {}", o.fee);
        assert!(o.fee > 0.09, "about ten cents, not a millionth of a dollar");
    }

    #[test]
    fn a_net_rebate_is_not_booked_as_income() {
        let v: Value = serde_json::json!({
            "ordId": "9", "state": "filled", "accFillSz": "1", "avgPx": "100", "fee": "0.02", "feeCcy": "USDT"
        });
        let o = parse_order(&v, "SOL", "USDT").unwrap();
        assert_eq!((o.fee, o.fee_base), (0.0, 0.0));
    }

    #[test]
    fn a_client_id_is_looked_up_as_it_was_sent_and_51603_means_never_received() {
        // Sent and looked up under the same cleaned id.
        assert_eq!(cl_ord_id("pythia-a1b2-ord_17"), "pythiaa1b2ord17");
        assert!(cl_ord_id("pythia-0123456789-0123456789-0123456789").len() <= 32);
        let v = serde_json::json!({"code": "51603", "msg": "Order does not exist", "data": []});
        let e = check_error(&v, "/api/v5/trade/order").unwrap_err();
        assert!(is_no_such_order(&e), "{e}");
        let other = check_error(&serde_json::json!({"code": "50011", "msg": "Rate limit"}), "/x").unwrap_err();
        assert!(!is_no_such_order(&other));
    }

    #[test]
    fn a_live_order_has_no_average_price() {
        let v: Value = serde_json::json!({"ordId": "1", "state": "live", "accFillSz": "0", "avgPx": ""});
        let o = parse_order(&v, "BTC", "USDT").unwrap();
        assert_eq!(o.avg_price, None);
        assert!(!o.status.is_terminal());
    }

    #[test]
    fn demo_sends_the_simulated_trading_header_and_live_says_it_is_not() {
        use super::super::{Environment, Exchange};
        let live = CexConnector::new(Exchange::Okx, "k".into(), "s".into(), "p".into());
        let demo = CexConnector::with_env(Exchange::Okx, "k".into(), "s".into(), "p".into(), Environment::Demo);
        assert_eq!(simulated_header(&live), ("x-simulated-trading", "0"));
        assert_eq!(simulated_header(&demo), ("x-simulated-trading", "1"));
        // Same host for both worlds: the header and the key pick the world.
        assert_eq!(live.base(BASE), demo.base(BASE));
        // A key from the other world is an auth problem, not a rejected order.
        let v = serde_json::json!({"code": "50101", "msg": "APIKey does not match current environment."});
        assert!(check_error(&v, "/x").is_err_and(|e| matches!(e, ConnectorError::Auth(_))));
    }

    #[test]
    fn the_timestamp_is_iso8601_with_milliseconds() {
        let ts = iso_timestamp();
        assert!(ts.ends_with('Z') && ts.contains('T') && ts.contains('.'), "{ts}");
        assert_eq!(ts.len(), 24, "yyyy-MM-ddTHH:mm:ss.sssZ — {ts}");
    }

    #[test]
    fn a_stop_with_a_target_is_an_oco_that_sells_at_the_market() {
        let mut r = OrderRequest::market("BTC/USD", super::super::super::Side::Sell, 0.01);
        r.client_order_id = Some("pythia-ab-ord_1b".into());
        r.target_price = Some(52_000.0);
        let b = stop_body("BTC-USDT", &r, 49_000.0);
        assert_eq!((&b["ordType"], &b["algoClOrdId"]), (&"oco".into(), &"pythiaabord1b".into()));
        assert_eq!((&b["tpTriggerPx"], &b["tpOrdPx"], &b["slTriggerPx"], &b["slOrdPx"]), (&"52000".into(), &"-1".into(), &"49000".into(), &"-1".into()));
    }
}
