//! Kraken spot (`https://api.kraken.com`).
//!
//! Private endpoints are POST form-encoded, signed per [`sign::kraken_signature`].
//! Two Kraken quirks drive most of the code here:
//!
//! 1. Errors come back inside a **200** response, in an `error` array — an
//!    `EOrder:Insufficient funds` looks exactly like success at the HTTP layer.
//! 2. The nonce must strictly increase per key, and the calls must arrive in
//!    that order. One counter and one lock per key serve the whole program
//!    ([`lane`]): two signed calls at once (the free cash and the key's rights
//!    are read together) would otherwise sign the same millisecond or overtake
//!    each other, and Kraken refuses the second one.

use super::super::{
    num, pair_view, num_or0, sign, Balance, BrokerOrder, BrokerOrderStatus, ConnectorError, KeyRights, OrderRequest,
    OrderType, Side, SizeRules,
};
use super::{is_fiat, is_pair_cid, normalize_asset, CexConnector, PAIR_ID};
use serde_json::Value;
use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock};

const BASE: &str = "https://api.kraken.com";

/// The lane of one key: the last nonce it signed, behind a lock that is held
/// until Kraken has answered. Keys are told apart by a hash, so no second copy
/// of a key is kept.
type Lane = Arc<tokio::sync::Mutex<u64>>;

fn lane(key: &str) -> Lane {
    use std::hash::{Hash, Hasher};
    static LANES: OnceLock<Mutex<HashMap<u64, Lane>>> = OnceLock::new();
    let mut h = std::hash::DefaultHasher::new();
    key.trim().hash(&mut h);
    let lanes = LANES.get_or_init(Mutex::default);
    lanes.lock().unwrap_or_else(std::sync::PoisonError::into_inner).entry(h.finish()).or_default().clone()
}

/// The next nonce after `last`: the clock in milliseconds, or one more than
/// the last when the clock has not moved on (or went back).
fn next_nonce(last: &mut u64) -> u64 {
    let n = u64::try_from(sign::epoch_ms()).unwrap_or(0).max(*last + 1);
    *last = n;
    n
}

/// Sign and POST one private call in its key's lane. `body` builds the wire
/// body around the nonce, so the signed string and the body cannot diverge.
async fn in_lane(c: &CexConnector, endpoint: &str, kind: &str, body: impl FnOnce(u64) -> String) -> Result<Value, ConnectorError> {
    let lane = lane(&c.key);
    let mut last = lane.lock().await;
    let nonce = next_nonce(&mut last);
    post(c, endpoint, &nonce.to_string(), body(nonce), kind).await
}

/// How long one private call may hold its key's lane. An order, or taking one
/// back, keeps the full 15 seconds; a mere reading gets 5, so a stop or a sale
/// never waits long behind a slow look at the balance.
fn call_timeout(endpoint: &str) -> std::time::Duration {
    const ORDERS: [&str; 8] = ["AddOrder", "AddGroup", "AddOrderBatch", "EditOrder", "AmendOrder", "CancelOrder", "CancelOrderBatch", "CancelAll"];
    std::time::Duration::from_secs(if ORDERS.contains(&endpoint) { 15 } else { 5 })
}

/// POST a signed private endpoint. `params` must NOT contain the nonce: it is
/// prepended here.
async fn private(c: &CexConnector, endpoint: &str, params: &[(&str, String)]) -> Result<Value, ConnectorError> {
    in_lane(c, endpoint, "application/x-www-form-urlencoded", |nonce| {
        let mut all: Vec<(&str, String)> = vec![("nonce", nonce.to_string())];
        all.extend(params.iter().cloned());
        sign::form_encode(&all)
    })
    .await
}

async fn post(c: &CexConnector, endpoint: &str, nonce: &str, postdata: String, kind: &str) -> Result<Value, ConnectorError> {
    let path = format!("/0/private/{endpoint}");
    let signature = sign::kraken_signature(&c.secret, &path, nonce, &postdata)
        .map_err(ConnectorError::Auth)?;

    let rb = c
        .http
        .post(format!("{BASE}{path}"))
        .timeout(call_timeout(endpoint))
        .header("API-Key", c.key.trim())
        .header("API-Sign", signature)
        .header("content-type", kind)
        .body(postdata);

    let v = c.send(rb, endpoint).await?;
    check_error(&v, endpoint)?;
    Ok(v.get("result").cloned().unwrap_or(Value::Null))
}

/// Kraken reports failures in a 200 body. Anything in `error` is the real answer.
fn check_error(v: &Value, what: &str) -> Result<(), ConnectorError> {
    let Some(errs) = v.get("error").and_then(Value::as_array) else { return Ok(()) };
    if errs.is_empty() {
        return Ok(());
    }
    let msg = errs.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("; ");
    // EAPI:Invalid key / EGeneral:Permission denied are credential problems, not
    // order problems — the distinction drives what the UI tells the user to fix.
    if msg.contains("Invalid key") || msg.contains("Permission denied") || msg.contains("Invalid signature") {
        return Err(ConnectorError::Auth(format!("Kraken: {msg}")));
    }
    let text = format!("Kraken {what}: {msg}");
    // Too many calls, or a nonce out of order: this one was turned away
    // before anything was done, and says nothing about an order or a key
    // (<https://docs.kraken.com/exchange/guides/rest/ratelimits>).
    if msg.contains("Rate limit exceeded") || msg.contains("EService:Throttled") || msg.contains("Invalid nonce") {
        return Err(ConnectorError::NotSent(text));
    }
    if msg.contains("EService:") {
        return Err(ConnectorError::Network(text));
    }
    Err(ConnectorError::Rejected(text))
}

