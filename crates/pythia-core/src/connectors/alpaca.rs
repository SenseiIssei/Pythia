//! Alpaca connector — US equities (and, for accounts that have it, Alpaca's own
//! 24/7 crypto book).
//!
//!   · Paper base:   https://paper-api.alpaca.markets  (start here — real API, no real money)
//!   · Live base:    https://api.alpaca.markets
//!   · Auth:         APCA-API-KEY-ID + APCA-API-SECRET-KEY headers
//!
//! Alpaca issues a **separate** key pair per account, and each pair only
//! authenticates against its own endpoint. The caller picks the pair that
//! matches `paper_endpoint` (see `vault::alpaca_slot`); this connector never
//! falls back to the other account's keys.
//!
//! Everything here is non-blocking: `submit_order` returns as soon as Alpaca
//! acknowledges the order, and the engine polls `order_status` across its own
//! ticks. See [`super`] for why that matters.
//!
//! ## What preflight catches
//!
//! Submitting an order that cannot possibly work produces a useless broker error
//! hours later. So before anything is sent we check, against short-lived caches:
//!
//! - the market clock (an equity market order at 03:00 CET fills at *tomorrow's*
//!   open, across an unknown overnight gap — we refuse rather than gamble),
//! - the asset (tradable at all? fractionable? shortable?),
//! - buying power for buys, and held quantity for sells.
//!
//! ## Why submission is more than one POST
//!
//! 1. **A network error is not a rejection.** If the connection drops after the
//!    POST, the order may well have reached the exchange. Every submission
//!    carries a deterministic `client_order_id`, so a retry either wins the race
//!    or gets a duplicate error we resolve by looking the order up.
//! 2. **Entries go out in dollars, exits in shares.** Notional sizing needs no
//!    client-side rounding and never over-spends, but it cannot express "sell
//!    exactly what I hold".
//! 3. **Outside regular hours Alpaca takes whole-share DAY limit orders only.**
//!    Dollar-sized entries are converted to whole shares and the limit band is
//!    widened, instead of eating a 422 at the venue.
//!
//! Fails closed without a configured key id/secret.

use super::alpaca_crypto::{self, CryptoRules, OpenOrder as CryptoOpenOrder, QtyFit};
use super::{
    num, num_or0, sent_or_not, Balance, BrokerOrder, BrokerOrderStatus, BrokerPosition, ConnectorError,
    MarketConnector, OpenOrder, OrderRequest, OrderType, Side, SizeRules, Venue,
};
use async_trait::async_trait;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeSet, HashMap};
use std::sync::Mutex;
use std::time::Duration;

/// How long a cached clock/asset/account answer stays good. Short enough that
/// arming right after the opening bell works, long enough that a busy tick loop
/// does not hammer the account endpoint.
const CLOCK_TTL_MS: i64 = 20_000;
const ACCOUNT_TTL_MS: i64 = 10_000;
const ASSET_TTL_MS: i64 = 3_600_000; // asset metadata changes ~never

pub struct AlpacaConnector {
    key_id: Option<String>,
    secret: Option<String>,
    /// When true, routes to the paper endpoint even if keys are present.
    paper_endpoint: bool,
    /// Cap on marketable-limit slippage, in basis points. 0 → plain market order.
    slippage_bps: f64,
    /// Trade the pre/post-market sessions. Alpaca only accepts extended-hours
    /// orders as whole-share DAY limit orders, never market or notional.
    extended_hours: bool,
    /// Allow opening *short* equity positions. Off by default: shorts need a
    /// margin account, a locate, and cannot be fractional — three ways for a
    /// strategy that happily emits sell signals to get a wall of rejections.
    allow_shorts: bool,
    http: reqwest::Client,
    /// Another address than Alpaca's, for tests against a local server.
    base: Option<String>,
    clock_cache: Mutex<Option<(i64, MarketClock)>>,
    account_cache: Mutex<Option<(i64, AlpacaAccount)>>,
    asset_cache: Mutex<HashMap<String, (i64, AssetInfo)>>,
}

/// A snapshot of the Alpaca account — used by the UI's connection test, the
/// PDT guard, preflight and the broker-status refresh. Safe, read-only; never
/// places an order.
///
/// Alpaca sends snake_case (`buying_power`); the frontend expects camelCase. A
/// single `rename_all` would break one side — notably the `*_blocked` flags
/// would silently default to `false`, hiding a restricted account — so the two
/// directions are configured independently.
#[derive(Debug, Clone, Deserialize, serde::Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct AlpacaAccount {
    pub status: String,
    #[serde(default)]
    pub currency: String,
    #[serde(default)]
    pub cash: String,
    #[serde(default)]
    pub buying_power: String,
    #[serde(default)]
    pub portfolio_value: String,
    #[serde(default)]
    pub equity: String,
    #[serde(default)]
    pub pattern_day_trader: bool,
    /// Day trades used in the trailing 5 business days. Under $25k equity, a
    /// 4th one flags the account as a Pattern Day Trader and restricts it.
    #[serde(default)]
    pub daytrade_count: u32,
    #[serde(default)]
    pub trading_blocked: bool,
    #[serde(default)]
    pub account_blocked: bool,
    #[serde(default)]
    pub shorting_enabled: bool,
    /// Which endpoint answered (so the UI can show paper vs live).
    #[serde(default)]
    pub paper: bool,
}

impl AlpacaAccount {
    fn f(s: &str) -> f64 {
        s.parse::<f64>().unwrap_or(0.0)
    }
    pub fn equity_f64(&self) -> f64 {
        Self::f(&self.equity)
    }
    pub fn buying_power_f64(&self) -> f64 {
        Self::f(&self.buying_power)
    }
    /// True when one more day trade would trip the PDT restriction: FINRA
    /// allows three in five business days below $25,000 of equity.
    pub fn day_trade_limit_reached(&self) -> bool {
        self.equity_f64() < 25_000.0 && self.daytrade_count >= 3
    }
    /// Anything that means "do not send orders to this account".
    pub fn is_restricted(&self) -> Option<String> {
        if self.account_blocked {
            return Some("account blocked".into());
        }
        if self.trading_blocked {
            return Some("trading blocked".into());
        }
        if !self.status.eq_ignore_ascii_case("ACTIVE") {
            return Some(format!("account status {}", self.status));
        }
        None
    }
    /// Whether the venue will accept *any* order right now.
    fn tradable(&self) -> Result<(), ConnectorError> {
        if self.account_blocked {
            return Err(ConnectorError::Preflight("Alpaca account is blocked".into()));
        }
        if self.trading_blocked {
            return Err(ConnectorError::Preflight("Alpaca trading is blocked on this account".into()));
        }
        if !self.status.eq_ignore_ascii_case("ACTIVE") {
            return Err(ConnectorError::Preflight(format!(
                "Alpaca account status is {} (needs ACTIVE)",
                self.status
            )));
        }
        Ok(())
    }
}

/// `GET /v2/clock`: the market session, straight from the broker. Beats
/// guessing from a local clock: it already knows about holidays, half-days and
/// DST.
#[derive(Debug, Clone, Deserialize, serde::Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct MarketClock {
    #[serde(default)]
    pub timestamp: String,
    pub is_open: bool,
    #[serde(default)]
    pub next_open: String,
    #[serde(default)]
    pub next_close: String,
}

impl MarketClock {
    /// Is the regular session running at `now_ms`, by this answer's own
    /// `next_close` and `next_open` (RFC 3339 with offset, so DST is the
    /// broker's)? A missing time keeps `is_open` as it was said.
    pub fn open_at(&self, now_ms: i64) -> bool {
        let at = |s: &str| chrono::DateTime::parse_from_rfc3339(s).ok().map(|d| d.timestamp_millis());
        let before_close = at(&self.next_close).is_none_or(|c| now_ms < c);
        if self.is_open {
            before_close
        } else {
            at(&self.next_open).is_some_and(|o| now_ms >= o) && before_close
        }
    }

    /// Exchange-local date and minute-of-day, taken from the broker's own
    /// timestamp.
    ///
    /// `timestamp` is RFC3339 *with the exchange's offset*, so parsing it as a
    /// fixed-offset datetime yields New York wall-clock time directly. That
    /// sidesteps a timezone database entirely — and more importantly sidesteps
    /// getting DST wrong twice a year, which would silently shift every session
    /// boundary by an hour.
    pub fn exchange_now(&self) -> Option<(String, u32)> {
        let dt = chrono::DateTime::parse_from_rfc3339(&self.timestamp).ok()?;
        let local = dt.naive_local();
        Some((
            local.format("%Y-%m-%d").to_string(),
            chrono::Timelike::hour(&local) * 60 + chrono::Timelike::minute(&local),
        ))
    }
}

/// One row of the trading calendar. `open`/`close` bound regular hours;
/// `session_open`/`session_close` bound the extended sessions (typically
/// 04:00–20:00 ET). Times are exchange-local `HH:MM`.
#[derive(Debug, Clone, Deserialize, serde::Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct CalendarDay {
    pub date: String,
    pub open: String,
    pub close: String,
    #[serde(default)]
    pub session_open: String,
    #[serde(default)]
    pub session_close: String,
}

/// Parse an exchange time into minutes past midnight, accepting both `"09:30"`
/// and `"0930"` — the calendar endpoint has used each shape.
fn hhmm_to_minutes(s: &str) -> Option<u32> {
    let digits: String = s.chars().filter(|c| c.is_ascii_digit()).collect();
    if digits.len() != 4 {
        return None;
    }
    let h: u32 = digits[..2].parse().ok()?;
    let m: u32 = digits[2..].parse().ok()?;
    (h < 24 && m < 60).then_some(h * 60 + m)
}

impl CalendarDay {
    /// Is `minute_of_day` inside the extended session (pre-market through
    /// after-hours)? Falls back to regular hours when the venue doesn't report
    /// a session window, which is the conservative reading.
    pub fn in_extended_session(&self, minute_of_day: u32) -> bool {
        let open = hhmm_to_minutes(&self.session_open).or_else(|| hhmm_to_minutes(&self.open));
        let close = hhmm_to_minutes(&self.session_close).or_else(|| hhmm_to_minutes(&self.close));
        match (open, close) {
            (Some(o), Some(c)) => minute_of_day >= o && minute_of_day < c,
            _ => false,
        }
    }

    /// Exchange-local end of the extended session, for display.
    pub fn session_end(&self) -> String {
        if self.session_close.is_empty() {
            self.close.clone()
        } else {
            self.session_close.clone()
        }
    }
}

/// `GET /v2/assets/{symbol}` — the subset that decides whether an order is legal.
#[derive(Debug, Clone, Default, Deserialize)]
struct AssetInfo {
    #[serde(default)]
    status: String,
    #[serde(default)]
    tradable: bool,
    #[serde(default)]
    fractionable: bool,
    #[serde(default)]
    shortable: bool,
    #[serde(default)]
    class: String, // "us_equity" | "crypto"
    /// Alpaca's flags, among them `fractional_eh_enabled`: fractions in the
    /// pre and post session (<https://docs.alpaca.markets/docs/fractional-trading>).
    #[serde(default)]
    attributes: Vec<String>,
    /// Crypto size rules, as Alpaca sends them (strings). See [`CryptoRules`].
    #[serde(default)]
    min_order_size: Option<Value>,
    #[serde(default)]
    min_trade_increment: Option<Value>,
    #[serde(default)]
    price_increment: Option<Value>,
}

impl AssetInfo {
    fn is_crypto(&self) -> bool {
        self.class == "crypto"
    }

    fn fractional_eh(&self) -> bool {
        self.fractionable && self.attributes.iter().any(|a| a == "fractional_eh_enabled")
    }

    /// The crypto size rules, when the asset carries them.
    fn rules(&self) -> Option<CryptoRules> {
        if !self.is_crypto() {
            return None;
        }
        CryptoRules::from_asset(&serde_json::json!({
            "min_order_size": self.min_order_size,
            "min_trade_increment": self.min_trade_increment,
            "price_increment": self.price_increment,
        }))
    }
}

/// How the connector should size an order on the wire.
///
/// Alpaca accepts a dollar `notional` OR a share `qty`, never both. Notional is
/// strictly better for entries — it needs no client-side rounding and never
/// over-spends — but it is **buy-side, fractionable, DAY-market only**, and
/// crucially cannot express "sell exactly what I hold". Exits therefore always
/// go out as `qty`.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Sizing {
    Shares(f64),
    Notional(f64),
}

/// Everything the Alpaca order path needs, after the venue-agnostic
/// [`OrderRequest`] has been translated.
#[derive(Debug, Clone)]
pub struct AlpacaOrder {
    pub symbol: String,
    pub side: Side,
    pub sizing: Sizing,
    /// Reference price, used to derive the marketable-limit band.
    pub ref_price: f64,
    /// An explicit limit chosen upstream (the execution policy resting an order
    /// inside the spread). Sent as-is; `None` means "marketable".
    pub limit_price: Option<f64>,
    /// Stable id for idempotent resubmission. Empty means "none".
    pub client_order_id: String,
    /// True when this order reduces or closes an existing position. Closing
    /// orders are allowed to be fractional; opening shorts are not.
    pub reduce_only: bool,
    /// Alpaca's own crypto book: 24/7, GTC, never an extended-hours order.
    pub crypto: bool,
    /// The asset's crypto size rules, when known: the quantity and a limit
    /// price are written on their steps (see [`CryptoRules`]).
    pub rules: Option<CryptoRules>,
    /// Immediate or cancel (`time_in_force: ioc`): fill what the book has
    /// at the limit now, drop the rest. Crypto only.
    pub ioc: bool,
    /// Rest until the price is here, then sell ([`OrderRequest::stop_price`]).
    pub stop_price: Option<f64>,
    /// The target that goes with the stop ([`OrderRequest::target_price`]).
    pub target_price: Option<f64>,
    /// Alpaca takes fractions of this stock outside regular hours (as a
    /// limit order), so an exit there need not leave the fraction behind.
    pub fractional_eh: bool,
}

/// Marks the id of a stop and a target placed together. What follows is the
/// target's order; the stop is its leg.
const PAIR_ID: &str = "oco:";

impl AlpacaConnector {
    pub fn new(key_id: Option<String>, secret: Option<String>, paper_endpoint: bool) -> Self {
        Self {
            key_id,
            secret,
            paper_endpoint,
            slippage_bps: 25.0,
            extended_hours: false,
            allow_shorts: false,
            http: reqwest::Client::builder()
                .timeout(Duration::from_secs(15))
                .build()
                .unwrap_or_default(),
            base: None,
            clock_cache: Mutex::new(None),
            account_cache: Mutex::new(None),
            asset_cache: Mutex::new(HashMap::new()),
        }
    }

