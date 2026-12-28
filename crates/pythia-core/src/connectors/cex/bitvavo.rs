//! Bitvavo spot (`https://api.bitvavo.com/v2`), read from
//! <https://docs.bitvavo.com> on 2026-12-23.
//!
//! Everything here trades in euros. A dollar order goes to the USDC pair,
//! which exists for about ten coins out of more than four hundred.
//!
//! The signature covers `timestamp + method + path with query + body`, so the
//! body is serialised once and sent as the signed string.
//!
//! Three things differ from the other exchanges:
//!
//! - An own order id must be a UUID and is only unique among open orders, so
//!   the exchange does not stop an order from being sent twice.
//! - A fill is settled a moment after it happened, and only then has a fee.
//! - It does not tell what a key may do. The order window then asks the user.

use super::super::{num_or0, sign, Balance, BrokerOrder, BrokerOrderStatus, ConnectorError, OrderRequest, OrderType, Side};
use super::{normalize_asset, CexConnector, FeeSplit};
use reqwest::Method;
use serde_json::Value;

const BASE: &str = "https://api.bitvavo.com";
const WINDOW_MS: &str = "10000";
/// Required with every order: which trader or program of the account it is.
const OPERATOR_ID: i64 = 1;
/// A fill without its fee is held back this long, then taken as it is.
const SETTLE_MS: i64 = 60_000;

fn signature(secret: &str, ts: &str, method: &str, path: &str, body: &str) -> String {
    sign::hmac_sha256_hex(secret.trim(), &format!("{ts}{method}{path}{body}"))
}

/// `path` starts with `/v2` and carries its query.
async fn private(c: &CexConnector, method: Method, path: &str, body: Option<&Value>, what: &str) -> Result<Value, ConnectorError> {
    let ts = sign::epoch_ms().to_string();
    let raw = body.map(Value::to_string).unwrap_or_default();
    let mut rb = c
        .http
        .request(method.clone(), format!("{}{path}", c.base(BASE)))
        .header("Bitvavo-Access-Key", c.key.trim())
        .header("Bitvavo-Access-Timestamp", &ts)
        .header("Bitvavo-Access-Window", WINDOW_MS)
        .header("Bitvavo-Access-Signature", signature(&c.secret, &ts, method.as_str(), path, &raw));
    if body.is_some() {
        rb = rb.header("Content-Type", "application/json").body(raw);
    }
    c.send(rb, what).await
}

/// What an error answer means (<https://docs.bitvavo.com/docs/errors/>).
/// `None`: the HTTP status says enough, as for a 5xx, after which nobody knows
/// whether an order arrived.
pub(super) fn refused(http: u16, body: &str) -> Option<ConnectorError> {
    let v: Value = serde_json::from_str(body).ok()?;
    let code = v.get("errorCode").and_then(Value::as_i64)?;
    let text = v.get("error").and_then(Value::as_str).unwrap_or("no reason given");
    Some(match code {
        302 | 304 => ConnectorError::NotSent("Bitvavo refused the time of the request. Let this computer set its clock by itself".into()),
        307 => ConnectorError::Auth("Bitvavo: the internet address of this computer is not on the list of this key".into()),
        310 => ConnectorError::Auth("Bitvavo: this key lacks the right \"Trade digital assets\"".into()),
        311 => ConnectorError::Auth("Bitvavo: this key lacks the right \"View access\"".into()),
        _ if http == 401 || http == 403 => ConnectorError::Auth(format!("Bitvavo: {text} ({code})")),
        // Chartaurus's ids are never used twice, so this one is out already.
        220 => ConnectorError::Network(format!("Bitvavo has an order with this id already ({code})")),
        _ if matches!(http, 400 | 404 | 409) => ConnectorError::Rejected(format!("Bitvavo: {text} ({code})")),
        _ => return None,
    })
}

/// There is no such pair: 205 "market parameter is invalid", or 219 "This
/// market has been delisted", which most former USDC pairs answer.
pub(super) fn pair_missing(v: &Value) -> bool {
    matches!(v.get("errorCode").and_then(Value::as_i64), Some(205 | 219))
}

