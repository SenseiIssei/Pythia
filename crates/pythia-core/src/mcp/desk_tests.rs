use std::sync::atomic::{AtomicU32, Ordering};

use super::super::channel;
use super::*;

const BTC: &str = "crypto:BTC/USD";

fn desk_with(can_edit: bool) -> Arc<Desk> {
    static NEXT: AtomicU32 = AtomicU32::new(0);
    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    let hub = Arc::new(McpHub::new(None, can_edit));
    Desk::new(Arc::new(Mutex::new(e)), hub, Host::Test(NEXT.fetch_add(1, Ordering::Relaxed)))
}

async fn desk(read: bool, drafts: bool) -> Arc<Desk> {
    let d = desk_with(true);
    d.set(Access { read, drafts }).await.unwrap();
    assert_eq!(d.view().problem, None);
    d
}

/// The whole way: over the channel, as the small program does it.
async fn ask(d: &Desk, tool: &str, arguments: Value) -> Option<Said> {
    let mut c = channel::connect(d.host).await.ok()?;
    send_line(&mut c, &json!({ "tool": tool, "arguments": arguments, "client": "Tester\u{202e}\n" })).await.ok()?;
    let l = next_line(&mut c, &mut Vec::new(), 1 << 20).await.ok()?;
    serde_json::from_slice(&l).ok()
}

async fn good(d: &Desk, tool: &str, arguments: Value) -> Value {
    let s = ask(d, tool, arguments).await.unwrap();
    assert!(!s.failed, "{}", s.text);
    serde_json::from_str(&s.text).unwrap_or(json!(s.text))
}

async fn bad(d: &Desk, tool: &str, arguments: Value) -> String {
    let s = ask(d, tool, arguments).await.unwrap();
    assert!(s.failed, "{}", s.text);
    s.text
}

fn draft(usd: f64) -> Value {
    json!({ "market": BTC, "side": "buy", "usd": usd, "reason": "because" })
}

#[tokio::test]
async fn off_until_the_user_switches_it_on_and_off_again() {
    let d = desk_with(true);
    d.apply().await;
    assert!(!d.view().read && !d.view().drafts);
    assert_eq!(ask(&d, "markets", json!({})).await, None);
    for _ in 0..3 {
        d.set(Access { read: true, drafts: false }).await.unwrap();
        assert_eq!(d.view().problem, None);
        assert!(good(&d, "markets", json!({})).await["found"].as_u64().unwrap() > 0);
        d.set(Access { read: false, drafts: true }).await.unwrap();
        assert!(!d.view().drafts, "no drafts without reading");
        assert_eq!(ask(&d, "markets", json!({})).await, None);
    }
    // Even a call that got in finds the switch off.
    assert!(d.answer(Ask { tool: "markets".into(), arguments: json!({}), client: String::new() }).await.failed);
}

