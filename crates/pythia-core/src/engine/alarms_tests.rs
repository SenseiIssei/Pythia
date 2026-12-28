use super::*;

const M5: i64 = 5 * MINUTE;
/// 2026-12-27 00:00 UTC.
const T0: i64 = 1_798_329_600_000;

fn bar(i: i64, high: f64, low: f64, close: f64) -> Ohlc {
    Ohlc { ts: T0 + i * M5, open: close, high, low, close, volume: 1.0 }
}
fn flat(n: i64, p: f64) -> Vec<Ohlc> {
    (0..n).map(|i| bar(i, p, p, p)).collect()
}
fn btc() -> Vec<String> {
    vec!["binance:BTCUSDT".into()]
}
fn new(id: &str, rule: Rule, repeat: bool) -> NewAlarm {
    NewAlarm { id: id.into(), market: "binance:BTCUSDT".into(), rule, repeat }
}
fn price(up: bool, level: f64) -> Rule {
    Rule::Price { up, level }
}
fn ema9(tf: &str) -> Rule {
    Rule::Line { up: true, line: ChartLine::Ema9, tf: tf.into() }
}
fn look(b: &mut Book, bars: &[Ohlc]) -> Vec<(String, Hit)> {
    b.look(M5, |id| (id == "crypto:BTC/USD").then_some(bars))
}

#[derive(Deserialize)]
struct Examples {
    candles: Vec<(i64, f64, f64, f64, f64)>,
    cases: Vec<Case>,
}
#[derive(Deserialize)]
struct Case {
    rule: Rule,
    after: i64,
    repeat: bool,
    hit: Option<Expected>,
}
#[derive(Deserialize)]
struct Expected {
    at: i64,
    value: f64,
    level: f64,
}

#[test]
fn it_goes_off_on_the_same_candle_as_the_window() {
    let e: Examples = serde_json::from_str(include_str!("alarms_examples.json")).unwrap();
    let c: Vec<Ohlc> = e.candles.iter().map(|&(ts, high, low, close, volume)| Ohlc { ts, open: close, high, low, close, volume }).collect();
    assert!(e.cases.iter().filter(|x| x.hit.is_some()).count() >= 15);
    for x in e.cases {
        let got = crossing(&x.rule, &c, M5, x.after, x.repeat);
        assert_eq!(got.map(|(i, ..)| c[i].ts + M5), x.hit.as_ref().map(|h| h.at), "{:?}", x.rule);
        if let (Some((_, v, l)), Some(h)) = (got, x.hit) {
            assert!((v - h.value).abs() < 1e-5 && (l - h.level).abs() < 1e-5, "{:?}: {v} {l}", x.rule);
        }
    }
}

#[test]
fn a_level_goes_off_once_and_only_for_what_came_after_it_was_set() {
    let mut b = Book::default();
    let mut bars = flat(3, 100.0);
    bars[1].high = 120.0;
    let set_at = T0 + 2 * M5 + 1000;
    b.set(new("a", price(true, 110.0), true), M5, &btc(), set_at).unwrap();
    assert!(!b.alarms[0].repeat, "a level is told once");
    // The candle it was set in had been there before: its high does not count.
    bars[2].high = 115.0;
    assert_eq!(look(&mut b, &bars), vec![]);
    bars.push(bar(3, 111.0, 99.0, 105.0));
    let hits = look(&mut b, &bars);
    assert_eq!(hits, vec![("a".into(), Hit { at: T0 + 4 * M5, what: ChartWhat::Price { up: true, level: 110.0, price: 105.0 } })]);
    // Not told yet (the hour is used up): found again.
    assert_eq!(look(&mut b, &bars), hits);
    b.told("a", &hits[0].1, "sent");
    assert!(b.idle());
    bars.push(bar(4, 130.0, 99.0, 130.0));
    assert_eq!(look(&mut b, &bars), vec![]);
}

#[test]
fn what_was_missed_while_the_server_was_off_is_told_with_its_time() {
    let mut b = Book::default();
    b.set(new("a", price(false, 90.0), false), M5, &btc(), T0).unwrap();
    let mut bars = flat(40, 100.0);
    bars[3].low = 89.0;
    let (_, hit) = look(&mut b, &bars).remove(0);
    let alert = b.alarms[0].alert(&hit, T0 + 40 * M5);
    assert_eq!((alert.key.as_str(), alert.market.as_str(), alert.ago_min), (format!("a:{}", (T0 + 4 * M5) / MINUTE).as_str(), "BTC/USDT", 180));
    assert_eq!(alert.check(), Ok(()));
}

