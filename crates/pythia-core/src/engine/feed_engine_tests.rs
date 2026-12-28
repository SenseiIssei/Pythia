//! The feed layer as the engine lives it: what reaches the mark, what a stop
//! may act on, how a candle source switch is installed, and what the health
//! report and the webhook say. The source-choice rules themselves are tested
//! with a fake clock in `crate::feeds`.

use super::*;
use crate::feeds::{ws, DataKind, FeedConfig, FeedSource, StreamStatus};

const BTC: &str = "crypto:BTC/USD";

fn quote(id: &str, price: f64) -> RealCrypto {
    let symbol = id.trim_start_matches("crypto:").to_string();
    RealCrypto { id: id.into(), symbol, price, change24h: 0.0 }
}

/// An engine whose host runs the feeds, polled only (no stream).
fn fed() -> Engine {
    let mut e = Engine::new();
    e.start_feeds(FeedConfig { stream: false, ..FeedConfig::default() });
    e
}

fn long_btc(e: &mut Engine, stop: f64) {
    e.positions.insert(
        BTC.into(),
        PositionInternal {
            market: BTC.into(),
            book: String::new(),
            venue: Venue::Crypto,
            symbol: "BTC/USD".into(),
            qty: 0.1,
            avg_price: 80_000.0,
            strategy_id: "ema-cross-1".into(),
            stop,
            target: 0.0,
            trail_ref: 80_000.0,
            live: false,
            demo: false,
        },
    );
}

fn journal_count(e: &Engine, needle: &str) -> usize {
    e.journal.iter().filter(|j| j.message.contains(needle)).count()
}

/// Forty closed 5-minute bars ending just before now, at `level`.
fn series(id: &str, level: f64) -> BarSeries {
    let iv = 300_000;
    let now = chrono::Utc::now().timestamp_millis();
    let last_open = now / iv * iv - iv;
    let bars = (0..40)
        .rev()
        .map(|k| {
            let c = level * (1.0 + k as f64 * 1e-4);
            Ohlc { ts: last_open - k * iv, open: c, high: c * 1.001, low: c * 0.999, close: c, volume: 1.0 }
        })
        .collect();
    BarSeries { id: id.into(), bars }
}

#[test]
fn a_refused_quote_never_becomes_the_mark_and_is_journaled_once() {
    let mut e = fed();
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_000.0)]), now);
    // Binance answers as the reference: accepted, but BTC stays on Kraken.
    e.apply_feed_quotes(FeedSource::Binance, Ok(vec![quote(BTC, 80_050.0)]), now);
    assert_eq!(e.price_of(BTC), 80_000.0);
    assert_eq!(e.feeds.current(DataKind::Quotes, BTC), Some(FeedSource::Kraken));

    // Kraken prints a fat finger, twice.
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 104_000.0)]), now + 1);
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 104_100.0)]), now + 2);
    assert_eq!(e.price_of(BTC), 80_000.0, "the bad tick is not the mark");
    assert_eq!(journal_count(&e, "quote refused"), 1, "said once per episode");
    let h = e.data_health();
    assert!(h.markets.iter().find(|m| m.market == BTC).unwrap().suspect.is_some());
    assert!(!h.rejections.is_empty());

    // A sane print clears it; the next bad one is a new episode.
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_100.0)]), now + 3);
    assert_eq!(e.price_of(BTC), 80_100.0);
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 40_000.0)]), now + 4);
    assert_eq!(journal_count(&e, "quote refused"), 2);
}

#[test]
fn a_bad_tick_does_not_trigger_a_stop() {
    let mut e = fed();
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_000.0)]), now);
    e.apply_feed_quotes(FeedSource::Binance, Ok(vec![quote(BTC, 80_020.0)]), now);
    long_btc(&mut e, 76_000.0);
    // A flash print far under the stop, which no other venue saw.
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 50_000.0)]), now + 1);
    e.check_position_exits();
    assert!(e.positions.contains_key(BTC), "stopped out on a price that never was");

    // A real move through the stop, seen by both venues, does stop it.
    e.apply_feed_quotes(FeedSource::Binance, Ok(vec![quote(BTC, 75_000.0)]), now + 2);
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 74_950.0)]), now + 3);
    e.check_position_exits();
    assert!(!e.positions.contains_key(BTC));
}

