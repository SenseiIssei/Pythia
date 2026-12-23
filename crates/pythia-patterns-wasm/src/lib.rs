//! The engine's chart pattern search (`pythia-core/src/engine/chart_patterns.rs`) for the app in a browser, where
//! there is no engine: the same source file, not a copy, behind two plain functions. The compiled file lies at
//! `src/trading/patterns.wasm`; `npm run patterns` makes it anew after a change there, and
//! `src/trading/patternScan.test.ts` compares it with the lab's fixture.

#[allow(dead_code)]
#[path = "../../pythia-core/src/engine/chart_patterns.rs"]
mod chart_patterns;

mod marketdata {
    #[derive(Debug, Clone, Copy, PartialEq)]
    pub struct Ohlc {
        pub ts: i64,
        pub open: f64,
        pub high: f64,
        pub low: f64,
        pub close: f64,
        pub volume: f64,
    }
}

use chart_patterns::{scan, ChartParams};
use marketdata::Ohlc;
use std::cell::RefCell;

const COLS: usize = 5;

thread_local! {
    /// Candles in: open times, then opens, highs, lows and closes.
    static BARS: RefCell<Vec<f64>> = const { RefCell::new(Vec::new()) };
    /// The answer out, as JSON.
    static OUT: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) };
}

/// Room for `n` candles, to be filled column by column before `find`.
#[no_mangle]
pub extern "C" fn room(n: usize) -> *mut f64 {
    BARS.with_borrow_mut(|b| {
        b.clear();
        b.resize(n * COLS, 0.0);
        b.as_mut_ptr()
    })
}

/// Searches the candles. `measured` picks the lab's numbers for coins: 1 for 1h, 2 for 4h, 3 for 1d, else none.
/// Returns the length of the answer; `answer` says where it is.
#[no_mangle]
pub extern "C" fn find(measured: u32, ended: usize) -> usize {
    let bars: Vec<Ohlc> = BARS.with_borrow(|b| {
        let n = b.len() / COLS;
        (0..n)
            .map(|i| Ohlc { ts: b[i] as i64, open: b[n + i], high: b[2 * n + i], low: b[3 * n + i], close: b[4 * n + i], volume: 0.0 })
            .collect()
    });
    let (market, tf) = match measured {
        1 => ("crypto", "1h"),
        2 => ("crypto", "4h"),
        3 => ("crypto", "1d"),
        _ => ("", ""),
    };
    let found = scan(&bars, &ChartParams { ended, market, tf });
    OUT.with_borrow_mut(|o| {
        o.clear();
        // A list of plain numbers and words always becomes JSON.
        let _ = serde_json::to_writer(&mut *o, &found);
        o.len()
    })
}

#[no_mangle]
pub extern "C" fn answer() -> *const u8 {
    OUT.with_borrow(|o| o.as_ptr())
}