#[test]
fn whoever_is_first_tells_it_and_the_other_does_not() {
    let hit = |at| Hit { at, what: ChartWhat::Price { up: true, level: 110.0, price: 111.0 } };
    let mut b = Book::default();
    b.set(new("a", price(true, 110.0), false), M5, &btc(), T0).unwrap();
    // The device was first: the server stays quiet.
    let Claim::Mine(before) = b.claim("a", &hit(T0 + M5)) else { panic!() };
    let mut bars = flat(3, 100.0);
    bars[2].high = 112.0;
    assert_eq!(look(&mut b, &bars), vec![]);
    // Its message failed: the server takes over.
    b.put_back(*before);
    let got = look(&mut b, &bars).remove(0).1;
    b.told("a", &got, "quiet");
    // The device sees it much later.
    assert_eq!(b.claim("a", &hit(T0 + 90 * M5)), Claim::Already("quiet".into()));
    assert_eq!(b.claim("zz", &hit(T0)), Claim::Unknown);
}

#[test]
fn a_repeating_alarm_takes_the_neighbour_candle_for_the_same_event() {
    let what = ChartWhat::Line { up: true, line: ChartLine::Ema9, level: 1.0, price: 2.0, tf: "5m".into() };
    let hit = |n: i64| Hit { at: T0 + n * M5, what: what.clone() };
    let mut b = Book::default();
    b.set(new("a", ema9("5m"), true), M5, &btc(), T0).unwrap();
    b.told("a", &hit(50), "sent");
    assert!(!b.idle());
    assert_eq!(b.claim("a", &hit(51)), Claim::Already("sent".into()));
    assert_eq!(b.claim("a", &hit(49)), Claim::Already("sent".into()));
    assert!(matches!(b.claim("a", &hit(52)), Claim::Mine(_)), "up again needs a candle down in between");

    // The same through its own candles: a jump on candle 60, told by the device one candle earlier.
    let mut b = Book::default();
    b.set(new("a", ema9("5m"), true), M5, &btc(), T0).unwrap();
    let mut bars = flat(60, 100.0);
    bars.push(bar(60, 105.0, 100.0, 105.0));
    assert_eq!(look(&mut b.clone(), &bars).len(), 1);
    b.claim("a", &hit(60));
    assert_eq!(look(&mut b, &bars), vec![]);
}

#[test]
fn longer_candles_are_whole_and_closed() {
    // Starts at 00:05: the first quarter hour is not whole.
    let bars: Vec<Ohlc> = (1..8).map(|i| bar(i, 100.0 + i as f64, 90.0 - i as f64, 95.0 + i as f64)).collect();
    let c = longer(&bars, M5, 3 * M5);
    assert_eq!(c.len(), 1, "00:15 is whole, 00:30 still runs");
    assert_eq!((c[0].ts, c[0].high, c[0].low, c[0].close, c[0].volume), (T0 + 3 * M5, 105.0, 85.0, 100.0, 3.0));
    let more: Vec<Ohlc> = (1..9).map(|i| bar(i, 1.0, 1.0, 1.0)).collect();
    assert_eq!(longer(&more, M5, 3 * M5).len(), 2);
}

#[test]
fn it_says_which_candles_it_can_watch() {
    let f = frames(M5);
    assert_eq!(f["rsi"], ["5m", "15m", "30m", "1h"]);
    assert_eq!(f["vwap"], ["5m", "15m", "30m", "1h", "4h"]);
    assert_eq!(f["sma50"], ["5m", "15m", "30m", "1h"]);
    assert_eq!(f["ema9"], ["5m", "15m", "30m", "1h"]);
    // Twelve hours of minutes do not reach back to midnight.
    assert_eq!(frames(MINUTE)["vwap"], Vec::<&str>::new());
}