#[test]
fn a_stale_price_holds_stops_and_trims_until_a_fresh_one_arrives() {
    let mut e = fed();
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 70_000.0)]), now);
    // The feed then went quiet for a minute, with the price under the stop.
    e.markets.iter_mut().find(|m| m.id == BTC).unwrap().updated_at = now - 60_000;
    long_btc(&mut e, 76_000.0);
    e.check_position_exits();
    e.check_position_exits();
    assert!(e.positions.contains_key(BTC), "a stale price must not stop out");
    assert_eq!(journal_count(&e, "Stop check on crypto:BTC/USD held"), 1, "journaled once");
    e.trim_position(BTC, 0.5, "volatility spike trim");
    assert!((e.positions[BTC].qty - 0.1).abs() < 1e-12, "nor trim");

    // A fresh price at the same level: the stop acts, and the hold is over.
    let later = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 70_000.0)]), later);
    e.check_position_exits();
    assert!(!e.positions.contains_key(BTC));
}

#[test]
fn the_simulator_and_markets_without_a_feed_are_not_held() {
    // A seeded, never-fed market is the simulator's, which is always current.
    let mut e = Engine::new();
    long_btc(&mut e, 76_000.0);
    e.check_position_exits();
    assert!(!e.positions.contains_key(BTC), "the seed price is under the stop");
}

#[test]
fn a_candle_source_switch_installs_the_new_series_whole_and_takes_no_entry_on_it() {
    let mut e = fed();
    e.apply_feed_candles(FeedSource::Kraken, Ok(vec![series(BTC, 80_000.0)]), 5);
    assert_eq!(e.feeds.current(DataKind::Candles, BTC), Some(FeedSource::Kraken));
    assert!(e.is_bar_backed(BTC));

    e.apply_feed_candles(FeedSource::Kraken, Err("HTTP 520".into()), 5);
    e.apply_feed_candles(FeedSource::Kraken, Err("HTTP 520".into()), 5);
    e.apply_feed_candles(FeedSource::Binance, Ok(vec![series(BTC, 81_000.0)]), 5);
    assert_eq!(e.feeds.current(DataKind::Candles, BTC), Some(FeedSource::Binance));

    // Every bar is Binance's: nothing of the Kraken series is left in it.
    let bars = &e.ohlc[BTC];
    assert_eq!(bars.len(), 40);
    assert!(bars.iter().all(|b| b.close >= 81_000.0), "a Kraken bar survived the switch");
    assert_eq!(e.history[BTC].len(), 40);
    assert_eq!(e.signalled_bar.get(BTC), e.last_bar_ts.get(BTC), "no entry on the switch bar");
    assert_eq!(journal_count(&e, "different series"), 1);
    assert_eq!(e.data_health().kinds[1].failovers_24h, 1);

    // Kraken's answers while it is not the source do not touch the series.
    e.apply_feed_candles(FeedSource::Kraken, Ok(vec![series(BTC, 79_000.0)]), 5);
    assert!(e.ohlc[BTC].iter().all(|b| b.close >= 81_000.0));
}

#[test]
fn a_candle_series_that_is_behind_or_off_the_live_price_is_refused() {
    let mut e = fed();
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_000.0)]), now);
    // Last close 30 % away from the live mark.
    e.apply_feed_candles(FeedSource::Kraken, Ok(vec![series(BTC, 56_000.0)]), 5);
    assert!(!e.is_bar_backed(BTC));
    // An hour behind.
    let mut old = series(BTC, 80_000.0);
    old.bars.iter_mut().for_each(|b| b.ts -= 3_600_000);
    e.apply_feed_candles(FeedSource::Kraken, Ok(vec![old]), 5);
    assert!(!e.is_bar_backed(BTC));
    assert!(e.data_health().rejections.iter().any(|r| r.kind == DataKind::Candles && r.reason.contains("behind")));
    // The forming bar is never installed, whichever venue sends it.
    let mut with_forming = series(BTC, 80_000.0);
    let forming = with_forming.bars.last().unwrap().ts + 300_000;
    with_forming.bars.push(Ohlc { ts: forming, ..*with_forming.bars.last().unwrap() });
    e.apply_feed_candles(FeedSource::Kraken, Ok(vec![with_forming]), 5);
    assert!(e.ohlc[BTC].iter().all(|b| b.ts < forming));
}