    /// Cap on how far a marketable limit may cross the book. 0 disables the
    /// limit and sends a plain market order (during regular hours only).
    pub fn with_slippage_bps(mut self, bps: f64) -> Self {
        self.slippage_bps = bps.max(0.0);
        self
    }

    pub fn with_extended_hours(mut self, on: bool) -> Self {
        self.extended_hours = on;
        self
    }

    pub fn with_shorts(mut self, on: bool) -> Self {
        self.allow_shorts = on;
        self
    }

    /// Build from a vault/env key map (fields `keyId`/`secret`, or Alpaca's own
    /// `APCA-API-KEY-ID`/`APCA-API-SECRET-KEY` names).
    pub fn from_fields(get: impl Fn(&str) -> Option<String>, paper_endpoint: bool) -> Self {
        let key_id = get("keyId").or_else(|| get("APCA_API_KEY_ID"));
        let secret = get("secret").or_else(|| get("APCA_API_SECRET_KEY"));
        Self::new(key_id, secret, paper_endpoint)
    }

    /// Point the connector at a local test server.
    #[cfg(test)]
    pub(crate) fn at_base(mut self, base: &str) -> Self {
        self.base = Some(base.to_string());
        self
    }

    fn base_url(&self) -> &str {
        if let Some(b) = &self.base {
            return b;
        }
        if self.paper_endpoint {
            "https://paper-api.alpaca.markets"
        } else {
            "https://api.alpaca.markets"
        }
    }

    fn creds(&self) -> Result<(&str, &str), ConnectorError> {
        let (Some(k), Some(s)) = (self.key_id.as_deref(), self.secret.as_deref()) else {
            return Err(ConnectorError::NotConfigured("alpaca".into()));
        };
        if k.trim().is_empty() || s.trim().is_empty() {
            return Err(ConnectorError::NotConfigured("alpaca".into()));
        }
        Ok((k, s))
    }

    fn req(&self, method: reqwest::Method, path: &str) -> Result<reqwest::RequestBuilder, ConnectorError> {
        let (k, s) = self.creds()?;
        Ok(self
            .http
            .request(method, format!("{}{path}", self.base_url()))
            .header("APCA-API-KEY-ID", k)
            .header("APCA-API-SECRET-KEY", s))
    }

    /// Send a request and map Alpaca's failure modes onto our error type. The
    /// 401/403 split matters: it is almost always paper keys pointed at the live
    /// endpoint (or the reverse), and saying so saves an hour.
    ///
    /// A success needs a body: an empty one, or one cut off on the way, says
    /// nothing, and reading it as "no position" or "no orders" would sell a
    /// holding as a short or forget an order. That is a network error. Only
    /// 204 No Content (a cancel) is empty by design.
    async fn send(&self, rb: reqwest::RequestBuilder, what: &str) -> Result<Value, ConnectorError> {
        self.send_as(rb, what, false).await
    }

    /// [`Self::send`] for a cancel: an empty success is an answer there,
    /// whatever the status (the request was taken, and a cancel can be
    /// repeated without harm).
    async fn send_cancel(&self, rb: reqwest::RequestBuilder, what: &str) -> Result<Value, ConnectorError> {
        self.send_as(rb, what, true).await
    }

    async fn send_as(&self, rb: reqwest::RequestBuilder, what: &str, empty_ok: bool) -> Result<Value, ConnectorError> {
        let resp = rb.send().await.map_err(sent_or_not)?;
        let code = resp.status().as_u16();
        let body = match resp.text().await {
            Ok(b) => b,
            // The status came, the rest did not: what was asked may have happened.
            Err(e) if (200..300).contains(&code) => {
                return Err(ConnectorError::Network(format!("{what} answer cut off: {e}")));
            }
            Err(_) => String::new(),
        };
        if !(200..300).contains(&code) {
            let text = body.trim();
            return Err(match code {
                // Alpaca answers an order it refuses for the balance or as a
                // wash trade with 403 too. That is the order, not the keys.
                403 if refusal_403(text) => ConnectorError::Rejected(format!("{what} {code}: {text}")),
                401 | 403 => ConnectorError::Auth(format!(
                    "HTTP {code} on {what}: are these {} keys? Paper and live accounts have separate key pairs; \
                     check they are saved in the right slot{}",
                    if self.paper_endpoint { "paper" } else { "live" },
                    if text.is_empty() { String::new() } else { format!(" (Alpaca says: {text})") }
                )),
                429 => ConnectorError::NotSent(format!("rate limited on {what}")),
                408 | 500..=599 => ConnectorError::Network(format!("Alpaca {code} on {what}")),
                _ => ConnectorError::Rejected(format!("{what} {code}: {}", body.trim())),
            });
        }
        if body.trim().is_empty() {
            return if code == 204 || empty_ok {
                Ok(Value::Null)
            } else {
                Err(ConnectorError::Network(format!("empty {what} answer (HTTP {code})")))
            };
        }
        serde_json::from_str(&body).map_err(|e| ConnectorError::Network(format!("bad {what} payload: {e}")))
    }

    /// GET a JSON resource under the trading API and decode it.
    async fn get_json<T: serde::de::DeserializeOwned>(&self, path: &str, what: &str) -> Result<T, ConnectorError> {
        let v = self.send(self.req(reqwest::Method::GET, path)?, what).await?;
        serde_json::from_value(v).map_err(|e| ConnectorError::Network(format!("bad {what} payload: {e}")))
    }

    /// Read-only account check for the UI's "test connection" button, the PDT
    /// guard and the broker-status refresh.
    pub async fn account(&self) -> Result<AlpacaAccount, ConnectorError> {
        let mut acct: AlpacaAccount = self.get_json("/v2/account", "account").await?;
        acct.paper = self.paper_endpoint;
        *self.account_cache.lock().unwrap() = Some((now_ms(), acct.clone()));
        Ok(acct)
    }

    async fn account_cached(&self) -> Result<AlpacaAccount, ConnectorError> {
        if let Some((at, a)) = self.account_cache.lock().unwrap().clone() {
            if now_ms() - at < ACCOUNT_TTL_MS {
                return Ok(a);
            }
        }
        self.account().await
    }

    /// Is the US equity market open? Asked of the broker, never inferred
    /// locally. Cached briefly — the tick loop asks often.
    pub async fn clock(&self) -> Result<MarketClock, ConnectorError> {
        if let Some((at, mut c)) = self.clock_cache.lock().unwrap().clone() {
            let now = now_ms();
            if now - at < CLOCK_TTL_MS {
                // Up to 20 s old: across the bell it would still say open
                // after 16:00 and send a market order into the closed book.
                c.is_open = c.open_at(now);
                return Ok(c);
            }
        }
        let c: MarketClock = self.get_json("/v2/clock", "clock").await?;
        *self.clock_cache.lock().unwrap() = Some((now_ms(), c.clone()));
        Ok(c)
    }

    /// Trading calendar for one exchange-local date.
    pub async fn calendar(&self, date: &str) -> Result<Vec<CalendarDay>, ConnectorError> {
        self.get_json(&format!("/v2/calendar?start={date}&end={date}"), "calendar").await
    }

    /// Where the market is right now: regular hours, extended session, or shut.
    ///
    /// Returns `(clock, extended_open, session_end)`. Extended hours matter
    /// because "the market is closed" is true for most of the day in European
    /// time zones — 4:00–20:00 ET is a far more useful window than 9:30–16:00,
    /// and Alpaca will accept limit orders across all of it.
    pub async fn session(&self) -> Result<(MarketClock, bool, Option<String>), ConnectorError> {
        let clock = self.clock().await?;
        if clock.is_open {
            // Regular hours are unambiguously inside the extended session; no
            // need to spend a second request to learn that.
            return Ok((clock, true, None));
        }
        let Some((date, minute)) = clock.exchange_now() else {
            return Ok((clock, false, None));
        };
        match self.calendar(&date).await {
            Ok(days) => match days.into_iter().find(|d| d.date == date) {
                // A date absent from the calendar is a weekend or holiday.
                Some(day) => {
                    let open = day.in_extended_session(minute);
                    let end = open.then(|| day.session_end());
                    Ok((clock, open, end))
                }
                None => Ok((clock, false, None)),
            },
            // Can't confirm a session → treat it as closed. Failing open here
            // would route orders into a market we couldn't verify was trading.
            Err(_) => Ok((clock, false, None)),
        }
    }

    async fn asset(&self, symbol: &str) -> Result<AssetInfo, ConnectorError> {
        if let Some((at, a)) = self.asset_cache.lock().unwrap().get(symbol).cloned() {
            if now_ms() - at < ASSET_TTL_MS {
                return Ok(a);
            }
        }
        // Crypto pairs carry a slash ("BTC/USD"); it has to survive the path.
        let path = format!("/v2/assets/{}", symbol.replace('/', "%2F"));
        let a: AssetInfo = self.get_json(&path, "asset").await?;
        self.asset_cache.lock().unwrap().insert(symbol.to_string(), (now_ms(), a.clone()));
        Ok(a)
    }

    /// Current signed quantity held in `symbol` (0 when flat), as far as it
    /// can be sold: `qty_available` when Alpaca reports it (coins tied up in
    /// open orders are not), else `qty`. A 404 from Alpaca means "no
    /// position", which is an answer, not an error.
    async fn position_qty(&self, symbol: &str) -> Result<f64, ConnectorError> {
        match self.send(self.req(reqwest::Method::GET, &position_path(symbol))?, "position").await {
            Ok(v) => Ok(sellable_qty(&v)),
            Err(ConnectorError::Rejected(msg)) if msg.contains("404") => Ok(0.0),
            Err(e) => Err(e),
        }
    }

    /// The dollars the account can spend on a new buy: settled cash less what
    /// its open buys will still take, capped by buying power. Read-only.
    ///
    /// Alpaca lowers `cash` only when a buy fills. On a cash account
    /// `buying_power` already counts open buys, but on a margin account it is
    /// a multiple of the equity, so `min(cash, buying_power)` alone gives the
    /// money of a resting buy out a second time, and two buys could then run
    /// on credit. The open buys are read alongside the account.
    pub async fn free_cash(&self) -> Result<f64, ConnectorError> {
        let open = self.req(reqwest::Method::GET, "/v2/orders?status=open&side=buy&limit=500")?;
        let (acct, open) = tokio::join!(self.account(), self.send(open, "open buys"));
        free_cash_of(&acct?, as_list(&open?, "open buys")?).map_err(ConnectorError::Preflight)
    }

    /// Cancel every open order — the panic button behind the kill switch.
    pub async fn cancel_all_orders(&self) -> Result<(), ConnectorError> {
        self.send_cancel(self.req(reqwest::Method::DELETE, "/v2/orders")?, "cancel all").await?;
        Ok(())
    }

    /// Crypto fees posted since `after` (RFC 3339 or `YYYY-MM-DD`), oldest
    /// first: `GET /v2/account/activities/{CFEE,FEE}` with the documented
    /// `after`, `direction`, `page_size` and `page_token` parameters
    /// (<https://docs.alpaca.markets/reference/getaccountactivitiesbyactivitytype-1>).
    /// Paper and live answer in the same shape. Read-only.
    pub async fn crypto_fee_activities(&self, after: &str) -> Result<Vec<CryptoFeeActivity>, ConnectorError> {
        const PAGE: usize = 100;
        const MAX_PAGES: usize = 20;
        let mut out = Vec::new();
        for kind in ["CFEE", "FEE"] {
            let mut token: Option<String> = None;
            for _ in 0..MAX_PAGES {
                let mut path = format!("/v2/account/activities/{kind}?direction=asc&page_size={PAGE}&after={after}");
                if let Some(t) = &token {
                    path.push_str(&format!("&page_token={t}"));
                }
                let v = self.send(self.req(reqwest::Method::GET, &path)?, "fee activities").await?;
                let page = v.as_array().cloned().unwrap_or_default();
                out.extend(page.iter().filter_map(parse_fee_activity));
                token = page.last().and_then(|a| a.get("id")).and_then(Value::as_str).map(str::to_string);
                if page.len() < PAGE || token.is_none() {
                    break;
                }
            }
        }
        Ok(out)
    }

    async fn order_json_by_client_id(&self, client_order_id: &str) -> Result<Value, ConnectorError> {
        let path = format!("/v2/orders:by_client_order_id?client_order_id={client_order_id}");
        self.send(self.req(reqwest::Method::GET, &path)?, "order lookup").await
    }

    /// Build the submission body using this connector's own session setting.
    /// See [`Sizing`] for why exits are share-based.
    fn order_body(&self, o: &AlpacaOrder) -> Value {
        self.order_body_for(o, self.extended_hours)
    }