/// The same, once the answer was read as a refusal.
pub(super) fn no_market(e: &ConnectorError) -> bool {
    matches!(e, ConnectorError::Rejected(m) if m.ends_with("(205)") || m.ends_with("(219)"))
}

/// "The order does not exist or is no longer active."
fn unknown_order(e: &ConnectorError) -> bool {
    matches!(e, ConnectorError::Rejected(m) if m.ends_with("(240)"))
}

fn map_status(s: &str) -> BrokerOrderStatus {
    match s {
        "filled" => BrokerOrderStatus::Filled,
        "partiallyFilled" => BrokerOrderStatus::PartiallyFilled,
        "canceled" => BrokerOrderStatus::Canceled,
        "expired" => BrokerOrderStatus::Expired,
        _ => BrokerOrderStatus::Working, // new, awaitingTrigger
    }
}

/// The UUID an engine client id is sent as. The same id always gives the same
/// one, which is what the lookup needs.
fn client_uuid(cid: &str) -> String {
    use sha2::{Digest, Sha256};
    let mut b = [0u8; 16];
    b.copy_from_slice(&Sha256::digest(cid.as_bytes())[..16]);
    uuid::Builder::from_random_bytes(b).into_uuid().to_string()
}

/// One order as Bitvavo reports it at `now`. A fill that is not settled yet
/// has no fee, and a fee that comes after its fill would never be booked, so
/// such a fill is left out until it has one.
fn parse_order(v: &Value, base: &str, quote: &str, now: i64) -> Result<BrokerOrder, ConnectorError> {
    let text = |k: &str| v.get(k).and_then(Value::as_str).filter(|s| !s.is_empty());
    let id = text("orderId").ok_or_else(|| ConnectorError::Network("Bitvavo's answer has no orderId".into()))?;
    let status = text("status").unwrap_or("new");
    let fills = v.get("fills").and_then(Value::as_array).map(Vec::as_slice).unwrap_or_default();
    let open = |f: &&Value| f.get("settled").and_then(Value::as_bool) == Some(false);
    let waits = |f: &Value| now - f.get("timestamp").and_then(Value::as_i64).unwrap_or(0) < SETTLE_MS;
    let hold = fills.iter().filter(open).any(waits);
    if !hold && fills.iter().any(|f| open(&f)) {
        tracing::warn!("Bitvavo named no fee for a fill of order {id} within a minute; it is booked without one");
    }
    let legs = |f: &Value| (f.get("feeCurrency").and_then(Value::as_str).unwrap_or(quote).to_string(), num_or0(f.get("fee")));

    let settled: Vec<&Value> = fills.iter().filter(|f| !(hold && open(f))).collect();
    // An empty sum is -0.
    let sum = |by: &dyn Fn(&Value) -> f64| settled.iter().map(|f| by(f)).sum::<f64>() + 0.0;
    let listed = sum(&|f| num_or0(f.get("amount")));
    let total = num_or0(v.get("filledAmount"));
    // The order's own sums, unless a fill is held back or the list is short.
    let from_list = hold || total <= 0.0;
    let (filled, value) = if from_list {
        (listed, sum(&|f| num_or0(f.get("amount")) * num_or0(f.get("price"))))
    } else {
        (total, num_or0(v.get("filledAmountQuote")))
    };
    let fees = if from_list || (listed - total).abs() <= total * 1e-9 {
        settled.iter().map(|f| legs(f)).collect()
    } else {
        vec![(text("feeCurrency").unwrap_or(quote).to_string(), num_or0(v.get("feePaid")))]
    };

    let reason = text("restatementReason").map(|r| format!(" ({r})")).unwrap_or_default();
    let mut order = BrokerOrder {
        id: id.to_string(),
        client_order_id: text("clientOrderId").map(str::to_string),
        status: match hold {
            true if filled > 0.0 => BrokerOrderStatus::PartiallyFilled,
            true => BrokerOrderStatus::Working,
            false => map_status(status),
        },
        filled_qty: filled,
        avg_price: (filled > 0.0 && value > 0.0).then(|| value / filled),
        fee: 0.0,
        fee_base: 0.0,
        fee_unpriced: Vec::new(),
        raw_status: format!("{status}{}{reason}", if hold { ", the fee is still being settled" } else { "" }),
    };
    FeeSplit::fold(fees, base, quote).apply(&mut order);
    Ok(order)
}

