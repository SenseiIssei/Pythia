//! Does a change to the engine change what it does? The same scripted day on
//! a real state, written out as JSON, to be compared between two builds:
//!
//! `PROBE_IN=<copy of state.json> PROBE_OUT=<file> cargo test -p pythia-core --lib state_probe -- --ignored`

use super::*;
use crate::feeds::{ws, FeedConfig, FeedSource, StreamStatus};

struct Dice(u64);
impl Dice {
    fn roll(&mut self) -> f64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 11) as f64 / (1u64 << 53) as f64 - 0.5
    }
}

fn bars(last: f64, now: i64, d: &mut Dice) -> Vec<Ohlc> {
    let newest = now / 300_000 * 300_000 - 300_000;
    let mut p = last;
    let mut v: Vec<Ohlc> = (0..320)
        .map(|i| {
            let close = p;
            p *= 1.0 + 0.006 * d.roll();
            Ohlc { ts: newest - i * 300_000, open: p, high: close.max(p) * 1.001, low: close.min(p) * 0.999, close, volume: 1e3 }
        })
        .collect();
    v.reverse();
    v
}

#[test]
#[ignore]
fn state_probe() {
    let (from, to) = (std::env::var("PROBE_IN").unwrap(), std::env::var("PROBE_OUT").unwrap());
    let p: Persisted = serde_json::from_slice(&std::fs::read(from).unwrap()).unwrap();
    let mut now = p.prices.values().map(|x| x.1).max().unwrap() + 60_000;
    TEST_CLOCK.set(Some(now));
    let mut px: Vec<(String, f64)> = p.prices.iter().map(|(k, v)| (k.clone(), v.0)).collect();
    px.sort_by(|a, b| a.0.cmp(&b.0));
    let mut e = Engine::new();
    e.apply_persisted(p);
    e.start_feeds(FeedConfig::default());
    // A minute instead of an hour, so that forecasts resolve and are scored.
    e.set_forecast_config(forecast::ForecastConfig { horizon_ms: 60_000, ..e.forecast_config() });
    let mut d = Dice(4242);
    let mut out = Vec::new();
    for k in 0..400i64 {
        for x in px.iter_mut() {
            let next = x.1 * (1.0 + 0.004 * d.roll());
            x.1 = if x.0.starts_with("polymarket:") { next.clamp(0.02, 0.98) } else { next };
        }
        let of = |kind: &str| px.iter().filter(|x| x.0.starts_with(kind)).cloned().collect::<Vec<_>>();
        let quotes = of("crypto:").into_iter().map(|(id, p)| (id[7..].to_string(), (p, 0.01))).collect();
        let status = StreamStatus { enabled: true, connected: true, last_message: Some(now), ..Default::default() };
        e.apply_stream(ws::Snapshot { status, quotes });
        if k % 8 == 0 {
            let real = of("alpaca:").into_iter().map(|(id, price)| RealEquity { symbol: id[7..].into(), id, price, change24h: 0.0 });
            e.apply_alpaca(&real.collect::<Vec<_>>());
            let odds = of("polymarket:").into_iter().map(|(id, price)| RealPrediction {
                symbol: id[11..].into(),
                id,
                price,
                no_price: Some(1.0 - price),
                liquidity: 5e4,
                end_at: Some(1_900_000_000_000),
            });
            e.apply_polymarket(&odds.collect::<Vec<_>>());
        }
        if k % 40 == 0 {
            let s = of("crypto:").into_iter().map(|(id, p)| BarSeries { bars: bars(p, now, &mut d), id }).collect();
            e.apply_feed_candles(FeedSource::Kraken, Ok(s), 5);
            let s: Vec<BarSeries> = of("alpaca:").into_iter().map(|(id, p)| BarSeries { bars: bars(p, now, &mut d), id }).collect();
            e.apply_bars(&s);
        }
        if k == 3 {
            // Books with stops, whatever the state had.
            for (id, price) in of("crypto:").into_iter().step_by(4) {
                let book = format!("probe{}", id.len() % 3);
                let p = PositionInternal {
                    market: id.clone(),
                    book: book.clone(),
                    venue: Venue::Crypto,
                    symbol: id[7..].into(),
                    qty: 500.0 / price * if id.len() % 2 == 0 { 1.0 } else { -1.0 },
                    avg_price: price,
                    strategy_id: "ema-cross-1".into(),
                    stop: price * if id.len() % 2 == 0 { 0.985 } else { 1.015 },
                    target: price * if id.len() % 2 == 0 { 1.03 } else { 0.97 },
                    trail_ref: price,
                    live: false,
                    demo: false,
                };
                e.positions.insert(pos_key(&book, &id), p);
            }
        }
        e.tick();
        e.finish_scoring();
        if k % 20 == 19 {
            out.push(serde_json::to_value(e.state_with_events()).unwrap());
            out.push(serde_json::json!({ "alerts": e.drain_alerts(), "orders": format!("{}", e.drain_live_orders().len()) }));
        }
        now += 1500;
        TEST_CLOCK.set(Some(now));
    }
    let mut last = serde_json::to_value(e.to_persisted()).unwrap();
    for k in ["forecast_store", "forecast_ledger"] {
        last.as_object_mut().unwrap().remove(k);
    }
    out.push(last);
    std::fs::write(to, serde_json::to_vec(&out).unwrap()).unwrap();
}