/// `pending`/`open` are live; `closed` means fully filled at Kraken (it has no
/// separate "partially filled" status — partials show as `open` with `vol_exec`).
fn map_status(s: &str) -> BrokerOrderStatus {
    match s {
        "closed" => BrokerOrderStatus::Filled,
        "canceled" => BrokerOrderStatus::Canceled,
        "expired" => BrokerOrderStatus::Expired,
        _ => BrokerOrderStatus::Working,
    }
}

/// <https://docs.kraken.com/api/docs/rest-api/get-ticker-information>
pub(super) fn quote_url(symbol: &str) -> String {
    format!("{BASE}/0/public/Ticker?pair={symbol}")
}

pub(super) async fn submit(c: &CexConnector, req: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
    if let (Some(stop), Some(target)) = (req.stop_price, req.target_price) {
        // The only endpoint here that takes no form.
        let mut body = pair_body(&c.exchange.symbol(&req.symbol), &req, stop, target);
        let result = in_lane(c, "AddGroup", "application/json", |nonce| {
            body["nonce"] = serde_json::json!(nonce);
            body.to_string()
        })
        .await
        .map_err(unsure_of_submit)?;
        return Ok(BrokerOrder::acknowledged(pair_id(&result)?, req.client_order_id));
    }
    let params = add_order_params(c.exchange.symbol(&req.symbol), &req);
    let result = private(c, "AddOrder", &params).await.map_err(unsure_of_submit)?;
    let txid = result
        .get("txid")
        .and_then(Value::as_array)
        .and_then(|a| a.first())
        .and_then(Value::as_str)
        .ok_or_else(|| ConnectorError::Network("Kraken accepted the order but returned no txid".into()))?;

    Ok(BrokerOrder::acknowledged(txid, req.client_order_id))
}

/// A stop and a target that cancel each other, an `oco` group: what one sells
/// is taken off the other. Both sell at the market once their price is there.
/// Each has an id of its own, made from ours
/// (<https://docs.kraken.com/api-reference/trading/add-group>, there since
/// 2026-12-17).
fn pair_body(pair: &str, req: &OrderRequest, stop: f64, target: f64) -> Value {
    let cid = req.client_order_id.as_deref().unwrap_or_default();
    let leg = |kind: &str, price: String, id: Option<String>| {
        let mut o = serde_json::json!({
            "ordertype": kind,
            "type": req.side.as_str(),
            "pair": pair,
            "volume": lot_volume(pair, req.qty),
            "price": price,
            "oflags": "fciq",
        });
        if let Some(id) = id {
            o["cl_ord_id"] = serde_json::json!(id);
        }
        o
    };
    let [a, b] = pair_cids(cid).map(|id| (!cid.trim().is_empty()).then_some(id));
    serde_json::json!({
        "group_type": "oco",
        "orders": [
            leg("stop-loss", limit_price(pair, Side::Buy, stop), a),
            leg("take-profit", limit_price(pair, Side::Sell, target), b),
        ],
    })
}

/// The ids the stop and the target of a pair are sent under.
fn pair_cids(cid: &str) -> [String; 2] {
    [cl_ord_id(cid), cl_ord_id(&format!("{cid}t"))]
}

fn pair_id(result: &Value) -> Result<String, ConnectorError> {
    let ids: Vec<&str> = result.get("order_ids").and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str).collect();
    match ids[..] {
        [a, b] => Ok(format!("{PAIR_ID}{a}:{b}")),
        _ => Err(ConnectorError::Network("Kraken answered without the ids of the two orders".into())),
    }
}

/// Kraken answers some failures of its own service in a 200 body. For a
/// submission those do not say whether the order arrived, so they are passed
/// on as "nobody knows" and looked up, not as a refusal.
fn unsure_of_submit(e: ConnectorError) -> ConnectorError {
    match e {
        ConnectorError::Rejected(m) if m.contains("EGeneral:Internal error") => ConnectorError::Network(m),
        e => e,
    }
}

/// The `cl_ord_id` an engine client id is sent as. Kraken takes a UUID, 32
/// hex characters or at most 18 free ones
/// (<https://docs.kraken.com/exchange/guides/general/clordid>); the engine's
/// id is longer, so its SHA-256 is cut to 32 hex characters. The same id
/// always gives the same value, which is what the lookup needs.
fn cl_ord_id(cid: &str) -> String {
    use sha2::{Digest, Sha256};
    Sha256::digest(cid.as_bytes()).iter().take(16).map(|b| format!("{b:02x}")).collect()
}

/// Look an order up by the client id it was sent under: first among the open
/// orders, then among the closed ones. Both take `cl_ord_id` as a filter
/// (<https://docs.kraken.com/api/docs/rest-api/get-open-orders>).
pub(super) async fn by_client_id(c: &CexConnector, cid: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
    if cid.trim().is_empty() {
        return Ok(None);
    }
    if !is_pair_cid(cid) {
        return find(c, &cl_ord_id(cid)).await;
    }
    // Kraken places both or none, so one that is missing answers for both.
    let [a, b] = pair_cids(cid);
    let Some(a) = find(c, &a).await? else { return Ok(None) };
    let Some(b) = find(c, &b).await? else {
        return Err(ConnectorError::Network("Kraken lists only one of the two orders so far".into()));
    };
    let id = format!("{PAIR_ID}{}:{}", a.id, b.id);
    Ok(Some(pair_view(id, Some(cid.to_string()), &[a, b])))
}