#[test]
fn the_stream_feeds_the_mark_and_a_dead_stream_fails_over_to_rest() {
    let mut e = Engine::new();
    e.start_feeds(FeedConfig::default());
    let now = e.now();
    let mut snap = ws::Snapshot {
        status: StreamStatus { enabled: true, connected: true, last_message: Some(now), ..Default::default() },
        quotes: [("BTC/USD".to_string(), (80_000.0, -0.01))].into_iter().collect(),
    };
    e.apply_stream(snap.clone());
    assert_eq!(e.price_of(BTC), 80_000.0);
    assert_eq!(e.feeds.current(DataKind::Quotes, BTC), Some(FeedSource::KrakenWs));
    assert!(e.feed_needs_poll(DataKind::Quotes, FeedSource::Kraken), "19 coins have no stream price yet");
    // Once the stream carries every coin, REST rests.
    let mut all = snap.clone();
    all.quotes = e.feed_markets().iter().map(|id| (id.trim_start_matches("crypto:").to_string(), (100.0, 0.0))).collect();
    all.quotes.insert("BTC/USD".into(), (80_000.0, -0.01));
    e.apply_stream(all);
    assert!(!e.feed_needs_poll(DataKind::Quotes, FeedSource::Kraken), "REST rests while the stream is up");

    snap.status.connected = false;
    snap.status.last_error = Some("closed by the server".into());
    e.apply_stream(snap.clone());
    e.apply_stream(snap);
    assert!(e.feed_needs_failover(DataKind::Quotes));
    assert!(e.feed_needs_poll(DataKind::Quotes, FeedSource::Kraken));
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_010.0)]), e.now());
    assert_eq!(e.feeds.current(DataKind::Quotes, BTC), Some(FeedSource::Kraken));
    assert_eq!(e.price_of(BTC), 80_010.0);
    assert!(journal_count(&e, "failed over from Kraken stream to Kraken (Kraken stream failed: closed by the server)") == 1);
    let h = e.data_health();
    assert_eq!(h.kinds[0].failovers_24h, 1);
    assert_eq!(h.stream.last_error.as_deref(), Some("closed by the server"));
}

#[test]
fn data_health_names_sources_ages_and_stale_markets() {
    let mut e = fed();
    // The feeds have been running for two minutes and only BTC has a price.
    let now = e.now();
    e.feeds = crate::feeds::FeedHealth::new(FeedConfig { stream: false, ..FeedConfig::default() });
    e.feeds.start(now - 120_000);
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_000.0)]), now);
    let h = e.data_health();
    assert!(h.running);
    assert!(!h.ok);
    let q = &h.kinds[0];
    assert_eq!(q.kind, DataKind::Quotes);
    assert_eq!(q.primary, Some(FeedSource::Kraken));
    assert_eq!(q.active, Some(FeedSource::Kraken));
    let n = crate::coins::configured().len();
    assert_eq!(q.markets, n, "the configured universe");
    assert_eq!(q.stale.len(), n - 1, "every market but BTC");
    assert!(!q.stale.contains(&BTC.to_string()));
    assert_eq!(q.last_update_age_sec, Some(0));
    assert_eq!(q.sources[0].markets, 1);
    assert_eq!(h.kinds[2].primary, Some(FeedSource::Kraken), "books follow the executing venue");

    // Serialised under the names the UI and the health check read.
    let v = serde_json::to_value(e.state()).unwrap();
    assert_eq!(v["dataHealth"]["kinds"][0]["active"], "kraken");
    assert!(v["dataHealth"]["kinds"][0]["failovers24h"].is_number());
    assert!(v["dataHealth"]["kinds"][0]["lastUpdateAgeSec"].is_number());

    // Without a host running feeds there is nothing to be stale.
    let quiet = Engine::new().data_health();
    assert!(!quiet.running && quiet.ok);
}