/// The body of a new order (<https://docs.bitvavo.com/docs/rest-api/create-order/>).
/// The size is always in coins (`amount`), never in euros (`amountQuote`). A
/// stop sells at the market once a trade at its price happened.
fn order_body(market: String, req: &OrderRequest) -> Value {
    // Rust writes a number without an exponent and no longer than needed; the
    // steps of the pair are on it already.
    let n = |x: f64| Value::from(x.to_string());
    let buy = req.side == Side::Buy;
    let mut body = serde_json::json!({
        "market": market,
        "side": if buy { "buy" } else { "sell" },
        "orderType": "market",
        "operatorId": OPERATOR_ID,
        "amount": n(req.qty),
        // The default shrinks both orders when they would meet an own one.
        // Here a buy gives way, and for a sale the older order does. Nobody
        // knows which one is older when a stop goes off, and it must not be
        // the one that gives way: it keeps the default and sells the rest.
        "selfTradePrevention": match (buy, req.stop_price) {
            (true, _) => "cancelNewest",
            (_, None) => "cancelOldest",
            _ => "decrementAndCancel",
        },
    });
    if let Some(p) = req.stop_price {
        body["orderType"] = "stopLoss".into();
        body["triggerType"] = "price".into();
        body["triggerReference"] = "lastTrade".into();
        body["triggerAmount"] = n(p);
    } else if let (OrderType::Limit, Some(p)) = (req.order_type, req.limit_price) {
        body["orderType"] = "limit".into();
        body["price"] = n(p);
        body["timeInForce"] = if req.ioc { "IOC" } else { "GTC" }.into();
    }
    if let Some(cid) = req.client_order_id.as_deref().filter(|c| !c.trim().is_empty()) {
        body["clientOrderId"] = client_uuid(cid).into();
    }
    body
}

pub(super) async fn submit(c: &CexConnector, req: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
    let (base, quote) = c.exchange.assets(&req.symbol);
    let body = order_body(c.exchange.symbol(&req.symbol), &req);
    let v = private(c, Method::POST, "/v2/order", Some(&body), "the order").await?;
    let order = parse_order(&v, &base, &quote, sign::epoch_ms())?;
    Ok(BrokerOrder { client_order_id: req.client_order_id, ..order })
}

pub(super) async fn status(c: &CexConnector, id: &str, market: &str, base: &str, quote: &str) -> Result<BrokerOrder, ConnectorError> {
    let path = format!("/v2/order?market={market}&orderId={}", sign::urlencode(id));
    let v = private(c, Method::GET, &path, None, "an order").await?;
    parse_order(&v, base, quote, sign::epoch_ms())
}

/// The latest order sent under this id, open or not
/// (<https://docs.bitvavo.com/releases/>, February 6, 2025).
pub(super) async fn by_client_id(c: &CexConnector, cid: &str, market: &str, base: &str, quote: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
    let id = client_uuid(cid);
    match private(c, Method::GET, &format!("/v2/order?market={market}&clientOrderId={id}"), None, "an order").await {
        Err(e) if unknown_order(&e) => Ok(None),
        Err(e) => Err(e),
        Ok(v) => same_id(&v, &id).and_then(|_| parse_order(&v, base, quote, sign::epoch_ms())).map(Some),
    }
}

/// An answer about some other order says nothing about this one.
fn same_id(v: &Value, id: &str) -> Result<(), ConnectorError> {
    match v.get("clientOrderId").and_then(Value::as_str) {
        Some(got) if got.eq_ignore_ascii_case(id) => Ok(()),
        _ => Err(ConnectorError::Network("Bitvavo answered with another order".into())),
    }
}

pub(super) async fn cancel(c: &CexConnector, id: &str, market: &str) -> Result<(), ConnectorError> {
    let path = format!("/v2/order?market={market}&orderId={}&operatorId={OPERATOR_ID}", sign::urlencode(id));
    match private(c, Method::DELETE, &path, None, "a cancellation").await {
        // Over already: the next look at the order says how it ended.
        Err(e) if !unknown_order(&e) => Err(e),
        _ => Ok(()),
    }
}

