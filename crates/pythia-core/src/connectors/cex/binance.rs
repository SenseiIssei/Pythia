//! Binance spot (`https://api.binance.com`).
//!
//! Demo: Spot Demo Mode at `https://demo-api.binance.com`, same paths and
//! signing, keys from Binance Demo Trading
//! (<https://developers.binance.com/en/docs/products/spot/demo-mode/general-info>).
//! Not the Spot Testnet (`testnet.binance.vision`), whose prices and books are
//! independent of the live exchange.
//!
//! Signed REST: every private call carries `timestamp`, and the signature is a
//! hex HMAC-SHA256 over the *exact* query string that is sent. Building the
//! string once and appending `&signature=` to it is the only way to guarantee
//! the two match — re-serialising a map here is how signature errors happen.
//!
//! Market **buy** orders take `quantity` in the base asset, which is what we
//! want; Binance's alternative `quoteOrderQty` is deliberately not used.

use super::super::{
    num, pair_view, num_or0, sign, Balance, BrokerOrder, BrokerOrderStatus, ConnectorError, KeyRights, OrderRequest,
    OrderType,
};
use super::{is_fiat, is_pair_cid, normalize_asset, CexConnector, FeeSplit, PAIR_ID};
use serde_json::Value;

const BASE: &str = "https://api.binance.com";
/// How much clock skew Binance tolerates between our timestamp and its own.
const RECV_WINDOW_MS: i64 = 10_000;

/// Sign `params` and issue the request. Returns the parsed body.
async fn signed(
    c: &CexConnector,
    method: reqwest::Method,
    path: &str,
    params: &[(&str, String)],
) -> Result<Value, ConnectorError> {
    let mut all: Vec<(&str, String)> = params.to_vec();
    all.push(("recvWindow", RECV_WINDOW_MS.to_string()));
    all.push(("timestamp", sign::epoch_ms().to_string()));

    let query = sign::form_encode(&all);
    let signature = sign::hmac_sha256_hex(c.secret.trim(), &query);
    let url = format!("{}{path}?{query}&signature={signature}", c.base(BASE));

    let rb = c.http.request(method, url).header("X-MBX-APIKEY", c.key.trim());
    let v = c.send(rb, path).await?;
    check_error(&v, path)?;
    Ok(v)
}

/// Binance signals most failures with a non-2xx status, but `code`/`msg` can
/// also ride along in a 200 body — check both.
fn check_error(v: &Value, what: &str) -> Result<(), ConnectorError> {
    let Some(code) = v.get("code").and_then(Value::as_i64) else { return Ok(()) };
    if code >= 0 {
        return Ok(());
    }
    let msg = v.get("msg").and_then(Value::as_str).unwrap_or("unknown error");
    Err(match code {
        _ if super::not_sent(super::Exchange::Binance, v) => ConnectorError::NotSent(format!("Binance {what}: {msg} ({code})")),
        // -1022 bad signature, -2014/-2015 bad API key or permissions.
        -1022 | -2014 | -2015 => ConnectorError::Auth(format!("Binance: {msg}")),
        _ if super::unsure(super::Exchange::Binance, v) => ConnectorError::Network(format!("Binance {what}: {msg} ({code})")),
        _ => ConnectorError::Rejected(format!("Binance {what}: {msg} ({code})")),
    })
}

fn map_status(s: &str) -> BrokerOrderStatus {
    match s {
        "FILLED" => BrokerOrderStatus::Filled,
        "PARTIALLY_FILLED" => BrokerOrderStatus::PartiallyFilled,
        "CANCELED" | "PENDING_CANCEL" => BrokerOrderStatus::Canceled,
        "REJECTED" => BrokerOrderStatus::Rejected,
        "EXPIRED" | "EXPIRED_IN_MATCH" => BrokerOrderStatus::Expired,
        _ => BrokerOrderStatus::Working, // NEW and anything unfamiliar
    }
}