async fn find(c: &CexConnector, id: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
    for (endpoint, field) in [("OpenOrders", "open"), ("ClosedOrders", "closed")] {
        let result = private(c, endpoint, &[("cl_ord_id", id.to_string())]).await?;
        if let Some(o) = find_client_order(&result, field, id) {
            return Ok(Some(o));
        }
    }
    Ok(None)
}

/// The order in a `OpenOrders` / `ClosedOrders` answer that carries our id. An
/// order without the field, or with another id, is never taken for ours.
fn find_client_order(result: &Value, field: &str, id: &str) -> Option<BrokerOrder> {
    result
        .get(field)?
        .as_object()?
        .iter()
        .find(|(_, o)| o.get("cl_ord_id").and_then(Value::as_str) == Some(id))
        .map(|(txid, o)| parse_order(txid, o))
}

/// The account's fees on one pair (`TradeVolume`, read-only; without the
/// pair Kraken leaves the fees out).
pub(super) async fn trade_volume(c: &CexConnector, pair: &str) -> Result<Value, ConnectorError> {
    private(c, "TradeVolume", &[("pair", pair.to_string())]).await
}

/// `GetApiKeyInfo` (<https://docs.kraken.com/api-reference/account-data/get-api-key-info>).
pub(super) async fn key_rights(c: &CexConnector) -> Result<KeyRights, ConnectorError> {
    Ok(super::rights::kraken(&private(c, "GetApiKeyInfo", &[]).await?))
}

/// What Kraken's public `AssetPairs` says about one pair Chartaurus trades:
/// the decimals an order volume may have (`lot_decimals`) and the smallest
/// volume it accepts (`ordermin`, in the base coin) and the decimals a limit
/// price may have (`pair_decimals`). Read from
/// <https://api.kraken.com/0/public/AssetPairs> on 2026-10-22. Kraken also
/// has a `costmin` of 0.5 USD on every one of them.
///
/// Newer listings (most memecoins) take only 5 decimals: a volume with 8 is
/// refused there, so an order for PEPE or BONK sized to the satoshi never
/// goes through. Prices are the same: BTC takes 1 decimal, PEPE 9.
const PAIRS: &[(&str, u32, f64, u32)] = &[
    ("XBTUSD", 8, 0.00006, 1),
    ("ETHUSD", 8, 0.002, 2),
    ("SOLUSD", 8, 0.05, 2),
    ("XRPUSD", 8, 4.0, 5),
    ("XDGUSD", 8, 50.0, 7),
    ("ADAUSD", 8, 20.0, 6),
    ("AVAXUSD", 8, 0.5, 3),
    ("LINKUSD", 8, 0.35, 5),
    ("LTCUSD", 8, 0.08, 2),
    ("DOTUSD", 8, 3.9, 4),
    ("BCHUSD", 8, 0.018, 2),
    ("TRXUSD", 8, 16.0, 6),
    ("SUIUSD", 5, 5.0, 4),
    ("NEARUSD", 8, 1.0, 4),
    ("ATOMUSD", 8, 3.0, 4),
    ("UNIUSD", 8, 0.7, 4),
    ("AAVEUSD", 8, 0.03, 2),
    ("XLMUSD", 8, 25.0, 6),
    ("PEPEUSD", 5, 1_100_000.0, 9),
    ("FILUSD", 8, 5.0, 3),
    ("ARBUSD", 5, 25.0, 4),
    ("BATUSD", 8, 50.0, 5),
    ("BONKUSD", 5, 1_300_000.0, 9),
    ("CRVUSD", 8, 15.0, 5),
    ("GRTUSD", 8, 170.0, 5),
    ("LDOUSD", 8, 11.0, 3),
    ("ONDOUSD", 5, 10.0, 5),
    ("POLUSD", 5, 50.0, 5),
    ("RENDERUSD", 5, 2.5, 3),
    ("SHIBUSD", 5, 770_000.0, 9),
    ("SUSHIUSD", 8, 20.0, 4),
    ("TRUMPUSD", 5, 2.5, 3),
    ("WIFUSD", 5, 20.0, 4),
    ("XTZUSD", 8, 13.0, 5),
    ("YFIUSD", 8, 0.0022, 1),
    // The euro pairs of the same coins, read on 2026-12-23 (`costmin` 0.45 EUR).
    ("XBTEUR", 8, 0.00006, 1),
    ("ETHEUR", 8, 0.002, 2),
    ("SOLEUR", 8, 0.05, 2),
    ("XRPEUR", 8, 4.0, 5),
    ("XDGEUR", 8, 50.0, 7),
    ("ADAEUR", 8, 20.0, 6),
    ("AVAXEUR", 8, 0.5, 3),
    ("LINKEUR", 8, 0.35, 5),
    ("LTCEUR", 8, 0.08, 2),
    ("DOTEUR", 8, 3.9, 4),
    ("BCHEUR", 8, 0.018, 2),
    ("TRXEUR", 8, 16.0, 6),
    ("SUIEUR", 5, 5.0, 4),
    ("NEAREUR", 8, 1.0, 4),
    ("ATOMEUR", 8, 4.0, 4),
    ("UNIEUR", 8, 0.7, 4),
    ("AAVEEUR", 8, 0.03, 2),
    ("XLMEUR", 8, 25.0, 6),
    ("PEPEEUR", 5, 1_100_000.0, 9),
    ("FILEUR", 8, 10.0, 4),
    ("ARBEUR", 5, 40.0, 4),
    ("BATEUR", 8, 70.0, 5),
    ("BONKEUR", 5, 2_500_000.0, 9),
    ("CRVEUR", 8, 15.0, 5),
    ("GRTEUR", 8, 300.0, 5),
    ("LDOEUR", 8, 20.0, 4),
    ("ONDOEUR", 5, 17.0, 5),
    ("POLEUR", 5, 60.0, 5),
    ("RENDEREUR", 5, 2.5, 3),
    ("SHIBEUR", 5, 770_000.0, 9),
    ("SUSHIEUR", 8, 30.0, 4),
    ("TRUMPEUR", 5, 6.0, 4),
    ("WIFEUR", 5, 35.0, 4),
    ("XTZEUR", 8, 20.0, 5),
    ("YFIEUR", 8, 0.003, 0),
];

