//! Price alarms the server watches while every device of the person is off.
//!
//! It looks at the closed candles the engine has anyway and asks no exchange
//! for more. The rules are those of the window (`src/trading/alarms.ts`); both
//! are tested against `alarms_examples.json`. Longer candles are put together
//! from the engine's own, so only lengths its history reaches back far enough
//! for are offered ([`frames`]).
//!
//! Pure: candles in, answers out. The host stores the list and sends.

use std::borrow::Cow;
use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

use super::Engine;
use crate::alerts::{ChartAlert, ChartLine, ChartWhat};
use crate::marketdata::Ohlc;

/// Alarms that are on, of all devices together.
pub const MAX_ON: usize = 30;
/// All that are kept, those that went off included: a device that was away
/// reads there what happened.
const MAX_KEPT: usize = 60;
const MINUTE: i64 = 60_000;
const DAY: i64 = 1440 * MINUTE;
/// Candles the engine's sources give per market.
const HISTORY: i64 = 720;
const RSI_LEN: usize = 14;

const FRAMES: [(&str, i64); 8] =
    [("1m", 1), ("3m", 3), ("5m", 5), ("15m", 15), ("30m", 30), ("1h", 60), ("4h", 240), ("1d", 1440)];

fn frame_ms(tf: &str) -> Option<i64> {
    FRAMES.iter().find(|(name, _)| *name == tf).map(|(_, m)| m * MINUTE)
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "camelCase", deny_unknown_fields)]
pub enum Rule {
    Price { up: bool, level: f64 },
    Rsi { up: bool, level: f64, tf: String },
    Line { up: bool, line: ChartLine, tf: String },
}

impl Rule {
    fn tf(&self) -> Option<&str> {
        match self {
            Rule::Price { .. } => None,
            Rule::Rsi { tf, .. } | Rule::Line { tf, .. } => Some(tf),
        }
    }

    /// Closed candles before its value can be trusted. RSI and EMA carry their
    /// start along; after this many it weighs a few percent.
    fn needs(&self) -> usize {
        match self {
            Rule::Price { .. } => 1,
            Rule::Rsi { .. } => 4 * RSI_LEN,
            Rule::Line { line: ChartLine::Ema9, .. } => 36,
            Rule::Line { line: ChartLine::Ema21, .. } => 57,
            Rule::Line { line: ChartLine::Sma50, .. } => 51,
            Rule::Line { line: ChartLine::Vwap, .. } => 2,
        }
    }

    /// Whether candles of `base` ms can answer it.
    fn fits(&self, base: i64) -> bool {
        let Some(tf) = self.tf() else { return true };
        let Some(ms) = frame_ms(tf) else { return false };
        if ms < base || ms % base != 0 {
            return false;
        }
        match self {
            // The whole day has to be there, or the average starts too late.
            Rule::Line { line: ChartLine::Vwap, .. } => ms < DAY && HISTORY * base > DAY,
            _ => HISTORY * base / ms > self.needs() as i64,
        }
    }
}

/// The candle lengths each kind of alarm can have here, for candles of `base` ms.
pub fn frames(base: i64) -> BTreeMap<&'static str, Vec<&'static str>> {
    let line = |line| Rule::Line { up: true, line, tf: String::new() };
    [
        ("rsi", Rule::Rsi { up: true, level: 50.0, tf: String::new() }),
        ("vwap", line(ChartLine::Vwap)),
        ("ema9", line(ChartLine::Ema9)),
        ("ema21", line(ChartLine::Ema21)),
        ("sma50", line(ChartLine::Sma50)),
    ]
    .into_iter()
    .map(|(name, mut rule)| {
        let fit = FRAMES.iter().filter_map(|(f, _)| {
            if let Rule::Rsi { tf, .. } | Rule::Line { tf, .. } = &mut rule {
                *tf = f.to_string();
            }
            rule.fits(base).then_some(*f)
        });
        (name, fit.collect())
    })
    .collect()
}

/// The engine's market behind the window's: `binance:BTCUSDT` is `crypto:BTC/USD`.
pub fn market_id(key: &str) -> Option<String> {
    let coin = key.strip_prefix("binance:")?.strip_suffix("USDT")?;
    let ok = !coin.is_empty() && coin.len() <= 20 && coin.bytes().all(|b| b.is_ascii_uppercase() || b.is_ascii_digit());
    ok.then(|| format!("crypto:{coin}/USD"))
}

/// What a device asks for.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct NewAlarm {
    /// The device's own id, so both sides mean the same alarm.
    pub id: String,
    pub market: String,
    pub rule: Rule,
    /// False: it goes off once and is then switched off.
    #[serde(default)]
    pub repeat: bool,
}

