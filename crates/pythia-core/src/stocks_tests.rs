//! US shares for the chart: candles, the live line and the search, with no
//! call to Alpaca (a local server stands in for its stream).

use super::*;
use tokio::net::TcpListener;

#[test]
fn every_chart_timeframe_has_an_alpaca_name() {
    for tf in ["1m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"] {
        assert!(timeframe(tf).is_some(), "{tf}");
    }
    assert_eq!(timeframe("1h"), Some(("1Hour", 3_600_000)));
    assert!(timeframe("2w").is_none());
}

#[test]
fn a_candle_read_asks_the_iex_feed_newest_first_before_a_time() {
    let before = chrono::DateTime::parse_from_rfc3339("2026-12-24T15:00:00Z").unwrap().timestamp_millis();
    let url = bars_url("AAPL", "5m", Some(before), 500, FEED).unwrap();
    assert!(url.starts_with("https://data.alpaca.markets/v2/stocks/AAPL/bars?timeframe=5Min"), "{url}");
    for part in ["feed=iex", "sort=desc", "limit=500", "adjustment=split", "end=2026-12-24T14:59:59Z"] {
        assert!(url.contains(part), "{part} in {url}");
    }
    assert!(bars_url("AAPL", "5m", None, 5000, FEED).unwrap().contains("limit=1000"), "capped");
    assert!(bars_url("BTC/USD", "5m", None, 10, FEED).is_none(), "a share, nothing else in the path");
    assert!(bars_url("AAPL", "7m", None, 10, FEED).is_none());
}

#[test]
fn candles_come_back_oldest_first_once_each() {
    let v: Value = serde_json::from_str(
        r#"{"bars":[
          {"t":"2026-12-24T14:35:00Z","o":2,"h":3,"l":1,"c":2.5,"v":10},
          {"t":"2026-12-24T14:30:00Z","o":1,"h":2,"l":1,"c":2,"v":5},
          {"t":"2026-12-24T14:30:00Z","o":1,"h":2,"l":1,"c":2,"v":5},
          {"t":"bad","o":1,"h":1,"l":1,"c":1}],"symbol":"AAPL","next_page_token":null}"#,
    )
    .unwrap();
    let bars = parse_bars(&v);
    assert_eq!(bars.len(), 2);
    assert!(bars[0].t < bars[1].t);
    assert_eq!((bars[1].c, bars[1].v), (2.5, 10.0));
    assert!(parse_bars(&serde_json::json!({ "bars": null })).is_empty(), "no candles in a quiet window");
}

