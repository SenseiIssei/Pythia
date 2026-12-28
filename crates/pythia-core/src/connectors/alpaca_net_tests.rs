//! The Alpaca connector against a local server that answers what a broken
//! network or a broken venue can answer.

use super::*;
use std::sync::Arc;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

/// A server that answers every request with `reply(path)`, written raw, and
/// then closes the connection. Returns its base address and the paths asked.
pub(super) async fn serve(reply: impl Fn(&str) -> String + Send + Sync + 'static) -> (String, Arc<Mutex<Vec<String>>>) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let base = format!("http://{}", listener.local_addr().unwrap());
    let asked: Arc<Mutex<Vec<String>>> = Default::default();
    let (reply, seen) = (Arc::new(reply), asked.clone());
    tokio::spawn(async move {
        loop {
            let Ok((mut sock, _)) = listener.accept().await else { return };
            let (reply, seen) = (reply.clone(), seen.clone());
            tokio::spawn(async move {
                let mut buf = Vec::new();
                let mut chunk = [0u8; 4096];
                while !buf.windows(4).any(|w| w == b"\r\n\r\n") {
                    match sock.read(&mut chunk).await {
                        Ok(0) | Err(_) => return,
                        Ok(n) => buf.extend_from_slice(&chunk[..n]),
                    }
                }
                let head = String::from_utf8_lossy(&buf).to_string();
                let line = head.lines().next().unwrap_or_default();
                let path = line.split(' ').nth(1).unwrap_or_default().to_string();
                seen.lock().unwrap().push(format!("{} {path}", line.split(' ').next().unwrap_or_default()));
                let _ = sock.write_all(reply(&path).as_bytes()).await;
                let _ = sock.shutdown().await;
            });
        }
    });
    (base, asked)
}

pub(super) fn http(code: u16, body: &str) -> String {
    format!("HTTP/1.1 {code} X\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{body}", body.len())
}

/// Says 400 bytes are coming, sends 10 and hangs up.
fn cut(code: u16) -> String {
    format!("HTTP/1.1 {code} X\r\ncontent-type: application/json\r\ncontent-length: 400\r\nconnection: close\r\n\r\n[{{\"symbol\"")
}

pub(super) fn conn(base: &str) -> AlpacaConnector {
    AlpacaConnector::new(Some("k".into()), Some("s".into()), true).at_base(base)
}

fn network(r: Result<impl std::fmt::Debug, ConnectorError>) -> bool {
    matches!(r, Err(ConnectorError::Network(_)))
}

#[tokio::test]
async fn an_empty_success_is_a_network_error_not_an_empty_account() {
    let (base, _) = serve(|_| http(200, "")).await;
    let c = conn(&base);
    // Before: no positions, no orders, flat in AAPL. An exit would then be
    // refused as a short, and a reconcile would forget a real holding.
    assert!(network(c.positions().await), "positions");
    assert!(network(c.open_orders().await), "open orders");
    assert!(network(c.position_qty("AAPL").await), "one position");
    assert!(network(c.account().await), "account");
}

#[tokio::test]
async fn a_cut_off_success_is_a_network_error() {
    let (base, _) = serve(|_| cut(200)).await;
    let c = conn(&base);
    assert!(network(c.positions().await), "positions");
    assert!(network(c.position_qty("AAPL").await), "one position");
    assert!(network(c.open_orders().await), "open orders");
}

