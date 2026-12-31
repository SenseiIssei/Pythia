use super::*;
use serde_json::json;

const T: i64 = 1_798_675_200_000; // 2026-12-31 00:00 UTC

#[test]
fn addresses_are_built_from_plain_names_only() {
    let fx = tiingo_url("FX:EURUSD", "5m", T, 100).unwrap();
    assert!(fx.starts_with("https://api.tiingo.com/tiingo/fx/eurusd/prices?startDate=2026-12-2"), "{fx}");
    assert!(fx.ends_with("&endDate=2027-01-01&resampleFreq=5min"), "{fx}");
    assert!(tiingo_url("AAPL", "1h", T, 100).unwrap().contains("/iex/aapl/prices?"));
    assert!(tiingo_url("BRK-B", "1d", T, 1000).unwrap().contains("/tiingo/daily/brk-b/prices?startDate=2022"));
    for bad in ["", "A/B", "A?x=1", "FX:EUR", "FX:EUR/US", "../x", "A B", "AAAAAAAAAAAAAAAAAAAAAAAA"] {
        assert!(tiingo_url(bad, "1h", T, 10).is_none(), "{bad}");
    }
    assert!(tiingo_url("AAPL", "7m", T, 10).is_none());
    let u = alpha_url(&[("function", "SYMBOL_SEARCH"), ("keywords", "a&apikey=x")], "k");
    assert!(u.as_str().contains("keywords=a%26apikey%3Dx&apikey=k"));
}

#[test]
fn days_of_shares_use_the_corrected_prices() {
    let rows = json!([
        { "date": "2026-12-30T00:00:00.000Z", "open": 400.0, "high": 410.0, "low": 390.0, "close": 404.0, "volume": 10, "adjOpen": 100.0, "adjHigh": 102.5, "adjLow": 97.5, "adjClose": 101.0, "adjVolume": 40 },
        { "date": "2026-12-29T00:00:00.000Z", "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5 },
        { "date": "2026-12-28T00:00:00.000Z", "open": 1.0, "high": 2.0, "low": 0.5, "close": 0.0 },
        { "date": "nonsense" }
    ]);
    let b = parse_tiingo(&rows);
    assert_eq!(b.len(), 2);
    assert!(b[0].t < b[1].t);
    assert_eq!((b[1].o, b[1].c, b[1].v), (100.0, 101.0, 40.0));
    assert_eq!(b[0].v, 0.0);
    assert!(parse_tiingo(&json!({ "detail": "no" })).is_empty());
}

#[test]
fn alpha_vantage_days_and_its_refusals() {
    // The shape of a real answer for MBG.DEX, read on 2026-12-31.
    let v = json!({ "Meta Data": { "2. Symbol": "MBG.DEX" }, "Time Series (Daily)": {
        "2026-12-30": { "1. open": "39.7150", "2. high": "40.0850", "3. low": "39.7150", "4. close": "39.9000", "5. volume": "1534884" },
        "2026-12-29": { "1. open": "39.5000", "2. high": "39.7650", "3. low": "39.4450", "4. close": "39.7150", "5. volume": "1786439" } } });
    let b = parse_alpha(&v).unwrap();
    assert_eq!((b.len(), b[1].c, b[1].t), (2, 39.9, T - DAY));
    let fx = json!({ "Time Series FX (Daily)": { "2026-12-30": { "1. open": "1.06250", "2. high": "1.06330", "3. low": "1.05940", "4. close": "1.05980" } } });
    assert_eq!(parse_alpha(&fx).unwrap()[0].v, 0.0);
    let no = |k: &str, text: &str| parse_alpha(&json!({ k: text })).unwrap_err();
    assert_eq!(no("Information", "We have detected your API key as SECRET and our standard API rate limit is 25 requests per day."), "limit");
    assert_eq!(no("Information", "This is a premium endpoint."), "paid");
    assert_eq!(no("Information", "The **demo** API key is for demo purposes only."), "refused");
    assert_eq!(no("Error Message", "Invalid API call."), "unknown");
    assert_eq!(parse_alpha(&json!({})).unwrap_err(), "down");
}

#[test]
fn searches_keep_only_names_that_can_be_asked_for() {
    let v = json!({ "bestMatches": [
        { "1. symbol": "TSCO.LON", "2. name": "Tesco PLC", "4. region": "United Kingdom", "8. currency": "GBX" },
        { "1. symbol": "BAD/ONE", "2. name": "x" } ] });
    assert_eq!(parse_hits(ALPHA, &v).unwrap(), vec![WorldHit { symbol: "TSCO.LON".into(), name: "Tesco PLC".into(), place: "United Kingdom".into(), currency: "GBX".into() }]);
    let t = json!([{ "ticker": "aapl", "name": "Apple Inc", "assetType": "Stock", "isActive": true }, { "ticker": "old", "name": "Gone", "isActive": false }]);
    let h = parse_hits(TIINGO, &t).unwrap();
    assert_eq!((h.len(), h[0].symbol.as_str()), (1, "AAPL"));
    assert_eq!(parse_hits(ALPHA, &json!({ "Note": "5 calls per minute" })).unwrap_err(), "limit");
}

#[test]
fn a_page_ends_before_the_time_asked_for() {
    let bars: Vec<ChartBar> = (0..10).map(|i| ChartBar { t: i * 10, o: 1.0, h: 1.0, l: 1.0, c: 1.0, v: 0.0 }).collect();
    let t = |b: Vec<ChartBar>| b.iter().map(|x| x.t).collect::<Vec<_>>();
    assert_eq!(t(last(bars.clone(), Some(50), 3)), vec![20, 30, 40]);
    assert_eq!(t(last(bars.clone(), None, 2)), vec![80, 90]);
    assert!(last(bars, Some(0), 5).is_empty());
}

#[test]
fn the_shelf_stays_small_and_fresh() {
    let mut s = Shelf::default();
    let start = Instant::now();
    for i in 0..KEPT + 5 {
        put(&mut s, &format!("S{i}"), &[], start + Duration::from_secs(i as u64));
    }
    assert_eq!(s.len(), KEPT);
    assert!(!s.contains_key("S0") && s.contains_key(&format!("S{}", KEPT + 4)));
    put(&mut s, "NEW", &[], start + KEEP + Duration::from_secs(100));
    assert_eq!(s.len(), 1);
}

#[tokio::test]
async fn without_a_key_and_for_short_candles_nothing_is_asked() {
    assert_eq!(key_from(|_| None, TIINGO).unwrap_err(), "nokey");
    assert_eq!(key_from(|_| Some("  ".into()), ALPHA).unwrap_err(), "nokey");
    assert_eq!(key_from(|_| Some("x".into()), "other").unwrap_err(), "unknown");
    assert_eq!(key_from(|s| Some(format!(" {s} ")), TIINGO).unwrap(), "tiingo");
    assert_eq!(fetch_bars(ALPHA, "k", "SAP.DEX", "1h", None, 10).await.unwrap_err(), "days");
    assert_eq!(fetch_bars(ALPHA, "k", "A/B", "1d", None, 10).await.unwrap_err(), "unknown");
    assert_eq!(fetch_bars(TIINGO, "k", "A/B", "1d", None, 10).await.unwrap_err(), "unknown");
}