/// Binance reports cumulative filled base qty and cumulative quote spend; the
/// average price is the ratio (it never sends an average directly).
///
/// The order itself carries no fee. Commission is per trade, as `commission`
/// plus `commissionAsset`: in the `fills` of a FULL new-order response
/// (market and limit orders default to FULL,
/// <https://developers.binance.com/docs/binance-spot-api-docs/rest-api/trading-endpoints>)
/// and in `GET /api/v3/myTrades`
/// (<https://developers.binance.com/docs/binance-spot-api-docs/rest-api/account-endpoints>).
/// Binance charges it in the asset received (the coin on a buy) unless the
/// account pays with BNB, so `commissionAsset` decides what it is.
fn parse_order(v: &Value, trades: Option<&Value>, base: &str, quote_asset: &str) -> Result<BrokerOrder, ConnectorError> {
    let id = num(v.get("orderId"))
        .map(|n| format!("{n:.0}"))
        .ok_or_else(|| ConnectorError::Network("Binance order response has no orderId".into()))?;
    let raw = v.get("status").and_then(Value::as_str).unwrap_or("NEW").to_string();
    let filled = num_or0(v.get("executedQty"));
    let quote = num_or0(v.get("cummulativeQuoteQty"));
    let mut order = BrokerOrder {
        id,
        client_order_id: v.get("clientOrderId").and_then(Value::as_str).map(str::to_string),
        status: map_status(&raw),
        filled_qty: filled,
        avg_price: (filled > 0.0 && quote > 0.0).then(|| quote / filled),
        fee: 0.0,
        fee_base: 0.0,
        fee_unpriced: Vec::new(),
        raw_status: raw,
    };
    let legs: Vec<(String, f64)> = trades
        .or_else(|| v.get("fills"))
        .and_then(Value::as_array)
        .map(|a| {
            a.iter()
                .filter_map(|t| {
                    let asset = t.get("commissionAsset").and_then(Value::as_str)?;
                    Some((asset.to_string(), num_or0(t.get("commission"))))
                })
                .collect()
        })
        .unwrap_or_default();
    FeeSplit::fold(legs, base, quote_asset).apply(&mut order);
    Ok(order)
}

pub(super) async fn submit(c: &CexConnector, req: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
    if let (Some(stop), Some(target)) = (req.stop_price, req.target_price) {
        let params = pair_params(c.exchange.symbol(&req.symbol), &req, stop, target);
        let v = signed(c, reqwest::Method::POST, "/api/v3/orderList/oco", &params).await?;
        return Ok(BrokerOrder::acknowledged(pair_id(&v)?, req.client_order_id));
    }
    let params = order_params(c.exchange.symbol(&req.symbol), &req);
    let v = signed(c, reqwest::Method::POST, "/api/v3/order", &params).await?;
    let (base, quote) = c.exchange.assets(&req.symbol);
    parse_order(&v, None, &base, &quote)
}

/// A stop and a target that cancel each other. Both sell at the market once
/// their price is there. A target that rests as a limit would take the stop
/// away as soon as a part of it is sold
/// (<https://developers.binance.com/docs/binance-spot-api-docs/rest-api/trading-endpoints>,
/// "New Order list - OCO").
fn pair_params(symbol: String, req: &OrderRequest, stop: f64, target: f64) -> Vec<(&'static str, String)> {
    let mut params = vec![
        ("symbol", symbol),
        ("side", req.side.as_str().to_uppercase()),
        ("quantity", sign::trim_decimals(req.qty, 8)),
        ("aboveType", "TAKE_PROFIT".into()),
        ("aboveStopPrice", sign::trim_decimals(target, 8)),
        ("belowType", "STOP_LOSS".into()),
        ("belowStopPrice", sign::trim_decimals(stop, 8)),
    ];
    if let Some(cid) = req.client_order_id.clone() {
        params.push(("aboveClientOrderId", leg_cid(&cid)));
        params.push(("listClientOrderId", cid));
    }
    params
}