/// The account's fees on one market (`GET /v2/account/fees`, read-only).
/// `market` is URL-encoded already.
pub(super) async fn market_fees(c: &CexConnector, market: &str) -> Result<Value, ConnectorError> {
    private(c, Method::GET, &format!("/v2/account/fees?market={market}"), None, "the fees").await
}

pub(super) async fn balances(c: &CexConnector) -> Result<Vec<Balance>, ConnectorError> {
    read_balances(&private(c, Method::GET, "/v2/balance", None, "the balance").await?)
}

fn read_balances(v: &Value) -> Result<Vec<Balance>, ConnectorError> {
    let list = v.as_array().ok_or_else(|| ConnectorError::Network("Bitvavo returned no balances".into()))?;
    let mut out: Vec<Balance> = list
        .iter()
        .filter_map(|b| {
            let asset = normalize_asset(b.get("symbol")?.as_str()?);
            let free = num_or0(b.get("available"));
            let total = free + num_or0(b.get("inOrder"));
            // Euros are no dollars: `wallets` values them at the real rate.
            let usd_value = (asset == "USDC").then_some(total);
            (total > 0.0).then_some(Balance { asset, free, total, usd_value })
        })
        .collect();
    out.sort_by(|a, b| a.asset.cmp(&b.asset));
    Ok(out)
}

/// What the check of a connection says. Euros are named as euros, and the fee
/// decides whether anything is left of a small gain.
pub(super) async fn summary(c: &CexConnector, balances: &[Balance]) -> String {
    let free = |a: &str| balances.iter().find(|b| b.asset == a).map_or(0.0, |b| b.free);
    let coins = balances.iter().filter(|b| !super::is_fiat(&b.asset)).count();
    let mut out = format!("Bitvavo · €{:.2} and {:.2} USDC free · {coins} other coin{}", free("EUR"), free("USDC"), if coins == 1 { "" } else { "s" });
    if let Some((maker, taker)) = fees(c).await {
        out.push_str(&format!(" · fees maker {:.2} % / taker {:.2} %", maker * 100.0, taker * 100.0));
    }
    out
}

/// The account's own (maker, taker) fee on ordinary euro pairs.
async fn fees(c: &CexConnector) -> Option<(f64, f64)> {
    let v = private(c, Method::GET, "/v2/account", None, "the fees").await.ok()?;
    let rate = |k: &str| v.pointer(k)?.as_str()?.parse::<f64>().ok();
    Some((rate("/fees/maker")?, rate("/fees/taker")?))
}

/// <https://docs.bitvavo.com/docs/rest-api/get-ticker-book/>
pub(super) fn quote_url(c: &CexConnector, market: &str) -> String {
    format!("{}/v2/ticker/book?market={market}", c.base(BASE))
}

/// <https://docs.bitvavo.com/docs/rest-api/get-markets/>
pub(super) fn instrument_url(c: &CexConnector, market: &str) -> String {
    format!("{}/v2/markets?market={market}", c.base(BASE))
}

#[cfg(test)]
mod tests {
    use super::*;

    const NOW: i64 = 1_542_967_486_256;

    /// The example of <https://docs.bitvavo.com/docs/rest-api/introduction/>.
    #[test]
    fn the_signature_is_the_one_from_the_documents() {
        let body = r#"{"market":"BTC-EUR","side":"buy","price":"5000","amount":"1.23","orderType":"limit"}"#;
        assert_eq!(
            signature("bitvavo", "1548172481125", "POST", "/v2/order", body),
            "44d022723a20973a18f7ee97398b9fdd405d2d019c8d39e24b8cc0dcb39ca016"
        );
    }