/// Kraken's smallest order value on every USD pair, in USD (`costmin`).
pub const COST_MIN_USD: f64 = 0.5;

/// Volume decimals for a pair not in [`PAIRS`]: 5, what most Kraken USD
/// pairs take (477 of 680 on 2026-10-22). A volume rounded to 5 is accepted
/// on a pair that allows 8; the other way round it is refused.
const DEFAULT_LOT_DECIMALS: u32 = 5;

/// (`lot_decimals`, `ordermin`) of a Kraken pair (`XBTUSD`), if known.
pub fn pair_limits(pair: &str) -> Option<(u32, f64)> {
    PAIRS.iter().find(|(p, ..)| *p == pair).map(|(_, d, m, _)| (*d, *m))
}

/// Price decimals for a pair not in [`PAIRS`]: 5, what most Kraken USD pairs
/// take (277 of 680 on 2026-10-22).
const DEFAULT_PRICE_DECIMALS: u32 = 5;

/// The limit-price decimals Kraken accepts on `pair`.
pub fn price_decimals(pair: &str) -> u32 {
    PAIRS.iter().find(|(p, ..)| *p == pair).map_or(DEFAULT_PRICE_DECIMALS, |l| l.3)
}

/// A limit price on the pair's price grid, rounded away from crossing: a buy
/// down, a sell up, so the order never pays more (or takes less) than the
/// engine asked for. Kraken refuses a price with more decimals than the pair has.
pub fn limit_price(pair: &str, side: Side, px: f64) -> String {
    let d = price_decimals(pair);
    let f = 10f64.powi(d as i32);
    // A hair of slack so a price that already sits on the grid is kept.
    let v = match side {
        Side::Buy => ((px * f) + 1e-6).floor() / f,
        Side::Sell => ((px * f) - 1e-6).ceil() / f,
    };
    sign::trim_decimals(v.max(0.0), d as usize)
}

/// The smallest volume and value on `pair` as Kraken's public list has them
/// now, in the steps this file rounds a volume to
/// (<https://docs.kraken.com/api/docs/rest-api/get-tradable-asset-pairs>).
pub(super) async fn size_rules(c: &CexConnector, pair: &str) -> Result<SizeRules, ConnectorError> {
    let url = format!("{BASE}/0/public/AssetPairs?pair={pair}");
    let v = c.send(c.http.get(url).timeout(std::time::Duration::from_secs(5)), "AssetPairs").await?;
    check_error(&v, "AssetPairs")?;
    read_size_rules(pair, &v).ok_or_else(|| ConnectorError::Network(format!("Kraken names no smallest order for {pair}")))
}

fn read_size_rules(pair: &str, v: &Value) -> Option<SizeRules> {
    let p = v.get("result")?.as_object()?.values().next()?;
    Some(SizeRules {
        step: 10f64.powi(-(lot_decimals(pair) as i32)),
        min_qty: num(p.get("ordermin")).filter(|x| *x > 0.0)?,
        min_value: num(p.get("costmin")).unwrap_or(0.0),
    })
}

/// The volume decimals Kraken accepts on `pair`.
pub fn lot_decimals(pair: &str) -> u32 {
    pair_limits(pair).map_or(DEFAULT_LOT_DECIMALS, |l| l.0)
}

/// `qty` rounded down to the pair's volume decimals: never more than was
/// asked for, so a sale of the whole holding never asks for coins the
/// account does not have. A hair of float noise is forgiven first, so
/// 0.3 stays 0.3 and does not become 0.29999.
pub fn lot_volume(pair: &str, qty: f64) -> String {
    let d = lot_decimals(pair) as usize;
    let f = 10f64.powi(d as i32);
    let v = ((qty * f) + 1e-6).floor() / f;
    sign::trim_decimals(v.max(0.0), d)
}