/// The id the target of a pair is sent under. The lookup goes by it: only for
/// a single order do Binance's documents name the answer "does not exist".
fn leg_cid(cid: &str) -> String {
    format!("{cid}t")
}

/// The list's id and those of its two orders, from Binance's answer.
fn pair_id(v: &Value) -> Result<String, ConnectorError> {
    let whole = |v: Option<&Value>| num(v).map(|n| format!("{n:.0}"));
    let legs: Vec<String> = v.get("orders").and_then(Value::as_array).into_iter().flatten().filter_map(|o| whole(o.get("orderId"))).collect();
    match (whole(v.get("orderListId")), &legs[..]) {
        (Some(list), [a, b]) => Ok(format!("{PAIR_ID}{list}:{a}:{b}")),
        _ => Err(ConnectorError::Network("Binance answered without the ids of the two orders".into())),
    }
}

/// The fields of a new order. A stop is `STOP_LOSS`: a market order once the
/// last price reaches `stopPrice`, with no `timeInForce`
/// (<https://developers.binance.com/docs/binance-spot-api-docs/rest-api/trading-endpoints>).
fn order_params(symbol: String, req: &OrderRequest) -> Vec<(&'static str, String)> {
    let mut params: Vec<(&'static str, String)> = vec![
        ("symbol", symbol),
        ("side", req.side.as_str().to_uppercase()),
        ("quantity", sign::trim_decimals(req.qty, 8)),
    ];
    match (req.stop_price, req.order_type, req.limit_price) {
        (Some(p), ..) => {
            params.push(("type", "STOP_LOSS".into()));
            params.push(("stopPrice", sign::trim_decimals(p, 8)));
        }
        (None, OrderType::Limit, Some(p)) => {
            params.push(("type", "LIMIT".into()));
            params.push(("timeInForce", "GTC".into()));
            params.push(("price", sign::trim_decimals(p, 8)));
        }
        _ => params.push(("type", "MARKET".into())),
    }
    if let Some(cid) = &req.client_order_id {
        params.push(("newClientOrderId", cid.clone()));
    }
    params
}

/// <https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints>
pub(super) fn quote_url(c: &CexConnector, symbol: &str) -> String {
    format!("{}/api/v3/ticker/bookTicker?symbol={symbol}", c.base(BASE))
}

pub(super) fn instrument_url(c: &CexConnector, symbol: &str) -> String {
    format!("{}/api/v3/exchangeInfo?symbol={symbol}", c.base(BASE))
}