    #[test]
    fn an_order_says_its_size_in_coins_and_carries_our_id() {
        let mut r = OrderRequest::market("BTC/EUR", Side::Buy, 0.00025);
        r.client_order_id = Some("pythia-ab12cd34-ord_7".into());
        let b = order_body("BTC-EUR".into(), &r);
        assert_eq!((&b["orderType"], &b["amount"], &b["side"]), (&"market".into(), &"0.00025".into(), &"buy".into()));
        assert!(b.get("amountQuote").is_none() && b.get("price").is_none() && b.get("triggerAmount").is_none());
        assert_eq!(b["operatorId"], 1);
        assert_eq!(b["selfTradePrevention"], "cancelNewest");
        let id = b["clientOrderId"].as_str().unwrap();
        assert!(uuid::Uuid::parse_str(id).is_ok_and(|u| u.get_version_num() == 4), "{id}");
        assert_eq!(id, client_uuid("pythia-ab12cd34-ord_7"), "found again under the same id");
        assert_ne!(id, client_uuid("pythia-ab12cd34-ord_8"));

        r.order_type = OrderType::Limit;
        r.limit_price = Some(44_093.12);
        let b = order_body("BTC-EUR".into(), &r);
        assert_eq!((&b["orderType"], &b["price"], &b["timeInForce"]), (&"limit".into(), &"44093.12".into(), &"GTC".into()));
        r.qty = 1e-8;
        r.limit_price = Some(0.00000817);
        let b = order_body("PEPE-EUR".into(), &r);
        assert_eq!((&b["amount"], &b["price"]), (&"0.00000001".into(), &"0.00000817".into()), "never with an exponent");
    }

    #[test]
    fn a_stop_waits_for_its_price_and_sells_at_the_market() {
        let mut r = OrderRequest::market("BTC/EUR", Side::Sell, 0.01);
        r.stop_price = Some(42_000.0);
        let b = order_body("BTC-EUR".into(), &r);
        assert_eq!((&b["orderType"], &b["triggerAmount"], &b["triggerType"]), (&"stopLoss".into(), &"42000".into(), &"price".into()));
        assert_eq!((&b["triggerReference"], &b["selfTradePrevention"]), (&"lastTrade".into(), &"decrementAndCancel".into()));
        r.stop_price = None;
        assert_eq!(order_body("BTC-EUR".into(), &r)["selfTradePrevention"], "cancelOldest");
        assert!(b.get("price").is_none());
        let waiting = serde_json::json!({"orderId": "a", "status": "awaitingTrigger", "filledAmount": "0", "filledAmountQuote": "0", "fills": []});
        assert_eq!(parse_order(&waiting, "BTC", "EUR", NOW).unwrap().status, BrokerOrderStatus::Working);
    }

    fn fill(amount: &str, price: &str, fee: Option<&str>) -> Value {
        let mut f = serde_json::json!({"id": "f", "timestamp": NOW, "amount": amount, "price": price, "taker": true, "settled": fee.is_some()});
        if let Some(x) = fee {
            f["fee"] = x.into();
            f["feeCurrency"] = "EUR".into();
        }
        f
    }

    fn order(status: &str, filled: &str, value: &str, paid: &str, fills: Vec<Value>) -> Value {
        serde_json::json!({"orderId": "1be6d0df-d5dc-4b53-a250-3376f3b393e6", "market": "BTC-EUR", "status": status, "side": "buy",
            "filledAmount": filled, "filledAmountQuote": value, "feePaid": paid, "feeCurrency": "EUR", "fills": fills})
    }

    #[test]
    fn a_fill_counts_once_its_fee_is_known() {
        let v = order("filled", "0.03", "1500", "0.25", vec![fill("0.002", "50000", Some("0.25")), fill("0.028", "50000", None)]);
        let o = parse_order(&v, "BTC", "EUR", NOW + 1_000).unwrap();
        assert_eq!((o.status, o.filled_qty, o.fee), (BrokerOrderStatus::PartiallyFilled, 0.002, 0.25), "the second one is still being settled");
        assert_eq!(o.avg_price, Some(50_000.0));

        let v = order("filled", "0.03", "1500", "3.75", vec![fill("0.002", "50000", Some("0.25")), fill("0.028", "50000", Some("3.5"))]);
        let o = parse_order(&v, "BTC", "EUR", NOW + 1_000).unwrap();
        assert_eq!((o.status, o.filled_qty, o.fee, o.fee_base), (BrokerOrderStatus::Filled, 0.03, 3.75, 0.0));

        // Nothing settled yet: not over. A minute later it is taken as it is.
        let v = order("filled", "0.03", "1500", "0", vec![fill("0.03", "50000", None)]);
        let o = parse_order(&v, "BTC", "EUR", NOW + 1_000).unwrap();
        assert_eq!((o.status, o.filled_qty, o.avg_price), (BrokerOrderStatus::Working, 0.0, None));
        let o = parse_order(&v, "BTC", "EUR", NOW + SETTLE_MS).unwrap();
        assert_eq!((o.status, o.filled_qty, o.fee), (BrokerOrderStatus::Filled, 0.03, 0.0));
        // A short list of fills: the order's own numbers count.
        let v = order("filled", "0.03", "1500", "3.75", vec![fill("0.002", "50000", Some("0.25"))]);
        let o = parse_order(&v, "BTC", "EUR", NOW).unwrap();
        assert_eq!((o.filled_qty, o.fee), (0.03, 3.75));
    }

