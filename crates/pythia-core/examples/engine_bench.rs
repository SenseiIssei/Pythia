//! What the engine costs with a real state: `cargo run --release -p pythia-core --example engine_bench -- <copy of state.json>`.
//! Median and worst tick, the state pushed to a client, a save, and the bytes held. Works on a copy: it
//! writes `<copy>.bench.json` next to it. No network, no keys.

use pythia_core::engine::Engine;
use pythia_core::feeds::{ws::Snapshot, FeedConfig, FeedSource, StreamStatus};
use pythia_core::marketdata::{BarSeries, Ohlc, RealEquity, RealPrediction};
use pythia_core::persist::{self, Loaded};
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
use std::sync::Mutex;
use std::time::Instant;

struct Counting;
static NOW: AtomicUsize = AtomicUsize::new(0);
static PEAK: AtomicUsize = AtomicUsize::new(0);
static TOTAL: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        TOTAL.fetch_add(l.size(), Relaxed);
        PEAK.fetch_max(NOW.fetch_add(l.size(), Relaxed) + l.size(), Relaxed);
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        NOW.fetch_sub(l.size(), Relaxed);
        unsafe { System.dealloc(p, l) }
    }
}

#[global_allocator]
static A: Counting = Counting;

const MB: f64 = 1_048_576.0;

fn bars(n: usize, last: f64, now: i64, seed: u64) -> Vec<Ohlc> {
    let mut s = seed | 1;
    let mut p = last;
    let newest = now / 300_000 * 300_000 - 300_000;
    let mut v: Vec<Ohlc> = (0..n)
        .map(|i| {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            let close = p;
            p *= 1.0 + 0.004 * ((s >> 11) as f64 / (1u64 << 53) as f64 - 0.5);
            Ohlc { ts: newest - i as i64 * 300_000, open: p, high: close.max(p) * 1.001, low: close.min(p) * 0.999, close, volume: 1000.0 }
        })
        .collect();
    v.reverse();
    v
}

/// Median, 95th and worst of the timings, in milliseconds.
fn row(name: &str, mut t: Vec<f64>) {
    t.sort_by(f64::total_cmp);
    let at = |q: f64| t[((t.len() - 1) as f64 * q) as usize];
    println!("{name:<34} median {:>8.3} ms   p95 {:>8.3}   worst {:>8.3}   n {}", at(0.5), at(0.95), at(1.0), t.len());
}

fn ms(t: Instant) -> f64 {
    t.elapsed().as_secs_f64() * 1000.0
}