#[test]
fn stale_data_alerts_the_webhook_once_and_its_recovery_once() {
    let mut e = fed();
    let t0 = e.now();
    e.drain_alerts();
    // No market has delivered anything; past the 30 s limit that is stale.
    e.check_data_alert(t0);
    e.check_data_alert(t0 + 60_000);
    e.check_data_alert(t0 + 4 * 60_000);
    assert!(e.drain_alerts().is_empty(), "a few minutes is not yet an alert");
    e.check_data_alert(t0 + 6 * 60_000);
    e.check_data_alert(t0 + 7 * 60_000);
    let alerts = e.drain_alerts();
    assert_eq!(alerts.len(), 1, "{alerts:?}");
    assert!(alerts[0].contains("Market data stale for 5 min"), "{}", alerts[0]);

    // Every market gets fresh quotes and candles.
    let ids = e.feed_markets();
    let now = e.now();
    let rows: Vec<RealCrypto> = ids.iter().map(|id| quote(id, 100.0)).collect();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(rows), now);
    let bars: Vec<BarSeries> = ids.iter().map(|id| series(id, 100.0)).collect();
    e.apply_feed_candles(FeedSource::Kraken, Ok(bars), 5);
    e.check_data_alert(e.now());
    e.check_data_alert(e.now());
    let alerts = e.drain_alerts();
    assert_eq!(alerts.len(), 1, "{alerts:?}");
    assert!(alerts[0].contains("Market data recovered") && alerts[0].contains("quotes on Kraken"), "{}", alerts[0]);
    assert!(e.data_health().ok);
}

#[test]
fn books_from_the_mirror_count_as_the_executing_venue_and_off_books_are_refused() {
    let mut e = fed();
    e.set_crypto_cost_venue(Some(CostVenue::Binance));
    assert_eq!(e.feed_priority(DataKind::Books), vec![FeedSource::Binance, FeedSource::BinanceVision, FeedSource::Alpaca]);
    e.apply_feed_candles(FeedSource::Kraken, Ok(vec![series(BTC, 80_000.0)]), 5);
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_000.0)]), now);
    let book = |mid: f64| BookSnapshot {
        id: BTC.into(),
        quote: BookQuote::from_levels(CostVenue::Binance, &[(mid - 1.0, 1.0)], &[(mid + 1.0, 1.0)], now).unwrap(),
    };
    e.apply_feed_books(FeedSource::Binance, Err("HTTP 418".into()));
    e.apply_feed_books(FeedSource::Binance, Err("HTTP 418".into()));
    e.apply_feed_books(FeedSource::BinanceVision, Ok(vec![book(80_000.0)]));
    assert_eq!(e.feeds.current(DataKind::Books, BTC), Some(FeedSource::BinanceVision));
    assert!(e.books.contains_key(BTC));
    // A book 20 % off the mark is not a book of this market.
    e.books.clear();
    e.apply_feed_books(FeedSource::BinanceVision, Ok(vec![book(96_000.0)]));
    assert!(!e.books.contains_key(BTC));
}