    #[test]
    fn what_was_bought_before_a_cancellation_is_kept_and_the_reason_named() {
        let mut v = order("canceled", "0.01", "500", "1.25", vec![fill("0.01", "50000", Some("1.25"))]);
        v["restatementReason"] = "cancelOnReferencePriceProtection".into();
        let o = parse_order(&v, "BTC", "EUR", NOW).unwrap();
        assert_eq!((o.status, o.filled_qty), (BrokerOrderStatus::Canceled, 0.01));
        assert!(o.raw_status.contains("cancelOnReferencePriceProtection"));
        assert!(map_status("expired").is_terminal() && !map_status("somethingNew").is_terminal());
    }

    #[test]
    fn a_refusal_is_told_from_an_answer_that_knows_nothing() {
        let e = |http: u16, code: i64| refused(http, &format!(r#"{{"errorCode":{code},"error":"text"}}"#));
        assert!(matches!(e(400, 216), Some(ConnectorError::Rejected(m)) if m.contains("text") && m.contains("216")));
        assert!(matches!(e(409, 431), Some(ConnectorError::Rejected(_))));
        assert!(matches!(e(403, 309), Some(ConnectorError::Auth(_))));
        assert!(matches!(e(403, 310), Some(ConnectorError::Auth(m)) if m.contains("Trade digital assets")));
        assert!(matches!(e(403, 304), Some(ConnectorError::NotSent(m)) if m.contains("clock")));
        assert!(matches!(e(400, 220), Some(ConnectorError::Network(_))), "the order is there: look it up");
        // 109: "The operation may or may not have succeeded."
        for code in [101, 107, 109, 111] {
            assert!(e(503, code).is_none() && e(500, code).is_none(), "{code}: left to the status, which is unsure");
        }
        assert!(refused(502, "<html>").is_none());
        assert!(unknown_order(&e(404, 240).unwrap()) && !unknown_order(&e(400, 205).unwrap()));
        assert!(no_market(&e(400, 205).unwrap()) && no_market(&e(400, 219).unwrap()) && !no_market(&e(404, 240).unwrap()));
    }

    #[test]
    fn a_strangers_order_is_never_taken_for_ours() {
        let id = client_uuid("pythia-a-1");
        assert!(same_id(&serde_json::json!({ "clientOrderId": id.to_uppercase() }), &id).is_ok());
        assert!(same_id(&serde_json::json!({"clientOrderId": client_uuid("pythia-a-2")}), &id).is_err());
        assert!(same_id(&serde_json::json!({}), &id).is_err());
    }

    #[test]
    fn euros_are_not_counted_as_dollars() {
        let v = serde_json::json!([{"symbol": "EUR", "available": "90", "inOrder": "10"}, {"symbol": "BTC", "available": "0.5", "inOrder": "0"},
            {"symbol": "USDC", "available": "20", "inOrder": "0"}, {"symbol": "ETH", "available": "0", "inOrder": "0"}]);
        let b = read_balances(&v).unwrap();
        let names: Vec<_> = b.iter().map(|x| (x.asset.as_str(), x.free, x.total, x.usd_value)).collect();
        assert_eq!(names, [("BTC", 0.5, 0.5, None), ("EUR", 90.0, 100.0, None), ("USDC", 20.0, 20.0, Some(20.0))]);
        assert!(read_balances(&serde_json::json!({"errorCode": 1})).is_err());
    }
}