/// The `AddOrder` form for one order on Kraken's `pair`.
fn add_order_params(pair: String, req: &OrderRequest) -> Vec<(&'static str, String)> {
    let volume = lot_volume(&pair, req.qty);
    // `stop-loss` sells at the market once the last price is at `price`, its
    // trigger. That is rounded down, never nearer to the market.
    let (kind, price) = match (req.stop_price, req.order_type) {
        (Some(p), _) => ("stop-loss", Some(limit_price(&pair, Side::Buy, p))),
        (None, OrderType::Limit) => ("limit", req.limit_price.map(|p| limit_price(&pair, req.side, p))),
        (None, OrderType::Market) => ("market", None),
    };
    let mut params: Vec<(&'static str, String)> = vec![
        ("ordertype", kind.into()),
        ("pair", pair),
        ("type", req.side.as_str().to_string()),
        ("volume", volume),
    ];
    params.extend(price.map(|p| ("price", p)));
    // Fee currency: Kraken's default is the quote currency on a buy and the
    // BASE coin on a sell ("fcib prefer fee in base currency (default if
    // selling)", <https://docs.kraken.com/api/docs/rest-api/add-order>). A
    // sell would then need more coin than it sells, and an exit of the whole
    // position could never go through. Pin the quote currency on both sides.
    params.push(("oflags", "fciq".into()));
    // Our own id, so an order whose answer is lost can be looked up.
    if let Some(cid) = req.client_order_id.as_deref().filter(|s| !s.trim().is_empty()) {
        params.push(("cl_ord_id", cl_ord_id(cid)));
    }
    params
}

pub(super) async fn status(c: &CexConnector, txid: &str) -> Result<BrokerOrder, ConnectorError> {
    let pair = txid.strip_prefix(PAIR_ID);
    let ids: Vec<&str> = pair.unwrap_or(txid).split(':').collect();
    let result = private(c, "QueryOrders", &[("txid", ids.join(","))]).await?;
    let one = |id: &&str| result.get(*id).map(|o| parse_order(id, o)).ok_or_else(|| ConnectorError::Rejected(format!("Kraken has no order {id}")));
    let mut found = ids.iter().map(one).collect::<Result<Vec<_>, _>>()?;
    Ok(if pair.is_some() { pair_view(txid.to_string(), None, &found) } else { found.remove(0) })
}

/// One order of `QueryOrders`
/// (<https://docs.kraken.com/api/docs/rest-api/get-orders-info>): `fee` is
/// the "Total fee (quote currency)" and `price` the "Average price". Orders
/// from Chartaurus carry `fciq`, so the fee was also charged in the quote
/// currency. An order with `fcib` in its `oflags` (placed elsewhere, or
/// before the pin) paid its fee in the base coin: the same value, taken as
/// coins at the average price.
fn parse_order(txid: &str, o: &Value) -> BrokerOrder {
    let raw = o.get("status").and_then(Value::as_str).unwrap_or("unknown").to_string();
    let exec = num_or0(o.get("vol_exec"));
    let mut st = map_status(&raw);
    // A resting order with some volume done is a partial fill; Kraken only says
    // "open", so infer it from vol_exec or the engine never books the partial.
    if st == BrokerOrderStatus::Working && exec > 0.0 {
        st = BrokerOrderStatus::PartiallyFilled;
    }
    // A cancel that caught a partial still filled that much — keep the quantity.
    let avg_price = num(o.get("price")).filter(|p| *p > 0.0);
    let fee = num_or0(o.get("fee"));
    let in_base = o
        .get("oflags")
        .and_then(Value::as_str)
        .is_some_and(|f| f.split(',').any(|x| x.trim() == "fcib"));
    BrokerOrder {
        id: txid.to_string(),
        client_order_id: None,
        status: st,
        filled_qty: exec,
        avg_price,
        fee,
        fee_base: match avg_price {
            Some(p) if in_base => fee / p,
            _ => 0.0,
        },
        fee_unpriced: Vec::new(),
        raw_status: raw,
    }
}

pub(super) async fn cancel(c: &CexConnector, txid: &str) -> Result<(), ConnectorError> {
    // Of a pair, cancelling one takes the other along.
    for id in txid.strip_prefix(PAIR_ID).unwrap_or(txid).split(':') {
        match private(c, "CancelOrder", &[("txid", id.to_string())]).await {
            Ok(_) => return Ok(()),
            // Already gone is the outcome we wanted.
            Err(ConnectorError::Rejected(m)) if m.contains("Unknown order") => {}
            Err(e) => return Err(e),
        }
    }
    Ok(())
}

