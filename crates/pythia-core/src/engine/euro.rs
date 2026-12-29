//! Orders by hand paid in euros.
//!
//! The engine counts in dollars: its markets, its books, the limits, the
//! P&L. An order in euros goes to the exchange's own euro pair (`BTC/EUR`),
//! so everything the user types and the exchange sees is in euros: the
//! amount, the limit, the stop, the target. Only when a fill is booked, or a
//! rule needs dollars, is it converted, with Kraken's public EUR/USD price.
//!
//! What was bought in euros has books of its own. A coin bought with dollars
//! and the same coin bought with euros are two positions with two stops, and
//! each is sold for the money it was bought with.
//!
//! Stored in euros: limits and stops of orders ([`super::ticket::HandOrder`]),
//! the levels of a position, waiting orders, the average price paid. Stored in
//! dollars: everything else, `PositionInternal::stop` included, which is why
//! the levels are put on again whenever the rate changes.

use super::ticket::{book_route, is_euro_book, TicketRoute};
use super::*;

/// A buy in euros needs a rate that is no older.
pub(super) const RATE_MS: i64 = 10 * 60_000;
/// How often the rate is read while something in euros is open.
const RATE_EVERY_MS: i64 = 60_000;
/// The rate is asked for again no sooner than this after a try that failed.
pub(super) const RATE_RETRY_MS: i64 = 30_000;
/// The price of the euro pair a check may use.
pub(super) const QUOTE_MS: i64 = 60_000;
/// The price of the euro pair Chartaurus watches a stop or a target by.
const WATCH_MS: i64 = 20_000;
/// How often it is read, near a level and far away from all of them.
const NEAR_MS: i64 = 5_000;
const FAR_MS: i64 = 60_000;
const NEAR: f64 = 0.03;
/// How far the euro pair may be from the dollar price before a buy is refused.
pub(super) const MAX_APART: f64 = 0.02;
/// Chartaurus only steps in for a stop in euros that rests at the exchange when
/// the pair's own price is through by more than this. Exchanges go by the last
/// trade, Chartaurus by bid and ask.
pub(super) const STOP_SLACK: f64 = 0.003;

/// The money an order is paid in.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Currency {
    #[default]
    Usd,
    Eur,
}

impl Currency {
    pub fn is_usd(&self) -> bool {
        *self == Currency::Usd
    }

    pub fn sign(self) -> &'static str {
        match self {
            Currency::Usd => "$",
            Currency::Eur => "€",
        }
    }

    /// A price in words, with the decimals the pages give it (`price` in
    /// `src/design/format.ts`): `$48,447.50`, `€0.1234`.
    pub fn price(self, x: f64) -> String {
        let dp = if x.abs() >= 1.0 { 2 } else if x.abs() >= 0.01 { 4 } else { 6 };
        format!("{}{}", self.sign(), crate::alerts::card::thousands(x, dp))
    }
}

/// Free money in an account: dollars with dollar coins, and euros.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct HandCash {
    pub usd: f64,
    pub eur: f64,
}

/// Best bid and ask of a pair.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PairQuote {
    pub bid: f64,
    pub ask: f64,
}

/// The saved part.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct EuroSaved {
    /// Dollars per euro, and when it was read.
    rate: f64,
    at: i64,
    /// Average price paid per position, in euros.
    paid: HashMap<String, f64>,
}

impl EuroSaved {
    pub(super) fn rate(&self) -> f64 {
        self.rate
    }
}

#[derive(Debug, Default)]
pub(super) struct EuroState {
    /// Per demo flag and market: the euro pair's price, `None` when the
    /// exchange has no such pair, and when it was read.
    quotes: HashMap<(bool, String), (Option<PairQuote>, i64)>,
    /// When a pair and EUR/USD were last asked for, answered or not.
    tried: HashMap<(bool, String), i64>,
    rate_tried: i64,
    /// The rate of the order whose fill is being booked.
    filling: Option<f64>,
}

/// What is held in euros, as the UI sees it.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct EuroStatus {
    /// Dollars per euro; 0 before the first reading.
    pub rate: f64,
    pub at_ms: i64,
    /// Average price paid per position key, in euros.
    pub paid: HashMap<String, f64>,
}

