//! Candles for the four roles and for scripts without the desktop app: from
//! Binance, which needs no key, or from a file the user brings.

use std::time::Duration;

use serde_json::Value;

const DAY: i64 = 86_400_000;
const HOUR: i64 = 3_600_000;
const HOSTS: [&str; 2] = ["https://api.binance.com", "https://data-api.binance.vision"];
const MONEY: [&str; 11] = ["USDT", "USDC", "FDUSD", "BTC", "ETH", "BNB", "EUR", "TRY", "BRL", "JPY", "USD1"];
const MAX_FILE: usize = 20_000_000;

pub type Bar = [f64; 6];

/// `btc`, `BTC/EUR` or `binance:BTCUSDT`: the coin and what it is paid in.
pub fn pair(market: &str) -> Result<(String, &'static str), String> {
    let m = market.trim().to_ascii_uppercase();
    let m: String = m.strip_prefix("BINANCE:").unwrap_or(&m).chars().filter(|c| !matches!(c, '/' | '-' | '_')).collect();
    if m.len() < 2 || m.len() > 30 || !m.bytes().all(|b| b.is_ascii_alphanumeric()) {
        return Err(format!("`{market}` is no market. Write it like BTCUSDT"));
    }
    Ok(match MONEY.iter().find_map(|q| m.strip_suffix(q).filter(|coin| coin.len() > 1).map(|coin| (coin.to_string(), *q))) {
        Some(p) => p,
        None => (m, "USDT"),
    })
}

pub struct Binance {
    http: reqwest::Client,
    hosts: Vec<String>,
}

impl Default for Binance {
    fn default() -> Self {
        Self::at(HOSTS.map(String::from).to_vec())
    }
}

impl Binance {
    fn at(hosts: Vec<String>) -> Self {
        let http = reqwest::Client::builder().timeout(Duration::from_secs(20)).build().expect("http client");
        Binance { http, hosts }
    }

    /// Up to 1,500 days, oldest first.
    pub async fn days(&self, symbol: &str) -> Result<Vec<Bar>, String> {
        let mut bars = self.read(symbol, "interval=1d&limit=1000").await?;
        if bars.len() == 1_000 {
            let older = self.read(symbol, &format!("interval=1d&limit=500&endTime={}", bars[0][0] as i64 - 1)).await?;
            bars.splice(0..0, older);
        }
        Ok(bars)
    }

    /// The newest `count` finished candles of any length, oldest first.
    pub async fn candles(&self, symbol: &str, tf: &str, count: u32) -> Result<Vec<Bar>, String> {
        if !(2..=30).contains(&symbol.len()) || !symbol.bytes().all(|b| b.is_ascii_alphanumeric()) {
            return Err(format!("`{symbol}` is no market of Binance"));
        }
        let now = chrono::Utc::now().timestamp_millis();
        // Every length starts a candle at midnight UTC, so the one still being made began at `open`.
        let step = match tf.split_at_checked(tf.len().saturating_sub(1)) {
            Some((n, unit)) => n.parse::<i64>().ok().filter(|n| *n > 0).and_then(|n| Some(n * match unit { "m" => 60_000, "h" => HOUR, "d" => DAY, _ => return None })),
            None => None,
        };
        let step = step.ok_or_else(|| format!("there are no candles of {tf}"))?;
        let mut before = now.div_euclid(step) * step;
        let mut pages: Vec<Vec<Bar>> = Vec::new();
        let mut left = count as usize;
        while left > 0 {
            let want = left.min(1_000);
            let page = self.read(symbol, &format!("interval={tf}&limit={want}&endTime={}", before - 1)).await?;
            let Some(first) = page.first() else { break };
            before = first[0] as i64;
            left -= page.len().min(left);
            let last = page.len() < want;
            pages.push(page);
            if last {
                break;
            }
        }
        pages.reverse();
        Ok(pages.concat())
    }

    /// The last price known at that moment.
    pub async fn price_at(&self, symbol: &str, at: i64) -> Result<f64, String> {
        let b = self.read(symbol, &format!("interval=1h&limit=1&endTime={}", at - HOUR)).await?;
        b.last().filter(|b| at - (b[0] as i64) < DAY).map(|b| b[4]).ok_or_else(|| format!("no price of {symbol} at that time"))
    }

    async fn read(&self, symbol: &str, what: &str) -> Result<Vec<Bar>, String> {
        let mut why = String::new();
        // Not every country reaches the first one.
        for host in &self.hosts {
            let sent = self.http.get(format!("{host}/api/v3/klines?symbol={symbol}&{what}")).send().await;
            let r = match sent {
                Ok(r) => r,
                Err(e) => {
                    why = format!("Binance does not answer: {}", e.without_url());
                    continue;
                }
            };
            let status = r.status();
            let v: Value = r.json().await.unwrap_or_default();
            if v["code"] == -1121 {
                return Err(format!("Binance has no market {symbol}. Write the coin and its money, like BTCUSDT. For anything else use --candles with a file"));
            }
            match bars(&v) {
                Some(b) if status.is_success() => return Ok(b),
                _ => why = format!("Binance sent no candles ({status})"),
            }
        }
        Err(why)
    }
}