#[tokio::test]
async fn a_backend_is_switched_only_by_its_file_and_takes_no_drafts() {
    let d = desk_with(false);
    assert!(d.set(Access { read: true, drafts: true }).await.is_err());
    let f = std::env::temp_dir().join(format!("pythia-desk-{}.json", std::process::id()));
    std::fs::write(&f, r#"{"assistant":{"read":true,"drafts":true}}"#).unwrap();
    let hub = McpHub::new(Some(f.clone()), false);
    std::fs::remove_file(f).unwrap();
    assert!(hub.access().read);
    assert_eq!(hub.access().drafts, cfg!(feature = "mock-venue"));
}

#[tokio::test]
async fn a_second_pythia_says_that_the_first_one_is_there() {
    let d = desk(true, false).await;
    let second = Desk::new(d.engine.clone(), d.hub.clone(), d.host);
    second.apply().await;
    assert!(second.view().problem.unwrap().contains("second Chartaurus"));
    good(&d, "account", json!({})).await;
}

#[tokio::test]
async fn it_reads_markets_strategies_and_the_practice_account() {
    let d = desk(true, false).await;
    let m = good(&d, "markets", json!({ "search": "btc", "limit": 5 })).await;
    assert!(m["markets"].as_array().unwrap().iter().any(|x| x[0] == BTC && x[5] == true));
    let a = good(&d, "account", json!({})).await;
    assert!(a["cash"].as_f64().unwrap() > 0.0);
    let s = good(&d, "strategies", json!({})).await;
    assert!(s["strategies"].as_array().unwrap().iter().any(|x| x["canBeTested"] == true));
    let last = d.view().last.unwrap();
    assert_eq!((last.client.as_str(), last.tool.as_str()), ("Tester", "strategies"));

    let all = s.to_string().len();
    let id = s["strategies"][0]["id"].clone();
    assert!(s["strategies"][0].get("settings").is_none());
    let one = good(&d, "strategies", json!({ "strategy": id })).await;
    assert_eq!(one["strategies"].as_array().unwrap().len(), 1);
    assert!(one["strategies"][0]["settings"].is_object() && one["strategies"][0]["markets"].is_array() && one.to_string().len() < all);
    assert!(bad(&d, "strategies", json!({ "strategy": "nope" })).await.contains("Unknown strategy"));

    assert!(bad(&d, "candles", json!({ "market": "nope" })).await.contains("Unknown market"));
    // Not asked of the exchange: it has no such market.
    assert!(bad(&d, "candles", json!({ "market": "alpaca:AAPL", "every": "day" })).await.contains("no daily candles"));
    assert!(bad(&d, "candles", json!({ "market": BTC, "every": "year" })).await.contains("does not fit"));
    assert!(bad(&d, "markets", json!({ "serach": "x" })).await.contains("serach"));
    assert!(bad(&d, "backtest", json!({ "strategy": "nope" })).await.contains("Unknown strategy"));
    assert_eq!(bad(&d, "ticket_confirm", json!({ "token": "x" })).await, "Unknown tool.");
}

#[tokio::test]
async fn several_markets_in_one_call_and_the_biggest_moves_first() {
    let d = desk(true, false).await;
    {
        let mut e = d.engine.lock().unwrap();
        e.closes_for_test(BTC, (0..40).map(|i| 100.0 + f64::from(i)).collect());
    }
    let a = good(&d, "analysis", json!({ "markets": [BTC, "nope"] })).await;
    let a = a.as_str().unwrap();
    assert!(a.contains("Market: BTC/USD") && a.contains("nope: unknown"));
    // The older name of the input still works.
    assert!(good(&d, "analysis", json!({ "market": BTC })).await.as_str().unwrap().contains("RSI"));
    assert!(bad(&d, "analysis", json!({ "markets": [] })).await.contains("Unknown market"));

    let moves = |v: Value| -> Vec<f64> { v["markets"].as_array().unwrap().iter().map(|x| x[3].as_f64().unwrap()).collect() };
    let up = moves(good(&d, "markets", json!({ "sort": "up", "limit": 100 })).await);
    let down = moves(good(&d, "markets", json!({ "sort": "down", "limit": 100 })).await);
    assert!(up.is_sorted_by(|a, b| a >= b) && down.is_sorted());
}

#[tokio::test]
async fn a_draft_needs_its_own_switch_and_sends_nothing() {
    let d = desk(true, false).await;
    assert!(bad(&d, "draft_order", draft(50.0)).await.contains("not allowed"));
    d.set(Access { read: true, drafts: true }).await.unwrap();
    good(&d, "draft_order", draft(50.0)).await;
    let state = || d.engine.lock().unwrap().state();
    let s = state();
    assert_eq!((s.hand.drafts.len(), s.orders.len(), s.positions.len(), s.hand.held.len()), (1, 0, 0, 0));
    assert_eq!(s.hand.drafts[0].client, "Tester");
    // Off means off: what waits is gone too.
    d.set(Access { read: true, drafts: false }).await.unwrap();
    assert!(state().hand.drafts.is_empty());
}

#[tokio::test]
async fn too_many_calls_wait() {
    let d = desk(true, false).await;
    let once = || d.answer(Ask { tool: "account".into(), arguments: json!({}), client: String::new() });
    for _ in 0..PER_MINUTE {
        assert!(!once().await.failed);
    }
    assert!(once().await.text.contains("Too many"));
}

#[tokio::test]
async fn a_silent_or_talkative_program_does_not_block_the_others() {
    let d = desk(true, false).await;
    let _silent = channel::connect(d.host).await.unwrap();
    let mut loud = channel::connect(d.host).await.unwrap();
    let _ = tokio::io::AsyncWriteExt::write_all(&mut loud, &vec![b'x'; MAX_ASK + 20_000]).await;
    good(&d, "account", json!({})).await;
}

#[test]
fn a_backtest_says_what_holding_did_and_how_many_were_tried() {
    let e = Engine::new();
    let mut cfg = e.state().strategies.into_iter().find(|s| research::is_validatable(s.kind) && s.universe.iter().any(|u| u == BTC)).unwrap();
    cfg.state = crate::engine::StrategyState::Paused;
    let bars: Vec<crate::marketdata::Ohlc> = (0..500)
        .map(|i| {
            let p = 100.0 + i as f64 + (i as f64 / 7.0).sin() * 9.0;
            crate::marketdata::Ohlc { ts: 1_700_000_000_000 + i * 86_400_000, open: p, high: p + 2.0, low: p - 2.0, close: p, volume: 1.0 }
        })
        .collect();
    let universe = vec![(BTC.to_string(), "BTC/USD".to_string(), bars)];
    let (v, n) = backtest(&cfg, &universe, &e.research_bt(&cfg)).unwrap();
    assert_eq!(n, 1);
    assert!(v["justHoldingPct"].as_f64().unwrap() > 100.0 && v["trades"].as_u64().unwrap() > 0, "{v}");
    assert_eq!(v["to"], "2025-03-27");
    let (v, n) = sweep(&cfg, &universe, &e.research_bt(&cfg)).unwrap();
    assert!(n > 1 && v["best"][0]["settings"].is_object() && v["best"][0]["chanceItIsLuck"].is_number());
    // Too short to trade is no result, and not a result of 0 %.
    let short = vec![(universe[0].0.clone(), universe[0].1.clone(), universe[0].2[..60].to_vec())];
    assert!(backtest(&cfg, &short, &e.research_bt(&cfg)).is_err() && sweep(&cfg, &short, &e.research_bt(&cfg)).is_err());
}