#[tokio::test]
async fn a_list_that_is_no_list_is_not_an_empty_list() {
    let (base, _) = serve(|_| http(200, r#"{"message":"maintenance"}"#)).await;
    let c = conn(&base);
    assert!(network(c.positions().await));
    assert!(network(c.open_orders().await));
    assert!(network(c.open_crypto_orders().await));
}

#[tokio::test]
async fn a_cancel_may_answer_empty_and_a_missing_position_is_flat() {
    let (base, _) = serve(|path| match path {
        p if p.starts_with("/v2/positions/") => http(404, r#"{"code":40410000,"message":"position does not exist"}"#),
        "/v2/orders" => http(200, ""),
        _ => http(204, ""),
    })
    .await;
    let c = conn(&base);
    assert!(c.cancel_order("abc", "AAPL").await.is_ok());
    assert!(c.cancel_all_orders().await.is_ok());
    assert_eq!(c.position_qty("AAPL").await.unwrap(), 0.0, "a 404 is an answer: no position");
}

fn account(cash: &str, bp: &str) -> String {
    format!(r#"{{"status":"ACTIVE","currency":"USD","cash":"{cash}","buying_power":"{bp}","equity":"{cash}","multiplier":"4"}}"#)
}

#[tokio::test]
async fn money_in_a_resting_buy_is_not_free_on_a_margin_account() {
    // Margin: 1,000 cash, 4,000 buying power, a limit buy of 2 shares at 300
    // resting, one already filled; a dollar buy of 150 with 50 spent.
    let (base, asked) = serve(|path| {
        if path.starts_with("/v2/account") {
            http(200, &account("1000", "4000"))
        } else {
            http(200, r#"[
              {"id":"a","symbol":"AAPL","side":"buy","qty":"3","filled_qty":"1","limit_price":"300","status":"partially_filled"},
              {"id":"b","symbol":"SPY","side":"buy","notional":"150","filled_qty":"0.1","filled_avg_price":"500","status":"accepted"},
              {"id":"c","symbol":"MSFT","side":"sell","qty":"1","limit_price":"400","status":"new"}
            ]"#)
        }
    })
    .await;
    // Before: min(cash, buying power) = 1,000, as if the two buys were not there.
    let free = conn(&base).free_cash().await.unwrap();
    assert!((free - 300.0).abs() < 1e-9, "1000 - 2*300 - (150-50) = 300, got {free}");
    let asked = asked.lock().unwrap().clone();
    assert!(asked.iter().any(|a| a.contains("status=open") && a.contains("side=buy")), "{asked:?}");
}

#[test]
fn a_cash_account_is_capped_by_buying_power_and_a_buy_without_price_is_unknown() {
    let acct: AlpacaAccount = serde_json::from_str(&account("1000", "400")).unwrap();
    assert_eq!(free_cash_of(&acct, &serde_json::json!([])).unwrap(), 400.0);
    let market = serde_json::json!([{ "symbol": "TSLA", "side": "buy", "qty": "2", "filled_qty": "0", "type": "market" }]);
    assert!(free_cash_of(&acct, &market).unwrap_err().contains("TSLA"));
    let done = serde_json::json!([{ "symbol": "TSLA", "side": "buy", "qty": "2", "filled_qty": "2" }]);
    assert_eq!(free_cash_of(&acct, &done).unwrap(), 400.0, "a filled rest takes nothing more");
}

fn order(side: Side, sizing: Sizing) -> AlpacaOrder {
    AlpacaOrder {
        symbol: "AAPL".into(),
        side,
        sizing,
        ref_price: 200.0,
        limit_price: None,
        client_order_id: "pythia-t-1".into(),
        reduce_only: false,
        crypto: false,
        rules: None,
        ioc: false,
        stop_price: None,
        target_price: None,
        fractional_eh: false,
    }
}

#[tokio::test]
async fn a_cached_clock_does_not_say_open_after_the_bell() {
    let c = AlpacaConnector::new(Some("k".into()), Some("s".into()), true);
    let now = chrono::Utc::now();
    let rfc = |d: chrono::DateTime<chrono::Utc>| d.with_timezone(&chrono::FixedOffset::west_opt(5 * 3600).unwrap()).to_rfc3339();
    // Read 10 s ago, open, closing 5 s ago: still in the cache.
    let open = MarketClock {
        timestamp: rfc(now - chrono::Duration::seconds(10)),
        is_open: true,
        next_open: rfc(now + chrono::Duration::hours(17)),
        next_close: rfc(now - chrono::Duration::seconds(5)),
    };
    *c.clock_cache.lock().unwrap() = Some((now_ms() - 10_000, open));
    assert!(!c.clock().await.unwrap().is_open, "the bell rang 5 s ago");
    // And the other way: read closed just before the open.
    let shut = MarketClock {
        timestamp: rfc(now - chrono::Duration::seconds(10)),
        is_open: false,
        next_open: rfc(now - chrono::Duration::seconds(2)),
        next_close: rfc(now + chrono::Duration::hours(6)),
    };
    *c.clock_cache.lock().unwrap() = Some((now_ms() - 10_000, shut));
    assert!(c.clock().await.unwrap().is_open, "opened 2 s ago");
}

#[test]
fn a_fraction_is_written_with_nine_decimals_rounded_down() {
    let c = AlpacaConnector::new(None, None, true);
    let mut o = order(Side::Sell, Sizing::Shares(0.123456789));
    o.reduce_only = true;
    // Before: "0.123457", more than the 0.123456789 held.
    assert_eq!(c.order_body_for(&o, false)["qty"], "0.123456789");
    assert_eq!(c.round_qty(0.123456789, "AAPL"), 0.123456789, "and not cut to 6 decimals, leaving dust");
}

#[test]
fn a_limit_under_a_dollar_keeps_four_decimals_and_never_crosses() {
    let c = AlpacaConnector::new(None, None, true);
    let mut buy = order(Side::Buy, Sizing::Shares(1000.0));
    buy.ref_price = 0.5234;
    buy.limit_price = Some(0.5234);
    // Before: "0.52".
    assert_eq!(c.order_body_for(&buy, false)["limit_price"], "0.5234");
    buy.limit_price = Some(100.006);
    buy.ref_price = 100.006;
    // Before: "100.01", a cent above the price chosen to rest below.
    assert_eq!(c.order_body_for(&buy, false)["limit_price"], "100.00");
    let mut sell = order(Side::Sell, Sizing::Shares(10.0));
    sell.limit_price = Some(100.004);
    assert_eq!(c.order_body_for(&sell, false)["limit_price"], "100.01");
    // A marketable band under a dollar: 25 bps above 0.5 is 0.50125.
    let mut cheap = order(Side::Buy, Sizing::Shares(1000.0));
    cheap.ref_price = 0.5;
    assert_eq!(c.order_body_for(&cheap, false)["limit_price"], "0.5013", "before: 0.50, below the price");
}

#[test]
fn a_fraction_can_be_sold_after_hours_where_alpaca_takes_it() {
    let c = AlpacaConnector::new(None, None, true).with_extended_hours(true);
    let mut exit = order(Side::Sell, Sizing::Shares(10.5));
    exit.reduce_only = true;
    exit.fractional_eh = true;
    let o = c.normalized_for_session_in(&exit, true).unwrap();
    assert_eq!(o.sizing, Sizing::Shares(10.5), "before: 10, leaving half a share");
    let body = c.order_body_for(&o, true);
    assert_eq!((&body["type"], &body["qty"], &body["extended_hours"]), (&"limit".into(), &"10.5".into(), &true.into()));
    let mut small = order(Side::Sell, Sizing::Shares(0.3));
    small.fractional_eh = true;
    assert_eq!(c.normalized_for_session_in(&small, true).unwrap().sizing, Sizing::Shares(0.3), "under one share, over $1");
    // Without the flag it stays whole shares.
    exit.fractional_eh = false;
    assert_eq!(c.normalized_for_session_in(&exit, true).unwrap().sizing, Sizing::Shares(10.0));
}

#[tokio::test]
async fn a_buy_is_held_to_the_cash_not_the_margin() {
    let (base, _) = serve(|path| {
        if path.starts_with("/v2/assets/") {
            http(200, r#"{"symbol":"AAPL","class":"us_equity","status":"active","tradable":true,"fractionable":true}"#)
        } else if path.starts_with("/v2/clock") {
            let now = chrono::Utc::now();
            http(200, &format!(
                r#"{{"timestamp":"{}","is_open":true,"next_open":"{}","next_close":"{}"}}"#,
                now.to_rfc3339(),
                (now + chrono::Duration::hours(20)).to_rfc3339(),
                (now + chrono::Duration::hours(2)).to_rfc3339()
            ))
        } else {
            http(200, &account("100", "400"))
        }
    })
    .await;
    let req = OrderRequest { ref_price: Some(200.0), ..OrderRequest::market("AAPL", Side::Buy, 1.0) };
    // Before: 200 < 400 buying power, sent on credit.
    let err = conn(&base).preflight(&req).await.unwrap_err();
    assert!(matches!(&err, ConnectorError::Preflight(m) if m.contains("free cash is $100.00")), "{err:?}");
}

#[tokio::test]
async fn the_asset_list_is_streamed_into_an_index_and_found_again() {
    let mut body = String::from("[");
    for i in 0..3000 {
        body.push_str(&format!(r#"{{"class":"us_equity","exchange":"NYSE","symbol":"S{i}","name":"Firm {i}","status":"active","tradable":{},"fractionable":true}},"#, i % 3 != 0));
    }
    body.push_str(r#"{"class":"us_equity","exchange":"ARCA","symbol":"SPY","name":"SPDR S&P 500 ETF Trust","status":"active","tradable":true,"fractionable":true,"shortable":true}]"#);
    let (base, asked) = serve(move |_| http(200, &body)).await;
    let path = std::env::temp_dir().join(format!("pythia-assets-net-{}.tsv", std::process::id()));
    let n = conn(&base).write_asset_index(&path).await.unwrap();
    assert_eq!(n, 2001, "the tradable ones only");
    assert!(asked.lock().unwrap()[0].contains("status=active&asset_class=us_equity"));
    let hits = assets::search_index(&path, "spy", 5).unwrap();
    assert_eq!((hits[0].symbol.as_str(), hits[0].shortable), ("SPY", true));
    assert!(!assets::index_stale(&path));
    // A list cut off half way leaves the old index as it was.
    let (cut_base, _) = serve(|_| cut(200)).await;
    assert!(network(conn(&cut_base).write_asset_index(&path).await));
    assert_eq!(assets::search_index(&path, "spy", 5).unwrap().len(), 1);
    let _ = std::fs::remove_file(path);
}