#[test]
fn trades_and_refusals_are_read_from_the_stream() {
    let t = r#"[{"T":"t","S":"AAPL","i":52983525029461,"x":"V","p":189.5,"s":3,"t":"2026-12-24T15:51:44.208Z","c":["@","I"],"z":"C"},{"T":"q","S":"AAPL"}]"#;
    assert_eq!(parse_trades(t), vec![StockEvent::Tick { symbol: "AAPL".into(), t: 1_798_127_504_208, p: 189.5, s: 3.0 }]);
    assert!(parse_trades("not json").is_empty());
    assert_eq!(control(r#"[{"T":"success","msg":"authenticated"}]"#), Some(Ok("authenticated")));
    let limit = control(r#"[{"T":"error","code":406,"msg":"connection limit exceeded"}]"#).unwrap().unwrap_err();
    assert!(limit.contains("one live connection"), "{limit}");
}

#[test]
fn the_line_is_told_only_what_changed() {
    let set = |s: &[&str]| s.iter().map(|x| x.to_string()).collect::<BTreeSet<_>>();
    assert_eq!(subscription_change(&set(&[]), &set(&["AAPL"])), vec![r#"{"action":"subscribe","trades":["AAPL"]}"#.to_string()]);
    assert_eq!(
        subscription_change(&set(&["AAPL"]), &set(&["MSFT"])),
        vec![r#"{"action":"subscribe","trades":["MSFT"]}"#.to_string(), r#"{"action":"unsubscribe","trades":["AAPL"]}"#.to_string()]
    );
    assert!(subscription_change(&set(&["AAPL"]), &set(&["AAPL"])).is_empty());
}

/// A stand-in for Alpaca's stream: takes the key, says authenticated, sends
/// a trade for each subscribed share and reports what it was sent.
async fn fake_stream() -> (String, mpsc::UnboundedReceiver<String>, Arc<std::sync::atomic::AtomicUsize>) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("ws://{}", listener.local_addr().unwrap());
    let (tx, rx) = mpsc::unbounded_channel();
    let opened = Arc::new(std::sync::atomic::AtomicUsize::new(0));
    let count = opened.clone();
    tokio::spawn(async move {
        while let Ok((sock, _)) = listener.accept().await {
            count.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
            let tx = tx.clone();
            tokio::spawn(async move {
                let mut ws = tokio_tungstenite::accept_async(sock).await.unwrap();
                while let Some(Ok(m)) = ws.next().await {
                    let Message::Text(text) = m else { continue };
                    let _ = tx.send(text.clone());
                    let v: Value = serde_json::from_str(&text).unwrap();
                    match v["action"].as_str() {
                        Some("auth") => {
                            ws.send(Message::Text(r#"[{"T":"success","msg":"authenticated"}]"#.into())).await.unwrap();
                        }
                        Some("subscribe") => {
                            for s in v["trades"].as_array().unwrap() {
                                let trade = format!(r#"[{{"T":"t","S":"{}","p":10.5,"s":2,"t":"2026-12-24T15:00:00Z"}}]"#, s.as_str().unwrap());
                                ws.send(Message::Text(trade)).await.unwrap();
                            }
                        }
                        _ => {}
                    }
                }
            });
        }
    });
    (url, rx, opened)
}

async fn next_tick(rx: &mut broadcast::Receiver<StockEvent>) -> StockEvent {
    loop {
        let ev = tokio::time::timeout(Duration::from_secs(5), rx.recv()).await.expect("an event in time").unwrap();
        if matches!(ev, StockEvent::Tick { .. }) {
            return ev;
        }
    }
}

#[tokio::test]
async fn one_line_serves_every_chart_and_closes_when_none_watches() {
    let (url, mut sent, opened) = fake_stream().await;
    let hub = StockLive::at(&url);
    let (mut rx, aapl) = hub.watch("aapl", "k", "s").unwrap();
    assert!(matches!(next_tick(&mut rx).await, StockEvent::Tick { ref symbol, p, .. } if symbol == "AAPL" && p == 10.5));
    assert!(sent.recv().await.unwrap().contains(r#""action":"auth""#), "the key goes to Alpaca, nowhere else");
    // A second chart on another share: the same line, one more subscription.
    let (mut rx2, msft) = hub.watch("MSFT", "k", "s").unwrap();
    assert!(matches!(next_tick(&mut rx2).await, StockEvent::Tick { ref symbol, .. } if symbol == "MSFT"));
    assert_eq!(opened.load(std::sync::atomic::Ordering::SeqCst), 1, "one connection for both");
    drop(aapl);
    let mut saw_drop = false;
    while let Ok(Some(m)) = tokio::time::timeout(Duration::from_secs(5), sent.recv()).await {
        if m.contains("unsubscribe") && m.contains("AAPL") {
            saw_drop = true;
            break;
        }
    }
    assert!(saw_drop, "a share no chart watches is given up");
    drop(msft);
    // Nothing watched: the line ends and the hub sleeps.
    for _ in 0..50 {
        if hub.inner.lock().unwrap().nudge.is_none() {
            break;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    assert!(hub.inner.lock().unwrap().nudge.is_none(), "no line while no chart watches");
    assert!(hub.watch("BTC/USD", "k", "s").is_err());
}

#[tokio::test]
async fn a_search_without_a_key_and_without_an_index_says_so() {
    let dir = std::env::temp_dir().join(format!("pythia-stocks-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let err = search(&Credentials::default(), Some(&dir), "apple").await.unwrap_err();
    assert!(err.contains("Alpaca key"), "{err}");
    // With an index from earlier, it is searched even without a key.
    std::fs::write(index_path(Some(&dir)), "AAPL\tApple Inc.\tNASDAQ\tfs\n").unwrap();
    let file = std::fs::File::options().write(true).open(index_path(Some(&dir))).unwrap();
    file.set_modified(std::time::SystemTime::now()).unwrap();
    assert_eq!(search(&Credentials::default(), Some(&dir), "apple").await.unwrap()[0].symbol, "AAPL");
    let _ = std::fs::remove_dir_all(dir);
}

#[tokio::test]
async fn a_market_needs_a_key_and_a_ticker() {
    let engine = Mutex::new(Engine::new());
    assert!(add_market(&engine, &Credentials::default(), FEED, "BTC/USD", &[]).await.unwrap_err().contains("ticker"));
    assert!(add_market(&engine, &Credentials::default(), FEED, "PLTR", &[]).await.unwrap_err().contains("Alpaca key"));
    // A seeded one is there already, no key needed.
    assert_eq!(add_market(&engine, &Credentials::default(), FEED, "aapl", &[]).await.unwrap(), "alpaca:AAPL");
}