#[test]
fn stale_data_past_ten_minutes_is_an_operator_alert_once() {
    use crate::alerts::AlertKind;
    let mut e = fed();
    let t0 = e.now();
    let stale = |e: &mut Engine| e.drain_alert_events().into_iter().filter(|a| a.kind == AlertKind::DataStale).collect::<Vec<_>>();
    // Stale from a minute in (past the 30 s limit), so ten minutes later.
    e.check_data_alert(t0 + 60_000);
    e.check_data_alert(t0 + 10 * 60_000);
    assert!(stale(&mut e).is_empty(), "nine minutes is not yet an alert");
    e.check_data_alert(t0 + 12 * 60_000);
    e.check_data_alert(t0 + 13 * 60_000);
    let a = stale(&mut e);
    assert_eq!(a.len(), 1, "{a:?}");
    assert_eq!(a[0].key, "stale:on");
    assert!(a[0].text.starts_with("for 1"), "{}", a[0].text);

    let ids = e.feed_markets();
    let now = e.now();
    let rows: Vec<RealCrypto> = ids.iter().map(|id| quote(id, 100.0)).collect();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(rows), now);
    let bars: Vec<BarSeries> = ids.iter().map(|id| series(id, 100.0)).collect();
    e.apply_feed_candles(FeedSource::Kraken, Ok(bars), 5);
    e.check_data_alert(e.now());
    let a = stale(&mut e);
    assert_eq!(a.len(), 1);
    assert_eq!(a[0].key, "stale:off");
}

#[test]
fn every_coin_of_the_universe_has_a_market_and_only_venues_that_list_it_are_asked() {
    let e = fed();
    let ids = e.feed_markets();
    assert_eq!(ids.len(), crate::coins::configured().len());
    for sym in ["BONK/USD", "WIF/USD", "TRUMP/USD", "HYPE/USD", "SKY/USD", "TRX/USD"] {
        let id = format!("crypto:{sym}");
        assert!(ids.contains(&id), "{sym}");
        let m = e.markets.iter().find(|m| m.id == id).unwrap();
        assert_eq!((m.venue, m.kind), (Venue::Crypto, MarketKind::Crypto));
        assert!(!e.real_ids.contains(&id), "a seed price is not a mark");
    }
    let kraken = e.feed_wanted(DataKind::Candles, FeedSource::Kraken);
    assert!(kraken.contains(&BTC.to_string()) && !kraken.iter().any(|m| m.ends_with("HYPE/USD")));
    // Nothing has delivered yet: Alpaca is asked about its coins only.
    let alpaca = e.feed_wanted(DataKind::Candles, FeedSource::Alpaca);
    assert!(alpaca.iter().any(|m| m.ends_with("HYPE/USD")) && !alpaca.iter().any(|m| m.ends_with("TRX/USD")));
    let binance = e.feed_wanted(DataKind::Quotes, FeedSource::Binance);
    assert!(binance.iter().any(|m| m.ends_with("BONK/USD")) && !binance.iter().any(|m| m.ends_with("SKY/USD")));
}

#[test]
fn a_coin_kraken_lacks_takes_its_quotes_and_candles_from_alpaca() {
    let mut e = fed();
    let hype = "crypto:HYPE/USD";
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Alpaca, Ok(vec![quote(hype, 41.0)]), now);
    e.apply_feed_candles(FeedSource::Alpaca, Ok(vec![series(hype, 41.0)]), 5);
    assert_eq!(e.feeds.current(DataKind::Quotes, hype), Some(FeedSource::Alpaca));
    assert_eq!(e.feeds.current(DataKind::Candles, hype), Some(FeedSource::Alpaca));
    assert!(e.real_ids.contains(hype));
    assert!((e.price_of(hype) - 41.0).abs() < 1.0);
    // Once it delivers, nobody further down is asked about it.
    assert!(!e.feed_wanted(DataKind::Quotes, FeedSource::Bybit).iter().any(|m| m == hype));
}

/// An engine priced by the stream, holding 0.1 BTC bought at 80,000.
fn streamed(stop: f64, target: f64) -> Engine {
    let mut e = Engine::new();
    e.start_feeds(FeedConfig::default());
    let now = e.now();
    e.apply_stream(ws::Snapshot {
        status: StreamStatus { enabled: true, connected: true, last_message: Some(now), ..Default::default() },
        quotes: [("BTC/USD".to_string(), (80_000.0, 0.0))].into(),
    });
    long_btc(&mut e, stop);
    e.positions.get_mut(BTC).unwrap().target = target;
    e
}