/// Query one order (by `orderId` or `origClientOrderId`, the two keys of
/// `GET /api/v3/order`) together with the commission of its trades.
async fn query(
    c: &CexConnector,
    key: (&'static str, String),
    symbol: &str,
    base: &str,
    quote: &str,
) -> Result<BrokerOrder, ConnectorError> {
    let v = signed(c, reqwest::Method::GET, "/api/v3/order", &[("symbol", symbol.to_string()), key]).await?;
    // The order has no fee field; its trades do. Without them a buy would
    // book coins Binance kept as commission, so a failed read is retried
    // (the error goes back to the poll) rather than booked without fees.
    let trades = match num(v.get("orderId")).map(|n| format!("{n:.0}")) {
        Some(order_id) if num_or0(v.get("executedQty")) > 0.0 => Some(
            signed(
                c,
                reqwest::Method::GET,
                "/api/v3/myTrades",
                &[("symbol", symbol.to_string()), ("orderId", order_id)],
            )
            .await?,
        ),
        _ => None,
    };
    parse_order(&v, trades.as_ref(), base, quote)
}

pub(super) async fn status(
    c: &CexConnector,
    order_id: &str,
    symbol: &str,
    base: &str,
    quote: &str,
) -> Result<BrokerOrder, ConnectorError> {
    let Some(pair) = order_id.strip_prefix(PAIR_ID) else {
        return query(c, ("orderId", order_id.to_string()), symbol, base, quote).await;
    };
    let mut legs = Vec::new();
    for id in pair.split(':').skip(1) {
        legs.push(query(c, ("orderId", id.to_string()), symbol, base, quote).await?);
    }
    Ok(pair_view(order_id.to_string(), None, &legs))
}

/// Look an order up by the client id it was sent under
/// (`origClientOrderId`); -2013 "Order does not exist." means it never arrived
/// (<https://developers.binance.com/docs/binance-spot-api-docs/errors>).
pub(super) async fn by_client_id(
    c: &CexConnector,
    cid: &str,
    symbol: &str,
    base: &str,
    quote: &str,
) -> Result<Option<BrokerOrder>, ConnectorError> {
    if is_pair_cid(cid) {
        let leg = signed(c, reqwest::Method::GET, "/api/v3/order", &[("symbol", symbol.to_string()), ("origClientOrderId", leg_cid(cid))]).await;
        let leg = match leg {
            Ok(v) => v,
            Err(e) if is_no_such_order(&e) => return Ok(None),
            Err(e) => return Err(e),
        };
        let list = num(leg.get("orderListId")).ok_or_else(|| ConnectorError::Network("Binance named no list for the order".into()))?;
        let list = signed(c, reqwest::Method::GET, "/api/v3/orderList", &[("orderListId", format!("{list:.0}"))]).await?;
        return status(c, &pair_id(&list)?, symbol, base, quote).await.map(Some);
    }
    match query(c, ("origClientOrderId", cid.to_string()), symbol, base, quote).await {
        Ok(o) => Ok(Some(o)),
        Err(e) if is_no_such_order(&e) => Ok(None),
        Err(e) => Err(e),
    }
}

/// `GET /sapi/v1/account/apiRestrictions`
/// (<https://developers.binance.com/docs/wallet/account/api-key-permission>).
/// The account's fees on one pair (`GET /sapi/v1/asset/tradeFee`, read-only).
pub(super) async fn trade_fee(c: &CexConnector, symbol: &str) -> Result<Value, ConnectorError> {
    signed(c, reqwest::Method::GET, "/sapi/v1/asset/tradeFee", &[("symbol", symbol.to_string())]).await
}

pub(super) async fn key_rights(c: &CexConnector) -> Result<KeyRights, ConnectorError> {
    Ok(super::rights::binance(&signed(c, reqwest::Method::GET, "/sapi/v1/account/apiRestrictions", &[]).await?))
}

fn is_no_such_order(e: &ConnectorError) -> bool {
    // A 400 carries it in the body (`{"code":-2013,...}`), a 200 through
    // `check_error` as "(-2013)": both contain the code.
    matches!(e, ConnectorError::Rejected(m) if m.contains("-2013"))
}

pub(super) async fn cancel(c: &CexConnector, order_id: &str, symbol: &str) -> Result<(), ConnectorError> {
    let (path, key) = match order_id.strip_prefix(PAIR_ID).and_then(|p| p.split(':').next()) {
        Some(list) => ("/api/v3/orderList", ("orderListId", list.to_string())),
        None => ("/api/v3/order", ("orderId", order_id.to_string())),
    };
    match signed(c, reqwest::Method::DELETE, path, &[("symbol", symbol.to_string()), key]).await
    {
        Ok(_) => Ok(()),
        // -2011 "Unknown order sent" — it is already gone, which is the goal.
        Err(ConnectorError::Rejected(m)) if m.contains("-2011") || m.contains("Unknown order") => Ok(()),
        Err(e) => Err(e),
    }
}

pub(super) async fn balances(c: &CexConnector) -> Result<Vec<Balance>, ConnectorError> {
    let v = signed(c, reqwest::Method::GET, "/api/v3/account", &[]).await?;
    let Some(arr) = v.get("balances").and_then(Value::as_array) else { return Ok(vec![]) };
    let mut out = Vec::new();
    for b in arr {
        let free = num_or0(b.get("free"));
        let locked = num_or0(b.get("locked"));
        let total = free + locked;
        if total <= 0.0 {
            continue;
        }
        let Some(asset) = b.get("asset").and_then(Value::as_str).map(normalize_asset) else { continue };
        let usd = is_fiat(&asset).then_some(total);
        out.push(Balance { asset, free, total, usd_value: usd });
    }
    out.sort_by(|a, b| a.asset.cmp(&b.asset));
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_clock_out_of_the_window_is_no_refusal() {
        let v = serde_json::json!({"code": -1021, "msg": "Timestamp for this request is outside of the recvWindow."});
        assert!(matches!(check_error(&v, "/api/v3/order"), Err(ConnectorError::NotSent(_))));
    }

    #[test]
    fn negative_codes_are_errors_and_signature_problems_are_auth() {
        assert!(check_error(&serde_json::json!({"code": -1022, "msg": "Signature invalid"}), "/order")
            .is_err_and(|e| matches!(e, ConnectorError::Auth(_))));
        assert!(check_error(&serde_json::json!({"code": -2010, "msg": "insufficient balance"}), "/order")
            .is_err_and(|e| matches!(e, ConnectorError::Rejected(_))));
        // A successful order body has no `code` at all.
        assert!(check_error(&serde_json::json!({"orderId": 1, "status": "FILLED"}), "/order").is_ok());
        // Some endpoints legitimately return code: 200.
        assert!(check_error(&serde_json::json!({"code": 200}), "/order").is_ok());
    }

    #[test]
    fn average_price_comes_from_the_quote_over_base_ratio() {
        let v: Value = serde_json::json!({
            "orderId": 28457, "clientOrderId": "pythia-3", "status": "FILLED",
            "executedQty": "0.50000000", "cummulativeQuoteQty": "16000.00000000"
        });
        let o = parse_order(&v, None, "BTC", "USDT").unwrap();
        assert_eq!(o.id, "28457", "the numeric id must not become 28457.0 or 2.8e4");
        assert_eq!(o.status, BrokerOrderStatus::Filled);
        assert_eq!(o.filled_qty, 0.5);
        assert_eq!(o.avg_price, Some(32000.0));
    }

    /// A FULL new-order response for a market buy: two fills, commission in
    /// the coin bought.
    #[test]
    fn a_market_buy_pays_commission_in_the_coin_it_bought() {
        let v: Value = serde_json::json!({
            "symbol": "BTCUSDT", "orderId": 28, "clientOrderId": "pythia-x-1", "status": "FILLED",
            "executedQty": "0.02000000", "cummulativeQuoteQty": "1200.00000000", "side": "BUY", "type": "MARKET",
            "fills": [
                {"price": "60000.00", "qty": "0.01500000", "commission": "0.00001500", "commissionAsset": "BTC"},
                {"price": "60000.00", "qty": "0.00500000", "commission": "0.00000500", "commissionAsset": "BTC"}
            ]
        });
        let o = parse_order(&v, None, "BTC", "USDT").unwrap();
        assert!((o.fee_base - 0.00002).abs() < 1e-15, "{}", o.fee_base);
        assert!((o.fee - 1.2).abs() < 1e-9, "0.00002 BTC at $60,000: {}", o.fee);
    }

    /// `GET /api/v3/myTrades` for a status poll: a sell paid in USDT and a
    /// trade paid in BNB, which this connector cannot price.
    #[test]
    fn trades_fold_quote_and_bnb_commission_apart() {
        let order: Value = serde_json::json!({
            "orderId": 7, "status": "FILLED", "executedQty": "2", "cummulativeQuoteQty": "300"
        });
        let trades: Value = serde_json::json!([
            {"orderId": 7, "price": "150", "qty": "1", "commission": "0.15", "commissionAsset": "USDT", "isBuyer": false},
            {"orderId": 7, "price": "150", "qty": "1", "commission": "0.0002", "commissionAsset": "BNB", "isBuyer": false}
        ]);
        let o = parse_order(&order, Some(&trades), "SOL", "USDT").unwrap();
        assert_eq!((o.fee, o.fee_base), (0.15, 0.0));
        assert_eq!(o.fee_unpriced, vec![("BNB".to_string(), 0.0002)]);
    }

    #[test]
    fn order_does_not_exist_means_the_order_never_arrived() {
        // How `CexConnector::send` reports Binance's HTTP 400 for -2013.
        let e = ConnectorError::Rejected(r#"/api/v3/order 400: {"code":-2013,"msg":"Order does not exist."}"#.into());
        assert!(is_no_such_order(&e));
        let e = check_error(&serde_json::json!({"code": -2013, "msg": "Order does not exist."}), "/api/v3/order").unwrap_err();
        assert!(is_no_such_order(&e));
        assert!(!is_no_such_order(&ConnectorError::Network("timeout".into())));
        assert!(!is_no_such_order(&ConnectorError::Rejected("insufficient balance (-2010)".into())));
    }

    #[test]
    fn an_unfilled_order_has_no_average_price() {
        let v: Value = serde_json::json!({
            "orderId": 1, "status": "NEW", "executedQty": "0", "cummulativeQuoteQty": "0"
        });
        let o = parse_order(&v, None, "BTC", "USDT").unwrap();
        assert_eq!(o.avg_price, None, "0/0 must not become NaN");
        assert!(!o.status.is_terminal());
    }

    #[test]
    fn a_stop_waits_at_its_price_and_carries_no_time_in_force() {
        let mut r = OrderRequest::market("BTC/USD", super::super::super::Side::Sell, 0.01);
        r.stop_price = Some(49_000.5);
        let p = order_params("BTCUSDT".into(), &r);
        let of = |k: &str| p.iter().find(|x| x.0 == k).map(|x| x.1.as_str());
        assert_eq!((of("type"), of("stopPrice"), of("side"), of("quantity")), (Some("STOP_LOSS"), Some("49000.5"), Some("SELL"), Some("0.01")));
        assert_eq!((of("price"), of("timeInForce")), (None, None), "Binance refuses fields the type does not have");
        r.stop_price = None;
        assert!(order_params("BTCUSDT".into(), &r).contains(&("type", "MARKET".into())));
    }

    #[test]
    fn statuses_map_and_unknown_stays_working() {
        assert_eq!(map_status("PARTIALLY_FILLED"), BrokerOrderStatus::PartiallyFilled);
        assert_eq!(map_status("EXPIRED_IN_MATCH"), BrokerOrderStatus::Expired);
        assert!(!map_status("SOMETHING_NEW").is_terminal());
    }

    #[test]
    fn a_stop_and_its_target_are_one_list_that_sells_at_the_market() {
        let mut r = OrderRequest::market("BTC/USD", super::super::super::Side::Sell, 0.01);
        r.client_order_id = Some("pythia-ab-ord_1b".into());
        let p = pair_params("BTCUSDT".into(), &r, 49_000.5, 52_000.0);
        let get = |k: &str| p.iter().find(|x| x.0 == k).map(|x| x.1.as_str());
        assert_eq!((get("side"), get("quantity"), get("listClientOrderId")), (Some("SELL"), Some("0.01"), Some("pythia-ab-ord_1b")));
        assert_eq!(get("aboveClientOrderId"), Some("pythia-ab-ord_1bt"));
        assert_eq!((get("aboveType"), get("aboveStopPrice")), (Some("TAKE_PROFIT"), Some("52000")));
        assert_eq!((get("belowType"), get("belowStopPrice")), (Some("STOP_LOSS"), Some("49000.5")));
        let v = serde_json::json!({ "orderListId": 27, "orders": [{ "orderId": 4 }, { "orderId": 5 }] });
        assert_eq!(pair_id(&v).unwrap(), "oco:27:4:5");
        assert!(matches!(pair_id(&serde_json::json!({ "orderListId": 27 })), Err(ConnectorError::Network(_))), "looked up, not sent again");
    }
}