    /// Build the submission body for a given session: `extended` means the
    /// order is going into the pre/post-market session.
    fn order_body_for(&self, o: &AlpacaOrder, extended: bool) -> Value {
        let mut body = serde_json::json!({
            "symbol": o.symbol,
            "side": o.side.as_str(),
            // Crypto is 24/7 and wants GTC (or IOC for a marketable limit
            // that must not rest); equities use DAY so a stale order cannot
            // wake up and fill days later.
            "time_in_force": match (o.crypto, o.ioc) {
                (true, true) => "ioc",
                (true, false) => "gtc",
                (false, _) => "day",
            },
        });
        if !o.client_order_id.is_empty() {
            body["client_order_id"] = serde_json::json!(o.client_order_id);
        }
        match o.sizing {
            // Crypto: up to 9 decimals, on the asset's step, rounded down.
            Sizing::Shares(q) if o.crypto => {
                let q = match &o.rules {
                    Some(r) => r.format_qty(q),
                    None => alpaca_crypto::format_qty_plain(q),
                };
                body["qty"] = serde_json::json!(q)
            }
            // Up to 9 decimals, rounded down: a notional buy leaves a holding
            // like 0.123456789, and six decimals rounded to the nearest asked
            // to sell 0.123457, more than is held.
            Sizing::Shares(q) => body["qty"] = serde_json::json!(alpaca_crypto::format_qty_plain(q)),
            Sizing::Notional(n) => body["notional"] = serde_json::json!(format!("{n:.2}")),
        }

        // A stop. Shares: `stop` sells at the market once the price is there,
        // in the regular session only. Whole shares keep it until cancelled
        // (Alpaca ends it after 90 days), a fraction only takes `day`
        // (<https://docs.alpaca.markets/docs/orders-at-alpaca>). Crypto has no
        // plain stop, only one with a limit.
        if let Some(stop) = o.stop_price {
            if o.crypto {
                let text = |p: f64| match &o.rules {
                    Some(r) => r.format_price(r.round_price(p, Side::Buy)),
                    None => crypto_price_text(p),
                };
                body["type"] = serde_json::json!("stop_limit");
                body["stop_price"] = serde_json::json!(text(stop));
                body["limit_price"] = serde_json::json!(text(stop * (1.0 - super::STOP_LIMIT_BAND)));
                return body;
            }
            let text = equity_price_text;
            // Stop and target for the same shares: the target rests as a
            // limit, the stop sells at the market, one cancels the other.
            if let Some(target) = o.target_price {
                body["type"] = serde_json::json!("limit");
                body["order_class"] = serde_json::json!("oco");
                body["take_profit"] = serde_json::json!({ "limit_price": text(target, true) });
                body["stop_loss"] = serde_json::json!({ "stop_price": text(stop, false) });
            } else {
                body["type"] = serde_json::json!("stop");
                body["stop_price"] = serde_json::json!(text(stop, false));
            }
            if let Sizing::Shares(q) = o.sizing {
                if whole_shares(q) {
                    body["qty"] = serde_json::json!(format!("{:.0}", q.round()));
                    body["time_in_force"] = serde_json::json!("gtc");
                }
            }
            return body;
        }

        // An explicit limit from the execution policy is honoured as-is: it is
        // the whole point of resting an order inside the spread. A crypto
        // limit sits on the asset's price step (a PEPE limit is not "0.00").
        if let Some(limit) = o.limit_price.filter(|l| *l > 0.0) {
            body["type"] = serde_json::json!("limit");
            // A resting buy rounds down and a sell up, so the tick never
            // makes it cross; four decimals under a dollar.
            body["limit_price"] = serde_json::json!(match (&o.rules, o.crypto) {
                (Some(r), true) => r.format_price(r.round_price(limit, o.side)),
                (None, true) => crypto_price_text(limit),
                _ => equity_price_text(limit, o.side == Side::Sell),
            });
            if extended {
                body["extended_hours"] = serde_json::json!(true);
            }
            return body;
        }

        // A marketable limit gets market-like fill probability while refusing to
        // pay through a gapped or thin book. Outside regular hours a limit price
        // is not optional — Alpaca rejects market and notional orders there — so
        // the band is forced on even if slippage protection was configured off.
        let fractional = matches!(o.sizing, Sizing::Notional(_))
            || matches!(o.sizing, Sizing::Shares(q) if q.fract() > f64::EPSILON);
        let want_limit = (self.slippage_bps > 0.0 || extended) && o.ref_price > 0.0;
        // Outside regular hours a fraction goes as a limit too (only where
        // `normalized_for_session_in` let it through).
        if want_limit && (!fractional || extended) {
            // Outside regular hours the book is thin, so a 25bps band often
            // sits inside the spread and never fills. Widen it there — this is
            // the price of trading a session with a fraction of the liquidity.
            let bps = if extended { self.slippage_bps.max(75.0) } else { self.slippage_bps };
            let band = o.ref_price * (bps / 10_000.0);
            let limit = match o.side {
                Side::Buy => o.ref_price + band,
                Side::Sell => (o.ref_price - band).max(0.01),
            };
            body["type"] = serde_json::json!("limit");
            body["limit_price"] = serde_json::json!(equity_price_text(limit, o.side == Side::Buy));
            if extended {
                body["extended_hours"] = serde_json::json!(true);
            }
        } else {
            // Fractional quantities and notional orders are market-only at Alpaca.
            body["type"] = serde_json::json!("market");
        }
        body
    }

    /// Reshape an order for this connector's session setting.
    fn normalized_for_session(&self, o: &AlpacaOrder) -> Result<AlpacaOrder, ConnectorError> {
        self.normalized_for_session_in(o, self.extended_hours)
    }

    /// Reshape an order for the session it will actually trade in.
    ///
    /// Outside regular hours Alpaca accepts **whole-share DAY limit orders
    /// only** — no market orders, no notional sizing, no fractions. The engine
    /// sizes entries in dollars because that's better during the day, so those
    /// have to be converted here rather than rejected at the venue with a 422.
    fn normalized_for_session_in(&self, o: &AlpacaOrder, extended: bool) -> Result<AlpacaOrder, ConnectorError> {
        if !extended {
            return Ok(o.clone());
        }
        if o.ref_price <= 0.0 && o.limit_price.is_none() {
            return Err(ConnectorError::Rejected(
                "extended-hours orders need a limit price, but no reference price was available".into(),
            ));
        }
        let px = if o.ref_price > 0.0 { o.ref_price } else { o.limit_price.unwrap_or(0.0) };
        let wanted = match o.sizing {
            Sizing::Notional(n) => n / px,
            Sizing::Shares(q) => q,
        };
        if o.fractional_eh {
            // A limit for a fraction, from $1 (<https://docs.alpaca.markets/docs/fractional-trading>).
            let shares = alpaca_crypto::floor_to(wanted, 0.0, alpaca_crypto::MAX_DECIMALS);
            if shares * px < 1.0 {
                return Err(ConnectorError::Rejected(format!("extended hours needs at least $1; sized to {shares} at {px:.2}")));
            }
            return Ok(AlpacaOrder { sizing: Sizing::Shares(shares), ..o.clone() });
        }
        let shares = wanted.floor();
        if shares < 1.0 {
            return Err(ConnectorError::Rejected(format!(
                "extended hours needs at least one whole share; sized to {shares:.4} at {px:.2}"
            )));
        }
        Ok(AlpacaOrder { sizing: Sizing::Shares(shares), ..o.clone() })
    }

    /// Submit an Alpaca order and return as soon as the venue acknowledges it.
    /// The engine's order state machine takes it from there.
    pub async fn submit(&self, o: &AlpacaOrder) -> Result<BrokerOrder, ConnectorError> {
        // Guard the one sizing Alpaca silently refuses: you cannot open a short
        // in fractional shares. Better to reject here with a readable reason
        // than to eat a 422 from the venue. Checked before any network call.
        if o.side == Side::Sell && !o.reduce_only {
            if let Sizing::Shares(q) = o.sizing {
                if q.fract() > f64::EPSILON {
                    return Err(ConnectorError::Rejected(
                        "fractional short selling is not supported by Alpaca".into(),
                    ));
                }
            }
        }

        // Extended-hours shape only when opted in AND the regular session is
        // not running. An unknown clock reads as "not open": the whole-share
        // limit shape is accepted in both sessions, a market order is not.
        let extended = self.extended_hours
            && !o.crypto
            && o.stop_price.is_none()
            && !self.clock().await.map(|c| c.is_open).unwrap_or(false);
        let o = self.normalized_for_session_in(o, extended)?;
        let body = self.order_body_for(&o, extended);
        let cid = o.client_order_id.as_str();

        let rb = self
            .req(reqwest::Method::POST, "/v2/orders")?
            .header("content-type", "application/json")
            .json(&body);
        match self.send(rb, "submit").await {
            Ok(v) => parse_order(&v),
            // 422 with a duplicate client_order_id means a previous attempt
            // *did* land — adopt that order instead of double-submitting.
            Err(ConnectorError::Rejected(msg)) if !cid.is_empty() && msg.contains("client_order_id") => {
                parse_order(&self.order_json_by_client_id(cid).await?)
            }
            // The request may or may not have reached Alpaca. Look it up by the
            // deterministic client id before deciding it failed.
            Err(ConnectorError::Network(e)) if !cid.is_empty() => match self.order_json_by_client_id(cid).await {
                Ok(v) => parse_order(&v),
                Err(_) => Err(ConnectorError::Network(e)),
            },
            Err(e) => Err(e),
        }
    }
}

/// A stock price as Alpaca takes it: two decimals from a dollar up, four
/// below (<https://docs.alpaca.markets/docs/orders-at-alpaca>), rounded `up`
/// or down onto that tick.
pub(crate) fn equity_price_text(p: f64, up: bool) -> String {
    let d = if p >= 1.0 { 2 } else { 4 };
    let f = 10f64.powi(d);
    let on = if up { (p * f - 1e-6).ceil() } else { (p * f + 1e-6).floor() };
    format!("{:.*}", d as usize, on / f)
}

/// A quantity Alpaca takes as whole shares.
pub(crate) fn whole_shares(q: f64) -> bool {
    q >= 1.0 && (q - q.round()).abs() < 1e-6
}

/// Map Alpaca's order status vocabulary onto ours. Anything unrecognised is
/// treated as still working — we would rather keep polling a live order than
/// declare it dead and lose track of a real position.
fn map_status(s: &str) -> BrokerOrderStatus {
    match s {
        "filled" => BrokerOrderStatus::Filled,
        "partially_filled" => BrokerOrderStatus::PartiallyFilled,
        // `pending_cancel` can still fill, and `stopped` is a fill Alpaca has
        // guaranteed but not made yet (<https://docs.alpaca.markets/docs/orders-at-alpaca>):
        // neither is the end, so both stay working (the catch-all below).
        "canceled" | "cancelled" | "done_for_day" => BrokerOrderStatus::Canceled,
        "rejected" => BrokerOrderStatus::Rejected,
        "expired" | "suspended" => BrokerOrderStatus::Expired,
        _ => BrokerOrderStatus::Working,
    }
}

fn parse_order(v: &Value) -> Result<BrokerOrder, ConnectorError> {
    let id = v
        .get("id")
        .and_then(Value::as_str)
        .ok_or_else(|| ConnectorError::Network("order response has no id".into()))?
        .to_string();
    let raw = v.get("status").and_then(Value::as_str).unwrap_or("unknown").to_string();
    Ok(BrokerOrder {
        id,
        client_order_id: v.get("client_order_id").and_then(Value::as_str).map(str::to_string),
        status: map_status(&raw),
        filled_qty: num_or0(v.get("filled_qty")),
        avg_price: num(v.get("filled_avg_price")).filter(|p| *p > 0.0),
        // US equities are commission-free. A crypto order does pay a fee, but
        // Alpaca's Order object has no fee field at all
        // (<https://docs.alpaca.markets/reference/getorderbyorderid-1>,
        // checked 2026-10-08): the fee is posted later as an account activity
        // and booked from there (see [`CryptoFeeActivity`] and
        // `engine::alpaca_fees`). Zero here means "not known yet" for crypto.
        fee: 0.0,
        fee_base: 0.0,
        fee_unpriced: Vec::new(),
        raw_status: raw,
    })
}

/// A stop and a target placed together: the target's order with the stop as
/// its leg (<https://docs.alpaca.markets/docs/orders-at-alpaca>, "OCO orders").
fn parse_pair(v: &Value) -> Result<BrokerOrder, ConnectorError> {
    let target = parse_order(v)?;
    let (id, cid) = (format!("{PAIR_ID}{}", target.id), target.client_order_id.clone());
    let mut orders = vec![target];
    for leg in v.get("legs").and_then(Value::as_array).into_iter().flatten() {
        orders.push(parse_order(leg)?);
    }
    if orders.len() != 2 {
        return Err(ConnectorError::Network("Alpaca did not list both orders of the pair".into()));
    }
    for o in &mut orders {
        // Not their end: a cancel under way, or the end of a trading day.
        if ["pending_cancel", "done_for_day", "stopped", "suspended"].contains(&o.raw_status.as_str()) {
            o.status = if o.filled_qty > 0.0 { BrokerOrderStatus::PartiallyFilled } else { BrokerOrderStatus::Working };
        }
    }
    Ok(super::pair_view(id, cid, &orders))
}

/// The open orders in a `GET /v2/orders` answer, with their symbols.
/// Entries without an id or a symbol are skipped.
pub fn parse_open_orders(v: &Value) -> Vec<OpenOrder> {
    v.as_array()
        .map(|a| {
            a.iter()
                .filter_map(|o| {
                    let symbol = o.get("symbol")?.as_str()?.to_string();
                    let mut order = parse_order(o).ok()?;
                    // Known here under the id of the pair ([`PAIR_ID`]).
                    if o.get("order_class").and_then(Value::as_str) == Some("oco") {
                        order.id = format!("{PAIR_ID}{}", order.id);
                    }
                    Some(OpenOrder { order, symbol })
                })
                .collect()
        })
        .unwrap_or_default()
}

/// Significant digits a crypto limit price is rounded to. Alpaca prices
/// crypto from about $0.00001 (PEPE) to about $100,000 (BTC), so a fixed
/// number of decimals is wrong at one end or the other: two decimals put a
/// DOGE limit a whole percent away from the touch.
const CRYPTO_PRICE_DIGITS: i32 = 6;

/// A crypto limit price rounded to [`CRYPTO_PRICE_DIGITS`] significant
/// digits (at most 9 decimals), `up` or down. A resting buy rounds down and
/// a resting sell up, so rounding never makes a maker order marketable; a
/// marketable limit rounds the other way. The engine rounds with this before
/// it compares a fill against its limit, and the body is written from the
/// same number ([`crypto_price_text`]).
pub fn round_crypto_price(px: f64, up: bool) -> f64 {
    if !px.is_finite() || px <= 0.0 {
        return 0.0;
    }
    let decimals = (CRYPTO_PRICE_DIGITS - 1 - px.log10().floor() as i32).clamp(0, 9);
    let scale = 10f64.powi(decimals);
    // A hair of slack so a price that already sits on the grid is kept.
    let scaled = px * scale;
    let r = if up { (scaled - 1e-6).ceil() } else { (scaled + 1e-6).floor() };
    r / scale
}

/// A crypto limit price as written into the order body: enough decimals for
/// [`CRYPTO_PRICE_DIGITS`] significant digits, trailing zeros dropped.
pub fn crypto_price_text(px: f64) -> String {
    if !px.is_finite() || px <= 0.0 {
        return "0".into();
    }
    let decimals = (CRYPTO_PRICE_DIGITS - 1 - px.log10().floor() as i32).clamp(0, 9) as usize;
    let s = format!("{px:.decimals$}");
    if s.contains('.') {
        s.trim_end_matches('0').trim_end_matches('.').to_string()
    } else {
        s
    }
}

