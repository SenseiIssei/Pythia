//! Markets beyond the exchanges, read-only and with the owner's own free
//! data key: currencies, metals and US shares from Tiingo, shares of many
//! countries (days only) from Alpha Vantage. The keys stay here, in the
//! program's core; the window only sees candles and names.
//!
//! Both services let people bring their own key to a program and forbid
//! passing the data on, so nothing is stored or shared here: only the last
//! answers stay in memory for a while, because Alpha Vantage's free plan
//! allows 25 reads a day.
//!
//! Errors are short codes; the window has the words for them.

use crate::stocks::{timeframe, ChartBar, MAX_BARS};
use serde::Serialize;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

pub const TIINGO: &str = "tiingo";
pub const ALPHA: &str = "alphavantage";
/// The vault slots, one per service, each with the field `key`.
pub const SLOTS: [&str; 2] = [TIINGO, ALPHA];

const DAY: i64 = 86_400_000;

/// The key of one service: from the key store or the environment.
pub fn key_from(get: impl Fn(&str) -> Option<String>, source: &str) -> Result<String, String> {
    if !SLOTS.contains(&source) {
        return Err("unknown".into());
    }
    get(source).map(|k| k.trim().to_string()).filter(|k| !k.is_empty()).ok_or_else(|| "nokey".into())
}

/// The environment variable of a backend that holds the key.
pub fn env_name(source: &str) -> &'static str {
    if source == TIINGO {
        "TIINGO_TOKEN"
    } else {
        "ALPHAVANTAGE_KEY"
    }
}

/// `FX:EURUSD` becomes `("EUR", "USD")`.
fn pair(symbol: &str) -> Option<(&str, &str)> {
    let p = symbol.strip_prefix("FX:")?;
    (p.len() == 6 && p.bytes().all(|b| b.is_ascii_uppercase())).then(|| p.split_at(3))
}

/// Letters, digits, dot and dash: nothing that could change an address.
fn plain(symbol: &str) -> bool {
    !symbol.is_empty() && symbol.len() <= 20 && symbol.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
}

fn date(ms: i64) -> String {
    chrono::DateTime::from_timestamp_millis(ms).map(|d| d.format("%Y-%m-%d").to_string()).unwrap_or_default()
}

/// The address of one read at Tiingo: the `count` candles before `end`, with
/// room for nights and weekends.
pub fn tiingo_url(symbol: &str, tf: &str, end: i64, count: usize) -> Option<String> {
    let (_, ms) = timeframe(tf)?;
    let fx = pair(symbol);
    if fx.is_none() && !plain(symbol) {
        return None;
    }
    let tenths = if fx.is_some() || ms >= DAY { 16 } else { 50 };
    let start = date(end - count.clamp(1, MAX_BARS) as i64 * ms * tenths / 10 - 3 * DAY);
    let until = date(end + DAY);
    let freq = match tf {
        "1h" => "1hour".to_string(),
        "4h" => "4hour".to_string(),
        "1d" => "1day".to_string(),
        m => format!("{}min", m.trim_end_matches('m')),
    };
    let name = symbol.trim_start_matches("FX:").to_ascii_lowercase();
    Some(if fx.is_some() {
        format!("https://api.tiingo.com/tiingo/fx/{name}/prices?startDate={start}&endDate={until}&resampleFreq={freq}")
    } else if ms >= DAY {
        format!("https://api.tiingo.com/tiingo/daily/{name}/prices?startDate={start}&endDate={until}")
    } else {
        format!("https://api.tiingo.com/iex/{name}/prices?startDate={start}&endDate={until}&resampleFreq={freq}&columns=open,high,low,close,volume")
    })
}

fn tidy(mut out: Vec<ChartBar>) -> Vec<ChartBar> {
    out.retain(|b| b.c > 0.0 && b.o > 0.0 && b.h > 0.0 && b.l > 0.0);
    out.sort_by_key(|b| b.t);
    out.dedup_by_key(|b| b.t);
    out
}