pub(super) async fn balances(c: &CexConnector) -> Result<Vec<Balance>, ConnectorError> {
    // BalanceEx splits free vs. held-in-orders; plain Balance does not. Prefer
    // it, but fall back so an older key permission set still works.
    let result = match private(c, "BalanceEx", &[]).await {
        Ok(v) => v,
        Err(_) => private(c, "Balance", &[]).await?,
    };
    let Some(map) = result.as_object() else { return Ok(vec![]) };

    let mut out = Vec::new();
    for (code, v) in map {
        let (total, hold) = match v {
            // BalanceEx shape
            Value::Object(_) => (num_or0(v.get("balance")), num_or0(v.get("hold_trade"))),
            // Balance shape: a bare string amount
            _ => (num_or0(Some(v)), 0.0),
        };
        if total <= 0.0 {
            continue;
        }
        let asset = normalize_asset(code);
        let usd = is_fiat(&asset).then_some(total);
        out.push(Balance { asset, free: (total - hold).max(0.0), total, usd_value: usd });
    }
    out.sort_by(|a, b| a.asset.cmp(&b.asset));
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Twenty signed calls of one key at once each get their own nonce, in
    /// the order they go out, and the next one waits for the one before.
    #[tokio::test]
    async fn one_key_signs_one_rising_nonce_at_a_time() {
        let key = "nonce-test-key";
        let sent = Arc::new(Mutex::new(Vec::new()));
        let mut tasks = Vec::new();
        for _ in 0..20 {
            let sent = sent.clone();
            tasks.push(tokio::spawn(async move {
                let lane = lane(key);
                let mut last = lane.lock().await;
                let n = next_nonce(&mut last);
                sent.lock().unwrap().push(n);
                tokio::task::yield_now().await;
                sent.lock().unwrap().push(n);
            }));
        }
        for t in tasks {
            t.await.unwrap();
        }
        let sent = sent.lock().unwrap();
        for pair in sent.chunks(2) {
            assert_eq!(pair[0], pair[1], "no call starts before the one before has its answer: {sent:?}");
        }
        assert!(sent.chunks(2).map(|p| p[0]).collect::<Vec<_>>().windows(2).all(|w| w[1] > w[0]), "strictly rising: {sent:?}");
        assert!(Arc::ptr_eq(&lane(" nonce-test-key "), &lane(key)), "one lane per key");
        assert!(!Arc::ptr_eq(&lane("another key"), &lane(key)));
        let mut last = u64::MAX - 1;
        assert_eq!(next_nonce(&mut last), u64::MAX, "a clock behind the last nonce never goes back");
    }

    /// A reading holds the key's lane 5 seconds at most, an order 15.
    #[test]
    fn a_reading_never_holds_an_order_up_for_long() {
        for read in ["Balance", "BalanceEx", "QueryOrders", "GetApiKeyInfo", "TradeVolume"] {
            assert_eq!(call_timeout(read).as_secs(), 5, "{read}");
        }
        for order in ["AddOrder", "AddGroup", "CancelOrder"] {
            assert_eq!(call_timeout(order).as_secs(), 15, "{order}");
        }
    }

    /// A nonce out of order was turned away before Kraken looked at it: no
    /// refusal of an order, and no answer about what a key may do.
    #[test]
    fn an_invalid_nonce_is_not_sent() {
        let e = check_error(&serde_json::json!({"error": ["EAPI:Invalid nonce"]}), "GetApiKeyInfo").unwrap_err();
        assert!(matches!(e, ConnectorError::NotSent(_)) && e.is_transient(), "{e:?}");
    }

    #[test]
    fn a_200_with_an_error_array_is_a_failure() {
        let v: Value = serde_json::json!({"error": ["EOrder:Insufficient funds"], "result": {}});
        let e = check_error(&v, "AddOrder").unwrap_err();
        assert!(matches!(e, ConnectorError::Rejected(_)));
        assert!(e.to_string().contains("Insufficient funds"));
    }

    #[test]
    fn credential_errors_are_reported_as_auth_failures() {
        let v: Value = serde_json::json!({"error": ["EAPI:Invalid key"]});
        assert!(matches!(check_error(&v, "Balance"), Err(ConnectorError::Auth(_))));
    }

    #[test]
    fn an_order_is_found_by_our_id_and_a_strangers_never_is() {
        let id = cl_ord_id("pythia-ab12cd34-ord_7");
        assert!(id.len() == 32 && id.chars().all(|c| c.is_ascii_hexdigit()), "{id}");
        assert_ne!(id, cl_ord_id("pythia-ab12cd34-ord_8"));
        let o = |cid: Option<&str>| {
            let mut v = serde_json::json!({"status": "closed", "vol_exec": "0.5", "price": "100.0", "fee": "0.1", "oflags": "fciq"});
            if let Some(c) = cid {
                v["cl_ord_id"] = c.into();
            }
            v
        };
        let v = serde_json::json!({"closed": {"OTHER": o(None), "ELSE": o(Some("x")), "OURS": o(Some(&id))}, "count": 3});
        let found = find_client_order(&v, "closed", &id).unwrap();
        assert_eq!((found.id.as_str(), found.filled_qty, found.status), ("OURS", 0.5, BrokerOrderStatus::Filled));
        // An answer that ignored the filter is not mistaken for our order.
        assert!(find_client_order(&serde_json::json!({"closed": {"OTHER": o(None)}}), "closed", &id).is_none());
        assert!(find_client_order(&serde_json::json!({}), "open", &id).is_none());
    }

    #[test]
    fn a_service_timeout_on_submit_is_unknown_and_a_refusal_stays_one() {
        let e = |m: &str| unsure_of_submit(check_error(&serde_json::json!({ "error": [m] }), "AddOrder").unwrap_err());
        for m in ["EService:Timeout", "EService:Deadline elapsed", "EGeneral:Internal error"] {
            assert!(matches!(e(m), ConnectorError::Network(_)), "{m}");
        }
        assert!(matches!(e("EOrder:Insufficient funds"), ConnectorError::Rejected(_)));
    }

    #[test]
    fn an_empty_error_array_is_success() {
        let v: Value = serde_json::json!({"error": [], "result": {"txid": ["OU22CG"]}});
        assert!(check_error(&v, "AddOrder").is_ok());
    }

    #[test]
    fn open_with_executed_volume_is_a_partial_fill() {
        // Kraken has no partially_filled status, so it must be inferred.
        assert_eq!(map_status("open"), BrokerOrderStatus::Working);
        assert_eq!(map_status("closed"), BrokerOrderStatus::Filled);
        assert_eq!(map_status("canceled"), BrokerOrderStatus::Canceled);
        assert!(!map_status("pending").is_terminal());
    }

    #[test]
    fn the_smallest_order_is_read_from_the_public_list() {
        // As the list answered on 2026-12-29.
        let v = serde_json::json!({"error": [], "result": {"XXBTZUSD": {"lot_decimals": 8, "ordermin": "0.00006", "costmin": "0.5"}}});
        assert_eq!(read_size_rules("XBTUSD", &v), Some(SizeRules { step: 1e-8, min_qty: 0.00006, min_value: 0.5 }));
        assert_eq!(read_size_rules("XBTUSD", &serde_json::json!({"error": [], "result": {}})), None);
    }

    /// Kraken's AssetPairs (2026-10-22): PEPE, BONK and SHIB take 5 volume
    /// decimals, BTC and NEAR 8. A volume with more decimals than the pair
    /// allows is refused, so the order is rounded down to the pair's lot.
    #[test]
    fn the_volume_is_rounded_down_to_the_pairs_lot_decimals() {
        assert_eq!(lot_decimals("PEPEUSD"), 5);
        assert_eq!(lot_decimals("BONKUSD"), 5);
        assert_eq!(lot_decimals("SHIBUSD"), 5);
        assert_eq!(lot_decimals("XBTUSD"), 8);
        assert_eq!(lot_decimals("NEARUSD"), 8);
        assert_eq!(lot_decimals("NEWCOINUSD"), 5, "an unknown pair gets the decimals most pairs take");
        assert_eq!(pair_limits("PEPEUSD"), Some((5, 1_100_000.0)));
        assert_eq!(pair_limits("XBTUSD"), Some((8, 0.00006)));

        let order = |pair: &str, qty: f64| {
            let req = OrderRequest::market("X/USD", super::super::super::Side::Sell, qty);
            let p = add_order_params(pair.into(), &req);
            p.iter().find(|(k, _)| *k == "volume").unwrap().1.clone()
        };
        assert_eq!(order("PEPEUSD", 2_345_678.123456789), "2345678.12345");
        assert_eq!(order("BONKUSD", 1_300_000.999999), "1300000.99999", "rounded down, never up");
        assert_eq!(order("SHIBUSD", 770_000.0), "770000");
        assert_eq!(order("XBTUSD", 0.00123456789), "0.00123456");
        assert_eq!(order("NEARUSD", 12.3456789012), "12.3456789");
        assert_eq!(order("NEARUSD", 0.3), "0.3", "float noise does not cost a lot");
        // Every pair in the table is one Chartaurus trades and has a real lot size.
        for (pair, d, min, pd) in PAIRS {
            assert!(*d == 5 || *d == 8, "{pair}");
            assert!(*min > 0.0, "{pair}");
            assert!((0..=10).contains(pd), "{pair}");
            let dollars = pair.replace("EUR", "USD");
            assert!(crate::coins::by_kraken_key(&dollars).is_some(), "{pair} is a coin Chartaurus knows");
            assert!(pair_limits(&dollars).is_some() && pair_limits(&pair.replace("USD", "EUR")).is_some(), "{pair} in both currencies");
        }
        assert_eq!(PAIRS.iter().map(|p| p.0).collect::<std::collections::HashSet<_>>().len(), PAIRS.len(), "each pair once");
    }

    /// Kraken's AssetPairs (2026-10-22): BTC prices take 1 decimal, ETH 2,
    /// PEPE 9. A limit with more is refused ("price can only be specified up
    /// to N decimals"), so it goes on the pair's grid, away from crossing.
    #[test]
    fn a_limit_price_goes_on_the_pairs_grid_away_from_crossing() {
        use super::super::super::Side::{Buy, Sell};
        assert_eq!(price_decimals("XBTUSD"), 1);
        assert_eq!(price_decimals("PEPEUSD"), 9);
        assert_eq!(price_decimals("NEWCOINUSD"), 5);
        let price = |pair: &str, side, px: f64| {
            let mut req = OrderRequest::market("X/USD", side, 1.0);
            req.order_type = OrderType::Limit;
            req.limit_price = Some(px);
            let p = add_order_params(pair.into(), &req);
            p.iter().find(|(k, _)| *k == "price").unwrap().1.clone()
        };
        assert_eq!(price("XBTUSD", Buy, 67_123.456789), "67123.4", "a buy never pays more");
        assert_eq!(price("XBTUSD", Sell, 67_123.456789), "67123.5", "a sell never takes less");
        assert_eq!(price("ETHUSD", Buy, 2_500.0), "2500");
        assert_eq!(price("ETHUSD", Sell, 2_500.1), "2500.1", "a price on the grid stays");
        assert_eq!(price("PEPEUSD", Buy, 0.0000123456789), "0.000012345");
        assert_eq!(price("SOLUSD", Sell, 150.001), "150.01");
        // A market order carries no price.
        let req = OrderRequest::market("BTC/USD", Buy, 0.01);
        assert!(add_order_params("XBTUSD".into(), &req).iter().all(|(k, _)| *k != "price"));
    }

    #[test]
    fn every_order_asks_for_its_fee_in_the_quote_currency() {
        for side in [super::super::super::Side::Buy, super::super::super::Side::Sell] {
            let req = OrderRequest::market("BTC/USD", side, 0.01);
            let p = add_order_params("XBTUSD".into(), &req);
            assert!(p.contains(&("oflags", "fciq".to_string())), "{side:?}: {p:?}");
        }
    }

    /// QueryOrders reports `fee` in the quote currency. With `fciq` that is
    /// money; an order carrying `fcib` paid the same value in coins.
    #[test]
    fn a_fee_in_the_quote_currency_takes_no_coins_and_fcib_does() {
        let quote: Value = serde_json::json!({
            "status": "closed", "vol_exec": "0.01000000", "price": "60000.0", "fee": "1.56000", "oflags": "fciq"
        });
        let o = parse_order("OABC", &quote);
        assert_eq!((o.fee, o.fee_base), (1.56, 0.0));
        assert_eq!(o.status, BrokerOrderStatus::Filled);

        let base: Value = serde_json::json!({
            "status": "closed", "vol_exec": "0.01000000", "price": "60000.0", "fee": "1.56000", "oflags": "fcib,post"
        });
        let o = parse_order("OABD", &base);
        assert_eq!(o.fee, 1.56);
        assert!((o.fee_base - 0.000026).abs() < 1e-12, "{}", o.fee_base);
    }

    #[test]
    fn a_stop_is_a_stop_loss_with_its_trigger_as_the_price() {
        let mut r = OrderRequest::market("BTC/USD", Side::Sell, 0.01);
        r.stop_price = Some(49_000.57);
        let p = add_order_params("XBTUSD".into(), &r);
        let of = |k: &str| p.iter().find(|x| x.0 == k).map(|x| x.1.as_str());
        assert_eq!((of("ordertype"), of("price"), of("type")), (Some("stop-loss"), Some("49000.5"), Some("sell")));
        r.stop_price = None;
        assert!(!add_order_params("XBTUSD".into(), &r).iter().any(|x| x.0 == "price"), "a market order has no price");
    }

    #[test]
    fn balance_ex_splits_free_from_held() {
        let result: Value = serde_json::json!({
            "XXBT": {"balance": "0.5", "hold_trade": "0.1"},
            "ZUSD": {"balance": "1000.0", "hold_trade": "0"},
            "ETH":  {"balance": "0",   "hold_trade": "0"}
        });
        let map = result.as_object().unwrap();
        let mut out: Vec<Balance> = Vec::new();
        for (code, v) in map {
            let (total, hold) = (num_or0(v.get("balance")), num_or0(v.get("hold_trade")));
            if total <= 0.0 {
                continue;
            }
            let asset = normalize_asset(code);
            let usd = is_fiat(&asset).then_some(total);
            out.push(Balance { asset, free: (total - hold).max(0.0), total, usd_value: usd });
        }
        out.sort_by(|a, b| a.asset.cmp(&b.asset));

        assert_eq!(out.len(), 2, "zero balances are dropped");
        assert_eq!(out[0].asset, "BTC");
        assert_eq!(out[0].free, 0.4);
        assert_eq!(out[0].total, 0.5);
        assert_eq!(out[0].usd_value, None, "BTC is priced by the wallet layer, not here");
        assert_eq!(out[1].asset, "USD");
        assert_eq!(out[1].usd_value, Some(1000.0));
    }

    #[test]
    fn a_stop_and_its_target_are_one_group_with_an_id_each() {
        let mut r = OrderRequest::market("BTC/USD", Side::Sell, 0.01);
        r.client_order_id = Some("pythia-ab-ord_1b".into());
        let b = pair_body("XBTUSD", &r, 49_000.57, 52_000.01);
        assert_eq!(b["group_type"], "oco");
        let (stop, target) = (&b["orders"][0], &b["orders"][1]);
        assert_eq!((&stop["ordertype"], &stop["price"]), (&"stop-loss".into(), &"49000.5".into()));
        assert_eq!((&target["ordertype"], &target["price"]), (&"take-profit".into(), &"52000.1".into()));
        for o in [stop, target] {
            assert_eq!((&o["type"], &o["volume"], &o["pair"], &o["oflags"]), (&"sell".into(), &"0.01".into(), &"XBTUSD".into(), &"fciq".into()));
        }
        let ids = pair_cids("pythia-ab-ord_1b");
        assert_eq!((stop["cl_ord_id"].as_str(), target["cl_ord_id"].as_str()), (Some(&ids[0][..]), Some(&ids[1][..])));
        assert_ne!(ids[0], ids[1]);
        assert_eq!(pair_id(&serde_json::json!({ "group_id": "G", "order_ids": ["OA-1", "OB-2"] })).unwrap(), "oco:OA-1:OB-2");
        assert!(matches!(pair_id(&serde_json::json!({ "group_id": "G" })), Err(ConnectorError::Network(_))));
    }

    #[test]
    fn too_many_calls_say_nothing_about_an_order() {
        let e = |m: &str| check_error(&serde_json::json!({ "error": [m] }), "OpenOrders").unwrap_err();
        for m in ["EAPI:Rate limit exceeded", "EService:Throttled: 1771", "EService:Unavailable", "EService:Timeout"] {
            assert!(e(m).is_transient(), "{m}");
        }
        // Of a submission: turned away for sure, or nobody knows.
        assert!(matches!(e("EOrder:Rate limit exceeded"), ConnectorError::NotSent(_)));
        assert!(matches!(e("EService:Unavailable"), ConnectorError::Network(_)));
        assert!(matches!(e("EOrder:Insufficient funds"), ConnectorError::Rejected(_)));
    }
}