/// The highest crypto fee Alpaca charges, in basis points: tier 1 taker
/// (30-day volume under $100k), from the fee table at
/// <https://docs.alpaca.markets/docs/crypto-trading> (section "Crypto Spot
/// Trading Fees", checked 2026-10-08; maker 15, taker 25, lower tiers less).
/// A fee in the coin can never be more than this share of the fill, which is
/// what bounds how far the book may follow the venue before an activity says
/// so (see `engine::alpaca_fees`). `config/costs.json` models the same rates.
pub const CRYPTO_FEE_MAX_BPS: f64 = 25.0;

/// What a position object says can be sold: the smaller of `qty` and
/// `qty_available` for a long (Alpaca's "available" in its refusal).
pub fn sellable_qty(v: &Value) -> f64 {
    let qty = num_or0(v.get("qty"));
    match v.get("qty_available").and_then(|a| num(Some(a))) {
        Some(a) if qty > 0.0 && a.is_finite() => qty.min(a.max(0.0)),
        _ => qty,
    }
}

/// A crypto sell never asks for more than the venue holds: `wanted` is
/// clamped to `held` and then rounded down to the asset's step (to the
/// decimals the float can carry, see [`alpaca_crypto::safe_decimals`]).
/// Below the step's grid the result can only be smaller, never larger.
pub fn clamp_crypto_sell(wanted: f64, held: f64, rules: Option<&CryptoRules>) -> f64 {
    let q = if held > 0.0 { wanted.min(held) } else { wanted };
    let floor = |x: f64| match rules {
        Some(r) => r.floor_qty(x),
        None => alpaca_crypto::floor_to(x, 0.0, alpaca_crypto::MAX_DECIMALS),
    };
    let mut out = floor(q);
    // Written in the body and read back, it must still fit what is held.
    if held > 0.0 && out > held {
        out = floor(held - (out - held));
    }
    out
}

/// True when `held` falls short of `wanted` by no more than Alpaca's highest
/// crypto fee: what a buy's fee taken in the coin leaves behind.
pub fn within_crypto_fee(wanted: f64, held: f64) -> bool {
    held > 0.0 && wanted > held && wanted - held <= wanted * CRYPTO_FEE_MAX_BPS / 10_000.0 * 1.01 + 2e-9
}

/// The sentence a crypto order below the asset's minimum is skipped with.
/// [`alpaca_crypto::classify_reject`] reads it as `BelowMinimum`.
pub fn below_minimum(qty: f64, symbol: &str, min: f64) -> String {
    format!("{} {symbol} is below Alpaca's minimum order size of {}; not sent", alpaca_crypto::format_qty_plain(qty), alpaca_crypto::format_qty_plain(min))
}

/// A 403 body that refuses the order rather than the keys: not enough
/// balance (cash, buying power, coins), a wash trade, or an order below
/// Alpaca's minimum ("cost basis must be >= minimal amount of order 10",
/// code 40310000: a crypto order under $10).
fn refusal_403(body: &str) -> bool {
    let b = body.to_ascii_lowercase();
    b.contains("insufficient") || b.contains("wash trade") || b.contains("cost basis must be") || b.contains("minimal amount of order")
}

/// One crypto fee Alpaca posted to the account.
///
/// How Alpaca charges it, per <https://docs.alpaca.markets/docs/crypto-trading>
/// ("Crypto Spot Trading Fees", checked 2026-10-08): "The crypto fee will be
/// charged on the credited crypto asset/fiat (what you receive) per trade."
/// Buying BTC/USD credits BTC, so the fee is in BTC; selling BTC/USD credits
/// dollars, so the fee is in USD. The same page says fees "are currently
/// calculated and posted end of day" and are read from the Activities API with
/// `activity_type` `CFEE` or `FEE`. Its example is a coin fee:
///
/// ```json
/// {"id": "20220812000000000::53be51ba-46f9-43de-b81f-576f241dc680",
///  "activity_type": "CFEE", "date": "2022-08-12", "net_amount": "0",
///  "description": "Coin Pair Transaction Fee (Non USD)", "symbol": "ETHUSD",
///  "qty": "-0.000195", "price": "1884.5", "status": "executed"}
/// ```
///
/// The endpoint and its fields: `GET /v2/account/activities/{activity_type}`
/// (<https://docs.alpaca.markets/reference/getaccountactivitiesbyactivitytype-1>):
/// a non-trade activity carries `date`, `net_amount`, `qty`, `symbol`,
/// `status` and no `order_id`, so a fee is matched to Chartaurus's fills by pair,
/// side and trade date. The order object itself has no fee field.
///
/// What the docs do not show: a USD fee on a sell. It is read from
/// `net_amount` when `qty` is zero, under either type.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CryptoFeeActivity {
    pub id: String,
    pub activity_type: String,
    /// The date Alpaca files the fee under, `YYYY-MM-DD`.
    pub date: String,
    /// The pair in the form orders use, `ETH/USD`.
    pub symbol: String,
    /// Fee taken in the base coin, in coins (positive: charged).
    pub coins: f64,
    /// Fee charged in dollars (positive: charged).
    pub usd: f64,
    /// The price on the record, kept for the journal only.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub price: Option<f64>,
}

/// Read one activity as a crypto fee. Anything else (a fill, a dividend, an
/// equity's regulatory `FEE`, a cancelled entry) is `None`.
///
/// A coin fee has a negative `qty` (the coins taken) and `net_amount` "0".
/// When `qty` is set, `net_amount` is ignored even if non-zero: counting both
/// would charge the same fee twice, once as coins and once as dollars.
pub fn parse_fee_activity(v: &Value) -> Option<CryptoFeeActivity> {
    let kind = v.get("activity_type")?.as_str()?.to_ascii_uppercase();
    if kind != "CFEE" && kind != "FEE" {
        return None;
    }
    let status = v.get("status").and_then(Value::as_str).unwrap_or("executed").to_ascii_lowercase();
    if status.starts_with("cancel") {
        return None;
    }
    let raw_symbol = v.get("symbol").and_then(Value::as_str)?;
    let symbol = position_symbol(raw_symbol, "crypto");
    if !symbol.contains('/') {
        return None; // an equity's fee, or one without a pair
    }
    let qty = num_or0(v.get("qty"));
    let (coins, usd) = if qty != 0.0 { (-qty, 0.0) } else { (0.0, -num_or0(v.get("net_amount"))) };
    if !(coins.is_finite() && usd.is_finite()) || (coins == 0.0 && usd == 0.0) {
        return None;
    }
    let date = v
        .get("date")
        .or_else(|| v.get("created_at"))
        .and_then(Value::as_str)
        .map(|d| d.chars().take(10).collect::<String>())
        .unwrap_or_default();
    Some(CryptoFeeActivity {
        id: v.get("id").and_then(Value::as_str).unwrap_or_default().to_string(),
        activity_type: kind,
        date,
        symbol,
        coins,
        usd,
        price: num(v.get("price")).filter(|p| *p > 0.0),
    })
}

/// Every crypto fee in an activities response (a JSON array).
pub fn parse_fee_activities(v: &Value) -> Vec<CryptoFeeActivity> {
    v.as_array().map(|a| a.iter().filter_map(parse_fee_activity).collect()).unwrap_or_default()
}

/// What an open buy still takes from cash, in dollars: the rest of its
/// shares at its limit (or stop) price, or the rest of its dollar amount.
/// `None` for a buy that names no price (a market order for shares).
pub fn open_buy_cost(o: &Value) -> Option<f64> {
    let filled = num_or0(o.get("filled_qty"));
    if let Some(n) = num(o.get("notional")).filter(|n| *n > 0.0) {
        let spent = filled * num_or0(o.get("filled_avg_price"));
        return Some((n - spent).max(0.0));
    }
    let rest = (num_or0(o.get("qty")) - filled).max(0.0);
    if rest == 0.0 {
        return Some(0.0);
    }
    let px = num(o.get("limit_price")).or_else(|| num(o.get("stop_price"))).filter(|p| *p > 0.0)?;
    Some(rest * px)
}

/// The free cash of [`AlpacaConnector::free_cash`] from an account and its
/// open orders (a list; sells are skipped). An open buy without a price
/// leaves the free cash unknown: it is not guessed.
pub fn free_cash_of(acct: &AlpacaAccount, open: &Value) -> Result<f64, String> {
    let mut held = 0.0;
    for o in open.as_array().into_iter().flatten() {
        if o.get("side").and_then(Value::as_str) != Some("buy") {
            continue;
        }
        let Some(cost) = open_buy_cost(o) else {
            let sym = o.get("symbol").and_then(Value::as_str).unwrap_or("?");
            return Err(format!("an open buy of {sym} names no price, so the free cash is not known until it fills or is cancelled"));
        };
        held += cost;
    }
    let cash = acct.cash.trim().parse::<f64>().unwrap_or(0.0);
    Ok((cash - held).min(acct.buying_power_f64()).max(0.0))
}

/// A list answer must be a list: anything else (an object, null) is not
/// "none", it is an answer we cannot read.
fn as_list<'a>(v: &'a Value, what: &str) -> Result<&'a Value, ConnectorError> {
    if v.is_array() {
        Ok(v)
    } else {
        Err(ConnectorError::Network(format!("{what} answer is not a list")))
    }
}

fn now_ms() -> i64 {
    chrono::Utc::now().timestamp_millis()
}

#[async_trait]
impl MarketConnector for AlpacaConnector {
    fn venue(&self) -> Venue {
        Venue::Alpaca
    }

    fn is_live_ready(&self) -> bool {
        self.creds().is_ok()
    }

    fn label(&self) -> String {
        format!("Alpaca ({})", if self.paper_endpoint { "paper" } else { "live" })
    }

    /// Alpaca takes up to 9 decimals on fractionable symbols. Anything below
    /// ~0.0001 share is worth less than the rounding and gets dropped.
    fn round_qty(&self, qty: f64, symbol: &str) -> f64 {
        let cached = self.asset_cache.lock().unwrap().get(symbol).map(|(_, a)| a.clone());
        // Crypto: the asset's step and minimum when known, else 9 decimals
        // down. Preflight holds the minimum against a fresh read either way.
        if let Some(rules) = cached.as_ref().and_then(AssetInfo::rules) {
            return match rules.fit_qty(qty) {
                QtyFit::Ok(q) => q,
                QtyFit::BelowMinimum { .. } => 0.0,
            };
        }
        if cached.as_ref().map(AssetInfo::is_crypto).unwrap_or_else(|| symbol.contains('/')) {
            return alpaca_crypto::floor_to(qty, 0.0, alpaca_crypto::MAX_DECIMALS);
        }
        let fractionable = cached.map(|a| a.fractionable).unwrap_or(true);
        if fractionable {
            let r = alpaca_crypto::floor_to(qty, 0.0, alpaca_crypto::MAX_DECIMALS);
            if r < 1e-4 {
                0.0
            } else {
                r
            }
        } else {
            qty.trunc()
        }
    }

    async fn verify(&self) -> Result<String, ConnectorError> {
        let a = self.account().await?;
        a.tradable()?;
        Ok(format!(
            "{} · {} · buying power ${:.2}",
            self.label(),
            a.status,
            a.buying_power_f64()
        ))
    }

    async fn preflight(&self, req: &OrderRequest) -> Result<(), ConnectorError> {
        let asset = self.asset(&req.symbol).await?;
        if !asset.tradable || asset.status != "active" {
            return Err(ConnectorError::Preflight(format!(
                "{} is not tradable at Alpaca (status {})",
                req.symbol, asset.status
            )));
        }

        // A crypto order below the asset's minimum, once on its step, would be
        // refused: say so here instead.
        if let Some(rules) = asset.rules() {
            if let QtyFit::BelowMinimum { qty, min } = rules.fit_qty(req.qty) {
                return Err(ConnectorError::Preflight(below_minimum(qty, &req.symbol, min)));
            }
        }

        // Equities respect the session clock; Alpaca crypto is 24/7. A stop
        // may be placed while the market is closed and waits for the open.
        if !asset.is_crypto() && req.stop_price.is_none() {
            let clock = self.clock().await?;
            if !clock.is_open && !self.extended_hours {
                return Err(ConnectorError::Preflight(format!(
                    "US market closed — next open {}. Enable extended hours to trade the pre/post session.",
                    clock.next_open
                )));
            }
        }

        let account = self.account_cached().await?;
        account.tradable()?;

        match req.side {
            Side::Buy => {
                if let Some(notional) = req.notional() {
                    // Cash, not buying power: on a margin account that is a
                    // multiple of the cash, and the buy would run on credit.
                    let cash = account.cash.trim().parse::<f64>().unwrap_or(0.0);
                    let bp = account.buying_power_f64().min(cash);
                    if notional > bp {
                        return Err(ConnectorError::Preflight(format!(
                            "order needs ${notional:.2} but the free cash is ${bp:.2}"
                        )));
                    }
                }
            }
            Side::Sell => {
                // Selling more than we hold is a short. Alpaca cannot short
                // fractionally at all, and will not short a non-shortable name.
                let held = self.position_qty(&req.symbol).await?;
                // A crypto exit for a few coins more than the venue shows is
                // the buy's fee, taken in the coin and not posted yet: the
                // submit sells what is held (see `submit_order`).
                // A crypto exit for more than is held sells what is held
                // (see `submit_order`): an exit, never a short.
                let sells_held = req.reduce_only && asset.is_crypto() && held > 0.0;
                if req.qty > held + 1e-9 && !sells_held {
                    if req.reduce_only {
                        return Err(ConnectorError::Preflight(format!(
                            "exit wants {:.4} {} but the broker only shows {:.4}",
                            req.qty, req.symbol, held
                        )));
                    }
                    if !self.allow_shorts {
                        return Err(ConnectorError::Preflight(format!(
                            "selling {:.4} {} would open a short (held {:.4}); shorts are disabled",
                            req.qty, req.symbol, held
                        )));
                    }
                    if !asset.shortable {
                        return Err(ConnectorError::Preflight(format!("{} is not shortable", req.symbol)));
                    }
                    if req.qty.fract() > 1e-9 {
                        return Err(ConnectorError::Preflight(
                            "Alpaca cannot short fractional shares — round to whole shares".into(),
                        ));
                    }
                }
            }
        }
        Ok(())
    }

    fn takes_stops(&self) -> bool {
        true
    }

    /// Shares only, and only whole ones: `submit_order` refuses the rest.
    fn takes_targets(&self) -> bool {
        true
    }