/// Tiingo's rows. Days of shares carry prices corrected for splits and
/// payouts, which are the ones to compare over time.
pub fn parse_tiingo(v: &Value) -> Vec<ChartBar> {
    let rows = v.as_array().map(Vec::as_slice).unwrap_or_default();
    tidy(
        rows.iter()
            .filter_map(|r| {
                let n = |adj: &str, raw: &str| r.get(adj).and_then(Value::as_f64).or_else(|| r.get(raw).and_then(Value::as_f64));
                Some(ChartBar {
                    t: chrono::DateTime::parse_from_rfc3339(r.get("date")?.as_str()?).ok()?.timestamp_millis(),
                    o: n("adjOpen", "open")?,
                    h: n("adjHigh", "high")?,
                    l: n("adjLow", "low")?,
                    c: n("adjClose", "close")?,
                    v: n("adjVolume", "volume").unwrap_or(0.0),
                })
            })
            .collect(),
    )
}

/// Alpha Vantage's days, or why there are none. Its own words are never
/// passed on: they can contain the key.
pub fn parse_alpha(v: &Value) -> Result<Vec<ChartBar>, String> {
    if let Some(rows) = v.as_object().and_then(|o| o.iter().find(|(k, _)| k.starts_with("Time Series"))).and_then(|(_, r)| r.as_object()) {
        return Ok(tidy(
            rows.iter()
                .filter_map(|(day, r)| {
                    let n = |k: &str| r.get(k).and_then(Value::as_str).and_then(|x| x.parse::<f64>().ok());
                    Some(ChartBar {
                        t: chrono::NaiveDate::parse_from_str(day, "%Y-%m-%d").ok()?.and_hms_opt(0, 0, 0)?.and_utc().timestamp_millis(),
                        o: n("1. open")?,
                        h: n("2. high")?,
                        l: n("3. low")?,
                        c: n("4. close")?,
                        v: n("5. volume").unwrap_or(0.0),
                    })
                })
                .collect(),
        ));
    }
    Err(alpha_error(v))
}

fn alpha_error(v: &Value) -> String {
    let said = ["Information", "Note"].iter().find_map(|k| v.get(k).and_then(Value::as_str)).unwrap_or_default().to_ascii_lowercase();
    let code = if v.get("Error Message").is_some() {
        "unknown"
    } else if said.contains("rate limit") || said.contains("per day") || said.contains("per minute") || said.contains("per second") {
        "limit"
    } else if said.contains("premium") {
        "paid"
    } else if said.contains("api key") || said.contains("apikey") {
        "refused"
    } else {
        "down"
    };
    code.into()
}

/// A market a search found.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct WorldHit {
    pub symbol: String,
    pub name: String,
    /// The country or the kind, as the service writes it.
    pub place: String,
    pub currency: String,
}

const MAX_HITS: usize = 25;

pub fn parse_hits(source: &str, v: &Value) -> Result<Vec<WorldHit>, String> {
    let text = |r: &Value, k: &str| r.get(k).and_then(Value::as_str).unwrap_or_default().to_string();
    let rows: Vec<WorldHit> = if source == TIINGO {
        v.as_array()
            .ok_or("down")?
            .iter()
            .filter(|r| r.get("isActive").and_then(Value::as_bool) != Some(false))
            .map(|r| WorldHit { symbol: text(r, "ticker").to_ascii_uppercase(), name: text(r, "name"), place: text(r, "assetType"), currency: "USD".into() })
            .collect()
    } else {
        v.get("bestMatches")
            .and_then(Value::as_array)
            .ok_or_else(|| alpha_error(v))?
            .iter()
            .map(|r| WorldHit { symbol: text(r, "1. symbol").to_ascii_uppercase(), name: text(r, "2. name"), place: text(r, "4. region"), currency: text(r, "8. currency") })
            .collect()
    };
    Ok(rows.into_iter().filter(|h| plain(&h.symbol)).take(MAX_HITS).collect())
}

async fn read(url: reqwest::Url, token: Option<&str>) -> Result<Value, String> {
    let mut r = reqwest::Client::new().get(url).timeout(Duration::from_secs(15));
    if let Some(t) = token {
        r = r.header("Authorization", format!("Token {t}"));
    }
    // The address can hold the key, so an error never carries it.
    let resp = r.send().await.map_err(|e| {
        tracing::warn!("price service: {}", e.without_url());
        "down".to_string()
    })?;
    match resp.status().as_u16() {
        200 => resp.json().await.map_err(|_| "down".to_string()),
        401 | 403 => Err("refused".into()),
        404 => Err("unknown".into()),
        429 => Err("limit".into()),
        _ => Err("down".into()),
    }
}