fn bars(v: &Value) -> Option<Vec<Bar>> {
    v.as_array()?
        .iter()
        .map(|k| {
            let n = |i: usize| k[i].as_str()?.parse::<f64>().ok();
            Some([k[0].as_i64()? as f64, n(1)?, n(2)?, n(3)?, n(4)?, n(5)?])
        })
        .collect()
}

/// Lines of time, open, high, low, close and perhaps volume. The time is a date,
/// or seconds or milliseconds since 1970. A first line with names is left out.
pub fn file(text: &str) -> Result<Vec<Bar>, String> {
    if text.len() > MAX_FILE {
        return Err("the file is too large".into());
    }
    let mut out: Vec<Bar> = Vec::new();
    for (i, line) in text.trim_start_matches('\u{feff}').lines().enumerate().filter(|(_, l)| !l.trim().is_empty()) {
        let cells: Vec<&str> = line.split(if line.contains(';') { ';' } else { ',' }).map(|c| c.trim().trim_matches('"')).collect();
        match row(&cells) {
            Some(b) => out.push(b),
            None if out.is_empty() && i == 0 => {}
            None => return Err(format!("line {} of the file is no candle. Each line needs time,open,high,low,close and may have volume", i + 1)),
        }
    }
    out.sort_by(|a, b| a[0].total_cmp(&b[0]));
    Ok(out)
}

fn row(cells: &[&str]) -> Option<Bar> {
    let n = |i: usize| cells.get(i)?.parse::<f64>().ok();
    let time = match cells.first()?.parse::<f64>() {
        Ok(t) if t < 1e11 => t * 1_000.0,
        Ok(t) => t,
        Err(_) => chrono::NaiveDate::parse_from_str(cells[0].get(..10)?, "%Y-%m-%d").ok()?.and_hms_opt(0, 0, 0)?.and_utc().timestamp_millis() as f64,
    };
    Some([time, n(1)?, n(2)?, n(3)?, n(4)?, n(5).unwrap_or(0.0)])
}

/// The close known at that moment, once the candles reach past it.
pub fn close_at(bars: &[Bar], at: i64) -> Option<f64> {
    let over = bars.partition_point(|b| b[0] as i64 + DAY <= at);
    let b = bars[..over].last().filter(|_| over < bars.len())?;
    (at - (b[0] as i64) < 7 * DAY).then_some(b[4])
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::llm::models::tests::server;

    #[test]
    fn a_market_is_read_the_way_people_write_it() {
        let p = |m: &str| pair(m).map(|(c, q)| format!("{c}/{q}")).unwrap_or_default();
        assert_eq!(["btc", "BTC/EUR", "binance:ETHBTC", "sol-usdc", "ETHUSDT"].map(p), ["BTC/USDT", "BTC/EUR", "ETH/BTC", "SOL/USDC", "ETH/USDT"]);
        assert!(["", "x", "BTC USDT", "BTC&limit=1", "../BTC"].iter().all(|m| pair(m).is_err()));
    }

    #[test]
    fn a_file_is_read_and_a_bad_line_is_named() {
        let b = file("time,open,high,low,close,volume\n2026-01-02,2,3,1,2.5,10\n2026-01-01,1,2,1,2\n").unwrap();
        assert_eq!((b.len(), b[0][0], b[0][5], b[1][4]), (2, 1_767_225_600_000.0, 0.0, 2.5));
        assert_eq!(file("1767225600;1;2;1;2;5").unwrap(), file("1767225600000,1,2,1,2,5").unwrap());
        assert!(file("2026-01-01,1,2,1,2\noops").unwrap_err().contains("line 2"));
    }

    fn candle(t: i64, close: &str) -> Value {
        serde_json::json!([t, "1", "9", "0.5", close, "3", t + DAY - 1])
    }

    #[tokio::test]
    async fn a_long_history_comes_in_two_parts_and_the_second_host_helps() {
        let new: Vec<Value> = (500..1_500).map(|i| candle(i * DAY, "2")).collect();
        let old: Vec<Value> = (0..500).map(|i| candle(i * DAY, "1")).collect();
        let (url, seen) = server(vec![(451, Value::Null), (200, new.into()), (200, old.into()), (400, serde_json::json!({ "code": -1121 }))]).await;
        let host = url.trim_end_matches("/v1").to_string();
        let b = Binance::at(vec![host.clone(), host]);
        let bars = b.days("BTCUSDT").await.unwrap();
        assert_eq!((bars.len(), bars[0][4], bars[1_499][4]), (1_500, 1.0, 2.0));
        assert!(bars.windows(2).all(|w| w[1][0] - w[0][0] == DAY as f64));
        assert!(b.days("NOPE").await.unwrap_err().contains("no market NOPE"));
        let seen = seen.await.unwrap();
        assert!(seen[2].contains(&format!("endTime={}", 500 * DAY - 1)), "{}", seen[2]);
    }

    #[test]
    fn a_price_is_taken_only_from_candles_that_reach_past_the_moment() {
        let bars: Vec<Bar> = (0..5).map(|i| [(i * DAY) as f64, 1.0, 1.0, 1.0, i as f64 + 10.0, 0.0]).collect();
        assert_eq!(close_at(&bars, 2 * DAY + HOUR), Some(11.0));
        assert_eq!(close_at(&bars, 5 * DAY), None, "the file may end before");
        assert_eq!(close_at(&bars, HOUR), None);
        assert_eq!(close_at(&[], 0), None);
    }
}