fn main() {
    let path = std::path::PathBuf::from(std::env::args().nth(1).expect("a copy of state.json"));
    let ticks: usize = std::env::args().nth(2).and_then(|v| v.parse().ok()).unwrap_or(300);
    let Loaded::Restored(p) = persist::load(&path) else { panic!("not a state file") };
    let saved = p.prices.clone();
    let mut e = Engine::new();
    e.apply_persisted(*p);
    e.start_feeds(FeedConfig::default());
    let now = chrono::Utc::now().timestamp_millis();

    let price = |id: &str| saved.get(id).map(|x| x.0);
    let mut crypto: Vec<(String, f64)> = saved.iter().filter_map(|(k, v)| Some((k.strip_prefix("crypto:")?.to_string(), v.0))).collect();
    crypto.sort_by(|a, b| a.0.cmp(&b.0));
    let stream = |k: usize| {
        let quotes = crypto.iter().map(|(s, p)| (s.clone(), (p * (1.0 + 1e-5 * (k % 7) as f64), 0.01))).collect();
        let t = Some(chrono::Utc::now().timestamp_millis());
        let status =
            StreamStatus { enabled: true, source: Some(FeedSource::KrakenWs), connected: true, since: t, last_message: t, ..Default::default() };
        Snapshot { status, quotes }
    };
    e.apply_stream(stream(0));
    let series = |n: usize, id: &str, seed: u64| price(id).map(|p| BarSeries { id: id.into(), bars: bars(n, p, now, seed) });
    let c: Vec<BarSeries> = crypto.iter().enumerate().filter_map(|(i, (s, _))| series(720, &format!("crypto:{s}"), 77 + i as u64)).collect();
    e.apply_feed_candles(FeedSource::Kraken, Ok(c), 5);
    let mut stocks: Vec<String> = saved.keys().filter(|k| k.starts_with("alpaca:")).cloned().collect();
    stocks.sort();
    let s: Vec<BarSeries> = stocks.iter().enumerate().filter_map(|(i, id)| series(700, id, 9001 + i as u64)).collect();
    e.apply_bars(&s);
    let quotes: Vec<RealEquity> = stocks
        .iter()
        .map(|id| RealEquity { id: id.clone(), symbol: id[7..].into(), price: price(id).unwrap_or(1.0), change24h: 0.0 })
        .collect();
    e.apply_alpaca(&quotes);
    let mut poly: Vec<&String> = saved.keys().filter(|k| k.starts_with("polymarket:")).collect();
    poly.sort();
    let poly: Vec<RealPrediction> = poly
        .iter()
        .map(|id| RealPrediction {
            id: id.to_string(),
            symbol: id[11..].into(),
            price: price(id).unwrap_or(0.5),
            no_price: Some(1.0 - price(id).unwrap_or(0.5)),
            liquidity: 50_000.0,
            end_at: Some(now + 90 * 86_400_000),
        })
        .collect();
    e.apply_polymarket(&poly);

    let (mut plain, mut fifth, mut sweep, mut intake) = (vec![], vec![], vec![], vec![]);
    let alloc0 = TOTAL.load(Relaxed);
    for k in 1..=ticks {
        let snap = stream(k);
        let t = Instant::now();
        e.apply_stream(snap);
        intake.push(ms(t));
        let t = Instant::now();
        e.tick();
        let d = ms(t);
        match k % 10 {
            1 => sweep.push(d),
            0 | 5 => fifth.push(d),
            _ => plain.push(d),
        }
        e.drain_alerts();
        e.drain_alert_events();
        e.drain_live_orders();
    }
    println!("{} markets, {} forecasts, {} positions, {} orders", e.state().markets.len(), e.state().forecast_stats.recorded, e.state().positions.len(), e.state().orders.len());
    println!("allocated per tick with intake      {:.2} MB", (TOTAL.load(Relaxed) - alloc0) as f64 / MB / ticks as f64);
    row("stream prices into the engine", intake);
    row("tick, plain", plain);
    row("tick with strategies (every 5th)", fifth);
    row("tick with forecasts (every 10th)", sweep);

    let (mut build, mut ser, mut size) = (vec![], vec![], 0);
    for _ in 0..60 {
        let t = Instant::now();
        let st = e.state();
        build.push(ms(t));
        let t = Instant::now();
        size = serde_json::to_string(&st).unwrap().len();
        ser.push(ms(t));
    }
    row("state()", build);
    row("state to JSON", ser);
    println!("state JSON                          {:.0} kB", size as f64 / 1024.0);

    println!("held by the engine                  {:.1} MB", NOW.load(Relaxed) as f64 / MB);
    let out = path.with_extension("bench.json");
    let e = Mutex::new(e);
    let (mut save, mut held) = (vec![], vec![]);
    PEAK.store(NOW.load(Relaxed), Relaxed);
    let before = NOW.load(Relaxed);
    for _ in 0..8 {
        let t = Instant::now();
        persist::save_engine(&out, &e).unwrap();
        save.push(ms(t));
        let t = Instant::now();
        std::hint::black_box(e.lock().unwrap().to_persisted());
        held.push(ms(t));
    }
    row("save", save);
    row("of it with the engine locked", held);
    println!("extra memory during a save          {:.1} MB", (PEAK.load(Relaxed) - before) as f64 / MB);
    println!("state file                          {:.2} MB", std::fs::metadata(&out).map(|m| m.len()).unwrap_or(0) as f64 / MB);
    let _ = std::fs::remove_file(&out);
}