/// The last time it went off, whoever saw it first.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Told {
    pub at: i64,
    pub what: ChartWhat,
    /// `sent`, `quiet`, `muted` or `off`, as the window says it.
    pub sent: String,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Alarm {
    pub id: String,
    pub market: String,
    pub rule: Rule,
    pub repeat: bool,
    pub on: bool,
    /// When it was set; nothing before counts.
    pub since: i64,
    /// Up to where its candles were looked at.
    #[serde(default)]
    pub seen: i64,
    #[serde(default)]
    pub last: Option<Told>,
}

impl Alarm {
    /// Two sources can put the same event one candle apart. The next real one
    /// in the same direction is at least two candles later.
    fn same_event(&self, at: i64) -> bool {
        let tf = self.rule.tf().and_then(frame_ms).unwrap_or(0);
        self.last.as_ref().is_some_and(|l| (at.div_euclid(MINUTE) - l.at.div_euclid(MINUTE)).abs() * MINUTE <= tf)
    }

    /// The key of the message, the same one the device would send.
    pub fn key(&self, at: i64) -> String {
        format!("{}:{}", self.id, at.div_euclid(MINUTE))
    }

    /// The message for something that happened at `at`.
    pub fn alert(&self, hit: &Hit, now: i64) -> ChartAlert {
        ChartAlert {
            key: self.key(hit.at),
            market: self.market.strip_prefix("binance:").and_then(|s| s.strip_suffix("USDT")).map(|c| format!("{c}/USDT")).unwrap_or_default(),
            ago_min: u32::try_from((now - hit.at).max(0) / MINUTE).unwrap_or(u32::MAX),
            what: hit.what.clone(),
        }
    }
}

/// It went off at `at`, the close of a candle.
#[derive(Debug, Clone, PartialEq)]
pub struct Hit {
    pub at: i64,
    pub what: ChartWhat,
}

/// What the list says to a device that saw an alarm go off.
#[derive(Debug, Clone, PartialEq)]
pub enum Claim {
    /// Not an alarm of this list.
    Unknown,
    /// Told already, with what became of it.
    Already(String),
    /// The device was first; the alarm as it was, for [`Book::put_back`].
    Mine(Box<Alarm>),
}

/// The alarms of all devices, oldest first.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct Book {
    pub alarms: Vec<Alarm>,
}

impl Book {
    pub fn idle(&self) -> bool {
        !self.alarms.iter().any(|a| a.on)
    }

    /// Set one, or set it anew under the same id. `base` is the length of the
    /// engine's candles, `markets` what it has candles for.
    pub fn set(&mut self, new: NewAlarm, base: i64, markets: &[String], now: i64) -> Result<(), String> {
        let id_ok = !new.id.is_empty() && new.id.len() <= 24 && new.id.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit());
        if !id_ok {
            return Err("id must be 1 to 24 small letters or digits".into());
        }
        if !markets.contains(&new.market) {
            return Err("this server does not follow that market".into());
        }
        let level_ok = match &new.rule {
            Rule::Price { level, .. } => *level > 0.0 && *level < 1e12,
            Rule::Rsi { level, .. } => *level > 0.0 && *level < 100.0,
            Rule::Line { .. } => true,
        };
        if !level_ok {
            return Err("that level is not possible".into());
        }
        if !new.rule.fits(base) {
            return Err("this server cannot watch that candle length".into());
        }
        let mut rest: Vec<Alarm> = self.alarms.iter().filter(|a| a.id != new.id).cloned().collect();
        if rest.iter().filter(|a| a.on).count() >= MAX_ON {
            return Err(format!("at most {MAX_ON} alerts on this server"));
        }
        while rest.len() >= MAX_KEPT {
            let old = rest.iter().position(|a| !a.on).unwrap_or(0);
            rest.remove(old);
        }
        let repeat = new.repeat && !matches!(new.rule, Rule::Price { .. });
        rest.push(Alarm { id: new.id, market: new.market, rule: new.rule, repeat, on: true, since: now, seen: 0, last: None });
        self.alarms = rest;
        Ok(())
    }

    pub fn remove(&mut self, id: &str) -> bool {
        let had = self.alarms.len();
        self.alarms.retain(|a| a.id != id);
        self.alarms.len() < had
    }

    /// Looks at the candles closed since the last look. What went off is
    /// returned and stays open until [`Book::told`], so a message that could
    /// not go out now is found again.
    pub fn look<'a>(&mut self, base: i64, bars: impl Fn(&str) -> Option<&'a [Ohlc]>) -> Vec<(String, Hit)> {
        let mut out = Vec::new();
        for a in self.alarms.iter_mut().filter(|a| a.on) {
            let Some(b) = market_id(&a.market).and_then(|id| bars(&id)) else { continue };
            let Some(end) = b.last().map(|x| x.ts + base) else { continue };
            if end <= a.seen.max(a.since) {
                continue;
            }
            match went_off(a, b, base) {
                Look::Short => {}
                Look::Quiet => a.seen = end,
                Look::Off(hit) if a.same_event(hit.at) => a.seen = end,
                Look::Off(hit) => out.push((a.id.clone(), hit)),
            }
        }
        out
    }

    /// It was told: a single alarm is switched off, a repeating one goes on.
    pub fn told(&mut self, id: &str, hit: &Hit, sent: &str) {
        if let Some(a) = self.alarms.iter_mut().find(|a| a.id == id) {
            a.seen = a.seen.max(hit.at);
            a.on = a.repeat;
            a.last = Some(Told { at: hit.at, what: hit.what.clone(), sent: sent.into() });
        }
    }

    /// A device saw it go off: whether this list had told it already. If not,
    /// it counts as told from here on.
    pub fn claim(&mut self, id: &str, hit: &Hit) -> Claim {
        let Some(a) = self.alarms.iter().find(|a| a.id == id) else { return Claim::Unknown };
        match &a.last {
            Some(l) if !a.on || a.same_event(hit.at) => Claim::Already(l.sent.clone()),
            _ => {
                let before = Box::new(a.clone());
                self.told(id, hit, "sent");
                Claim::Mine(before)
            }
        }
    }

    /// The device's message did not go out after all.
    pub fn put_back(&mut self, before: Alarm) {
        if let Some(a) = self.alarms.iter_mut().find(|a| a.id == before.id) {
            *a = before;
        }
    }

    /// When the next candle of a watched market has closed, at the earliest;
    /// `None` when nothing is watched.
    pub fn next_look<'a>(&self, base: i64, bars: impl Fn(&str) -> Option<&'a [Ohlc]>) -> Option<i64> {
        let next = |a: &Alarm| market_id(&a.market).and_then(|id| bars(&id)).and_then(|b| b.last()).map_or(0, |b| b.ts + 2 * base);
        self.alarms.iter().filter(|a| a.on).map(next).min()
    }
}