    /// A coin has its own steps. A share is sold whole or, where the broker
    /// allows it, in parts worth a dollar and more
    /// (<https://docs.alpaca.markets/docs/fractional-trading>).
    async fn size_rules(&self, symbol: &str) -> Result<Option<SizeRules>, ConnectorError> {
        let a = self.asset(symbol).await?;
        Ok(Some(match a.rules() {
            Some(r) => SizeRules { step: r.min_trade_increment, min_qty: r.min_order_size, min_value: 0.0 },
            None if a.is_crypto() => return Ok(None),
            None if a.fractionable => SizeRules { step: 1e-9, min_qty: 0.0, min_value: 1.0 },
            None => SizeRules { step: 1.0, min_qty: 1.0, min_value: 0.0 },
        }))
    }

    /// Translate the venue-agnostic request and submit it.
    ///
    /// Entries (buy, market, fractionable equity) go out in dollars; exits,
    /// limits and crypto go out in shares. Extended-hours reshaping and the
    /// marketable-limit band happen in [`AlpacaConnector::submit`].
    async fn submit_order(&self, req: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
        if req.stop_price.is_some() && req.side != Side::Sell {
            return Err(ConnectorError::Preflight("only a stop that sells can rest at the broker".into()));
        }
        let pair = req.target_price.is_some();
        if pair && !(req.stop_price.is_some() && whole_shares(req.qty)) {
            return Err(ConnectorError::Preflight("Alpaca takes stop and target together for whole shares only".into()));
        }
        let asset = self.asset(&req.symbol).await.ok();
        let crypto = asset.as_ref().map(AssetInfo::is_crypto).unwrap_or_else(|| req.symbol.contains('/'));
        let rules = asset.as_ref().and_then(AssetInfo::rules);
        let fractionable = asset.as_ref().map(|a| a.fractionable).unwrap_or(true);
        let ref_price = req.ref_price.or(req.limit_price).unwrap_or(0.0);
        let limit_price = if req.order_type == OrderType::Limit { req.limit_price } else { None };

        // Alpaca takes a buy's crypto fee out of the coins bought, and Chartaurus
        // only learns how many when the fee activity is posted. Until then an
        // exit can ask for slightly more than the account holds; it sells
        // what is held instead, and the engine books the gap as that fee.
        // Any crypto sell is clamped to what the account holds, rounded down:
        // asking for a hair more is refused as "insufficient balance".
        let mut req = req;
        if crypto && req.side == Side::Sell {
            let held = self.position_qty(&req.symbol).await?;
            if held > 0.0 && (req.reduce_only || req.qty <= held || within_crypto_fee(req.qty, held)) {
                req.qty = clamp_crypto_sell(req.qty, held, rules.as_ref());
            }
        }
        // On the asset's step, rounded down; below its minimum it is never sent.
        if crypto {
            if let Some(r) = &rules {
                match r.fit_qty(req.qty) {
                    QtyFit::Ok(q) => req.qty = q,
                    QtyFit::BelowMinimum { qty, min } => {
                        return Err(ConnectorError::Preflight(below_minimum(qty, &req.symbol, min)));
                    }
                }
            }
        }

        let notional_entry = req.side == Side::Buy
            && !req.reduce_only
            && limit_price.is_none()
            && !crypto
            && fractionable
            && ref_price > 0.0;
        let sizing = if notional_entry {
            Sizing::Notional((req.qty * ref_price * 100.0).round() / 100.0)
        } else {
            Sizing::Shares(req.qty)
        };

        let order = AlpacaOrder {
            symbol: req.symbol.clone(),
            side: req.side,
            sizing,
            ref_price,
            limit_price,
            client_order_id: req.client_order_id.clone().unwrap_or_default(),
            reduce_only: req.reduce_only,
            crypto,
            rules,
            ioc: req.ioc && crypto && limit_price.is_some(),
            stop_price: req.stop_price,
            target_price: req.target_price,
            fractional_eh: asset.as_ref().is_some_and(AssetInfo::fractional_eh),
        };
        if pair && crypto {
            return Err(ConnectorError::Preflight("Alpaca takes no target together with a stop for coins".into()));
        }
        let o = self.submit(&order).await?;
        // How it stands is only known with both of its orders.
        Ok(if pair { BrokerOrder::acknowledged(format!("{PAIR_ID}{}", o.id), req.client_order_id) } else { o })
    }

    /// Alpaca keys orders on the id alone, so `symbol` is unused here.
    async fn order_status(&self, broker_id: &str, _symbol: &str) -> Result<BrokerOrder, ConnectorError> {
        if let Some(id) = broker_id.strip_prefix(PAIR_ID) {
            let v = self.send(self.req(reqwest::Method::GET, &format!("/v2/orders/{id}?nested=true"))?, "order").await?;
            return parse_pair(&v);
        }
        let v = self
            .send(self.req(reqwest::Method::GET, &format!("/v2/orders/{broker_id}"))?, "order")
            .await?;
        parse_order(&v)
    }

    async fn cancel_order(&self, broker_id: &str, _symbol: &str) -> Result<(), ConnectorError> {
        // Of a pair, cancelling one takes the other along.
        let broker_id = broker_id.strip_prefix(PAIR_ID).unwrap_or(broker_id);
        match self
            .send_cancel(self.req(reqwest::Method::DELETE, &format!("/v2/orders/{broker_id}"))?, "cancel")
            .await
        {
            Ok(_) => Ok(()),
            // 404 (gone) and 422 (already terminal) both mean "nothing resting".
            Err(ConnectorError::Rejected(msg)) if msg.contains("404") || msg.contains("422") => Ok(()),
            Err(e) => Err(e),
        }
    }

    /// `GET /v2/orders:by_client_order_id`; a 404 means Alpaca has no order
    /// under that id, so it never arrived.
    async fn order_by_client_id(&self, client_order_id: &str, symbol: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
        match self.order_json_by_client_id(client_order_id).await {
            Ok(v) if v.get("order_class").and_then(Value::as_str) == Some("oco") => {
                self.order_status(&format!("{PAIR_ID}{}", parse_order(&v)?.id), symbol).await.map(Some)
            }
            Ok(v) => parse_order(&v).map(Some),
            Err(ConnectorError::Rejected(msg)) if msg.contains(" 404") => Ok(None),
            Err(e) => Err(e),
        }
    }

    /// `GET /v2/orders?status=open`, newest first, up to Alpaca's page cap of
    /// 500 (<https://docs.alpaca.markets/reference/getallorders-1>).
    async fn open_orders(&self) -> Result<Vec<OpenOrder>, ConnectorError> {
        let v = self
            .send(self.req(reqwest::Method::GET, "/v2/orders?status=open&limit=500&direction=desc")?, "open orders")
            .await?;
        Ok(parse_open_orders(as_list(&v, "open orders")?))
    }

    async fn positions(&self) -> Result<Vec<BrokerPosition>, ConnectorError> {
        let v = self.send(self.req(reqwest::Method::GET, "/v2/positions")?, "positions").await?;
        let arr = as_list(&v, "positions")?.as_array().map(Vec::as_slice).unwrap_or_default();
        Ok(arr
            .iter()
            .filter_map(|p| {
                let symbol = p.get("symbol")?.as_str()?;
                let class = p.get("asset_class").and_then(|c| c.as_str()).unwrap_or("");
                Some(BrokerPosition {
                    symbol: position_symbol(symbol, class),
                    qty: num(p.get("qty"))?,
                    avg_price: num_or0(p.get("avg_entry_price")),
                    market_value: num_or0(p.get("market_value")),
                })
            })
            .collect())
    }

    async fn balances(&self) -> Result<Vec<Balance>, ConnectorError> {
        let a = self.account().await?;
        let cash: f64 = a.cash.parse().unwrap_or(0.0);
        let currency = if a.currency.is_empty() { "USD".to_string() } else { a.currency.clone() };
        Ok(vec![Balance {
            asset: currency,
            free: a.buying_power_f64(),
            total: cash,
            usd_value: Some(cash),
        }])
    }
}

/// The path of one open position: `GET /v2/positions/{symbol_or_asset_id}`.
///
/// A crypto pair goes in without its slash, `BTCUSD`, never `BTC%2FUSD`.
/// Alpaca's reference for this endpoint
/// (<https://docs.alpaca.markets/reference/getopenposition-1>, checked
/// 2026-10-07) only says "symbol or assetId". Its crypto guide
/// (<https://docs.alpaca.markets/docs/crypto-trading>) says pairs moved from
/// `BTCUSD` to `BTC/USD` and that the API keeps supporting the legacy form
/// "for backwards compatibility", and `GET /v2/positions` itself lists crypto
/// positions as `BTCUSD` (see [`position_symbol`]). The slash form is not
/// documented for this path and has been reported to find nothing
/// (forum.alpaca.markets/t/10424). A lookup that finds nothing is read as
/// "flat" by `position_qty`, so the slash form refused every crypto sell as a
/// short. The legacy form is the one this endpoint is known to answer.
fn position_path(symbol: &str) -> String {
    format!("/v2/positions/{}", symbol.replace('/', ""))
}

/// The symbol a position is reported under, in the form orders and markets
/// use. Alpaca takes crypto orders as `BTC/USD` but lists the position as
/// `BTCUSD`; without putting the slash back, reconciliation would not find the
/// market and would treat a real holding as someone else's.
fn position_symbol(symbol: &str, asset_class: &str) -> String {
    if asset_class != "crypto" || symbol.contains('/') {
        return symbol.to_string();
    }
    // Longest quote first, so `USDT` is not read as `USD` plus a stray `T`.
    for quote in ["USDT", "USDC", "USD", "BTC"] {
        if let Some(base) = symbol.strip_suffix(quote).filter(|b| !b.is_empty()) {
            return format!("{base}/{quote}");
        }
    }
    symbol.to_string()
}

// ── the crypto venue's demo route on the Alpaca paper account ──────────────

/// The Alpaca pair for one of Chartaurus's crypto market symbols, or `None` when
/// Alpaca cannot trade it. Alpaca's crypto pairs used here are USD-quoted and
/// written `BTC/USD`; Chartaurus's crypto markets are `BTC/USD` too, so the usual
/// case is the identity. Kraken's old names (`XBT`, `XDG`) and the forms
/// without a slash are accepted for safety. Another quote (`USDT`, `EUR`) is
/// `None`: the engine prices these markets in dollars.
pub fn alpaca_crypto_pair(symbol: &str) -> Option<String> {
    let s = symbol.trim().to_ascii_uppercase();
    let (base, quote) = match s.split_once(['/', '-']) {
        Some((b, q)) => (b.to_string(), q.to_string()),
        None => {
            // `BTCUSD`: only a plain USD suffix, never `USDT` read as `USD` + `T`.
            if s.ends_with("USDT") || s.ends_with("USDC") {
                return None;
            }
            let b = s.strip_suffix("USD")?;
            (b.to_string(), "USD".to_string())
        }
    };
    if quote != "USD" || base.is_empty() || !base.chars().all(|c| c.is_ascii_alphanumeric()) {
        return None;
    }
    let base = match base.as_str() {
        "XBT" => "BTC".to_string(),
        "XDG" => "DOGE".to_string(),
        _ => base,
    };
    Some(format!("{base}/USD"))
}

/// The USD pairs a `GET /v2/assets?asset_class=crypto&status=active` answer
/// lists as tradable, in the `BTC/USD` form. Entries that are not crypto, not
/// active, not tradable or not USD-quoted are left out.
pub fn parse_tradable_usd_pairs(v: &Value) -> BTreeSet<String> {
    let Some(arr) = v.as_array() else { return BTreeSet::new() };
    arr.iter()
        .filter(|a| a.get("tradable").and_then(Value::as_bool).unwrap_or(false))
        .filter(|a| a.get("status").and_then(Value::as_str).is_none_or(|s| s.eq_ignore_ascii_case("active")))
        .filter(|a| a.get("class").and_then(Value::as_str).is_none_or(|c| c == "crypto"))
        .filter_map(|a| a.get("symbol").and_then(Value::as_str))
        .filter(|s| s.contains('/'))
        .filter_map(alpaca_crypto_pair)
        .collect()
}

impl AlpacaConnector {
    /// The crypto orders open on this account: `GET /v2/orders?status=open`
    /// (<https://docs.alpaca.markets/reference/getallorders-1>), up to the
    /// documented maximum of 500. Read-only.
    pub async fn open_crypto_orders(&self) -> Result<Vec<CryptoOpenOrder>, ConnectorError> {
        let v = self
            .send(self.req(reqwest::Method::GET, "/v2/orders?status=open&limit=500&direction=asc")?, "open orders")
            .await?;
        Ok(alpaca_crypto::parse_open_orders(as_list(&v, "open orders")?))
    }

    /// The crypto positions on this account, in the pair form. Read-only.
    pub async fn crypto_positions(&self) -> Result<Vec<BrokerPosition>, ConnectorError> {
        Ok(self.positions().await?.into_iter().filter(|p| p.symbol.contains('/')).collect())
    }

    /// A crypto pair's size rules (`GET /v2/assets/{symbol}`), cached for an
    /// hour. `None` for an asset that publishes none.
    pub async fn crypto_rules(&self, pair: &str) -> Result<Option<CryptoRules>, ConnectorError> {
        Ok(self.asset(pair).await?.rules())
    }

    /// The crypto pairs this account can trade in dollars right now:
    /// `GET /v2/assets?asset_class=crypto&status=active`
    /// (<https://docs.alpaca.markets/reference/get-v2-assets-1>). Read-only.
    pub async fn tradable_crypto_pairs(&self) -> Result<BTreeSet<String>, ConnectorError> {
        let v = self
            .send(self.req(reqwest::Method::GET, "/v2/assets?asset_class=crypto&status=active")?, "crypto assets")
            .await?;
        Ok(parse_tradable_usd_pairs(&v))
    }
}

/// The reason a crypto market cannot go to the Alpaca paper account.
pub fn not_listed_reason(symbol: &str) -> String {
    format!("{symbol} is not listed on Alpaca, so the crypto demo route (Alpaca paper) cannot trade it")
}

/// The crypto venue's demo route on the Alpaca **paper** account
/// (`PYTHIA_DEMO_EXCHANGE=alpaca`): `Venue::Crypto` orders in demo mode go to
/// Alpaca's crypto book with the paper key pair, at
/// `paper-api.alpaca.markets` only. Built by
/// `execution::Credentials::connector_env` from the paper pair and nothing
/// else, so a live Alpaca key can never reach it.
///
/// It translates Chartaurus's market symbol into the Alpaca pair and refuses a
/// coin Alpaca does not list ([`not_listed_reason`]) before anything is sent.
/// Everything else is the ordinary Alpaca order path: crypto goes out in
/// coins, fractional, GTC, as a market order (or as the limit the engine
/// chose), and its fee is posted later as a `CFEE` activity.
pub struct AlpacaCryptoDemo {
    inner: AlpacaConnector,
}

