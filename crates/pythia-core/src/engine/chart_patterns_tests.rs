//! The chart patterns against the research lab's fixture (`tests/fixtures/chart_patterns_parity.json`, written by
//! `python -m lab.chartpatterns.export_fixture`), and that no bar changes what was known before it.

use super::chart_patterns::{clean, run, scan, stats_for, ChartParams, NAMES};
use crate::marketdata::Ohlc;
use serde_json::Value;
use std::collections::HashSet;

fn fixture() -> Value {
    serde_json::from_str(include_str!("../../tests/fixtures/chart_patterns_parity.json")).expect("fixture parses")
}

fn bars_of(f: &Value, s: &Value) -> Vec<Ohlc> {
    let (t0, step) = (f["t0"].as_i64().unwrap(), f["step"].as_i64().unwrap());
    let col = |k: &str| -> Vec<f64> { s[k].as_array().unwrap().iter().map(|v| v.as_f64().unwrap_or(f64::NAN)).collect() };
    let (o, h, l, c) = (col("o"), col("h"), col("l"), col("c"));
    (0..o.len())
        .map(|i| Ohlc { ts: t0 + step * i as i64, open: o[i], high: h[i], low: l[i], close: c[i], volume: 0.0 })
        .collect()
}

/// Equal up to the last place: serde_json's reader may be one unit off on 17 digits, the detector is not.
fn same(a: f64, b: f64) -> bool {
    (a - b).abs() <= 4e-16 * a.abs().max(b.abs())
}

fn same_value(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Number(x), Value::Number(y)) => match (x.as_i64(), y.as_i64()) {
            (Some(i), Some(j)) => i == j,
            _ => same(x.as_f64().unwrap(), y.as_f64().unwrap()),
        },
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(i, j)| same_value(i, j)),
        (Value::Object(x), Value::Object(y)) => {
            x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| same_value(v, w)))
        }
        _ => a == b,
    }
}

#[test]
fn every_pattern_equals_the_labs() {
    let f = fixture();
    let mut fired = HashSet::new();
    let mut count = 0;
    for s in f["series"].as_array().unwrap() {
        let name = s["name"].as_str().unwrap();
        let bars = bars_of(&f, s);
        let got = run(&clean(&bars));
        let want = s["patterns"].as_array().unwrap();
        assert_eq!(got.len(), want.len(), "{name}");
        for (p, w) in got.iter().zip(want) {
            let state = serde_json::to_value(p.state).unwrap();
            let head = serde_json::json!([
                p.name, p.dir0, p.dir, p.scale, state, p.known, p.t_trig, p.t_end, p.end, p.life,
                (p.t_trig >= 0).then_some(p.p_trig), p.inv, p.target,
                p.points.iter().map(|x| x.0).collect::<Vec<_>>(),
                p.points.iter().map(|x| x.1).collect::<Vec<_>>(),
            ]);
            assert!(same_value(&head, w), "{name}\n got {head}\nwant {w}");
            if p.t_trig >= 0 {
                fired.insert((p.name, p.dir));
            }
            count += 1;
        }
    }
    let signals = f["signals"].as_array().unwrap();
    assert_eq!(signals.len(), 49);
    for s in signals {
        let key = (s[0].as_str().unwrap(), s[1].as_i64().unwrap() as i8);
        assert!(fired.contains(&key), "{key:?} never fires in the fixture");
        assert!(NAMES.contains(&key.0));
    }
    assert!(count > 1500, "{count}");
}

#[test]
fn the_json_equals_the_labs() {
    let f = fixture();
    let bars = bars_of(&f, &f["series"][0]);
    let got = serde_json::to_value(scan(&bars, &ChartParams::default())).unwrap();
    let want = &f["scan"];
    for (g, w) in got["patterns"].as_array().unwrap().iter().zip(want["patterns"].as_array().unwrap()) {
        assert!(same_value(g, w), "\n got {g}\nwant {w}");
    }
    assert!(same_value(&got, want));
}

#[test]
fn later_bars_change_nothing_known_before() {
    let f = fixture();
    let bars = clean(&bars_of(&f, &f["series"][1])).into_owned();
    let bars = &bars[..500];
    type Key = (i64, &'static str, i8, u8, Option<f64>, Option<f64>);
    let key = |n: usize, upto: i64| -> Vec<Key> {
        let mut v: Vec<_> = (run(&bars[..n]).iter())
            .filter(|p| p.t_trig >= 0 && p.t_trig < upto)
            .map(|p| (p.t_trig, p.name, p.dir, p.scale, p.inv, p.target))
            .collect();
        v.sort_by(|a, b| a.partial_cmp(b).unwrap());
        v
    };
    assert!(key(500, 500).len() > 20);
    for n in (60..500).step_by(11) {
        assert_eq!(key(n, n as i64), key(500, n as i64), "{n} bars");
    }
}

#[test]
fn short_and_empty_input() {
    let r = scan(&[], &ChartParams::default());
    assert_eq!((r.bars, r.last_ts, r.patterns.len()), (0, None, 0));
    let flat = Ohlc { ts: 0, open: 1.0, high: 1.0, low: 1.0, close: 1.0, volume: 0.0 };
    let bars: Vec<Ohlc> = (0..300).map(|i| Ohlc { ts: i * 60_000, ..flat }).collect();
    assert!(scan(&bars, &ChartParams::default()).patterns.is_empty());
    assert!(scan(&bars[..59], &ChartParams::default()).patterns.is_empty());
}

#[test]
fn stats_need_a_market_and_a_timeframe() {
    assert_eq!(stats_for("double_bottom", 1, "", ""), None);
    assert_eq!(stats_for("no_such_pattern", 1, "crypto", "1d"), None);
    let s = stats_for("double_bottom", 1, "crypto", "1h").expect("measured by the study");
    assert!(s.n >= 50 && s.hit > 0.0 && s.hit < 1.0 && s.random > 0.0 && s.random < 1.0);
}