enum Look {
    /// Too few candles to say.
    Short,
    Quiet,
    Off(Hit),
}

fn went_off(a: &Alarm, bars: &[Ohlc], base: i64) -> Look {
    let after = a.since.max(a.seen);
    let Some(price) = bars.last().map(|b| b.close) else { return Look::Short };
    if let Rule::Price { up, level } = a.rule {
        let hit = bars.iter().filter(|b| b.ts + base > after).find(|b| {
            // The candle it was set in may have been there before: only its close counts.
            let p = if b.ts < a.since { b.close } else if up { b.high } else { b.low };
            if up { p >= level } else { p <= level }
        });
        return hit.map_or(Look::Quiet, |b| Look::Off(Hit { at: b.ts + base, what: ChartWhat::Price { up, level, price } }));
    }
    let Some(ms) = a.rule.tf().and_then(frame_ms) else { return Look::Short };
    let c = longer(bars, base, ms);
    if c.len() < a.rule.needs() {
        return Look::Short;
    }
    let Some((i, value, level)) = crossing(&a.rule, &c, ms, after, a.repeat) else { return Look::Quiet };
    let (at, price) = (c[i].ts + ms, c[i].close);
    let what = match &a.rule {
        Rule::Rsi { up, tf, .. } => ChartWhat::Rsi { up: *up, level, value, price, tf: tf.clone() },
        Rule::Line { up, line, tf } => ChartWhat::Line { up: *up, line: *line, level, price, tf: tf.clone() },
        Rule::Price { .. } => return Look::Quiet,
    };
    Look::Off(Hit { at, what })
}

/// The closed candles of `ms`, put together from closed ones of `base`. The
/// first is left out unless it is whole.
fn longer(bars: &[Ohlc], base: i64, ms: i64) -> Cow<'_, [Ohlc]> {
    if ms <= base {
        return Cow::Borrowed(bars);
    }
    let mut out: Vec<Ohlc> = Vec::with_capacity(bars.len() / (ms / base) as usize + 1);
    let whole = bars.iter().position(|b| b.ts % ms == 0).unwrap_or(bars.len());
    for b in &bars[whole..] {
        let ts = b.ts - b.ts % ms;
        match out.last_mut() {
            Some(l) if l.ts == ts => {
                l.high = l.high.max(b.high);
                l.low = l.low.min(b.low);
                l.close = b.close;
                l.volume += b.volume;
            }
            _ => out.push(Ohlc { ts, ..*b }),
        }
    }
    // The one that still runs.
    if out.last().zip(bars.last()).is_some_and(|(l, b)| b.ts + base < l.ts + ms) {
        out.pop();
    }
    Cow::Owned(out)
}

