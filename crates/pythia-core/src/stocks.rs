//! US shares with the owner's own Alpaca key: search, candles for the chart
//! and live trades, all read-only. The key stays here, in the program's core;
//! the window only ever sees the answers.
//!
//! Prices come from the IEX exchange, the one Alpaca's free data plan
//! carries: a single exchange with a few percent of US volume, so a quiet
//! share can show gaps and its prices can differ a little from the
//! consolidated tape. The window says so.
//!
//! Live trades go over a single connection to Alpaca, shared by every chart
//! that watches: Alpaca's free plan allows one per key. It opens when the
//! first chart starts watching and closes when the last one stops.

use crate::connectors::alpaca::assets::{self, AssetHit};
use crate::engine::Engine;
use crate::execution::Credentials;
use futures_util::{SinkExt, StreamExt};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tokio::sync::{broadcast, mpsc};
use tokio_tungstenite::tungstenite::Message;

/// The data feed: Alpaca's free one.
pub const FEED: &str = "iex";

/// Shown next to every US share chart.
pub const ONE_EXCHANGE_NOTE: &str = "Prices from IEX only, one US exchange with a small share of trading";

/// The keys charts and searches read with: paper first, else live. Both
/// read the same market data.
pub fn data_keys(creds: &Credentials) -> Option<(String, String)> {
    creds.alpaca_keys(true).or_else(|| creds.alpaca_keys(false)).cloned()
}

const NO_KEY: &str = "Add your Alpaca key in Settings to see US shares";

// ── search ──────────────────────────────────────────────────────────────────

/// Where the share index lives: in `dir` (the app's data folder), else in
/// the system's temporary folder.
pub fn index_path(dir: Option<&Path>) -> PathBuf {
    dir.map(Path::to_path_buf).unwrap_or_else(std::env::temp_dir).join("alpaca-assets.tsv")
}

/// Find US shares and ETFs by symbol or name. The index of every tradable
/// one is read from Alpaca once a day; a search reads the file, not memory.
/// An index that could not be renewed is still searched.
pub async fn search(creds: &Credentials, dir: Option<&Path>, query: &str) -> Result<Vec<AssetHit>, String> {
    static RENEW: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
    let path = index_path(dir);
    if assets::index_stale(&path) {
        let _one = RENEW.lock().await;
        if assets::index_stale(&path) {
            let conn = creds.alpaca_connector(true, false).or_else(|_| creds.alpaca_connector(false, false)).map_err(|_| NO_KEY.to_string())?;
            if let Err(e) = conn.write_asset_index(&path).await {
                if !path.exists() {
                    return Err(format!("the list of US shares could not be read: {e}"));
                }
                tracing::warn!("share index not renewed: {e}");
            }
        }
    }
    let q = query.to_string();
    tokio::task::spawn_blocking(move || assets::search_index(&path, &q, assets::MAX_HITS))
        .await
        .map_err(|e| e.to_string())?
        .map_err(|e| e.to_string())
}

/// Add a market for `symbol` to the engine at the price Alpaca quotes now,
/// so the order window can trade it, or mark the one there is as looked at.
/// Returns its id. `keep`: markets of price alarms, which never make room.
pub async fn add_market(engine: &Mutex<Engine>, creds: &Credentials, feed: &str, symbol: &str, keep: &[String]) -> Result<String, String> {
    let symbol = symbol.trim().to_ascii_uppercase();
    if !crate::engine::equities::valid_ticker(&symbol) {
        return Err(format!("\"{symbol}\" is not a US ticker"));
    }
    let id = format!("alpaca:{symbol}");
    if engine.lock().unwrap().touch_equity(&id) {
        return Ok(id);
    }
    let (key, secret) = data_keys(creds).ok_or(NO_KEY)?;
    let quote = crate::marketdata::fetch_alpaca_for(&key, &secret, feed, std::slice::from_ref(&symbol)).await;
    let q = quote.into_iter().find(|r| r.symbol == symbol).ok_or_else(|| format!("Alpaca has no price for {symbol} just now"))?;
    let mut e = engine.lock().unwrap();
    let id = e.add_equity_market(&symbol, q.price, q.change24h, keep)?;
    e.wake_host();
    Ok(id)
}

// ── candles ─────────────────────────────────────────────────────────────────

/// One candle for the chart: open time in ms and the prices, as the chart's
/// own candles are written.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct ChartBar {
    pub t: i64,
    pub o: f64,
    pub h: f64,
    pub l: f64,
    pub c: f64,
    pub v: f64,
}

