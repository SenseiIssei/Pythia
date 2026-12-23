//! What one scan of the chart patterns costs: `cargo run --release -p pythia-core --example chart_patterns_bench`.
//! Times 500 and 1,000 bars and counts the bytes the scan allocates (its peak above the bars themselves).

use pythia_core::engine::chart_patterns::{scan, ChartParams};
use pythia_core::marketdata::Ohlc;
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

struct Counting;
static NOW: AtomicUsize = AtomicUsize::new(0);
static PEAK: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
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

fn walk(n: usize) -> Vec<Ohlc> {
    let (mut s, mut p) = (7u64, 100.0f64);
    let mut rnd = || {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        (s >> 11) as f64 / (1u64 << 53) as f64 - 0.5
    };
    (0..n)
        .map(|i| {
            let open = p;
            let (mut high, mut low) = (p, p);
            for _ in 0..12 {
                p *= 1.0 + 0.01 * rnd();
                high = high.max(p);
                low = low.min(p);
            }
            Ohlc { ts: i as i64 * 3_600_000, open, high, low, close: p, volume: 1.0 }
        })
        .collect()
}

fn main() {
    for n in [500, 1000] {
        let bars = walk(n);
        let base = NOW.load(Relaxed);
        PEAK.store(base, Relaxed);
        let found = scan(&bars, &ChartParams::default()).patterns.len();
        let peak = PEAK.load(Relaxed) - base;
        let t = std::time::Instant::now();
        for _ in 0..2000 {
            std::hint::black_box(scan(std::hint::black_box(&bars), &ChartParams::default()));
        }
        let us = t.elapsed().as_secs_f64() * 1e6 / 2000.0;
        println!("{n} bars: {us:.0} us a scan, {} KB at its peak, {found} patterns returned", peak / 1024);
    }
}