/// The first (for a repeating alarm the last) candle that crossed and closed
/// after `after`: its place, the value, and what it crossed.
fn crossing(rule: &Rule, c: &[Ohlc], ms: i64, after: i64, last: bool) -> Option<(usize, f64, f64)> {
    let (up, line, level) = match rule {
        Rule::Rsi { up, level, .. } => (*up, None, *level),
        Rule::Line { up, line, .. } => (*up, Some(*line), f64::NAN),
        Rule::Price { .. } => return None,
    };
    let column = match line {
        None => rsi(c),
        Some(ChartLine::Vwap) => vwap(c),
        Some(ChartLine::Ema9) => ema(c, 9),
        Some(ChartLine::Ema21) => ema(c, 21),
        Some(ChartLine::Sma50) => sma(c, 50),
    };
    let at = |i: usize| if line.is_some() { (c[i].close, column[i]) } else { (column[i], level) };
    let mut found = None;
    for i in 1..c.len() {
        if c[i].ts + ms <= after {
            continue;
        }
        if line == Some(ChartLine::Vwap) {
            let day = c[i].ts.div_euclid(DAY);
            // Each day starts anew, and one whose start is missing has no average.
            if day != c[i - 1].ts.div_euclid(DAY) || c[0].ts > day * DAY {
                continue;
            }
        }
        let ((v0, l0), (v1, l1)) = (at(i - 1), at(i));
        let (a, b) = (v0 - l0, v1 - l1);
        if if up { a <= 0.0 && b > 0.0 } else { a >= 0.0 && b < 0.0 } {
            found = Some((i, v1, l1));
            if !last {
                break;
            }
        }
    }
    found
}

fn sma(c: &[Ohlc], len: usize) -> Vec<f64> {
    let mut sum = 0.0;
    (0..c.len())
        .map(|i| {
            sum += c[i].close;
            if i >= len {
                sum -= c[i - len].close;
            }
            if i + 1 >= len { sum / len as f64 } else { f64::NAN }
        })
        .collect()
}

/// Started from the simple average of the first `len` closes.
fn ema(c: &[Ohlc], len: usize) -> Vec<f64> {
    let k = 2.0 / (len as f64 + 1.0);
    let (mut sum, mut e) = (0.0, f64::NAN);
    (0..c.len())
        .map(|i| {
            if i < len {
                sum += c[i].close;
                if i + 1 == len {
                    e = sum / len as f64;
                }
            } else {
                e = c[i].close * k + e * (1.0 - k);
            }
            e
        })
        .collect()
}

/// Wilder's smoothing, as the chart draws it (the rules' `indicators::rsi` is
/// the simple one).
fn rsi(c: &[Ohlc]) -> Vec<f64> {
    let n = RSI_LEN as f64;
    let (mut gain, mut loss) = (0.0, 0.0);
    (0..c.len())
        .map(|i| {
            if i == 0 {
                return f64::NAN;
            }
            let d = c[i].close - c[i - 1].close;
            let (g, l) = (d.max(0.0), (-d).max(0.0));
            if i <= RSI_LEN {
                gain += g / n;
                loss += l / n;
                if i < RSI_LEN {
                    return f64::NAN;
                }
            } else {
                gain = (gain * (n - 1.0) + g) / n;
                loss = (loss * (n - 1.0) + l) / n;
            }
            if gain + loss == 0.0 { 50.0 } else { 100.0 * gain / (gain + loss) }
        })
        .collect()
}

/// The day's average price by volume, from 00:00 UTC.
fn vwap(c: &[Ohlc]) -> Vec<f64> {
    let (mut day, mut pv, mut v) = (i64::MIN, 0.0, 0.0);
    c.iter()
        .map(|b| {
            let d = b.ts.div_euclid(DAY);
            if d != day {
                (day, pv, v) = (d, 0.0, 0.0);
            }
            let typical = (b.high + b.low + b.close) / 3.0;
            pv += typical * b.volume;
            v += b.volume;
            if v > 0.0 { pv / v } else { typical }
        })
        .collect()
}

impl Engine {
    /// The closed candles of a market, oldest first; `None` before the first
    /// real ones came.
    pub fn closed_candles(&self, market_id: &str) -> Option<&[Ohlc]> {
        self.ohlc.get(market_id).map(Vec::as_slice).filter(|b| !b.is_empty())
    }

    /// The length of its candles, in ms.
    pub fn candle_ms(&self) -> i64 {
        self.feeds.candle_interval_ms()
    }

    /// The markets an alarm can be set on, as the window names them.
    pub fn alarm_markets(&self) -> Vec<String> {
        self.feed_markets()
            .into_iter()
            .filter(|id| self.closed_candles(id).is_some())
            .filter_map(|id| Some(format!("binance:{}USDT", id.strip_prefix("crypto:")?.strip_suffix("/USD")?)))
            .filter(|key| market_id(key).is_some())
            .collect()
    }
}

#[cfg(test)]
#[path = "alarms_tests.rs"]
mod tests;