/// Alpaca's name of a chart timeframe and its length in ms.
pub fn timeframe(tf: &str) -> Option<(&'static str, i64)> {
    Some(match tf {
        "1m" => ("1Min", 60_000),
        "3m" => ("3Min", 180_000),
        "5m" => ("5Min", 300_000),
        "15m" => ("15Min", 900_000),
        "30m" => ("30Min", 1_800_000),
        "1h" => ("1Hour", 3_600_000),
        "4h" => ("4Hour", 14_400_000),
        "1d" => ("1Day", 86_400_000),
        _ => return None,
    })
}

/// The most candles one read returns.
pub const MAX_BARS: usize = 1000;

/// The candles of a `/v2/stocks/{symbol}/bars` answer, oldest first.
pub fn parse_bars(v: &Value) -> Vec<ChartBar> {
    let mut out: Vec<ChartBar> = v
        .get("bars")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter_map(|b| {
            Some(ChartBar {
                t: chrono::DateTime::parse_from_rfc3339(b.get("t")?.as_str()?).ok()?.timestamp_millis(),
                o: b.get("o")?.as_f64()?,
                h: b.get("h")?.as_f64()?,
                l: b.get("l")?.as_f64()?,
                c: b.get("c")?.as_f64()?,
                v: b.get("v").and_then(Value::as_f64).unwrap_or(0.0),
            })
        })
        .filter(|b| b.c > 0.0)
        .collect();
    out.sort_by_key(|b| b.t);
    out.dedup_by_key(|b| b.t);
    out
}

/// The address of one candle read: the newest `count` before `before_ms`
/// (or now). The window opened before it is wide enough for nights,
/// weekends and quiet minutes, newest first, split-adjusted.
pub fn bars_url(symbol: &str, tf: &str, before_ms: Option<i64>, count: usize, feed: &str) -> Option<String> {
    let (name, ms) = timeframe(tf)?;
    if !crate::engine::equities::valid_ticker(symbol) {
        return None;
    }
    let count = count.clamp(1, MAX_BARS);
    let end = before_ms.map(|b| b - 1).unwrap_or_else(|| chrono::Utc::now().timestamp_millis());
    let wide = if ms >= 86_400_000 { 16 } else { 50 };
    let floor = chrono::DateTime::parse_from_rfc3339("2016-01-01T00:00:00Z").ok()?.timestamp_millis();
    let start = (end - count as i64 * ms * wide / 10).max(floor);
    let iso = |t: i64| chrono::DateTime::from_timestamp_millis(t).map(|d| d.format("%Y-%m-%dT%H:%M:%SZ").to_string());
    Some(format!(
        "https://data.alpaca.markets/v2/stocks/{symbol}/bars?timeframe={name}&start={}&end={}&limit={count}&feed={feed}&adjustment=split&sort=desc",
        iso(start)?,
        iso(end)?
    ))
}

/// Up to `count` candles of `symbol` before `before_ms`, oldest first.
pub async fn fetch_bars(creds: &Credentials, symbol: &str, tf: &str, before_ms: Option<i64>, count: usize, feed: &str) -> Result<Vec<ChartBar>, String> {
    let symbol = symbol.trim().to_ascii_uppercase();
    let url = bars_url(&symbol, tf, before_ms, count, feed).ok_or_else(|| format!("no candles for \"{symbol}\" at {tf}"))?;
    let (key, secret) = data_keys(creds).ok_or(NO_KEY)?;
    let resp = reqwest::Client::new()
        .get(&url)
        .header("APCA-API-KEY-ID", key)
        .header("APCA-API-SECRET-KEY", secret)
        .timeout(Duration::from_secs(12))
        .send()
        .await
        .map_err(|e| format!("Alpaca did not answer: {e}"))?;
    let code = resp.status().as_u16();
    if !resp.status().is_success() {
        return Err(match code {
            401 | 403 => "Alpaca refused the key for market data".to_string(),
            429 => "Alpaca asks for fewer requests; try again in a minute".to_string(),
            _ => format!("Alpaca answered {code}"),
        });
    }
    let v: Value = resp.json().await.map_err(|e| format!("Alpaca's answer was cut off: {e}"))?;
    Ok(parse_bars(&v))
}

// ── live trades ─────────────────────────────────────────────────────────────

/// What the live line sends to a chart.
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "kind", rename_all = "camelCase")]
pub enum StockEvent {
    /// One trade: time in ms, price, size.
    Tick { symbol: String, t: i64, p: f64, s: f64 },
    /// `connecting`, `live` or `lost`, with a reason when there is one.
    State { state: String, note: Option<String> },
}