/// A currency with its rate, for turning dollars into what the user reads.
#[derive(Debug, Clone, Copy)]
pub(super) struct Money {
    pub currency: Currency,
    /// Dollars per unit.
    pub rate: f64,
}

impl Money {
    /// A price in dollars, in this currency. A converted one is cut to seven
    /// digits, so a message does not end in a tail of decimals.
    pub fn price(&self, usd: f64) -> f64 {
        if self.currency.is_usd() {
            usd
        } else {
            digits(usd / self.rate)
        }
    }

    /// An amount in dollars, in words: `$12.34` or `€12.34`.
    pub fn text(&self, usd: f64) -> String {
        format!("{}{:.2}", self.currency.sign(), usd / self.rate)
    }
}

fn digits(x: f64) -> f64 {
    format!("{x:.6e}").parse().unwrap_or(x)
}

/// `BTC/USD` as its euro pair.
pub(super) fn euro_pair(symbol: &str) -> String {
    format!("{}/EUR", symbol.split('/').next().unwrap_or(symbol))
}

impl Engine {
    /// Dollars for one unit of this currency; 0 while no rate is known.
    pub(super) fn hand_rate(&self, c: Currency) -> f64 {
        match c {
            Currency::Usd => 1.0,
            Currency::Eur => self.hand.saved.euro.rate,
        }
    }

    pub(super) fn book_currency(book: &str) -> Currency {
        if is_euro_book(book) {
            Currency::Eur
        } else {
            Currency::Usd
        }
    }

    pub(super) fn book_rate(&self, book: &str) -> f64 {
        self.hand_rate(Self::book_currency(book))
    }

    /// The price of a market in the money this book pays with; 0 when unknown.
    ///
    /// For euros at an exchange that is the converted dollar price, moved into
    /// the bid and ask of the euro pair when they were just read. So a rate
    /// that is off, or a pair with a price of its own, does not set off a stop
    /// or a target, and neither does a thin book with a wide gap in it.
    pub(super) fn hand_price(&self, book: &str, market: &str) -> f64 {
        let price = self.price_of(market);
        if !is_euro_book(book) {
            return price;
        }
        let rate = self.book_rate(book);
        let price = if rate > 0.0 { price / rate } else { 0.0 };
        match self.pair_quote(book, market) {
            Some(q) if price > 0.0 => price.clamp(q.bid, q.ask),
            _ => price,
        }
    }

    /// The euro pair's price at the exchange of this book, read a moment ago.
    pub(super) fn pair_quote(&self, book: &str, market: &str) -> Option<PairQuote> {
        let demo = match book_route(book)? {
            TicketRoute::Paper => return None,
            r => r == TicketRoute::Demo,
        };
        self.hand_quote(demo, market).filter(|(_, age)| *age <= WATCH_MS)?.0
    }

    /// Euro pairs to read now, because something is held or waits there: every
    /// few seconds near a stop, a target or the price of a waiting order, once
    /// a minute otherwise. Counts as asked.
    pub fn euro_watch_due(&mut self) -> Vec<(bool, String)> {
        let now = self.now();
        let mut levels: HashMap<(bool, String), Vec<f64>> = HashMap::new();
        for (key, p) in self.positions.iter().filter(|(_, p)| is_euro_book(&p.book) && (p.live || p.demo)) {
            let (stop, target) = self.hand.saved.levels.get(key).copied().unwrap_or_default();
            let part = self.hand.saved.parts.get(key).and_then(|x| x.list.first()).map(|t| t.price);
            levels.entry((p.demo, p.market.clone())).or_default().extend([stop, part.unwrap_or(target)]);
        }
        for r in self.hand.saved.held.iter().map(|t| &t.request) {
            if r.currency == Currency::Eur && r.route != TicketRoute::Paper {
                levels.entry((r.route == TicketRoute::Demo, r.market_id.clone())).or_default().extend(r.price);
            }
        }
        let rate = self.hand.saved.euro.rate;
        let due: Vec<(bool, String)> = levels
            .into_iter()
            .filter(|((demo, market), at)| {
                let quote = self.hand.euro.quotes.get(&(*demo, market.clone())).and_then(|q| q.0);
                let seen = [if rate > 0.0 { self.price_of(market) / rate } else { 0.0 }, quote.map_or(0.0, |q| q.bid)];
                let near = at.iter().any(|l| *l > 0.0 && seen.iter().any(|p| *p > 0.0 && (p / l - 1.0).abs() < NEAR));
                let tried = self.hand.euro.tried.get(&(*demo, market.clone())).copied().unwrap_or(0);
                now - tried >= if near { NEAR_MS } else { FAR_MS }
            })
            .map(|(k, _)| k)
            .collect();
        self.hand.euro.tried.retain(|_, at| now - *at < FAR_MS);
        self.hand.euro.tried.extend(due.iter().map(|k| (k.clone(), now)));
        due
    }