fn alpha_url(ask: &[(&str, &str)], key: &str) -> reqwest::Url {
    let mut u = reqwest::Url::parse("https://www.alphavantage.co/query").expect("a fixed address");
    u.query_pairs_mut().extend_pairs(ask).append_pair("apikey", key);
    u
}

/// Shares by symbol or name.
pub async fn search(source: &str, key: &str, query: &str) -> Result<Vec<WorldHit>, String> {
    let q: String = query.trim().chars().take(40).collect();
    if q.is_empty() {
        return Ok(Vec::new());
    }
    let v = if source == TIINGO {
        let u = reqwest::Url::parse_with_params("https://api.tiingo.com/tiingo/utilities/search", [("query", q.as_str())]).map_err(|_| "unknown")?;
        read(u, Some(key)).await?
    } else {
        read(alpha_url(&[("function", "SYMBOL_SEARCH"), ("keywords", &q)], key), None).await?
    };
    parse_hits(source, &v)
}

/// How long the days of Alpha Vantage are good for, and how many markets are kept.
const KEEP: Duration = Duration::from_secs(6 * 3600);
const KEPT: usize = 24;

type Shelf = HashMap<String, (Instant, Vec<ChartBar>)>;

fn shelf() -> std::sync::MutexGuard<'static, Shelf> {
    static SHELF: OnceLock<Mutex<Shelf>> = OnceLock::new();
    SHELF.get_or_init(Mutex::default).lock().unwrap_or_else(|e| e.into_inner())
}

fn put(s: &mut Shelf, symbol: &str, bars: &[ChartBar], now: Instant) {
    s.retain(|_, (at, _)| now.duration_since(*at) < KEEP);
    if s.len() >= KEPT && !s.contains_key(symbol) {
        if let Some(oldest) = s.iter().min_by_key(|(_, (at, _))| *at).map(|(k, _)| k.clone()) {
            s.remove(&oldest);
        }
    }
    s.insert(symbol.to_string(), (now, bars.to_vec()));
}

fn last(bars: Vec<ChartBar>, before: Option<i64>, count: usize) -> Vec<ChartBar> {
    let end = before.map_or(bars.len(), |b| bars.partition_point(|x| x.t < b));
    bars[end.saturating_sub(count.clamp(1, MAX_BARS))..end].to_vec()
}

/// Up to `count` candles before `before` (ms), oldest first.
pub async fn fetch_bars(source: &str, key: &str, symbol: &str, tf: &str, before: Option<i64>, count: usize) -> Result<Vec<ChartBar>, String> {
    let symbol = symbol.trim().to_ascii_uppercase();
    if source == TIINGO {
        let end = before.unwrap_or_else(|| chrono::Utc::now().timestamp_millis());
        let url = tiingo_url(&symbol, tf, end, count).ok_or("unknown")?;
        let v = read(url.parse().map_err(|_| "unknown")?, Some(key)).await?;
        return Ok(last(parse_tiingo(&v), before, count));
    }
    if tf != "1d" {
        return Err("days".into());
    }
    let fx = pair(&symbol);
    if fx.is_none() && !plain(&symbol) {
        return Err("unknown".into());
    }
    let had = shelf().get(&symbol).filter(|(at, _)| at.elapsed() < KEEP).map(|(_, b)| b.clone());
    let bars = match had {
        Some(b) => b,
        None => {
            let ask: Vec<(&str, &str)> = match fx {
                Some((a, b)) => vec![("function", "FX_DAILY"), ("from_symbol", a), ("to_symbol", b)],
                None => vec![("function", "TIME_SERIES_DAILY"), ("symbol", &symbol)],
            };
            let bars = parse_alpha(&read(alpha_url(&ask, key), None).await?)?;
            put(&mut shelf(), &symbol, &bars, Instant::now());
            bars
        }
    };
    Ok(last(bars, before, count))
}

#[cfg(test)]
#[path = "world_tests.rs"]
mod tests;