/// The trades in one message from Alpaca's stream (an array of objects).
pub fn parse_trades(text: &str) -> Vec<StockEvent> {
    let Ok(Value::Array(items)) = serde_json::from_str::<Value>(text) else { return Vec::new() };
    items
        .iter()
        .filter(|m| m.get("T").and_then(Value::as_str) == Some("t"))
        .filter_map(|m| {
            Some(StockEvent::Tick {
                symbol: m.get("S")?.as_str()?.to_string(),
                t: chrono::DateTime::parse_from_rfc3339(m.get("t")?.as_str()?).ok()?.timestamp_millis(),
                p: m.get("p")?.as_f64().filter(|p| *p > 0.0)?,
                s: m.get("s").and_then(Value::as_f64).unwrap_or(0.0),
            })
        })
        .collect()
}

/// An error or the end of the handshake in a message from Alpaca's stream.
fn control(text: &str) -> Option<Result<&'static str, String>> {
    let Ok(Value::Array(items)) = serde_json::from_str::<Value>(text) else { return None };
    for m in &items {
        match (m.get("T").and_then(Value::as_str), m.get("msg").and_then(Value::as_str)) {
            (Some("success"), Some("authenticated")) => return Some(Ok("authenticated")),
            (Some("success"), Some("connected")) => return Some(Ok("connected")),
            (Some("error"), msg) => {
                let code = m.get("code").and_then(Value::as_i64).unwrap_or(0);
                let why = match code {
                    406 => "Alpaca allows one live connection per key, and another app uses it".to_string(),
                    402 | 401 => "Alpaca refused the key for live prices".to_string(),
                    _ => format!("Alpaca: {}", msg.unwrap_or("error")),
                };
                return Some(Err(why));
            }
            _ => {}
        }
    }
    None
}

/// What to send so the line carries exactly `want`, having `had`.
pub fn subscription_change(had: &BTreeSet<String>, want: &BTreeSet<String>) -> Vec<String> {
    let add: Vec<&String> = want.difference(had).collect();
    let drop: Vec<&String> = had.difference(want).collect();
    let mut out = Vec::new();
    if !add.is_empty() {
        out.push(serde_json::json!({ "action": "subscribe", "trades": add }).to_string());
    }
    if !drop.is_empty() {
        out.push(serde_json::json!({ "action": "unsubscribe", "trades": drop }).to_string());
    }
    out
}

#[derive(Default)]
struct Inner {
    want: BTreeMap<String, usize>,
    keys: Option<(String, String)>,
    /// Tells the running line that `want` changed; `None` while none runs.
    nudge: Option<mpsc::UnboundedSender<()>>,
}

/// The one live line to Alpaca, shared by every watcher.
pub struct StockLive {
    tx: broadcast::Sender<StockEvent>,
    inner: Mutex<Inner>,
    url: String,
}

/// A chart watching one share. Dropping it stops the watch.
pub struct Watch {
    hub: Arc<StockLive>,
    symbol: String,
}

impl Drop for Watch {
    fn drop(&mut self) {
        let mut i = self.hub.inner.lock().unwrap();
        if let Some(n) = i.want.get_mut(&self.symbol) {
            *n -= 1;
            if *n == 0 {
                i.want.remove(&self.symbol);
            }
        }
        if let Some(n) = &i.nudge {
            let _ = n.send(());
        }
    }
}

impl StockLive {
    pub fn new() -> Arc<Self> {
        Self::at(&format!("wss://stream.data.alpaca.markets/v2/{FEED}"))
    }

    /// A hub on another address, for tests.
    pub fn at(url: &str) -> Arc<Self> {
        // Small: a chart reads each trade at once; one that lags drops the oldest.
        let (tx, _) = broadcast::channel(256);
        Arc::new(Self { tx, inner: Mutex::new(Inner::default()), url: url.to_string() })
    }

    /// The shares watched now.
    pub fn watched(&self) -> BTreeSet<String> {
        self.inner.lock().unwrap().want.keys().cloned().collect()
    }