    /// The market as this book trades it: the euro pair with its price in
    /// euros, or the market itself.
    pub(super) fn market_in(&self, m: &Market, c: Currency) -> Market {
        let mut m = m.clone();
        if c == Currency::Eur {
            m.symbol = euro_pair(&m.symbol);
            let r = self.hand_rate(c);
            m.price = if r > 0.0 { m.price / r } else { 0.0 };
        }
        m
    }

    /// Where the euro pair of a market trades, and its name.
    pub fn euro_pair_of(&self, market: &str) -> Option<(Venue, String)> {
        let m = self.markets.iter().find(|m| m.id == market && m.venue == Venue::Crypto)?;
        Some((m.venue, euro_pair(&m.symbol)))
    }

    /// The exchange a coin is traded at by hand and what its pair is called
    /// there. For the price beside the chart, so nothing here is private.
    pub fn pair_at_venue(&self, market: &str, demo: bool, c: Currency) -> Option<(CostVenue, String)> {
        let m = self.markets.iter().find(|m| m.id == market && m.venue == Venue::Crypto)?;
        let pair = if c.is_usd() { m.symbol.clone() } else { euro_pair(&m.symbol) };
        Some((self.hand_account(m, demo), pair))
    }

    fn euro_open(&self) -> bool {
        self.positions.values().any(|p| is_euro_book(&p.book))
            || self.inflight.values().any(|f| f.euro.is_some())
            || self.hand.saved.held.iter().any(|t| t.request.currency == Currency::Eur)
    }

    /// The host should read EUR/USD: something in euros is open and the rate
    /// is a minute old. Nothing is read while there are no euros anywhere.
    /// Counts as asked, so a source that is down is not asked in every round.
    pub fn euro_due(&mut self) -> bool {
        let now = self.now();
        let due = now - self.hand.saved.euro.at >= RATE_EVERY_MS && now - self.hand.euro.rate_tried >= RATE_RETRY_MS && self.euro_open();
        if due {
            self.hand.euro.rate_tried = now;
        }
        due
    }

    /// Dollars for one euro, just read.
    pub fn note_euro_rate(&mut self, rate: f64) {
        if !(rate.is_finite() && (0.5..=2.0).contains(&rate)) {
            return;
        }
        let now = self.now();
        let e = &mut self.hand.saved.euro;
        // The euro does not jump. A reading that does is the odd one out,
        // until it has been the only one for a while.
        if e.rate > 0.0 && now - e.at < RATE_MS && (rate / e.rate - 1.0).abs() > 0.03 {
            return;
        }
        (e.rate, e.at) = (rate, now);
        let keys: Vec<String> = self.positions.iter().filter(|(_, p)| is_euro_book(&p.book)).map(|(k, _)| k.clone()).collect();
        for key in keys {
            self.hand_apply_levels(&key);
        }
    }

    pub(super) fn euro_rate_fresh(&self) -> bool {
        let e = &self.hand.saved.euro;
        e.rate > 0.0 && self.now() - e.at <= RATE_MS
    }