impl AlpacaCryptoDemo {
    /// `inner` must be the paper connector; anything else is refused.
    pub fn new(inner: AlpacaConnector) -> Result<Self, String> {
        if !inner.paper_endpoint {
            return Err("the crypto demo route only runs on the Alpaca paper account".into());
        }
        Ok(AlpacaCryptoDemo { inner })
    }

    pub fn is_paper(&self) -> bool {
        self.inner.paper_endpoint
    }

    /// The key id it would sign with, for tests that prove which pair it got.
    #[cfg(test)]
    pub(crate) fn key_id(&self) -> Option<&str> {
        self.inner.key_id.as_deref()
    }

    fn pair(&self, symbol: &str) -> Result<String, ConnectorError> {
        alpaca_crypto_pair(symbol).ok_or_else(|| ConnectorError::Preflight(not_listed_reason(symbol)))
    }
}

#[async_trait]
impl MarketConnector for AlpacaCryptoDemo {
    fn venue(&self) -> Venue {
        Venue::Crypto
    }

    fn is_live_ready(&self) -> bool {
        self.inner.is_live_ready()
    }

    fn label(&self) -> String {
        self.inner.label()
    }

    fn round_qty(&self, qty: f64, symbol: &str) -> f64 {
        match alpaca_crypto_pair(symbol) {
            Some(p) => self.inner.round_qty(qty, &p),
            None => qty,
        }
    }

    async fn verify(&self) -> Result<String, ConnectorError> {
        self.inner.verify().await.map(|s| format!("{s} · crypto demo route"))
    }

    async fn size_rules(&self, symbol: &str) -> Result<Option<SizeRules>, ConnectorError> {
        self.inner.size_rules(&self.pair(symbol)?).await
    }

    async fn preflight(&self, req: &OrderRequest) -> Result<(), ConnectorError> {
        let pair = self.pair(&req.symbol)?;
        let req = OrderRequest { symbol: pair.clone(), ..req.clone() };
        match self.inner.preflight(&req).await {
            // `GET /v2/assets/{symbol}` answers 404 for a pair Alpaca does not have.
            Err(ConnectorError::Rejected(msg)) if msg.contains("404") => {
                Err(ConnectorError::Preflight(not_listed_reason(&pair)))
            }
            Ok(()) => {
                let asset = self.inner.asset(&pair).await?;
                if !asset.is_crypto() {
                    return Err(ConnectorError::Preflight(not_listed_reason(&pair)));
                }
                Ok(())
            }
            other => other,
        }
    }

    fn takes_stops(&self) -> bool {
        true
    }

    async fn submit_order(&self, req: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
        let pair = self.pair(&req.symbol)?;
        self.inner.submit_order(OrderRequest { symbol: pair, ..req }).await
    }

    async fn order_status(&self, broker_id: &str, symbol: &str) -> Result<BrokerOrder, ConnectorError> {
        self.inner.order_status(broker_id, symbol).await
    }

    async fn cancel_order(&self, broker_id: &str, symbol: &str) -> Result<(), ConnectorError> {
        self.inner.cancel_order(broker_id, symbol).await
    }

    async fn order_by_client_id(&self, client_order_id: &str, symbol: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
        self.inner.order_by_client_id(client_order_id, symbol).await
    }

    /// Only the crypto orders: the paper account may hold equity orders too,
    /// and those are not this route's to touch.
    async fn open_orders(&self) -> Result<Vec<OpenOrder>, ConnectorError> {
        Ok(self.inner.open_orders().await?.into_iter().filter(|o| o.symbol.contains('/')).collect())
    }

    /// Only the crypto positions: the paper account may hold shares too.
    async fn positions(&self) -> Result<Vec<BrokerPosition>, ConnectorError> {
        Ok(self.inner.positions().await?.into_iter().filter(|p| p.symbol.contains('/')).collect())
    }

    async fn balances(&self) -> Result<Vec<Balance>, ConnectorError> {
        self.inner.balances().await
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// `a <= b` for two plain decimal strings, digit by digit: the venue
    /// compares decimals, not floats.
    fn dec_le(a: &str, b: &str) -> bool {
        let split = |x: &str| {
            let (i, f) = x.split_once('.').unwrap_or((x, ""));
            (i.trim_start_matches('0').to_string(), f.to_string())
        };
        let ((ai, af), (bi, bf)) = (split(a), split(b));
        if ai.len() != bi.len() {
            return ai.len() < bi.len();
        }
        let w = af.len().max(bf.len());
        let pad = |f: &str| format!("{f:0<w$}");
        (ai, pad(&af)) <= (bi, pad(&bf))
    }

    // The incident: the book held 490974559.154990673 PEPE, the Alpaca paper
    // account 490974559.154990649, and both market sells were refused as
    // "insufficient balance for PEPE (requested 490974559.154990673,
    // available 490974559.154990649)".
    const PEPE_BOOK: f64 = 490974559.154990673;
    const PEPE_AVAILABLE: &str = "490974559.154990649";

    #[test]
    fn a_pepe_sell_never_asks_for_more_than_the_account_holds() {
        let held: f64 = PEPE_AVAILABLE.parse().unwrap();
        // The old body: nine decimals of a float that carries six there.
        assert_eq!(format!("{held:.9}"), "490974559.154990673", "the float prints more than is held");
        let pepe_step = CryptoRules { min_order_size: 0.0, min_trade_increment: 1e-9, price_increment: 0.0 };
        for rules in [None, Some(&pepe_step)] {
            let q = clamp_crypto_sell(PEPE_BOOK, held, rules);
            let body = match rules {
                Some(r) => r.format_qty(q),
                None => alpaca_crypto::format_qty_plain(q),
            };
            assert!(dec_le(&body, PEPE_AVAILABLE), "{body} is more than {PEPE_AVAILABLE}");
            assert_eq!(body, "490974559.15499", "rounded down to the last real decimal");
            assert!(q <= held);
        }
        // On a whole-coin step it is rounded down to whole coins.
        let whole = CryptoRules { min_order_size: 1000.0, min_trade_increment: 1.0, price_increment: 1e-9 };
        assert_eq!(whole.format_qty(clamp_crypto_sell(PEPE_BOOK, held, Some(&whole))), "490974559");
        // A sell for less than is held is only rounded down.
        let q = clamp_crypto_sell(0.123456789987, 1.0, None);
        assert_eq!(alpaca_crypto::format_qty_plain(q), "0.123456789");
    }

    #[test]
    fn the_sellable_quantity_is_what_is_available_not_what_is_tied_up() {
        let v: Value = serde_json::from_str(
            r#"{"symbol":"PEPEUSD","qty":"490974559.154990649","qty_available":"490974559.154990649"}"#,
        )
        .unwrap();
        assert_eq!(sellable_qty(&v), PEPE_AVAILABLE.parse::<f64>().unwrap());
        let tied: Value = serde_json::from_str(r#"{"qty":"2.5","qty_available":"1.5"}"#).unwrap();
        assert_eq!(sellable_qty(&tied), 1.5);
        let old: Value = serde_json::from_str(r#"{"qty":"2.5"}"#).unwrap();
        assert_eq!(sellable_qty(&old), 2.5);
    }

    #[test]
    fn crypto_market_symbols_map_onto_alpaca_usd_pairs() {
        assert_eq!(alpaca_crypto_pair("BTC/USD").as_deref(), Some("BTC/USD"));
        assert_eq!(alpaca_crypto_pair(" eth/usd ").as_deref(), Some("ETH/USD"));
        assert_eq!(alpaca_crypto_pair("SOL-USD").as_deref(), Some("SOL/USD"));
        assert_eq!(alpaca_crypto_pair("BTCUSD").as_deref(), Some("BTC/USD"));
        assert_eq!(alpaca_crypto_pair("XBT/USD").as_deref(), Some("BTC/USD"));
        assert_eq!(alpaca_crypto_pair("XDG/USD").as_deref(), Some("DOGE/USD"));
        assert_eq!(alpaca_crypto_pair("PEPE/USD").as_deref(), Some("PEPE/USD"));
        // Not a dollar pair, or not a pair at all: nothing to send.
        assert_eq!(alpaca_crypto_pair("BTC/USDT"), None);
        assert_eq!(alpaca_crypto_pair("BTCUSDT"), None);
        assert_eq!(alpaca_crypto_pair("ETH/EUR"), None);
        assert_eq!(alpaca_crypto_pair("AAPL"), None);
        assert_eq!(alpaca_crypto_pair("/USD"), None);
    }

    #[test]
    fn the_tradable_list_keeps_active_tradable_usd_pairs_only() {
        // The shape of GET /v2/assets (reference get-v2-assets-1): one Asset
        // object per entry, crypto pairs written with a slash.
        let v: Value = serde_json::from_str(
            r#"[
              {"id":"1","class":"crypto","exchange":"CRYPTO","symbol":"BTC/USD","status":"active","tradable":true,"fractionable":true},
              {"id":"2","class":"crypto","exchange":"CRYPTO","symbol":"ETH/USD","status":"active","tradable":true},
              {"id":"3","class":"crypto","exchange":"CRYPTO","symbol":"BTC/USDT","status":"active","tradable":true},
              {"id":"4","class":"crypto","exchange":"CRYPTO","symbol":"SOL/USD","status":"active","tradable":false},
              {"id":"5","class":"crypto","exchange":"CRYPTO","symbol":"DOGE/USD","status":"inactive","tradable":true},
              {"id":"6","class":"us_equity","exchange":"NASDAQ","symbol":"AAPL","status":"active","tradable":true}
            ]"#,
        )
        .unwrap();
        let set = parse_tradable_usd_pairs(&v);
        assert_eq!(set.into_iter().collect::<Vec<_>>(), vec!["BTC/USD".to_string(), "ETH/USD".to_string()]);
        assert!(parse_tradable_usd_pairs(&Value::Null).is_empty());
    }

    #[test]
    fn the_crypto_demo_route_is_the_paper_account_only() {
        let live = AlpacaConnector::new(Some("k".into()), Some("s".into()), false);
        assert!(AlpacaCryptoDemo::new(live).is_err(), "never built on the live endpoint");
        let demo = AlpacaCryptoDemo::new(conn()).unwrap();
        assert!(demo.is_paper());
        assert_eq!(demo.venue(), Venue::Crypto);
        assert_eq!(demo.label(), "Alpaca (paper)");
    }

    #[tokio::test]
    async fn an_order_on_a_pair_alpaca_cannot_trade_is_refused_before_any_request() {
        let demo = AlpacaCryptoDemo::new(conn()).unwrap();
        let req = OrderRequest::market("BTC/USDT", Side::Buy, 0.001);
        let err = demo.preflight(&req).await.unwrap_err();
        assert!(matches!(err, ConnectorError::Preflight(_)));
        assert!(err.to_string().contains("not listed on Alpaca"), "{err}");
        let err = demo.submit_order(req).await.unwrap_err();
        assert!(err.to_string().contains("not listed on Alpaca"), "{err}");
    }

    #[test]
    fn crypto_positions_come_back_in_the_pair_form_orders_use() {
        assert_eq!(position_symbol("BTCUSD", "crypto"), "BTC/USD");
        assert_eq!(position_symbol("ETHUSDT", "crypto"), "ETH/USDT");
        assert_eq!(position_symbol("ETH/USD", "crypto"), "ETH/USD");
        // An equity ticker that happens to end in USD is left alone.
        assert_eq!(position_symbol("ABUSD", "us_equity"), "ABUSD");
        assert_eq!(position_symbol("AAPL", ""), "AAPL");
    }

    #[test]
    fn a_crypto_position_is_looked_up_without_its_slash() {
        assert_eq!(position_path("BTC/USD"), "/v2/positions/BTCUSD");
        assert_eq!(position_path("ETH/USDT"), "/v2/positions/ETHUSDT");
        assert_eq!(position_path("AAPL"), "/v2/positions/AAPL");
        // Round trip: the lookup key is the symbol the position list reports.
        assert_eq!(position_symbol(position_path("BTC/USD").trim_start_matches("/v2/positions/"), "crypto"), "BTC/USD");
    }

    fn conn() -> AlpacaConnector {
        AlpacaConnector::new(Some("k".into()), Some("s".into()), true)
    }

    fn order(side: Side, sizing: Sizing) -> AlpacaOrder {
        AlpacaOrder {
            symbol: "AAPL".into(),
            side,
            sizing,
            ref_price: 200.0,
            limit_price: None,
            client_order_id: "pythia-test-1".into(),
            reduce_only: false,
            crypto: false,
            rules: None,
            ioc: false,
            stop_price: None,
            target_price: None,
            fractional_eh: false,
        }
    }

    fn account(status: &str) -> AlpacaAccount {
        AlpacaAccount {
            status: status.into(),
            currency: "USD".into(),
            cash: "1000".into(),
            buying_power: "2000".into(),
            portfolio_value: "1000".into(),
            equity: "1000".into(),
            pattern_day_trader: false,
            daytrade_count: 0,
            trading_blocked: false,
            account_blocked: false,
            shorting_enabled: false,
            paper: true,
        }
    }

    #[test]
    fn maps_every_alpaca_status_we_can_receive() {
        assert_eq!(map_status("filled"), BrokerOrderStatus::Filled);
        assert_eq!(map_status("partially_filled"), BrokerOrderStatus::PartiallyFilled);
        assert_eq!(map_status("canceled"), BrokerOrderStatus::Canceled);
        assert_eq!(map_status("rejected"), BrokerOrderStatus::Rejected);
        assert_eq!(map_status("expired"), BrokerOrderStatus::Expired);
        // In-flight states must stay non-terminal so the engine keeps polling.
        for s in ["new", "accepted", "pending_new", "accepted_for_bidding", "calculated"] {
            assert_eq!(map_status(s), BrokerOrderStatus::Working, "{s}");
        }
        // An unknown status must NOT be mistaken for terminal.
        assert!(!map_status("something_alpaca_added_later").is_terminal());
    }

    #[test]
    fn terminal_states_cover_every_dead_order() {
        for s in ["filled", "canceled", "cancelled", "expired", "rejected", "done_for_day", "suspended"] {
            assert!(map_status(s).is_terminal(), "{s} should be terminal");
        }
        // A cancel under way can still fill; `stopped` is a fill to come.
        for s in ["pending_cancel", "stopped"] {
            assert!(!map_status(s).is_terminal(), "{s} is not over");
        }
        for s in ["new", "accepted", "pending_new", "partially_filled"] {
            assert!(!map_status(s).is_terminal(), "{s} is still working");
        }
    }

    #[test]
    fn a_filled_crypto_order_carries_no_fee_because_alpaca_reports_none() {
        // The Order object's fields (reference getorderbyorderid-1) have no
        // fee or commission; this is the shape a filled BTC/USD buy comes in.
        let v: Value = serde_json::from_str(
            r#"{"id":"61e69015-8549-4bfd-b9c3-01e75843f47d","client_order_id":"pythia-ord_9-x",
                "created_at":"2026-10-08T12:00:00.1Z","filled_at":"2026-10-08T12:00:00.4Z",
                "asset_class":"crypto","symbol":"BTC/USD","qty":"0.016","filled_qty":"0.016",
                "filled_avg_price":"60000","order_type":"market","type":"market","side":"buy",
                "time_in_force":"gtc","status":"filled","extended_hours":false}"#,
        )
        .unwrap();
        let o = parse_order(&v).unwrap();
        assert_eq!((o.status, o.filled_qty, o.avg_price), (BrokerOrderStatus::Filled, 0.016, Some(60_000.0)));
        assert_eq!((o.fee, o.fee_base), (0.0, 0.0), "not known yet: posted later as an activity");
    }

    #[test]
    fn reads_the_crypto_fee_activity_from_alpacas_own_example() {
        // Verbatim from docs.alpaca.markets/docs/crypto-trading.
        let v: Value = serde_json::from_str(
            r#"{"id":"20220812000000000::53be51ba-46f9-43de-b81f-576f241dc680","activity_type":"CFEE",
                "date":"2022-08-12","net_amount":"0","description":"Coin Pair Transaction Fee (Non USD)",
                "symbol":"ETHUSD","qty":"-0.000195","price":"1884.5","status":"executed"}"#,
        )
        .unwrap();
        let a = parse_fee_activity(&v).expect("a crypto fee");
        assert_eq!(a.id, "20220812000000000::53be51ba-46f9-43de-b81f-576f241dc680");
        assert_eq!((a.activity_type.as_str(), a.date.as_str(), a.symbol.as_str()), ("CFEE", "2022-08-12", "ETH/USD"));
        assert_eq!((a.coins, a.usd), (0.000195, 0.0), "charged in ETH, the coin bought");
        assert_eq!(a.price, Some(1884.5));
        // In dollars at the record's price, the way the engine values it at the fill.
        assert!((a.coins * 1884.5 - 0.3674775).abs() < 1e-9);
    }

