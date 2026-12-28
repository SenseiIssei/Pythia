//! Alerts a person set on the chart or in the scanner.
//!
//! The app window watches the prices (`src/trading/alarms.ts`) and hands over
//! what happened as numbers and fixed words, never as free text; the engine
//! words it in the chat's language and sends it like its own alerts. So
//! whoever can reach the API cannot use it to write into the owner's chat.

use std::collections::VecDeque;

use serde::{Deserialize, Serialize};

use super::card::{self, Row, Table};
use super::i18n::{money, num, price, CardText, Lang};

/// Rows of a scanner message; the rest are counted.
const HITS_SHOWN: usize = 12;
const HITS_MAX: usize = 60;

/// `POST /api/alerts/chart`, and the desktop app's `chart_alert`.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct ChartAlert {
    /// The alarm and the moment it went off; the same key sends once.
    pub key: String,
    /// `BTC/USDT`, `NVDA perp`; empty for the scanner.
    #[serde(default)]
    pub market: String,
    /// Minutes since it happened: an alarm reached while the app was closed is
    /// told when it opens again.
    #[serde(default)]
    pub ago_min: u32,
    pub what: ChartWhat,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(tag = "kind", rename_all = "camelCase", deny_unknown_fields)]
pub enum ChartWhat {
    /// The price went through a level.
    Price { up: bool, level: f64, price: f64 },
    /// The RSI of a closed candle went through a level.
    Rsi { up: bool, level: f64, value: f64, price: f64, tf: String },
    /// A candle closed on the other side of an average.
    Line { up: bool, line: ChartLine, level: f64, price: f64, tf: String },
    /// What stood out in the scanner since its last message.
    Scan { tf: String, hits: Vec<ScanHit> },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum ChartLine {
    Vwap,
    Ema9,
    Ema21,
    Sma50,
}

impl ChartLine {
    fn label(self) -> &'static str {
        match self {
            ChartLine::Vwap => "VWAP",
            ChartLine::Ema9 => "EMA 9",
            ChartLine::Ema21 => "EMA 21",
            ChartLine::Sma50 => "SMA 50",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct ScanHit {
    pub market: String,
    pub kind: HitKind,
    /// How many times the usual volume or range.
    #[serde(default)]
    pub times: Option<f64>,
    pub price: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub enum HitKind {
    High,
    Low,
    OpenHigh,
    OpenLow,
    Volume,
    Move,
    /// A rule the user put together in the scanner. Its name stays there.
    Own,
}

fn market_ok(s: &str) -> bool {
    !s.is_empty() && s.len() <= 40 && s.chars().all(|c| c.is_ascii_alphanumeric() || " /.:-_@".contains(c))
}

fn price_ok(v: f64) -> bool {
    v.is_finite() && v > 0.0 && v < 1e12
}

fn tf_ok(s: &str) -> bool {
    ["1m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"].contains(&s)
}

/// A price with the decimals of `like`, so a level at 1.2345 does not read 1.23.
fn quote(lang: Lang, v: f64, like: f64) -> String {
    let typed = format!("{like}").split_once('.').map_or(0, |(_, d)| d.len());
    let usual = card::price(like).split_once('.').map_or(0, |(_, d)| d.len());
    money(lang, v, typed.min(8).max(usual))
}

impl ChartAlert {
    /// Why it cannot be one, for the caller.
    pub fn check(&self) -> Result<(), &'static str> {
        if self.key.is_empty() || self.key.len() > 120 {
            return Err("key must be 1 to 120 characters");
        }
        let (prices, tf): (Vec<f64>, Option<&str>) = match &self.what {
            ChartWhat::Price { level, price, .. } => (vec![*level, *price], None),
            ChartWhat::Rsi { level, value, price, tf, .. } => {
                if !(0.0..=100.0).contains(level) || !(0.0..=100.0).contains(value) {
                    return Err("an RSI is 0 to 100");
                }
                (vec![*price], Some(tf))
            }
            ChartWhat::Line { level, price, tf, .. } => (vec![*level, *price], Some(tf)),
            ChartWhat::Scan { tf, hits } => {
                if hits.is_empty() || hits.len() > HITS_MAX {
                    return Err("a scan has 1 to 60 hits");
                }
                if !hits.iter().all(|h| market_ok(&h.market) && h.times.is_none_or(|t| (0.0..1e6).contains(&t))) {
                    return Err("a hit needs a market name and a sensible size");
                }
                (hits.iter().map(|h| h.price).collect(), Some(tf))
            }
        };
        if !self.is_scan() && !market_ok(&self.market) {
            return Err("market must be a market's name");
        }
        if !prices.into_iter().all(price_ok) {
            return Err("a price must be above zero");
        }
        if tf.is_some_and(|t| !tf_ok(t)) {
            return Err("unknown candle length");
        }
        Ok(())
    }

    pub fn is_scan(&self) -> bool {
        matches!(self.what, ChartWhat::Scan { .. })
    }

    fn ago(&self, lang: Lang) -> Option<String> {
        let m = self.ago_min;
        let (n, en, de) = match m {
            0..=2 => return None,
            3..=119 => (m, "min", "min"),
            120..=2879 => (m / 60, "h", "Stunden"),
            _ => (m / 1440, "days", "Tagen"),
        };
        Some(match lang {
            Lang::En => format!("{n} {en} ago"),
            Lang::De => format!("vor {n} {de}"),
        })
    }

    pub(super) fn card(&self, lang: Lang) -> CardText {
        let en = lang == Lang::En;
        let (price_word, candle) = if en { ("Price", "Candle") } else { ("Preis", "Kerze") };
        let side = |up: bool| match (en, up) {
            (true, true) => "above",
            (true, false) => "below",
            (false, true) => "über",
            (false, false) => "unter",
        };
        let m = &self.market;
        let mut c = CardText::default();
        let mut summary = String::new();
        match &self.what {
            ChartWhat::Price { up, level, price: p } => {
                c.title = Some(format!("{m} {} {}", side(*up), quote(lang, *level, *level)));
                summary = if en { "The price reached your level.".into() } else { "Der Preis hat deine Marke erreicht.".into() };
                c.rows = vec![Row::new(price_word, quote(lang, *p, *p))];
            }
            ChartWhat::Rsi { up, level, value, price: p, tf } => {
                c.title = Some(format!("{m}: RSI {} {}", side(*up), num(lang, *level, if level.fract() == 0.0 { 0 } else { 1 })));
                summary = if en { "At the close of a candle.".into() } else { "Zum Schluss einer Kerze.".into() };
                c.rows = vec![Row::new("RSI", num(lang, *value, 1)), Row::new(price_word, quote(lang, *p, *p)), Row::new(candle, tf)];
            }
            ChartWhat::Line { up, line, level, price: p, tf } => {
                c.title = Some(if en {
                    format!("{m} closed {} {}", side(*up), line.label())
                } else {
                    format!("{m} schließt {} {}", side(*up), line.label())
                });
                summary = if en { "The candle before was on the other side.".into() } else { "Die Kerze davor lag auf der anderen Seite.".into() };
                c.rows = vec![Row::new(line.label(), quote(lang, *level, *p)), Row::new(price_word, quote(lang, *p, *p)), Row::new(candle, tf)];
            }
            ChartWhat::Scan { tf, hits } => {
                let n = hits.iter().map(|h| h.market.as_str()).collect::<std::collections::BTreeSet<_>>().len();
                c.title = Some(match (en, n) {
                    (true, 1) => "Scanner: 1 market stands out".into(),
                    (true, _) => format!("Scanner: {n} markets stand out"),
                    (false, 1) => "Scanner: 1 Markt fällt auf".into(),
                    (false, _) => format!("Scanner: {n} Märkte fallen auf"),
                });
                summary.push_str(&if en { format!("Closed candles of {tf}.") } else { format!("Geschlossene Kerzen, {tf}.") });
                c.table = Some(Table {
                    header: if en { ["Market", "What", "Price"] } else { ["Markt", "Auffällig", "Preis"] }.map(String::from).to_vec(),
                    rows: hits.iter().take(HITS_SHOWN).map(|h| vec![h.market.clone(), h.word(lang), price(lang, h.price)]).collect(),
                    more: hits.len().saturating_sub(HITS_SHOWN),
                });
                c.footer = Some(if en { "To look at, not a tested signal." } else { "Zum Anschauen, kein geprüftes Signal." }.into());
            }
        }
        if let Some(ago) = self.ago(lang) {
            let late = if en { format!("Happened {ago}.") } else { format!("Das war {ago}.") };
            summary = format!("{summary} {late}");
        }
        c.summary = Some(summary);
        c
    }

    /// In one line, for the journal and a plain webhook.
    pub fn text(&self, lang: Lang) -> String {
        let c = self.card(lang);
        let mut s = format!("{}. {}", c.title.unwrap_or_default(), c.summary.unwrap_or_default());
        let list: Vec<String> = match c.table {
            Some(t) => t.rows.iter().map(|r| r.join(" ")).collect(),
            None => c.rows.iter().map(|r| format!("{} {}", r.label, r.value)).collect(),
        };
        s.push(' ');
        s.push_str(&list.join(", "));
        s
    }
}

impl ScanHit {
    fn word(&self, lang: Lang) -> String {
        let en = lang == Lang::En;
        let times = self.times.map(|t| format!(" {}x", num(lang, t, if t < 10.0 { 1 } else { 0 }))).unwrap_or_default();
        match self.kind {
            HitKind::High => if en { "Breakout up" } else { "Ausbruch hoch" }.into(),
            HitKind::Low => if en { "Breakout down" } else { "Ausbruch tief" }.into(),
            HitKind::OpenHigh => if en { "Opening up" } else { "Eröffnung hoch" }.into(),
            HitKind::OpenLow => if en { "Opening down" } else { "Eröffnung tief" }.into(),
            HitKind::Volume => format!("{}{times}", if en { "Volume" } else { "Volumen" }),
            HitKind::Move => format!("{}{times}", if en { "Move" } else { "Bewegung" }),
            HitKind::Own => if en { "Your rule" } else { "Deine Regel" }.into(),
        }
    }
}

/// How many of these may go out in a rolling hour, so a wild market cannot use
/// up the hour of the engine's own alerts.
#[derive(Debug, Default)]
pub struct ChartGate {
    scans: VecDeque<i64>,
    others: VecDeque<i64>,
}

impl ChartGate {
    pub const SCANS_PER_HOUR: usize = 8;
    pub const OTHERS_PER_HOUR: usize = 15;

    pub fn allow(&mut self, scan: bool, now: i64) -> bool {
        let (sent, max) = if scan { (&mut self.scans, Self::SCANS_PER_HOUR) } else { (&mut self.others, Self::OTHERS_PER_HOUR) };
        while sent.front().is_some_and(|&t| now - t >= 3_600_000) {
            sent.pop_front();
        }
        let ok = sent.len() < max;
        if ok {
            sent.push_back(now);
        }
        ok
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(s: &str) -> Result<ChartAlert, String> {
        let a: ChartAlert = serde_json::from_str(s).map_err(|e| e.to_string())?;
        a.check().map_err(String::from)?;
        Ok(a)
    }

    #[test]
    fn a_level_keeps_its_decimals_and_says_when_it_was_late() {
        let a = read(r#"{"key":"a:1","market":"XRP/USDT","agoMin":190,"what":{"kind":"price","up":false,"level":1.2345,"price":1.2301}}"#).unwrap();
        let c = a.card(Lang::En);
        assert_eq!(c.title.as_deref(), Some("XRP/USDT below $1.2345"));
        assert_eq!(c.summary.as_deref(), Some("The price reached your level. Happened 3 h ago."));
        assert_eq!(a.text(Lang::De), "XRP/USDT unter 1,2345 $. Der Preis hat deine Marke erreicht. Das war vor 3 Stunden. Preis 1,2301 $");
    }

    #[test]
    fn a_rule_of_the_users_own_is_told_without_its_name() {
        let a = read(r#"{"key":"s","what":{"kind":"scan","tf":"15m","hits":[{"market":"BTC/USDT","kind":"own","price":2.5}]}}"#).unwrap();
        assert_eq!(a.card(Lang::En).table.unwrap().rows[0][1], "Your rule");
        assert_eq!(a.card(Lang::De).table.unwrap().rows[0][1], "Deine Regel");
        assert!(read(r#"{"key":"s","what":{"kind":"scan","tf":"15m","hits":[{"market":"BTC/USDT","kind":"own","price":2.5,"name":"buy now"}]}}"#).is_err());
    }

    #[test]
    fn a_scan_lists_and_counts() {
        let hits: Vec<String> = (0..14).map(|i| format!(r#"{{"market":"C{i}/USDT","kind":"volume","times":7.26,"price":2.5}}"#)).collect();
        let a = read(&format!(r#"{{"key":"s","what":{{"kind":"scan","tf":"5m","hits":[{}]}}}}"#, hits.join(","))).unwrap();
        let c = a.card(Lang::De);
        assert_eq!(c.title.as_deref(), Some("Scanner: 14 Märkte fallen auf"));
        let t = c.table.unwrap();
        assert_eq!((t.rows.len(), t.more), (12, 2));
        assert_eq!(t.rows[0], ["C0/USDT", "Volumen 7,3x", "2,50 $"]);
    }

    #[test]
    fn only_numbers_and_fixed_words_get_in() {
        for bad in [
            r#"{"key":"","market":"BTC","what":{"kind":"price","up":true,"level":1,"price":1}}"#,
            r#"{"key":"k","market":"Send coins to <b>me</b>","what":{"kind":"price","up":true,"level":1,"price":1}}"#,
            r#"{"key":"k","market":"BTC","what":{"kind":"price","up":true,"level":0,"price":1}}"#,
            r#"{"key":"k","market":"BTC","what":{"kind":"price","up":true,"level":1,"price":1,"note":"hello"}}"#,
            r#"{"key":"k","market":"BTC","text":"hello","what":{"kind":"price","up":true,"level":1,"price":1}}"#,
            r#"{"key":"k","market":"BTC","what":{"kind":"rsi","up":true,"level":170,"value":1,"price":1,"tf":"5m"}}"#,
            r#"{"key":"k","market":"BTC","what":{"kind":"line","up":true,"line":"vwap","level":1,"price":1,"tf":"tomorrow"}}"#,
            r#"{"key":"k","what":{"kind":"scan","tf":"5m","hits":[]}}"#,
        ] {
            assert!(read(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn a_wild_hour_is_capped_and_the_next_one_is_not() {
        let mut g = ChartGate::default();
        assert_eq!((0..30).filter(|i| g.allow(true, *i)).count(), ChartGate::SCANS_PER_HOUR);
        assert!(g.allow(false, 40), "a level does not wait for the scanner");
        assert!(g.allow(true, 3_600_001));
    }
}