    /// The price of a market's euro pair at the exchange, just read. `None`:
    /// the exchange has no such pair.
    pub fn note_hand_quote(&mut self, demo: bool, market: &str, quote: Option<PairQuote>) {
        if quote.is_some_and(|q| !(q.bid > 0.0 && q.ask >= q.bid && q.ask.is_finite())) {
            return;
        }
        let now = self.now();
        let quotes = &mut self.hand.euro.quotes;
        quotes.retain(|_, q| now - q.1 <= 2 * QUOTE_MS);
        quotes.insert((demo, market.to_string()), (quote, now));
    }

    /// The highest price a stop may be below: the exchange compares it with
    /// its own pair, not with the converted price.
    pub(super) fn hand_price_for_stop(&self, book: &str, market: &str) -> f64 {
        let demo = book_route(book) == Some(TicketRoute::Demo);
        let bid = self.hand_quote(demo, market).filter(|_| is_euro_book(book)).and_then(|(q, _)| q).map_or(f64::INFINITY, |q| q.bid);
        self.hand_price(book, market).min(bid)
    }

    /// The last reading of the euro pair and its age.
    pub(super) fn hand_quote(&self, demo: bool, market: &str) -> Option<(Option<PairQuote>, i64)> {
        self.hand.euro.quotes.get(&(demo, market.to_string())).map(|&(q, at)| (q, self.now() - at))
    }

    pub(super) fn forget_quotes(&mut self) {
        self.hand.euro.quotes.clear();
    }

    /// An exchange's report about a euro order, turned into dollars, which
    /// is what the books are in. One order keeps one rate from its first
    /// fill on: its reports count up, and a second rate would book the
    /// difference as a fee.
    pub(super) fn euro_update(&mut self, order_id: &str, update: &mut LiveUpdate) {
        let now_rate = self.hand.saved.euro.rate;
        let Some(f) = self.inflight.get_mut(order_id) else { return };
        let Some(rate) = f.euro.as_mut() else { return };
        if f.booked_qty <= 0.0 && now_rate > 0.0 {
            *rate = now_rate;
        }
        update.avg_price = update.avg_price.map(|p| p * *rate);
        update.fee *= *rate;
        self.hand.euro.filling = Some(*rate);
    }

    pub(super) fn euro_update_done(&mut self) {
        self.hand.euro.filling = None;
    }

    /// Keep the average price paid in euros next to the book's dollars.
    pub(super) fn euro_note_fill(&mut self, key: &str, was_qty: f64, side: Side, qty: f64, usd: f64) {
        if !is_euro_book(split_key(key).0) || side != Side::Buy || qty <= 0.0 {
            return;
        }
        let rate = self.hand.euro.filling.unwrap_or(self.hand.saved.euro.rate);
        if rate <= 0.0 {
            return;
        }
        let was = was_qty.max(0.0);
        let paid = self.hand.saved.euro.paid.entry(key.to_string()).or_insert(0.0);
        let before = if *paid > 0.0 { *paid } else { usd / rate };
        *paid = (before * was + usd / rate * qty) / (was + qty);
    }

    /// Forget what was paid for positions that are closed.
    pub(super) fn euro_tidy(&mut self) {
        let positions = &self.positions;
        self.hand.saved.euro.paid.retain(|k, _| positions.contains_key(k));
    }

    pub(super) fn euro_status(&self) -> Option<EuroStatus> {
        let e = &self.hand.saved.euro;
        (e.rate > 0.0 || self.euro_open()).then(|| EuroStatus { rate: e.rate, at_ms: e.at, paid: e.paid.clone() })
    }

    /// Why this market cannot be traded in euros on this route, or `None`.
    pub(super) fn euro_blocked(&self, m: &Market, route: TicketRoute, buy: bool) -> Option<String> {
        if m.venue != Venue::Crypto {
            return Some("only coins can be traded in euros here. Shares at Alpaca are paid in dollars".into());
        }
        if route != TicketRoute::Paper && self.hand_account(m, route == TicketRoute::Demo) == CostVenue::Alpaca {
            return Some("Alpaca only trades in dollars".into());
        }
        if self.hand.saved.euro.rate <= 0.0 || buy && !self.euro_rate_fresh() {
            return Some("the euro price in dollars could not be read just now. Try again in a moment".into());
        }
        None
    }
}