#[test]
fn too_little_history_waits_instead_of_guessing() {
    let mut b = Book::default();
    b.set(new("a", ema9("1h"), false), M5, &btc(), T0).unwrap();
    // A fallback source with 25 hours only.
    let mut bars = flat(300, 100.0);
    bars[299].close = 200.0;
    assert_eq!(look(&mut b, &bars), vec![]);
    assert_eq!(b.alarms[0].seen, 0, "looked at again once there is more");
}

#[test]
fn it_refuses_what_it_cannot_watch_and_is_bounded() {
    let mut b = Book::default();
    let mut no = |a: NewAlarm| b.set(a, M5, &btc(), T0).unwrap_err();
    assert!(no(new("A b", price(true, 1.0), false)).contains("id"));
    assert!(no(NewAlarm { market: "hyperliquid:BTC".into(), ..new("a", price(true, 1.0), false) }).contains("market"));
    assert!(no(new("a", price(true, -1.0), false)).contains("level"));
    assert!(no(new("a", price(true, f64::NAN), false)).contains("level"));
    assert!(no(new("a", ema9("4h"), false)).contains("candle"));
    assert!(no(new("a", ema9("1m"), false)).contains("candle"));
    assert!(no(new("a", ema9("7m"), false)).contains("candle"));

    for i in 0..MAX_ON {
        b.set(new(&format!("a{i}"), price(true, 1.0), false), M5, &btc(), T0).unwrap();
    }
    assert!(b.set(new("more", price(true, 1.0), false), M5, &btc(), T0).unwrap_err().contains("at most 30"));
    b.set(new("a3", price(true, 2.0), false), M5, &btc(), T0).unwrap();
    assert_eq!(b.alarms.len(), MAX_ON, "the same id is set anew");
    // Those that went off make room, and the oldest of them go.
    let hit = Hit { at: T0, what: ChartWhat::Price { up: true, level: 1.0, price: 1.0 } };
    for i in 0..200 {
        b.alarms.iter().map(|a| a.id.clone()).collect::<Vec<_>>().iter().for_each(|id| b.told(id, &hit, "sent"));
        b.set(new(&format!("b{i}"), price(true, 1.0), false), M5, &btc(), T0).unwrap();
    }
    assert_eq!(b.alarms.len(), MAX_KEPT);
    assert!(b.remove("b199") && !b.remove("b199"));
}

#[test]
fn it_sleeps_until_the_next_candle_can_be_there() {
    let bars = flat(10, 1.0);
    let mut b = Book::default();
    let next = |b: &Book| b.next_look(M5, |_| Some(&bars[..]));
    assert_eq!(next(&b), None);
    b.set(new("a", price(true, 2.0), false), M5, &btc(), T0).unwrap();
    assert_eq!(next(&b), Some(T0 + 11 * M5));
}

#[test]
fn the_list_survives_being_written_and_read() {
    let mut b = Book::default();
    b.set(new("a", ema9("15m"), true), M5, &btc(), T0).unwrap();
    b.told("a", &Hit { at: T0, what: ChartWhat::Rsi { up: true, level: 30.0, value: 31.0, price: 1.0, tf: "5m".into() } }, "sent");
    let text = serde_json::to_string(&b).unwrap();
    assert_eq!(serde_json::from_str::<Book>(&text).unwrap(), b);
}

/// `cargo test --release -p pythia-core alarms -- --ignored --nocapture`
#[test]
#[ignore = "a measurement"]
fn how_long_a_look_takes() {
    let mut bars = flat(720, 100.0);
    for (i, b) in bars.iter_mut().enumerate() {
        b.close = 100.0 + (i as f64 / 9.0).sin();
    }
    let mut full = Book::default();
    for i in 0..MAX_ON {
        full.set(new(&format!("a{i}"), Rule::Rsi { up: true, level: 99.9, tf: if i % 2 == 0 { "5m" } else { "1h" }.into() }, true), M5, &btc(), T0).unwrap();
    }
    let t = std::time::Instant::now();
    for _ in 0..1000 {
        assert!(look(&mut full.clone(), &bars).is_empty());
    }
    println!("{} alarms: {:.1} microseconds a look", MAX_ON, t.elapsed().as_secs_f64() * 1000.0);
    println!("list on disk: {} bytes, in memory about {}", serde_json::to_vec(&full).unwrap().len(), MAX_ON * (std::mem::size_of::<Alarm>() + 30));
}