    /// Watch `symbol` with these keys. The events of every watched share come
    /// on the receiver; a chart keeps those of its own.
    pub fn watch(self: &Arc<Self>, symbol: &str, key: &str, secret: &str) -> Result<(broadcast::Receiver<StockEvent>, Watch), String> {
        let symbol = symbol.trim().to_ascii_uppercase();
        if !crate::engine::equities::valid_ticker(&symbol) {
            return Err(format!("\"{symbol}\" is not a US ticker"));
        }
        let rx = self.tx.subscribe();
        let mut i = self.inner.lock().unwrap();
        *i.want.entry(symbol.clone()).or_default() += 1;
        i.keys = Some((key.to_string(), secret.to_string()));
        let running = i.nudge.as_ref().is_some_and(|n| n.send(()).is_ok());
        if !running {
            let (nudge, rx_nudge) = mpsc::unbounded_channel();
            i.nudge = Some(nudge);
            let hub = self.clone();
            tokio::spawn(async move { hub.run(rx_nudge).await });
        }
        drop(i);
        Ok((rx, Watch { hub: self.clone(), symbol }))
    }

    fn say(&self, state: &str, note: Option<String>) {
        let _ = self.tx.send(StockEvent::State { state: state.into(), note });
    }

    /// The line: open, keep it on what is watched, open again after a break
    /// with growing pauses, end when nothing is watched.
    async fn run(self: Arc<Self>, mut nudge: mpsc::UnboundedReceiver<()>) {
        let mut pause = Duration::from_secs(1);
        loop {
            {
                let mut i = self.inner.lock().unwrap();
                if i.want.is_empty() {
                    i.nudge = None;
                    return;
                }
            }
            self.say("connecting", None);
            let started = std::time::Instant::now();
            let why = match self.session(&mut nudge).await {
                Ok(()) => continue,
                Err(why) => why,
            };
            if started.elapsed() > Duration::from_secs(60) {
                pause = Duration::from_secs(1);
            }
            // Another app on the key: asking again soon only fails again.
            let wait = if why.contains("one live connection") { Duration::from_secs(60) } else { pause };
            self.say("lost", Some(why));
            tokio::select! {
                _ = tokio::time::sleep(wait) => {}
                _ = async { while nudge.recv().await.is_some() { if self.watched().is_empty() { break } } } => {}
            }
            pause = (pause * 2).min(Duration::from_secs(60));
        }
    }

    async fn session(&self, nudge: &mut mpsc::UnboundedReceiver<()>) -> Result<(), String> {
        let (key, secret) = {
            let i = self.inner.lock().unwrap();
            i.keys.clone().ok_or("no key")?
        };
        let (mut ws, _) = tokio::time::timeout(Duration::from_secs(10), tokio_tungstenite::connect_async(self.url.as_str()))
            .await
            .map_err(|_| "Alpaca did not answer".to_string())?
            .map_err(|e| format!("no connection to Alpaca: {e}"))?;
        let auth = serde_json::json!({ "action": "auth", "key": key, "secret": secret }).to_string();
        ws.send(Message::Text(auth)).await.map_err(|e| e.to_string())?;
        let mut had: BTreeSet<String> = BTreeSet::new();
        let mut authed = false;
        loop {
            tokio::select! {
                msg = tokio::time::timeout(Duration::from_secs(90), ws.next()) => {
                    let msg = match msg {
                        Err(_) => return Err("no word from Alpaca for 90 s".into()),
                        Ok(None) => return Err("Alpaca closed the line".into()),
                        Ok(Some(Err(e))) => return Err(e.to_string()),
                        Ok(Some(Ok(m))) => m,
                    };
                    let text = match msg {
                        Message::Text(t) => t,
                        Message::Binary(b) => String::from_utf8_lossy(&b).to_string(),
                        Message::Ping(p) => { ws.send(Message::Pong(p)).await.map_err(|e| e.to_string())?; continue }
                        Message::Close(_) => return Err("Alpaca closed the line".into()),
                        _ => continue,
                    };
                    match control(&text) {
                        Some(Err(why)) => return Err(why),
                        Some(Ok("authenticated")) => {
                            authed = true;
                            for m in subscription_change(&had, &self.watched()) {
                                ws.send(Message::Text(m)).await.map_err(|e| e.to_string())?;
                            }
                            had = self.watched();
                            self.say("live", None);
                        }
                        _ => for ev in parse_trades(&text) { let _ = self.tx.send(ev); },
                    }
                }
                n = nudge.recv() => {
                    let want = self.watched();
                    if n.is_none() || want.is_empty() {
                        let _ = ws.close(None).await;
                        return Ok(());
                    }
                    if authed {
                        for m in subscription_change(&had, &want) {
                            ws.send(Message::Text(m)).await.map_err(|e| e.to_string())?;
                        }
                        had = want;
                    }
                }
            }
        }
    }
}

#[cfg(test)]
#[path = "stocks_tests.rs"]
mod tests;