#[test]
fn a_stop_and_a_target_go_off_at_the_price_that_reaches_them_without_a_tick() {
    for (hit, why) in [(76_900.0, "stop-loss"), (84_100.0, "take-profit")] {
        let mut e = streamed(77_000.0, 84_000.0);
        assert_eq!(e.stream_levels(), [("BTC/USD".to_string(), (77_000.0, 84_000.0))].into());
        let (ticks, at) = (e.tick_count, e.now());
        e.apply_hits(vec![("BTC/USD".into(), hit, 0.0, at)]);
        assert!(!e.positions.contains_key(BTC), "{why}");
        assert_eq!(journal_count(&e, why), 1);
        assert_eq!(e.tick_count, ticks, "no tick was needed");
        assert!(e.stream_levels().is_empty(), "nothing left to watch");
    }
}

#[test]
fn a_flash_print_reported_as_a_hit_is_refused_like_any_other_quote() {
    let mut e = streamed(77_000.0, 0.0);
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Binance, Ok(vec![quote(BTC, 80_010.0)]), now);
    e.apply_hits(vec![("BTC/USD".into(), 50_000.0, 0.0, now + 1)]);
    assert!(e.positions.contains_key(BTC), "no other venue saw that price");
    assert_eq!(e.price_of(BTC), 80_000.0);
}

#[test]
fn only_what_the_tick_would_act_on_is_watched() {
    // A lab book has no stops of its own.
    let mut e = streamed(77_000.0, 0.0);
    e.strategies.iter_mut().find(|s| s.id == "ema-cross-1").unwrap().kind = StrategyKind::LabTargets;
    assert!(e.stream_levels().is_empty());
    // A short is stopped above and takes its profit below.
    let mut e = streamed(84_000.0, 77_000.0);
    e.positions.get_mut(BTC).unwrap().qty = -0.1;
    assert_eq!(e.stream_levels(), [("BTC/USD".to_string(), (77_000.0, 84_000.0))].into());
    // Two books in one coin: the nearer level of each side counts.
    let mut other = e.positions[BTC].clone();
    (other.qty, other.stop, other.target, other.book) = (0.1, 78_000.0, 0.0, "ap_1".into());
    e.positions.insert(pos_key("ap_1", BTC), other);
    assert_eq!(e.stream_levels(), [("BTC/USD".to_string(), (78_000.0, 84_000.0))].into());
    // The coin is priced by another venue: its prices do not come over the stream.
    let mut e = fed();
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_000.0)]), now);
    long_btc(&mut e, 77_000.0);
    assert!(e.stream_levels().is_empty());
}

#[test]
fn a_polled_price_at_the_stop_closes_the_position_without_a_tick() {
    let mut e = fed();
    let now = e.now();
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 80_000.0)]), now);
    long_btc(&mut e, 77_000.0);
    e.apply_feed_quotes(FeedSource::Kraken, Ok(vec![quote(BTC, 76_900.0)]), now + 1);
    e.check_levels();
    assert!(!e.positions.contains_key(BTC));
}

/// The whole way from a trade on the stream to the closed position and the
/// host's wake-up, against the clock.
#[tokio::test]
async fn a_trade_at_the_stop_closes_the_position_within_milliseconds() {
    let e = std::sync::Arc::new(std::sync::Mutex::new(streamed(77_000.0, 0.0)));
    let (wake, shared) = (e.lock().unwrap().orders_wait(), std::sync::Arc::new(ws::Shared::default()));
    let at = e.lock().unwrap().now();
    shared.trade_for_test("BTC/USD", 80_000.0, at);
    tokio::spawn(crate::feeds::runner::drain_loop(e.clone(), shared.clone()));
    tokio::time::sleep(std::time::Duration::from_millis(100)).await;
    e.lock().unwrap().drain_alerts();
    let t = std::time::Instant::now();
    shared.trade_for_test("BTC/USD", 76_900.0, at + 100);
    tokio::time::timeout(std::time::Duration::from_millis(500), wake.notified()).await.expect("long before the next tick");
    println!("from the trade to the closed position: {:?}", t.elapsed());
    assert!(!e.lock().unwrap().positions.contains_key(BTC));
}