    #[test]
    fn a_sells_fee_is_in_dollars_and_everything_else_is_not_a_crypto_fee() {
        let v: Value = serde_json::from_str(
            r#"[
              {"id":"1","activity_type":"FEE","date":"2026-10-08","net_amount":"-2.75","symbol":"BTCUSD","status":"executed"},
              {"id":"2","activity_type":"CFEE","date":"2026-10-08","net_amount":"-1.50","qty":"0","symbol":"ETH/USD"},
              {"id":"3","activity_type":"FILL","order_id":"904837e3-3b76-47ec-b432-046db621571b","symbol":"BTC/USD","qty":"0.1","price":"60000","side":"buy"},
              {"id":"4","activity_type":"FEE","date":"2026-10-08","net_amount":"-0.02","symbol":"AAPL"},
              {"id":"5","activity_type":"DIV","date":"2026-10-08","net_amount":"1.10","symbol":"MSFT"},
              {"id":"6","activity_type":"CFEE","date":"2026-10-08","net_amount":"0","qty":"-0.0001","symbol":"BTCUSD","status":"canceled"},
              {"id":"7","activity_type":"CFEE","date":"2026-10-08","net_amount":"0","qty":"0","symbol":"BTCUSD"}
            ]"#,
        )
        .unwrap();
        let fees = parse_fee_activities(&v);
        let ids: Vec<&str> = fees.iter().map(|a| a.id.as_str()).collect();
        assert_eq!(ids, ["1", "2"], "the fills, the equity fee, the dividend, the cancelled and the empty entry are not crypto fees");
        assert_eq!((fees[0].symbol.as_str(), fees[0].coins, fees[0].usd), ("BTC/USD", 0.0, 2.75));
        assert_eq!((fees[1].symbol.as_str(), fees[1].coins, fees[1].usd), ("ETH/USD", 0.0, 1.5));
    }

    #[test]
    fn an_exit_may_fall_short_by_at_most_alpacas_highest_fee() {
        // 1 BTC bought, 25 bps kept: 0.9975 held.
        assert!(within_crypto_fee(1.0, 0.9975));
        assert!(within_crypto_fee(1.0, 0.9985), "a lower tier keeps less");
        assert!(!within_crypto_fee(1.0, 0.99), "1 % short is not a fee");
        assert!(!within_crypto_fee(1.0, 1.0) && !within_crypto_fee(1.0, 1.2), "nothing short");
        assert!(!within_crypto_fee(1.0, 0.0), "nothing held is not a fee");
    }

    #[test]
    fn parses_a_partially_filled_order() {
        let v: Value = serde_json::from_str(
            r#"{"id":"abc-123","client_order_id":"pythia-7","status":"partially_filled",
                "qty":"10","filled_qty":"4","filled_avg_price":"231.47"}"#,
        )
        .unwrap();
        let o = parse_order(&v).unwrap();
        assert_eq!(o.id, "abc-123");
        assert_eq!(o.client_order_id.as_deref(), Some("pythia-7"));
        assert_eq!(o.status, BrokerOrderStatus::PartiallyFilled);
        assert_eq!(o.filled_qty, 4.0);
        assert_eq!(o.avg_price, Some(231.47));
        assert!(!o.status.is_terminal(), "a partial fill is still working");
    }

    #[test]
    fn a_cancel_that_caught_a_partial_still_reports_the_shares() {
        // A cancelled-after-partial order still moved shares; dropping it would
        // leave the engine flat on paper and long in reality. The engine books
        // `filled_qty` whatever the terminal status says.
        let v: Value = serde_json::from_str(
            r#"{"id":"o1","status":"canceled","filled_qty":"2","filled_avg_price":"201.25"}"#,
        )
        .unwrap();
        let o = parse_order(&v).unwrap();
        assert!(o.status.is_terminal());
        assert_eq!(o.filled_qty, 2.0);
        assert_eq!(o.avg_price, Some(201.25));
    }

    #[test]
    fn parses_an_unfilled_order_without_an_average_price() {
        // A brand-new order has filled_avg_price: null — that must not blow up.
        let v: Value = serde_json::from_str(r#"{"id":"x","status":"new","filled_qty":"0","filled_avg_price":null}"#).unwrap();
        let o = parse_order(&v).unwrap();
        assert_eq!(o.filled_qty, 0.0);
        assert_eq!(o.avg_price, None);
    }

    #[test]
    fn an_order_response_without_an_id_is_an_error_not_a_panic() {
        let v: Value = serde_json::from_str(r#"{"status":"new"}"#).unwrap();
        assert!(parse_order(&v).is_err());
    }

    #[test]
    fn missing_keys_fail_closed() {
        let c = AlpacaConnector::new(None, None, true);
        assert!(!c.is_live_ready());
        let blank = AlpacaConnector::new(Some("  ".into()), Some("".into()), true);
        assert!(!blank.is_live_ready(), "whitespace-only keys are not keys");
    }

    #[test]
    fn endpoint_follows_the_paper_flag() {
        assert_eq!(
            AlpacaConnector::new(Some("k".into()), Some("s".into()), true).base_url(),
            "https://paper-api.alpaca.markets"
        );
        assert_eq!(
            AlpacaConnector::new(Some("k".into()), Some("s".into()), false).base_url(),
            "https://api.alpaca.markets"
        );
    }

    #[test]
    fn blocked_accounts_are_refused_before_any_order() {
        let mut a = account("ACTIVE");
        assert!(a.tradable().is_ok());
        a.trading_blocked = true;
        assert!(a.tradable().is_err());
        a.trading_blocked = false;
        a.status = "ONBOARDING".into();
        assert!(a.tradable().is_err());
    }

    #[test]
    fn qty_rounding_respects_a_non_fractionable_asset() {
        let c = conn();
        // Nothing cached → assume fractionable (Alpaca's common case).
        // Up to 9 decimals, as Alpaca takes and holds them.
        assert_eq!(c.round_qty(1.234_567_8, "AAPL"), 1.234_567_8);
        assert_eq!(c.round_qty(1.234_567_891_2, "AAPL"), 1.234_567_891);
        // Dust is dropped rather than sent and rejected.
        assert_eq!(c.round_qty(0.000_01, "AAPL"), 0.0);

        c.asset_cache.lock().unwrap().insert(
            "BRK.A".into(),
            (
                now_ms(),
                AssetInfo { status: "active".into(), tradable: true, fractionable: false, shortable: false, class: "us_equity".into(), ..Default::default() },
            ),
        );
        assert_eq!(c.round_qty(3.9, "BRK.A"), 3.0, "non-fractionable → whole shares");
    }

    #[test]
    fn whole_share_orders_get_a_marketable_limit_band() {
        let body = conn().order_body(&order(Side::Buy, Sizing::Shares(3.0)));
        assert_eq!(body["type"], "limit");
        // 25bps above a $200 reference.
        assert_eq!(body["limit_price"], "200.50");
        assert_eq!(body["qty"], "3");
        assert_eq!(body["client_order_id"], "pythia-test-1");
        assert_eq!(body["time_in_force"], "day");
    }

    #[test]
    fn sell_limit_sits_below_the_reference() {
        let body = conn().order_body(&order(Side::Sell, Sizing::Shares(3.0)));
        assert_eq!(body["limit_price"], "199.50");
        assert_eq!(body["side"], "sell");
    }

    #[test]
    fn fractional_and_notional_orders_stay_market() {
        // Alpaca only accepts fractional/notional sizing on market DAY orders,
        // so the limit band has to be dropped rather than silently 422 at submit.
        let frac = conn().order_body(&order(Side::Buy, Sizing::Shares(1.5)));
        assert_eq!(frac["type"], "market");
        assert!(frac.get("limit_price").is_none());

        let notional = conn().order_body(&order(Side::Buy, Sizing::Notional(250.0)));
        assert_eq!(notional["type"], "market");
        assert_eq!(notional["notional"], "250.00");
        assert!(notional.get("qty").is_none(), "qty and notional are mutually exclusive");
    }

    #[test]
    fn zero_slippage_means_a_plain_market_order() {
        let c = conn().with_slippage_bps(0.0);
        let body = c.order_body(&order(Side::Buy, Sizing::Shares(3.0)));
        assert_eq!(body["type"], "market");
    }

    #[test]
    fn an_explicit_limit_from_the_execution_policy_is_sent_as_is() {
        // A passive order resting inside the spread must not be overwritten by
        // the marketable band, or the execution policy never gets to rest.
        let mut o = order(Side::Buy, Sizing::Shares(3.0));
        o.limit_price = Some(199.9);
        let body = conn().order_body(&o);
        assert_eq!(body["type"], "limit");
        assert_eq!(body["limit_price"], "199.90");
    }

    #[test]
    fn crypto_orders_are_good_til_cancelled() {
        let mut o = order(Side::Buy, Sizing::Shares(0.01));
        o.symbol = "BTC/USD".into();
        o.crypto = true;
        assert_eq!(conn().order_body(&o)["time_in_force"], "gtc");
    }

    #[tokio::test]
    async fn rejects_a_fractional_short_before_it_reaches_the_venue() {
        let err = conn().submit(&order(Side::Sell, Sizing::Shares(1.5))).await.unwrap_err();
        assert!(err.to_string().contains("fractional short"), "got: {err}");
    }

    #[test]
    fn extended_hours_converts_notional_to_whole_shares() {
        // Alpaca rejects notional and fractional sizing outside regular hours,
        // so a dollar-sized entry has to become whole shares before it's sent.
        let c = conn().with_extended_hours(true);
        let normalized = c.normalized_for_session(&order(Side::Buy, Sizing::Notional(750.0))).unwrap();
        assert_eq!(normalized.sizing, Sizing::Shares(3.0), "$750 at $200 → 3 whole shares");

        let frac = c.normalized_for_session(&order(Side::Buy, Sizing::Shares(4.8))).unwrap();
        assert_eq!(frac.sizing, Sizing::Shares(4.0), "rounds down, never up");

        let body = c.order_body(&normalized);
        assert_eq!(body["type"], "limit", "extended hours is limit-only");
        assert_eq!(body["extended_hours"], true);
        assert!(body.get("notional").is_none());
    }

    #[test]
    fn extended_hours_refuses_an_order_too_small_to_round() {
        let c = conn().with_extended_hours(true);
        let err = c.normalized_for_session(&order(Side::Buy, Sizing::Notional(150.0))).unwrap_err();
        assert!(err.to_string().contains("whole share"), "got: {err}");
    }

    #[test]
    fn extended_hours_widens_the_limit_band() {
        // A 25bps band inside a thin after-hours spread simply never fills.
        let day = conn().order_body(&order(Side::Buy, Sizing::Shares(3.0)));
        let ext = conn().with_extended_hours(true).order_body(&order(Side::Buy, Sizing::Shares(3.0)));
        let day_px: f64 = day["limit_price"].as_str().unwrap().parse().unwrap();
        let ext_px: f64 = ext["limit_price"].as_str().unwrap().parse().unwrap();
        assert!(ext_px > day_px, "after-hours buy limit {ext_px} should sit above the RTH one {day_px}");
    }

    #[test]
    fn extended_hours_forces_a_limit_even_with_slippage_protection_off() {
        // 0 bps means "plain market order" during the day, but a market order
        // outside RTH is rejected outright, so the band is not optional there.
        let c = conn().with_slippage_bps(0.0).with_extended_hours(true);
        let body = c.order_body(&order(Side::Buy, Sizing::Shares(3.0)));
        assert_eq!(body["type"], "limit");
    }

    #[test]
    fn extended_session_window_is_read_from_the_calendar() {
        let day = CalendarDay {
            date: "2026-07-24".into(),
            open: "09:30".into(),
            close: "16:00".into(),
            session_open: "04:00".into(),
            session_close: "20:00".into(),
        };
        assert!(!day.in_extended_session(3 * 60 + 59), "03:59 is before the pre-market open");
        assert!(day.in_extended_session(4 * 60), "04:00 opens the pre-market");
        assert!(day.in_extended_session(17 * 60 + 32), "17:32 is after-hours, still tradable");
        assert!(!day.in_extended_session(20 * 60), "20:00 closes it");
        assert_eq!(day.session_end(), "20:00");
    }

    #[test]
    fn a_day_without_a_session_window_falls_back_to_regular_hours() {
        let day = CalendarDay {
            date: "2026-07-24".into(),
            open: "09:30".into(),
            close: "16:00".into(),
            session_open: String::new(),
            session_close: String::new(),
        };
        assert!(day.in_extended_session(10 * 60));
        assert!(!day.in_extended_session(17 * 60), "no session data → don't invent an after-hours window");
    }

    #[test]
    fn exchange_time_comes_from_the_brokers_own_offset() {
        // Parsing the exchange's offset-aware timestamp gives New York wall
        // clock without a timezone database — and without getting DST wrong.
        let clock = MarketClock {
            timestamp: "2026-07-24T17:32:00-04:00".into(),
            is_open: false,
            next_open: "2026-07-27T09:30:00-04:00".into(),
            next_close: "2026-07-27T16:00:00-04:00".into(),
        };
        let (date, minute) = clock.exchange_now().expect("parsed");
        assert_eq!(date, "2026-07-24");
        assert_eq!(minute, 17 * 60 + 32);
    }

    #[test]
    fn a_clock_without_a_timestamp_still_parses() {
        // Older or trimmed responses omit `timestamp`; the open flag is what
        // preflight needs, and the session check then reads "no session".
        let c: MarketClock = serde_json::from_str(r#"{"is_open":true}"#).unwrap();
        assert!(c.is_open);
        assert!(c.exchange_now().is_none());
    }

    #[test]
    fn hhmm_accepts_both_shapes_the_calendar_has_used() {
        assert_eq!(hhmm_to_minutes("09:30"), Some(570));
        assert_eq!(hhmm_to_minutes("0930"), Some(570));
        assert_eq!(hhmm_to_minutes("2000"), Some(1200));
        assert_eq!(hhmm_to_minutes("nonsense"), None);
        assert_eq!(hhmm_to_minutes("2560"), None);
    }

    #[test]
    fn pdt_guard_only_bites_below_the_equity_floor() {
        let mut a = AlpacaAccount { equity: "10000".into(), daytrade_count: 3, ..account("ACTIVE") };
        assert!(a.day_trade_limit_reached(), "3 day trades under $25k is the cap");
        a.daytrade_count = 2;
        assert!(!a.day_trade_limit_reached());
        a.daytrade_count = 9;
        a.equity = "50000".into();
        assert!(!a.day_trade_limit_reached(), "PDT rule does not apply above $25k");
    }

    #[test]
    fn restricted_accounts_are_named() {
        let base = account("ACTIVE");
        assert!(base.is_restricted().is_none());

        let blocked = AlpacaAccount { trading_blocked: true, ..base.clone() };
        assert_eq!(blocked.is_restricted().as_deref(), Some("trading blocked"));

        let inactive = AlpacaAccount { status: "ONBOARDING".into(), ..base };
        assert!(inactive.is_restricted().unwrap().contains("ONBOARDING"));
    }

    // ── crypto size rules on the wire ──

    fn pepe_asset() -> AssetInfo {
        serde_json::from_str(
            r#"{"status":"active","tradable":true,"fractionable":true,"class":"crypto",
                "min_order_size":"1000","min_trade_increment":"1","price_increment":"0.000000001"}"#,
        )
        .unwrap()
    }

    fn btc_asset() -> AssetInfo {
        serde_json::from_str(
            r#"{"status":"active","tradable":true,"fractionable":true,"class":"crypto",
                "min_order_size":"0.0001","min_trade_increment":"0.000000001","price_increment":"1"}"#,
        )
        .unwrap()
    }

    #[test]
    fn a_crypto_order_body_carries_up_to_nine_decimals_on_the_assets_step() {
        let c = conn();
        // A stop: a market order for shares, one with a limit for coins.
        let stop = |q: f64, at: f64| AlpacaOrder { stop_price: Some(at), ref_price: 100.0, reduce_only: true, ..order(Side::Sell, Sizing::Shares(q)) };
        let body = c.order_body_for(&stop(3.0, 95.129), false);
        assert_eq!((&body["type"], &body["stop_price"], &body["time_in_force"], &body["qty"]), (&"stop".into(), &"95.12".into(), &"gtc".into(), &"3".into()));
        assert!(body.get("limit_price").is_none());
        let body = c.order_body_for(&stop(2.5, 0.51239), false);
        assert_eq!((&body["stop_price"], &body["time_in_force"]), (&"0.5123".into(), &"day".into()), "a fraction only takes a day order");
        let body = c.order_body_for(&AlpacaOrder { symbol: "BTC/USD".into(), crypto: true, rules: btc_asset().rules(), ..stop(0.01, 49_000.0) }, false);
        assert_eq!((&body["type"], &body["time_in_force"]), (&"stop_limit".into(), &"gtc".into()));
        assert_eq!((body["stop_price"].as_str().unwrap().parse::<f64>(), body["limit_price"].as_str().unwrap().parse::<f64>()), (Ok(49_000.0), Ok(46_550.0)));

        let btc = AlpacaOrder {
            symbol: "BTC/USD".into(),
            sizing: Sizing::Shares(0.0074719999),
            crypto: true,
            rules: btc_asset().rules(),
            ..order(Side::Buy, Sizing::Shares(0.0))
        };
        let body = c.order_body_for(&btc, false);
        assert_eq!(body["qty"], "0.007471999", "9 decimals, rounded down, not 6");
        assert_eq!(body["time_in_force"], "gtc");

        // PEPE in whole coins, and a limit price that is not "0.00".
        let pepe = AlpacaOrder {
            symbol: "PEPE/USD".into(),
            sizing: Sizing::Shares(49_452_471.482889),
            limit_price: Some(0.0000123456789),
            crypto: true,
            rules: pepe_asset().rules(),
            ..order(Side::Buy, Sizing::Shares(0.0))
        };
        let body = c.order_body_for(&pepe, false);
        assert_eq!(body["qty"], "49452471");
        assert_eq!(body["limit_price"], "0.000012345");

        // Without rules: 9 decimals down, never rounded up.
        let plain = AlpacaOrder { rules: None, ..btc };
        assert_eq!(c.order_body_for(&plain, false)["qty"], "0.007471999");
    }

    #[test]
    fn round_qty_follows_the_cached_rules_and_drops_what_is_below_the_minimum() {
        let c = conn();
        // Unknown asset: 9 decimals down, nothing dropped (preflight checks the minimum).
        assert_eq!(c.round_qty(0.00005, "BTC/USD"), 0.00005);
        c.asset_cache.lock().unwrap().insert("BTC/USD".into(), (now_ms(), btc_asset()));
        c.asset_cache.lock().unwrap().insert("PEPE/USD".into(), (now_ms(), pepe_asset()));
        assert_eq!(c.round_qty(0.00005, "BTC/USD"), 0.0, "below 0.0001 BTC: too small to send");
        assert_eq!(c.round_qty(0.0074719999, "BTC/USD"), 0.007471999);
        assert_eq!(c.round_qty(49_452_471.482889, "PEPE/USD"), 49_452_471.0);
        assert_eq!(c.round_qty(999.0, "PEPE/USD"), 0.0);
        // Equities: 9 decimals down.
        assert_eq!(c.round_qty(1.23456789, "AAPL"), 1.23456789);
    }

    #[test]
    fn a_403_for_the_balance_or_a_wash_trade_is_a_refusal_not_a_key_problem() {
        assert!(refusal_403(r#"{"code":40310000,"message":"insufficient balance for USD (requested: 1000, available: 12.5)"}"#));
        assert!(refusal_403(r#"{"message":"potential wash trade detected. use complex orders"}"#));
        assert!(!refusal_403(r#"{"message":"forbidden."}"#));
        assert!(!refusal_403(""));
        // A crypto order under $10: Alpaca answers 403, and the keys are fine.
        let small = r#"{"code":40310000,"message":"cost basis must be >= minimal amount of order 10"}"#;
        assert!(refusal_403(small));
        assert_eq!(alpaca_crypto::classify_reject(&format!("submit 403: {small}")), alpaca_crypto::RejectKind::BelowMinimum);
        let msg = below_minimum(0.00005, "BTC/USD", 0.0001);
        assert_eq!(msg, "0.00005 BTC/USD is below Alpaca's minimum order size of 0.0001; not sent");
        assert_eq!(alpaca_crypto::classify_reject(&msg), alpaca_crypto::RejectKind::BelowMinimum);
    }

    #[test]
    fn crypto_limits_keep_six_significant_digits_and_round_away_from_crossing() {
        // A resting buy rounds down, a resting sell up: never marketable by rounding.
        assert_eq!(round_crypto_price(60_123.456, false), 60_123.4);
        assert_eq!(round_crypto_price(60_123.456, true), 60_123.5);
        assert_eq!(round_crypto_price(0.1234567, false), 0.123456);
        assert_eq!(round_crypto_price(0.1234567, true), 0.123457);
        // On the grid already: kept as it is.
        assert_eq!(round_crypto_price(0.123456, true), 0.123456);
        assert_eq!(round_crypto_price(60_000.0, false), 60_000.0);
        // PEPE-sized prices stop at 9 decimals.
        assert_eq!(round_crypto_price(0.0000123456, false), 0.000012345);
        assert_eq!(crypto_price_text(60_123.4), "60123.4");
        assert_eq!(crypto_price_text(60_000.0), "60000");
        assert_eq!(crypto_price_text(0.123456), "0.123456");
        assert_eq!(crypto_price_text(0.000012345), "0.000012345");
        assert_eq!(round_crypto_price(0.0, true), 0.0);
    }

    #[test]
    fn a_crypto_limit_goes_out_with_its_own_precision_and_ioc_when_asked() {
        let mut o = order(Side::Buy, Sizing::Shares(1_000.0));
        o.symbol = "DOGE/USD".into();
        o.crypto = true;
        o.limit_price = Some(0.123456);
        let body = conn().order_body(&o);
        assert_eq!(body["type"], "limit");
        assert_eq!(body["limit_price"], "0.123456", "two decimals would be a whole percent off");
        assert_eq!(body["time_in_force"], "gtc");
        o.ioc = true;
        assert_eq!(conn().order_body(&o)["time_in_force"], "ioc");
        // Equities never go out IOC from here.
        let mut eq = order(Side::Buy, Sizing::Shares(1.0));
        eq.ioc = true;
        assert_eq!(conn().order_body(&eq)["time_in_force"], "day");
    }

    #[test]
    fn open_orders_are_read_with_their_symbols() {
        let v: Value = serde_json::from_str(
            r#"[
              {"id":"a1","client_order_id":"pythia-ab12cd34-ord_7","symbol":"BTC/USD","status":"new","filled_qty":"0","filled_avg_price":null},
              {"id":"a2","client_order_id":"mine","symbol":"AAPL","status":"partially_filled","filled_qty":"1","filled_avg_price":"200"},
              {"client_order_id":"no-id","symbol":"ETH/USD","status":"new"}
            ]"#,
        )
        .unwrap();
        let open = parse_open_orders(&v);
        assert_eq!(open.len(), 2);
        assert_eq!((open[0].symbol.as_str(), open[0].order.id.as_str()), ("BTC/USD", "a1"));
        assert_eq!(open[0].order.client_order_id.as_deref(), Some("pythia-ab12cd34-ord_7"));
        assert_eq!(open[1].order.status, BrokerOrderStatus::PartiallyFilled);
    }

    #[test]
    fn a_stop_with_a_target_is_an_oco_and_read_as_one_order() {
        let c = AlpacaConnector::new(None, None, true);
        let o = AlpacaOrder {
            symbol: "AAPL".into(),
            side: Side::Sell,
            sizing: Sizing::Shares(3.0),
            ref_price: 100.0,
            limit_price: None,
            client_order_id: "pythia-ab-ord_1b".into(),
            reduce_only: true,
            crypto: false,
            rules: None,
            ioc: false,
            stop_price: Some(95.129),
            target_price: Some(110.111),
            fractional_eh: false,
        };
        let b = c.order_body_for(&o, false);
        assert_eq!((&b["order_class"], &b["type"], &b["time_in_force"], &b["qty"]), (&"oco".into(), &"limit".into(), &"gtc".into(), &"3".into()));
        assert_eq!((&b["take_profit"]["limit_price"], &b["stop_loss"]["stop_price"]), (&"110.12".into(), &"95.12".into()));
        assert!(b["stop_loss"].get("limit_price").is_none() && b.get("stop_price").is_none());

        // The stop sold: the target's own order only says that it is cancelled.
        let view = |target: (&str, &str), stop: (&str, &str)| {
            let leg = |id: &str, x: (&str, &str)| serde_json::json!({ "id": id, "status": x.0, "filled_qty": x.1, "filled_avg_price": "95.0", "order_class": "oco", "symbol": "AAPL" });
            let mut v = leg("a", target);
            v["legs"] = serde_json::json!([leg("b", stop)]);
            parse_pair(&v).unwrap()
        };
        let o = view(("canceled", "0"), ("filled", "3"));
        assert_eq!((o.id.as_str(), o.status, o.filled_qty, o.avg_price), ("oco:a", BrokerOrderStatus::Filled, 3.0, Some(95.0)));
        assert_eq!(view(("new", "0"), ("held", "0")).status, BrokerOrderStatus::Working);
        assert_eq!(view(("partially_filled", "1"), ("held", "0")).status, BrokerOrderStatus::PartiallyFilled);
        assert_eq!(view(("pending_cancel", "0"), ("canceled", "0")).status, BrokerOrderStatus::Working, "not over yet");
        assert_eq!(view(("canceled", "1"), ("canceled", "0")).status, BrokerOrderStatus::Canceled);
        assert!(parse_pair(&serde_json::json!({ "id": "a", "status": "canceled" })).is_err(), "half an answer decides nothing");
        let open = parse_open_orders(&serde_json::json!([{ "id": "a", "symbol": "AAPL", "status": "new", "order_class": "oco" }]));
        assert_eq!(open[0].order.id, "oco:a", "found again after a restart, not taken for a stranger");
    }
}

/// Every US share Alpaca trades, searchable from a small file.
#[path = "alpaca_assets.rs"]
pub mod assets;

#[cfg(test)]
#[path = "alpaca_net_tests.rs"]
mod net_tests;
