//! The order ticket: orders a person places by hand, in two steps.
//!
//! [`Engine::ticket_preview`] checks an order and says what it would cost;
//! [`Engine::ticket_confirm`] sends exactly that order, once, within
//! [`TOKEN_MS`]. Nothing else in the engine places a hand order. Every buy
//! passes `risk::evaluate` like any other order, and everything that goes to
//! a venue takes `route_fill_in`, the path the strategies use. The rules on
//! top of that for real money only add to the arm (SAFETY.md, section 3h).
//!
//! Hand orders have three books of their own, one per route, so practice,
//! demo and real money never meet in one position, and three more for what is
//! paid in euros ([`super::euro`]). Spot only: a sell closes what the same
//! book holds and is never blocked by a cap or the kill switch.
//!
//! What rests where: a limit order on the demo and live route rests at the
//! venue, and so does the highest stop below a position ([`super::stops`]). A
//! stop buy, a target, a second stop and every practice order is watched
//! here, so it only works while Chartaurus runs.

use super::euro::{euro_pair, Currency, HandCash, Money, PairQuote, MAX_APART, QUOTE_MS};
use super::parts::{self, AtTarget, Parts, TargetPart};
use super::*;
use crate::connectors::cex::{fees as cex_fees, Exchange};
use crate::connectors::{FeeRates, KeyRights, SizeRules};

/// How long a preview can be confirmed.
pub const TOKEN_MS: i64 = 30_000;
/// The free cash and price a real order is checked against may be this old.
pub const CASH_MS: i64 = 60_000;
/// What a key may do is read again after this long.
const RIGHTS_MS: i64 = 10 * 60_000;
/// The account's own fee tier is read once a day, and so is the smallest
/// order of a market.
const FEES_MS: i64 = 24 * 3_600_000;
/// How far the price may move between preview and confirmation.
const MAX_MOVE: f64 = 0.005;
/// A limit this far through the market is a typing error, not a price.
const MAX_THROUGH: f64 = 0.05;
/// How long a limit order rests at the venue before Chartaurus cancels it.
pub const LIMIT_GOOD_MS: i64 = 24 * 3_600_000;
/// Typed by the user, per venue, on top of the arm.
pub const HAND_PHRASE: &str = "TRADE BY HAND";

const MAX_QUOTED: usize = 8;
const MAX_HELD: usize = 20;
const MAX_UNCLEAR: usize = 100;

const BOOK_LIVE: &str = "hand";
const BOOK_DEMO: &str = "hand-demo";
const BOOK_PAPER: &str = "hand-paper";
const BOOK_LIVE_EUR: &str = "hand-eur";
const BOOK_DEMO_EUR: &str = "hand-demo-eur";
const BOOK_PAPER_EUR: &str = "hand-paper-eur";

/// The route a hand book belongs to; `None` for every other book.
pub(crate) fn book_route(book: &str) -> Option<TicketRoute> {
    match book {
        BOOK_LIVE | BOOK_LIVE_EUR => Some(TicketRoute::Live),
        BOOK_DEMO | BOOK_DEMO_EUR => Some(TicketRoute::Demo),
        BOOK_PAPER | BOOK_PAPER_EUR => Some(TicketRoute::Paper),
        _ => None,
    }
}

pub(crate) fn is_hand_book(book: &str) -> bool {
    book_route(book).is_some()
}

/// The risk manager counts what was bought by hand on one route together,
/// whatever it was paid in.
pub(crate) fn risk_book(book: &str) -> &str {
    book_route(book).map_or(book, |r| r.book_in(Currency::Usd))
}

/// What this book holds was paid in euros.
pub(crate) fn is_euro_book(book: &str) -> bool {
    matches!(book, BOOK_LIVE_EUR | BOOK_DEMO_EUR | BOOK_PAPER_EUR)
}

/// A hand book in words, for the journal and the positions list.
pub(crate) fn hand_book_name(book: &str) -> Option<&'static str> {
    match book {
        BOOK_LIVE => Some("By hand"),
        BOOK_DEMO => Some("By hand (demo)"),
        BOOK_PAPER => Some("By hand (practice)"),
        BOOK_LIVE_EUR => Some("By hand in euros"),
        BOOK_DEMO_EUR => Some("By hand in euros (demo)"),
        BOOK_PAPER_EUR => Some("By hand in euros (practice)"),
        _ => None,
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum TicketRoute {
    /// Simulated here.
    Paper,
    /// The venue's demo account.
    Demo,
    /// Real money.
    Live,
}

impl TicketRoute {
    pub(super) fn book_in(self, c: Currency) -> &'static str {
        match (self, c) {
            (TicketRoute::Paper, Currency::Usd) => BOOK_PAPER,
            (TicketRoute::Demo, Currency::Usd) => BOOK_DEMO,
            (TicketRoute::Live, Currency::Usd) => BOOK_LIVE,
            (TicketRoute::Paper, Currency::Eur) => BOOK_PAPER_EUR,
            (TicketRoute::Demo, Currency::Eur) => BOOK_DEMO_EUR,
            (TicketRoute::Live, Currency::Eur) => BOOK_LIVE_EUR,
        }
    }

    pub(super) fn intent(self, side: Side) -> RouteIntent {
        match (self, side) {
            (TicketRoute::Paper, _) => RouteIntent::Paper,
            (TicketRoute::Demo, _) => RouteIntent::Demo,
            (TicketRoute::Live, Side::Buy) => RouteIntent::Live,
            (TicketRoute::Live, Side::Sell) => RouteIntent::LiveExit,
        }
    }

    fn word(self) -> &'static str {
        match self {
            TicketRoute::Paper => "practice",
            TicketRoute::Demo => "DEMO",
            TicketRoute::Live => "LIVE",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum TicketKind {
    Market,
    Limit,
    /// Becomes a market order once the price is through `price`.
    Stop,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TicketRequest {
    pub market_id: String,
    pub side: Side,
    pub kind: TicketKind,
    pub route: TicketRoute,
    /// The money it is paid in. Every price and amount below is in it.
    #[serde(default, skip_serializing_if = "Currency::is_usd")]
    pub currency: Currency,
    /// Amount in coins or shares. Wins over `notional`.
    #[serde(default)]
    pub qty: Option<f64>,
    /// Amount in money. A sell with neither amount sells everything held.
    #[serde(default)]
    pub notional: Option<f64>,
    /// The limit, or the price a stop order waits for.
    #[serde(default)]
    pub price: Option<f64>,
    #[serde(default)]
    pub stop_loss: Option<f64>,
    #[serde(default)]
    pub take_profit: Option<f64>,
    /// Several targets, each for a part ([`super::parts`]). Then there is no
    /// `take_profit`.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub targets: Vec<TargetPart>,
    /// The user has read that Chartaurus could not check what the key may do.
    #[serde(default)]
    pub accept_unchecked_key: bool,
}

impl TicketRequest {
    pub(super) fn book(&self) -> &'static str {
        self.route.book_in(self.currency)
    }

    pub(super) fn key(&self) -> String {
        pos_key(self.book(), &self.market_id)
    }

    /// The same order with its money in dollars.
    fn in_dollars(&self, rate: f64) -> TicketRequest {
        let usd = |x: Option<f64>| x.map(|v| v * rate);
        TicketRequest {
            notional: usd(self.notional),
            price: usd(self.price),
            stop_loss: usd(self.stop_loss),
            take_profit: usd(self.take_profit),
            targets: self.targets.iter().map(|t| TargetPart { price: t.price * rate, ..*t }).collect(),
            ..self.clone()
        }
    }
}

/// One line of "what was checked".
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TicketCheck {
    pub label: String,
    pub ok: bool,
    pub detail: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TicketPreview {
    /// Hand this back to send the order. Absent when it is blocked.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub token: Option<String>,
    pub expires_ms: i64,
    pub symbol: String,
    /// The money every number here is in.
    pub currency: Currency,
    /// Where it goes, in words.
    pub venue: String,
    pub qty: f64,
    /// The last price.
    pub price: f64,
    /// The price the order should get: the limit, or the expected fill.
    pub est_price: f64,
    pub notional: f64,
    pub fee: f64,
    /// Where the fee rate comes from, in words.
    #[serde(skip_serializing_if = "String::is_empty")]
    pub fee_source: String,
    /// The fee of the same order at every exchange Chartaurus trades: each one's
    /// lowest tier, the account's own rate where it was read. A sum, no advice.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub fee_elsewhere: Vec<FeeElsewhere>,
    /// Spread and slippage expected against the last price.
    pub slippage: f64,
    /// What leaves the account on a buy, what arrives on a sell.
    pub total: f64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub free_cash: Option<f64>,
    /// Result at the stop and at the target, fees of both ways included.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub at_stop: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub at_target: Option<f64>,
    /// Each of several targets: what it sells and brings.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub at_targets: Vec<AtTarget>,
    pub checks: Vec<TicketCheck>,
    pub warnings: Vec<String>,
    /// Why it cannot be sent.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub blocked: Option<String>,
    /// The user has to tick that the key could not be checked.
    pub needs_key_consent: bool,
}

/// One exchange's fee for the order in the preview.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FeeElsewhere {
    pub exchange: String,
    /// A fraction of the order's value.
    pub rate: f64,
    pub fee: f64,
    /// The exchange this order goes to.
    pub this: bool,
}

/// The exchange behind a cost venue, for the six spot exchanges.
fn exchange_of(v: CostVenue) -> Option<Exchange> {
    Some(match v {
        CostVenue::Kraken => Exchange::Kraken,
        CostVenue::Binance => Exchange::Binance,
        CostVenue::Bybit => Exchange::Bybit,
        CostVenue::Okx => Exchange::Okx,
        CostVenue::Coinbase => Exchange::Coinbase,
        CostVenue::Bitvavo => Exchange::Bitvavo,
        _ => return None,
    })
}

impl TicketPreview {
    /// Worked out in dollars, shown in the money of the order.
    fn shown_in(&mut self, rate: f64) {
        for f in &mut self.fee_elsewhere {
            f.fee /= rate;
        }
        for t in &mut self.at_targets {
            t.price /= rate;
            t.fee /= rate;
            t.result /= rate;
        }
        for x in [&mut self.price, &mut self.est_price, &mut self.notional, &mut self.fee, &mut self.slippage, &mut self.total] {
            *x /= rate;
        }
        for x in [&mut self.free_cash, &mut self.at_stop, &mut self.at_target].into_iter().flatten() {
            *x /= rate;
        }
    }

    fn check(&mut self, label: &str, fail: Option<String>, ok: impl Into<String>) {
        let good = fail.is_none();
        let detail = fail.unwrap_or_else(|| ok.into());
        if !good && self.blocked.is_none() {
            self.blocked = Some(detail.clone());
        }
        self.checks.push(TicketCheck { label: label.into(), ok: good, detail });
    }
}

/// What became of a confirmed order.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TicketSent {
    pub id: String,
    /// It waits in Chartaurus for its price; nothing is at the venue yet.
    pub held: bool,
    /// It goes out as soon as the exchange has taken the stop back that holds
    /// the coins.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub after_stop: bool,
}

/// An order Chartaurus holds until its price comes.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HeldTicket {
    pub id: String,
    pub created_ms: i64,
    pub symbol: String,
    pub qty: f64,
    pub request: TicketRequest,
    /// When its price came and it could not go out yet.
    #[serde(default)]
    pub due_ms: i64,
    /// The exchange it was placed for. It never goes to another one.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub account: Option<CostVenue>,
    /// The order a stop sell went out as. It stays here until that order
    /// filled, so a refused one leaves the position with its stop.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub out: Option<String>,
    /// A confirmed order that only waits until the stop at the exchange is
    /// taken back, and the price it was confirmed at.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub after_stop: Option<f64>,
}

/// A hand order on its way to or resting at a venue; part of [`InFlight`].
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct HandOrder {
    pub(super) limit: Option<f64>,
    /// Cancel it after this time; 0 for a market order, which follows the
    /// normal order timeout.
    #[serde(default)]
    pub(super) good_until: i64,
    /// Cancel it now, and why.
    #[serde(default)]
    pub(super) cancel: Option<String>,
    /// When the venue last answered about it.
    #[serde(default)]
    pub(super) seen_ms: i64,
    /// A stop that rests at the venue until the price is here
    /// ([`super::stops`]). It has no end of its own.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub(super) stop: Option<f64>,
    /// The target that rests there with the stop.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub(super) target: Option<f64>,
    /// The stop-loss and target typed with this buy, 0 where none was. They
    /// count from its first fill on.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub(super) levels: Option<(f64, f64)>,
    /// Several targets typed with this buy.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub(super) targets: Vec<TargetPart>,
    /// This sells the parts of the position due up to this target.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub(super) sells_to: Option<f64>,
    /// The user set the levels of the position after this buy was sent. Then
    /// this buy only brings its own when it opens a new position.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub(super) levels_newer: bool,
    /// When the venue last could not say anything about this stop.
    #[serde(default)]
    pub(super) blind_ms: i64,
    /// The exchange itself refused it, so it was no hiccup on the way there.
    #[serde(skip)]
    pub(super) refused: bool,
}

impl HandOrder {
    pub(super) fn rests(&self) -> bool {
        self.good_until > 0 || self.stop.is_some()
    }
}

/// The user's own caps on real hand orders. They only ever add to the risk
/// manager's.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HandLimits {
    pub per_order_usd: f64,
    pub per_day_usd: f64,
}

impl Default for HandLimits {
    fn default() -> Self {
        HandLimits { per_order_usd: 100.0, per_day_usd: 300.0 }
    }
}

/// The saved part. Whether real hand trading is on is not in it: a restart
/// turns it off, like the arm.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct HandSaved {
    pub(super) held: Vec<HeldTicket>,
    /// Stop-loss and target per position key; 0 means none.
    pub(super) levels: HashMap<String, (f64, f64)>,
    /// Several targets per position key; the target in `levels` is 0 then.
    pub(super) parts: HashMap<String, Parts>,
    limits: HandLimits,
    /// Real buys sent: (time, order id, USD).
    pub(super) spent: Vec<(i64, String, f64)>,
    /// The exchange each demo or real position was bought at.
    accounts: HashMap<String, CostVenue>,
    /// Orders that ended without the venue saying what became of them.
    unclear: Vec<String>,
    /// Per position: the target the exchange did not take with the stop, and why.
    pub(super) alone: HashMap<String, (f64, String)>,
    /// The user wants stops watched by Chartaurus instead of at the exchange.
    pub(super) stops_here: bool,
    pub(super) euro: super::euro::EuroSaved,
    pub(super) day: super::day_rules::DaySaved,
}

#[derive(Debug, Clone)]
struct Quoted {
    token: String,
    expires: i64,
    price: f64,
    qty: f64,
    request: TicketRequest,
}

/// Everything the order ticket keeps in the engine.
#[derive(Debug, Default)]
pub(super) struct HandState {
    pub(super) saved: HandSaved,
    quoted: Vec<Quoted>,
    /// Venues real hand orders are switched on for.
    live_on: HashSet<Venue>,
    /// Free cash per venue and demo flag, and when it was read.
    cash: HashMap<(Venue, bool), (HandCash, i64)>,
    /// What the live key may do; `None` when the venue could not say.
    rights: HashMap<Venue, (Option<KeyRights>, i64)>,
    /// The live account's own fees per exchange; `None` when it did not say.
    fees: HashMap<CostVenue, (Option<FeeRates>, i64)>,
    /// The smallest order per market, demo flag and money; `None` when the
    /// exchange names none.
    pub(super) sizes: HashMap<(String, bool, Currency), (Option<SizeRules>, i64)>,
    /// The price of a market's dollar pair at the live exchange, `None` when
    /// it has none. Only read where most coins have none.
    dollar_pairs: HashMap<String, (Option<PairQuote>, i64)>,
    /// Set while a hand order is being routed.
    pub(super) next: Option<HandOrder>,
    stamp: ReadStamp,
    pub(super) stops: super::stops::StopState,
    pub(super) euro: super::euro::EuroState,
    /// An order that waited for a stop is being checked right now.
    firing: bool,
    /// An order of the user's changed something that must survive a crash.
    pub(super) save_due: bool,
}

impl HandState {
    /// A ticket for this market has a price the person may still confirm.
    pub(super) fn quoting(&self, market_id: &str, now: i64) -> bool {
        self.quoted.iter().any(|q| q.expires > now && q.request.market_id == market_id)
    }
}

/// What an account reading belongs to. Reading takes a moment; if the keys
/// changed or a buy filled meanwhile, the answer is about something else and
/// is thrown away.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct ReadStamp {
    keys: u64,
    fills: u64,
}

/// What the host has to read from a venue before a ticket can be judged.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct HandReads {
    pub cash: bool,
    /// The price of the euro pair, and EUR/USD itself.
    pub quote: bool,
    pub rights: bool,
    /// The pair whose fees the live account's own tier is read for, once a day.
    pub fees: Option<String>,
    /// The market whose dollar pair may not exist there.
    pub dollar_pair: Option<String>,
    /// The pair whose smallest order the parts are held against.
    pub sizes: Option<String>,
    pub stamp: ReadStamp,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RestingTicket {
    pub id: String,
    pub market_id: String,
    pub symbol: String,
    pub side: Side,
    pub route: TicketRoute,
    pub qty: f64,
    pub filled_qty: f64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub limit: Option<f64>,
    pub good_until_ms: i64,
    pub cancelling: bool,
    /// The venue gave no clear answer; Chartaurus is looking the order up.
    pub unclear: bool,
    /// It is at this exchange, and Chartaurus is connected to another one now.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub elsewhere: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HandLevels {
    pub key: String,
    pub stop_loss: f64,
    pub take_profit: f64,
    /// Several targets, each with its share of what is held now.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub targets: Vec<TargetPart>,
}

/// The order ticket as the UI sees it.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct HandStatus {
    pub limits: HandLimits,
    pub spent_today_usd: f64,
    pub live_on: Vec<Venue>,
    pub held: Vec<HeldTicket>,
    pub resting: Vec<RestingTicket>,
    pub levels: Vec<HandLevels>,
    /// Where the stop of each demo or real position is.
    pub stops: Vec<super::stops::HandStop>,
    /// Stops stay in Chartaurus, by the user's choice.
    pub stops_here: bool,
    /// The euro rate and what was paid in euros.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub euro: Option<super::euro::EuroStatus>,
    /// Orders an AI program drafted. Nothing happens with them by themselves.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub drafts: Vec<super::assistant::Draft>,
    /// The user's own limits for a day, and how the day stands.
    pub day: super::day_rules::DayStatus,
}

pub(super) fn positive(v: Option<f64>) -> Option<f64> {
    v.filter(|x| x.is_finite() && *x > 0.0)
}

impl Engine {
    /// Check an order and say what it would cost. Sends nothing.
    pub fn ticket_preview(&mut self, r: TicketRequest) -> TicketPreview {
        let r = r.one_target();
        let mut p = self.ticket_check(&r);
        if p.blocked.is_none() {
            let now = self.now();
            let token = uuid::Uuid::new_v4().simple().to_string();
            p.expires_ms = now + TOKEN_MS;
            self.hand.quoted.retain(|q| q.expires > now);
            if self.hand.quoted.len() >= MAX_QUOTED {
                self.hand.quoted.remove(0);
            }
            self.hand.quoted.push(Quoted { token: token.clone(), expires: p.expires_ms, price: p.price, qty: p.qty, request: r });
            p.token = Some(token);
        }
        p
    }

    /// Send the order a preview described. A token works once: a second
    /// click finds nothing to send.
    pub fn ticket_confirm(&mut self, token: &str) -> Result<TicketSent, String> {
        let i = self
            .hand
            .quoted
            .iter()
            .position(|q| q.token == token)
            .ok_or("this preview was already used or is unknown. Check the order list before you preview again")?;
        let q = self.hand.quoted.remove(i);
        let now = self.now();
        if now >= q.expires {
            return Err("the preview is older than 30 seconds. Preview again".into());
        }
        let mut r = q.request;
        r.qty = Some(q.qty);
        r.notional = None;
        let p = self.ticket_check(&r);
        if let Some(why) = p.blocked {
            return Err(why);
        }
        if p.qty < q.qty * (1.0 - 1e-6) {
            return Err("less room than a moment ago, the order would be smaller now. Preview again".into());
        }
        if (p.price / q.price - 1.0).abs() > MAX_MOVE {
            let c = r.currency;
            return Err(format!("the price moved from {} to {} since the preview. Preview again", c.price(q.price), c.price(p.price)));
        }
        if r.kind == TicketKind::Stop || (r.kind == TicketKind::Limit && r.route == TicketRoute::Paper) {
            let id = self.next_id("hold");
            let account = (r.route != TicketRoute::Paper).then(|| self.markets.iter().find(|m| m.id == r.market_id)).flatten();
            let account = account.map(|m| self.hand_account(m, r.route == TicketRoute::Demo));
            let t = HeldTicket {
                id: id.clone(),
                created_ms: now,
                symbol: p.symbol.clone(),
                qty: q.qty,
                request: r,
                due_ms: 0,
                account,
                out: None,
                after_stop: None,
            };
            let there = t.request.side == Side::Sell && t.request.route != TicketRoute::Paper && !self.hand.saved.stops_here;
            self.log(
                JournalKind::Order,
                format!(
                    "By hand, {}: {:?} {} {} waits for {}. {}",
                    t.request.route.word(),
                    t.request.side,
                    t.qty,
                    t.symbol,
                    t.request.currency.price(t.request.price.unwrap_or(0.0)),
                    if there { "Chartaurus puts it at the exchange and watches it until it is there" } else { "It only works while Chartaurus runs" }
                ),
                Some("manual".into()),
                Some(t.request.market_id.clone()),
            );
            self.hand.saved.held.push(t);
            return Ok(TicketSent { id, held: true, after_stop: false });
        }
        // The stop at the exchange holds the coins, and only one order per
        // market is out at a time. It comes back first.
        let key = r.key();
        if r.route != TicketRoute::Paper && self.stop_out(&key).is_some() {
            let id = self.next_id("hold");
            let demo = r.route == TicketRoute::Demo;
            let account = self.markets.iter().find(|m| m.id == r.market_id).map(|m| self.hand_account(m, demo));
            self.hand_stand_down(r.book(), &r.market_id, demo, "your own order goes first");
            self.hand.saved.held.push(HeldTicket {
                id: id.clone(),
                created_ms: now,
                symbol: p.symbol,
                qty: q.qty,
                request: r,
                due_ms: now,
                account,
                out: None,
                after_stop: Some(p.price),
            });
            return Ok(TicketSent { id, held: true, after_stop: true });
        }
        let usd = p.total * self.hand_rate(r.currency);
        self.hand_send(&r, q.qty, usd).map(|id| TicketSent { id, held: false, after_stop: false })
    }

    /// Cancel a hand order, held here or resting at the venue. A resting one
    /// is cancelled by the next poll; what filled until then stays booked.
    pub fn ticket_cancel(&mut self, id: &str) -> Result<(), String> {
        if let Some(i) = self.hand.saved.held.iter().position(|t| t.id == id) {
            self.hand_drop(i, "cancelled by you");
            return Ok(());
        }
        if let Some(at) = self.inflight.get(id).filter(|f| f.hand.is_some()).and_then(|f| self.order_elsewhere(f)) {
            let why = format!("it is at {}, and Chartaurus is connected to another exchange now, so nothing was cancelled there", at.id());
            self.hand_lost(id, &why);
            return Ok(());
        }
        if self.hand_remove_stop(id) {
            return Ok(());
        }
        match self.inflight.get_mut(id).and_then(|f| f.hand.as_mut()) {
            Some(h) => {
                h.cancel.get_or_insert_with(|| "cancelled by you".into());
                Ok(())
            }
            None => Err("this order is not open any more".into()),
        }
    }

    /// Change the stop-loss and target of a position opened by hand.
    pub fn hand_set_levels(&mut self, key: &str, stop: Option<f64>, target: Option<f64>) -> Result<(), String> {
        self.hand_put_levels(key, stop, target, Some(&[]))
    }

    /// Change only the stop-loss. A target, or several, stay.
    pub fn hand_move_stop(&mut self, key: &str, stop: Option<f64>) -> Result<(), String> {
        let target = self.hand.saved.levels.get(key).map(|l| l.1);
        self.hand_put_levels(key, stop, target, None)
    }

    /// The stop-loss and up to three targets, each with a share of what is
    /// held now.
    pub fn hand_set_targets(&mut self, key: &str, stop: Option<f64>, targets: &[TargetPart]) -> Result<(), String> {
        match targets {
            [] => self.hand_put_levels(key, stop, None, Some(&[])),
            t if t.len() == 1 && Parts::of(t).all && t[0].pct <= 100.0 => self.hand_put_levels(key, stop, Some(t[0].price), Some(&[])),
            t => self.hand_put_levels(key, stop, None, Some(t)),
        }
    }

    /// `targets`: `None` leaves several targets as they are.
    fn hand_put_levels(&mut self, key: &str, stop: Option<f64>, target: Option<f64>, targets: Option<&[TargetPart]>) -> Result<(), String> {
        let p = self.positions.get(key).filter(|p| is_hand_book(&p.book)).ok_or("no position opened by hand here")?;
        let price = self.hand_price_for_stop(&p.book, &p.market);
        if price <= 0.0 {
            return Err("the price in euros is not known yet. Try again in a moment".into());
        }
        let currency = if is_euro_book(&p.book) { Currency::Eur } else { Currency::Usd };
        level_error(currency, price, positive(stop), positive(target)).map_or(Ok(()), Err)?;
        if let Some(t) = targets {
            if self.part_out(key) {
                return Err("a part is being sold at its target right now. Try again in a moment".into());
            }
            if let Some(why) = parts::typed_error(price, t, currency) {
                return Err(why);
            }
            if let (false, Some(m)) = (t.is_empty(), self.markets.iter().find(|m| m.id == p.market)) {
                let route = book_route(&p.book).unwrap_or(TicketRoute::Paper);
                // Read with the order that bought it. After a restart it may
                // not be there; a part too small then stays with the rest.
                let known = self.size_rules(m, route, currency).is_some();
                if let Some(why) = known.then(|| self.parts_error(m, route, currency, p.qty, positive(stop).unwrap_or(0.0), &Parts::of(t))).flatten() {
                    return Err(why);
                }
            }
        }
        let l = (positive(stop).unwrap_or(0.0), positive(target).unwrap_or(0.0));
        let market = p.market.clone();
        let real = p.live || p.demo;
        let both = l.1 > 0.0 && self.markets.iter().find(|m| m.id == p.market).is_some_and(|m| self.takes_both(m, p.demo, p.qty));
        self.hand.saved.levels.insert(key.to_string(), l);
        if let Some(t) = targets {
            self.hand_put_parts(key, t);
        }
        self.hand_apply_levels(key);
        let several = self.hand.saved.parts.get(key).map(|p| p.list.iter().map(|t| currency.price(t.price)).collect::<Vec<_>>().join(", "));
        for f in self.inflight.values_mut().filter(|f| pos_key(&f.book, &f.market_id) == key) {
            if let Some(h) = f.hand.as_mut().filter(|h| h.levels.is_some()) {
                h.levels_newer = true;
            }
        }
        // What was refused before is offered again.
        self.hand.stops.forget(key);
        self.hand.saved.alone.remove(key);
        self.hand.save_due = true;
        let word = |v: f64| if v > 0.0 { currency.price(v) } else { "none".into() };
        self.log(
            JournalKind::Order,
            format!(
                "By hand: stop-loss {} and target {} for {market}{}",
                word(l.0),
                several.unwrap_or_else(|| word(l.1)),
                match real && l.0 > 0.0 && !self.hand.saved.stops_here {
                    true if both => ". Chartaurus puts both at the exchange",
                    true if l.1 > 0.0 => ". Chartaurus puts the stop at the exchange and watches the target",
                    true => ". Chartaurus puts the stop at the exchange",
                    false => ", watched by Chartaurus",
                }
            ),
            Some("manual".into()),
            Some(market),
        );
        Ok(())
    }

    /// Switch real hand orders on for one armed venue, by typed phrase, or
    /// off. Off is always allowed.
    pub fn hand_set_live(&mut self, venue: Venue, on: bool, phrase: &str) -> Result<(), String> {
        if !on {
            if self.hand.live_on.remove(&venue) {
                self.hand_drop_live_buys(Some(venue), "real hand trading was switched off");
                self.log(JournalKind::Risk, format!("Real orders by hand OFF for {venue:?}"), None, None);
            }
            return Ok(());
        }
        if !matches!(venue, Venue::Crypto | Venue::Alpaca) {
            return Err(format!("{venue:?} has no real order path in Chartaurus"));
        }
        if !self.live_routable(venue) {
            return Err("arm live trading for this venue first, on the Live page".into());
        }
        if self.live.paper || self.live.dry_run {
            return Err("live trading is armed for the paper endpoint or as a dry run, so there is no real money to switch on".into());
        }
        if phrase.trim() != HAND_PHRASE {
            return Err(format!("type {HAND_PHRASE} to switch this on"));
        }
        self.hand.live_on.insert(venue);
        let l = self.hand.saved.limits;
        self.log(
            JournalKind::Risk,
            format!(
                "REAL ORDERS BY HAND ON for {venue:?}: at most ${} per order and ${} per day, each with a preview and a \
                 confirmation",
                l.per_order_usd, l.per_day_usd
            ),
            None,
            None,
        );
        Ok(())
    }

    /// Change the caps on real hand orders. A higher cap switches real hand
    /// orders off, so it takes the typed phrase again.
    pub fn hand_set_limits(&mut self, l: HandLimits) -> Result<(), String> {
        let ok = |v: f64| v.is_finite() && (1.0..=1_000_000.0).contains(&v);
        if !ok(l.per_order_usd) || !ok(l.per_day_usd) {
            return Err("the limits must be between 1 and 1,000,000 USD".into());
        }
        let was = std::mem::replace(&mut self.hand.saved.limits, l);
        self.log(
            JournalKind::Risk,
            format!("Limits for real orders by hand: ${} per order, ${} per day", l.per_order_usd, l.per_day_usd),
            None,
            None,
        );
        if l.per_order_usd > was.per_order_usd || l.per_day_usd > was.per_day_usd {
            for v in self.hand.live_on.clone() {
                self.hand_set_live(v, false, "")?;
            }
        }
        Ok(())
    }

    /// The exchange an order on this route goes to right now.
    pub(super) fn hand_account(&self, m: &Market, demo: bool) -> CostVenue {
        if demo {
            self.demo_cost_venue(m)
        } else {
            self.cost_venue(m)
        }
    }

    /// Why nothing may be sent for this hand position: it was bought at
    /// another exchange than the one connected now. The same coin there is
    /// not Chartaurus's to sell.
    pub(super) fn hand_elsewhere(&self, book: &str, m: &Market) -> Option<String> {
        if matches!(book_route(book), None | Some(TicketRoute::Paper)) {
            return None;
        }
        let key = pos_key(book, &m.id);
        let at = *self.hand.saved.accounts.get(&key).filter(|_| self.positions.contains_key(&key))?;
        let now = self.hand_account(m, book_route(book) == Some(TicketRoute::Demo));
        (at != now).then(|| {
            format!("you bought this at {}, and Chartaurus is connected to {} now. Connect {} again to trade it here", at.id(), now.id(), at.id())
        })
    }

    /// The exchange an open crypto order is at, when that is not the one
    /// connected now. Asking another exchange about it proves nothing.
    pub(super) fn order_elsewhere(&self, f: &InFlight) -> Option<CostVenue> {
        if f.venue != Venue::Crypto || f.maker.is_some() {
            return None;
        }
        let now = if f.demo { self.crypto_demo_venue? } else { self.crypto_venue };
        (f.cost_venue != now).then_some(f.cost_venue)
    }

    pub fn hand_stamp(&self) -> ReadStamp {
        self.hand.stamp
    }

    /// What must be read from the venue before this order can be judged.
    pub fn hand_reads(&self, r: &TicketRequest) -> (Venue, HandReads) {
        let Some(m) = self.markets.iter().find(|m| m.id == r.market_id) else { return (Venue::Crypto, HandReads::default()) };
        let now = self.now();
        let live = r.route == TicketRoute::Live;
        let old = |at: Option<i64>, max: i64| at.is_none_or(|at| now - at > max);
        let venue = self.cost_venue(m);
        let c = r.currency;
        let sizes = (!r.targets.is_empty() && r.route != TicketRoute::Paper && matches!(m.venue, Venue::Crypto | Venue::Alpaca))
            .then(|| self.hand.sizes.get(&(m.id.clone(), !live, c)).map(|s| s.1))
            .filter(|at| old(*at, FEES_MS))
            .map(|_| self.market_in(m, c).symbol);
        let fees = (live && exchange_of(venue).is_some() && old(self.hand.fees.get(&venue).map(|f| f.1), FEES_MS)).then(|| m.symbol.clone());
        if r.route == TicketRoute::Paper || r.side == Side::Sell || !matches!(m.venue, Venue::Crypto | Venue::Alpaca) {
            // The rate is all that practice money and a sale in euros need,
            // and a real sale the fee.
            return (m.venue, HandReads { quote: r.currency == Currency::Eur && m.venue == Venue::Crypto, fees, ..HandReads::default() });
        }
        (
            m.venue,
            HandReads {
                // Half the limit, so a confirmation in time still finds it fresh.
                cash: old(self.hand.cash.get(&(m.venue, !live)).map(|c| c.1), CASH_MS / 2),
                quote: r.currency == Currency::Eur && self.hand_quote(!live, &m.id).is_none_or(|(_, age)| age > QUOTE_MS / 2),
                rights: live && old(self.hand.rights.get(&m.venue).map(|r| r.1), RIGHTS_MS),
                fees,
                dollar_pair: (live
                    && r.currency == Currency::Usd
                    && self.cost_venue(m) == CostVenue::Bitvavo
                    && old(self.hand.dollar_pairs.get(&m.id).map(|r| r.1), QUOTE_MS / 2))
                .then(|| m.symbol.clone()),
                sizes,
                stamp: self.hand.stamp,
            },
        )
    }

    /// True once after a real order was made, acknowledged, filled or ended, a
    /// stop, a limit or a strategy's state changed, or the kill switch moved.
    /// The host then saves at once instead of at the next minute: a crash must
    /// not make Chartaurus forget a real position, or let buying start again.
    /// Orders queued up to now may be sent after that save, later ones not
    /// ([`Self::drain_saved_orders`]).
    pub fn take_save_due(&mut self) -> bool {
        self.saved_orders = Some(self.pending_live.iter().map(|o| o.order_id.clone()).collect());
        std::mem::take(&mut self.hand.save_due)
    }

    /// Buys whose price came and that wait for a fresh reading of the account.
    pub fn hand_due_reads(&self) -> Vec<TicketRequest> {
        self
            .hand
            .saved
            .held
            .iter()
            .filter(|t| t.due_ms > 0 && t.request.side == Side::Buy && t.request.route != TicketRoute::Paper)
            .filter(|t| {
                let r = self.hand_reads(&t.request).1;
                r.cash || r.quote || r.dollar_pair.is_some()
            })
            .map(|t| t.request.clone())
            .collect()
    }

    /// `stamp` is the one from before the reading started.
    pub fn note_hand_cash(&mut self, venue: Venue, demo: bool, cash: HandCash, stamp: ReadStamp) {
        if cash.usd.is_finite() && cash.eur.is_finite() && stamp == self.hand.stamp {
            let cash = HandCash { usd: cash.usd.max(0.0), eur: cash.eur.max(0.0) };
            self.hand.cash.insert((venue, demo), (cash, self.now()));
        }
    }

    /// `None`: the venue does not say, or did not answer.
    pub fn note_hand_rights(&mut self, venue: Venue, rights: Option<KeyRights>, stamp: ReadStamp) {
        if stamp.keys == self.hand.stamp.keys {
            self.hand.rights.insert(venue, (rights, self.now()));
        }
    }

    /// The live account's own fees on a market's exchange. `None`: the
    /// exchange named none, and the lowest tier of its page stands.
    pub fn note_hand_fees(&mut self, market: &str, fees: Option<FeeRates>, stamp: ReadStamp) {
        let Some(m) = self.markets.iter().find(|m| m.id == market) else { return };
        let venue = self.cost_venue(m);
        if stamp.keys == self.hand.stamp.keys && exchange_of(venue).is_some() {
            let now = self.now();
            self.hand.fees.insert(venue, (fees, now));
        }
    }

    /// `None`: the exchange names no smallest order for this pair.
    pub fn note_hand_sizes(&mut self, r: &TicketRequest, sizes: Option<SizeRules>, stamp: ReadStamp) {
        if stamp.keys == self.hand.stamp.keys {
            let now = self.now();
            self.hand.sizes.retain(|_, s| now - s.1 <= FEES_MS);
            self.hand.sizes.insert((r.market_id.clone(), r.route == TicketRoute::Demo, r.currency), (sizes, now));
        }
    }

    /// The fees an order by hand is shown with, and where they come from.
    /// Real orders: the account's own tier when its exchange named one, else
    /// the lowest tier of the exchange's fee page. Practice money pays what
    /// Chartaurus's cost model says, as its fills do.
    fn hand_fees(&self, venue: CostVenue, route: TicketRoute, model: &CostModel) -> (FeeRates, String) {
        let modelled = FeeRates { maker: model.maker_bps / 10_000.0, taker: model.taker_bps / 10_000.0 };
        let Some(ex) = exchange_of(venue).filter(|_| route != TicketRoute::Paper) else {
            let why = if route == TicketRoute::Paper { "Practice fee from Chartaurus's cost model" } else { "From Chartaurus's cost model" };
            return (modelled, why.into());
        };
        if let Some(own) = self.hand.fees.get(&venue).and_then(|f| f.0).filter(|_| route == TicketRoute::Live) {
            return (own, format!("Your {} account's own rate", ex.label()));
        }
        let l = cex_fees::listed(ex);
        (FeeRates { maker: l.maker, taker: l.taker }, format!("{}'s lowest tier, fee page read {}", ex.label(), l.checked))
    }

    pub fn note_dollar_pair(&mut self, market: &str, quote: Option<PairQuote>, stamp: ReadStamp) {
        if stamp.keys == self.hand.stamp.keys {
            let now = self.now();
            self.hand.dollar_pairs.retain(|_, q| now - q.1 <= 2 * QUOTE_MS);
            self.hand.dollar_pairs.insert(market.to_string(), (quote, now));
        }
    }

    /// A buy filled at a venue: that money is gone from the last reading,
    /// and the next preview reads again.
    pub(super) fn hand_cash_used(&mut self, book: &str, venue: Venue, demo: bool, usd: f64) {
        self.hand.stamp.fills += 1;
        let old = self.now() - CASH_MS / 2 - 1;
        let rate = self.book_rate(book);
        if let Some(c) = self.hand.cash.get_mut(&(venue, demo)) {
            if is_euro_book(book) {
                c.0.eur = if rate > 0.0 { (c.0.eur - usd / rate).max(0.0) } else { 0.0 };
            } else {
                c.0.usd = (c.0.usd - usd).max(0.0);
            }
            c.1 = c.1.min(old);
        }
    }

    /// What open buys of any part of Chartaurus still take from this account and
    /// a reading from `read_at` cannot show yet, in the currency's own money.
    fn hand_reserved(&self, venue: Venue, demo: bool, read_at: i64, c: Currency) -> f64 {
        self.inflight
            .values()
            .filter(|f| f.side == Side::Buy && f.venue == venue && f.demo == demo && Self::book_currency(&f.book) == c)
            .filter(|f| f.broker_id.is_none() || f.submitted_at + 2_000 >= read_at)
            .map(|f| {
                let own = f.hand.as_ref().and_then(|h| h.limit).unwrap_or(f.arrival / f.euro.unwrap_or(1.0));
                (f.qty - f.booked_qty).max(0.0) * own
            })
            .sum()
    }

    /// The live keys or the exchange changed: nothing known about the old
    /// account holds for the new one.
    pub(super) fn hand_forget_account(&mut self, venue: Venue) {
        self.hand.stamp.keys += 1;
        self.hand.cash.retain(|(v, _), _| *v != venue);
        self.hand.rights.remove(&venue);
        self.hand.dollar_pairs.clear();
        self.hand.sizes.clear();
        self.hand.quoted.clear();
        self.forget_quotes();
        let _ = self.hand_set_live(venue, false, "");
    }

    /// The host saved or removed live keys for `venue`.
    pub fn hand_keys_changed(&mut self, venue: Venue) {
        self.hand_forget_account(venue);
    }

    // ── the check ───────────────────────────────────────────────────────────

    /// The one check behind preview, confirmation and a held order whose
    /// price came.
    ///
    /// It works in dollars. An order in euros is converted on the way in, and
    /// the numbers of its preview on the way out; `typed` is what the user
    /// typed, for everything that is compared or said in their money.
    fn ticket_check(&self, r: &TicketRequest) -> TicketPreview {
        let mut p = TicketPreview { currency: r.currency, ..TicketPreview::default() };
        let Some(m) = self.markets.iter().find(|m| m.id == r.market_id) else {
            p.check("Market", Some(format!("unknown market {}", r.market_id)), "");
            return p;
        };
        if r.currency.is_usd() {
            self.ticket_check_in(m, r, r, Money { currency: r.currency, rate: 1.0 }, &mut p);
            return p;
        }
        p.symbol = euro_pair(&m.symbol);
        if let Some(why) = self.euro_blocked(m, r.route, r.side == Side::Buy) {
            p.check("Euros", Some(why), "");
            return p;
        }
        let rate = self.hand_rate(r.currency);
        self.ticket_check_in(m, &r.in_dollars(rate), r, Money { currency: r.currency, rate }, &mut p);
        p.shown_in(rate);
        p
    }

    fn ticket_check_in(&self, m: &Market, r: &TicketRequest, typed: &TicketRequest, money: Money, p: &mut TicketPreview) {
        let now = self.now();
        let buy = r.side == Side::Buy;
        let real_venue = matches!(m.venue, Venue::Crypto | Venue::Alpaca);
        let cost_venue = if r.route == TicketRoute::Demo { self.demo_cost_venue(m) } else { self.cost_venue(m) };
        if r.currency.is_usd() {
            p.symbol = m.symbol.clone();
        }
        p.price = m.price;
        p.venue = match r.route {
            TicketRoute::Paper => "Practice account".into(),
            TicketRoute::Demo => format!("{} demo", cost_venue.id()),
            TicketRoute::Live => cost_venue.id().into(),
        };

        // Market and price.
        let mut bad = match (m.venue, r.route) {
            (Venue::Perps, _) => Some("perpetual futures cannot be traded by hand here, only spot markets".into()),
            (_, TicketRoute::Demo | TicketRoute::Live) if !real_venue => Some(format!("{:?} has no order path in Chartaurus", m.venue)),
            _ => None,
        };
        if !(m.price.is_finite() && m.price > 0.0) {
            bad = bad.or(Some("no price for this market yet".into()));
        }
        p.check("Market", bad, "can be traded on this route");
        if p.blocked.is_some() {
            return;
        }
        let last = money.price(m.price);
        let last_text = r.currency.price(last);
        // An exit is not held up by an old price; the connector still bounds it.
        let age = (now - m.updated_at).max(0) / 1000;
        let limit_age = self.limits.max_data_staleness_sec as i64;
        let simulated = !self.real_ids.contains(&m.id);
        let stale = if simulated && r.route != TicketRoute::Paper {
            Some("this market shows a simulated price right now, so nothing is sent on it".into())
        } else {
            (age > limit_age).then(|| format!("the last price is {age} seconds old, over the limit of {limit_age}"))
        };
        match stale {
            Some(why) if !buy => p.warnings.push(why),
            bad => p.check("Price", bad, format!("{age} s old")),
        }

        // The order's own price.
        let at = positive(r.price);
        let basis = if r.kind == TicketKind::Market { m.price } else { at.unwrap_or(m.price) };
        let crosses = r.kind == TicketKind::Limit && if buy { basis >= m.price } else { basis <= m.price };
        let bad = match r.kind {
            TicketKind::Market => None,
            _ if at.is_none() => Some("enter a price".into()),
            TicketKind::Limit => {
                let through = if buy { basis / m.price - 1.0 } else { 1.0 - basis / m.price };
                (through > MAX_THROUGH).then(|| format!("the limit is {:.0}% beyond the last price {last_text}. Is that a typo?", through * 100.0))
            }
            TicketKind::Stop if buy && basis <= m.price => Some(format!("a stop buy waits above the price, which is {last_text}")),
            TicketKind::Stop if !buy && basis >= m.price => Some(format!("a stop sell waits below the price, which is {last_text}")),
            TicketKind::Stop => None,
        };
        p.check("Order price", bad, if r.kind == TicketKind::Market { "at the market" } else { "plausible" });
        if crosses {
            p.warnings.push("This limit is at or through the last price, so it can fill at once like a market order.".into());
        }

        // Amount.
        let book = r.book();
        let key = pos_key(book, &m.id);
        let held = self
            .positions
            .get(&key)
            .filter(|x| x.qty > 0.0 && x.live == (r.route == TicketRoute::Live) && x.demo == (r.route == TicketRoute::Demo))
            .map_or(0.0, |x| x.qty);
        let asked = positive(r.qty).or_else(|| positive(r.notional).map(|n| n / basis));
        let mut qty = asked.unwrap_or(if buy { 0.0 } else { held });
        let bad = if !buy && held <= 0.0 {
            Some(format!("you hold no {} from orders by hand on this route. A sell here only closes what you bought here", m.symbol))
        } else if qty <= 0.0 {
            Some("enter an amount".into())
        } else if !buy && qty > held * (1.0 + 1e-6) {
            Some(format!("you hold {held} here, less than you want to sell"))
        } else {
            None
        };
        if !buy {
            qty = qty.min(held);
        }
        p.check("Amount", bad, "ok");

        // Stop-loss and target.
        if positive(r.stop_loss).is_some() || positive(r.take_profit).is_some() || !r.targets.is_empty() {
            let bad = if buy {
                let entry = if r.kind == TicketKind::Market { last } else { positive(typed.price).unwrap_or(last) };
                let both = (positive(typed.take_profit).is_some() && !typed.targets.is_empty()).then(|| "one target or several, not both".to_string());
                level_error(r.currency, entry, positive(typed.stop_loss), positive(typed.take_profit))
                    .or(both)
                    .or_else(|| parts::typed_error(entry, &typed.targets, r.currency))
            } else {
                Some("a stop-loss and a target belong to a buy; to protect a position you hold, change its levels".into())
            };
            p.check("Stop and target", bad, "in order");
            if p.blocked.is_none() {
                p.warnings.extend(self.level_words(m, r));
            }
        } else if r.kind == TicketKind::Stop {
            p.warnings.push(self.stop_words(m, r));
        }
        if p.blocked.is_some() {
            return;
        }
        if buy && held > 0.0 {
            let old = self.hand.saved.levels.get(&key).copied().unwrap_or_default();
            let several = self.hand.saved.parts.contains_key(&key);
            if several && typed.take_profit.is_none() && typed.targets.is_empty() {
                p.warnings.push("You already hold this with several targets. They stay, each with its share of the whole position.".into());
            }
            p.warnings.extend(add_words(r.currency, old, typed_levels(typed)));
            if !typed.targets.is_empty() {
                p.warnings.push("You already hold this. The new targets take the place of the old ones, each for its share of the whole position.".into());
            }
        }

        // The account behind the route.
        self.ticket_check_account(r, m, book, &key, basis, p);
        let pair = if r.currency == Currency::Eur { self.ticket_check_pair(r, typed, m, money, p) } else { self.ticket_check_dollars(r, m, p) };

        // The risk manager, as for every other order.
        if buy {
            let req = crate::connectors::OrderRequest {
                symbol: m.symbol.clone(),
                side: r.side,
                order_type: OrderType::Market,
                qty,
                limit_price: None,
                ref_price: Some(basis),
                client_order_id: None,
                reduce_only: false,
                ioc: false,
                stop_price: None,
                target_price: None,
            };
            let d = risk::evaluate(&req, basis, &self.limits, &self.risk_ctx(book, &m.id, "manual", basis));
            if d.approved && d.qty < qty * (1.0 - 1e-9) {
                p.warnings.push(format!("The risk limits cut the amount from {qty:.8} to {:.8}.", d.qty));
            }
            if d.approved {
                qty = d.qty;
            }
            p.check("Risk limits", (!d.approved).then(|| d.reason.unwrap_or_default()), "within the limits");
        }

        // What it costs.
        let cost = self.exec_cost_at(m, r.side, cost_venue);
        let bps = 1.0 / 10_000.0;
        let (rates, source) = self.hand_fees(cost_venue, r.route, &cost.model);
        let maker = r.kind == TicketKind::Limit && !crosses;
        if maker {
            p.est_price = basis;
            p.fee = basis * qty * rates.maker;
        } else {
            let f = paper_fill_detail(&cost, m.kind, r.side, qty, basis);
            // The live book is around the last price, a stop fills around its trigger.
            p.est_price = if r.kind == TicketKind::Stop {
                basis * (1.0 + if buy { 1.0 } else { -1.0 } * cost.slippage_bps(qty * basis) * bps)
            } else if r.kind == TicketKind::Limit {
                if buy { f.price.min(basis) } else { f.price.max(basis) }
            } else {
                f.price
            };
            // The euro pair has a book of its own, and its spread is wider.
            if let (Some(side), true) = (pair, r.kind != TicketKind::Stop) {
                let est = if buy { p.est_price.max(side) } else { p.est_price.min(side) };
                p.est_price = if r.kind == TicketKind::Limit { if buy { est.min(basis) } else { est.max(basis) } } else { est };
            }
            p.fee = p.est_price * qty * rates.taker;
            p.slippage = ((p.est_price - basis) * if buy { qty } else { -qty }).max(0.0);
        }
        p.qty = qty;
        p.notional = p.est_price * qty;
        p.total = if buy { p.notional + p.fee } else { p.notional - p.fee };
        p.fee_source = source;
        if m.venue == Venue::Crypto {
            let this = exchange_of(cost_venue).filter(|_| r.route != TicketRoute::Paper);
            p.fee_elsewhere = cex_fees::LISTED
                .iter()
                .map(|l| {
                    let here = this == Some(l.exchange);
                    let rate = match (here, maker) {
                        (true, true) => rates.maker,
                        (true, false) => rates.taker,
                        (false, true) => l.maker,
                        (false, false) => l.taker,
                    };
                    FeeElsewhere { exchange: l.exchange.label().into(), rate, fee: p.notional * rate, this: here }
                })
                .collect();
        }
        let result = |exit: f64| (exit - p.est_price) * qty - p.fee - exit * qty * rates.taker;
        p.at_stop = positive(r.stop_loss).filter(|_| buy).map(result);
        p.at_target = positive(r.take_profit).filter(|_| buy).map(result);
        // The coins are confirmed already when an order that waited goes out.
        if buy && !r.targets.is_empty() && !self.hand.firing {
            let parts = Parts::of(&typed.targets);
            // Some exchanges take the fee of a buy out of the coins.
            let whole = held + if r.route == TicketRoute::Paper { qty } else { qty * (1.0 - rates.taker) };
            let stop = positive(typed.stop_loss).unwrap_or(0.0);
            p.check("Parts", self.parts_error(m, r.route, r.currency, whole, stop, &parts), "each one is big enough to be sold");
            let step = self.size_rules(m, r.route, r.currency).map_or(0.0, |s| s.step);
            p.at_targets = parts
                .list
                .iter()
                .zip(parts.split(qty, step))
                .map(|(t, q)| {
                    let price = t.price * money.rate;
                    let fee = price * q * rates.taker;
                    AtTarget { price, pct: t.pct, qty: q, fee, result: (price - p.est_price) * q - p.fee * q / qty - fee }
                })
                .collect();
        }
        let least = self.venue_min_order(&self.market_in(m, r.currency), r.route.intent(r.side));
        if least > 0.0 {
            let sign = r.currency.sign();
            p.check(
                "Smallest order",
                (qty * basis / money.rate < least).then(|| format!("the exchange takes no order under about {sign}{least:.2}")),
                format!("over {sign}{least:.2}"),
            );
        }
        if buy {
            self.ticket_check_money(r, m.venue, now, money, p);
            let own = self.day_block(r.route);
            if let Some(ok) = own.clone().or_else(|| self.day_left(r.route)) {
                p.check("Your day", own, ok);
            }
        }
    }

    /// Is there a euro pair at this exchange, and is its price in line with
    /// the dollar price every other check uses? Gives the side of its book
    /// this order would meet, in dollars.
    fn ticket_check_pair(&self, r: &TicketRequest, typed: &TicketRequest, m: &Market, money: Money, p: &mut TicketPreview) -> Option<f64> {
        if r.route == TicketRoute::Paper {
            return None;
        }
        let buy = r.side == Side::Buy;
        let demo = r.route == TicketRoute::Demo;
        let read = self.hand_quote(demo, &m.id).filter(|(_, age)| *age <= QUOTE_MS).map(|q| q.0);
        let side = read.flatten().map(|q| if buy { q.ask } else { q.bid } * money.rate);
        let apart = side.map_or(0.0, |s| s / m.price - 1.0);
        let bad = match read {
            None => Some(format!("the price of {} at the exchange could not be read just now", p.symbol)),
            Some(None) => Some(format!("there is no {} at {}. Trade it in dollars, or pick another coin", p.symbol, self.hand_account(m, demo).id())),
            Some(Some(_)) if apart.abs() > MAX_APART => Some(format!(
                "{} costs {} at the exchange, {:.1}% away from the dollar price. That pair is too thin, or one of the prices is old",
                p.symbol,
                money.currency.price(money.price(side.unwrap_or(0.0))),
                apart.abs() * 100.0
            )),
            _ => None,
        };
        // The exchange goes by its own price, not by the converted one.
        let real = read.flatten().map_or(f64::INFINITY, |q| q.bid);
        let stop = positive(if buy { typed.stop_loss } else if r.kind == TicketKind::Stop { typed.price } else { None });
        let bad = match stop {
            Some(s) if bad.is_none() && s >= real => {
                Some(format!("the stop must be below the price of {} at the exchange, which is {}", p.symbol, money.currency.price(real)))
            }
            _ => bad,
        };
        match bad {
            Some(why) if !buy && stop.is_some_and(|s| s >= real) => p.check("Euro price", Some(why), ""),
            // A sale is never held up by a price that could not be read.
            Some(why) if !buy => p.warnings.push(format!("{}{}.", why[..1].to_uppercase(), &why[1..])),
            bad => p.check("Euro price", bad, "in line with the dollar price"),
        }
        side
    }

    /// The same for a buy in dollars at an exchange that trades in euros: most
    /// coins have no dollar pair there, and the others are thin. Gives its ask.
    fn ticket_check_dollars(&self, r: &TicketRequest, m: &Market, p: &mut TicketPreview) -> Option<f64> {
        if r.side == Side::Sell || r.route != TicketRoute::Live || m.venue != Venue::Crypto || self.cost_venue(m) != CostVenue::Bitvavo {
            return None;
        }
        let read = self.hand.dollar_pairs.get(&m.id).filter(|q| self.now() - q.1 <= QUOTE_MS).map(|q| q.0);
        let ask = read.flatten().map(|q| q.ask);
        let apart = ask.map_or(0.0, |a| a / m.price - 1.0);
        let coin = m.symbol.split('/').next().unwrap_or_default();
        let bad = match read {
            None => Some(format!("the price of {coin} in dollars at the exchange could not be read just now")),
            Some(None) => Some(format!("Bitvavo does not sell {coin} for dollars. Pay in euros")),
            Some(Some(_)) if apart.abs() > MAX_APART => Some(format!(
                "{coin} costs {} at the exchange, {:.1}% away from the usual price. Its dollar pair is thin there. Pay in euros",
                Currency::Usd.price(ask.unwrap_or(0.0)),
                apart.abs() * 100.0
            )),
            _ => None,
        };
        p.check("Dollar pair", bad, "in line with the usual price");
        ask
    }

    fn ticket_check_account(&self, r: &TicketRequest, m: &Market, book: &str, key: &str, basis: f64, p: &mut TicketPreview) {
        let demo = r.route == TicketRoute::Demo;
        let buy = r.side == Side::Buy;
        let waits_here = r.kind == TicketKind::Stop;
        if waits_here && self.hand.saved.held.len() >= MAX_HELD {
            p.check("Waiting orders", Some(format!("{MAX_HELD} orders wait already, cancel one first")), "");
        }
        if r.route == TicketRoute::Paper {
            return;
        }
        let bad = match r.route {
            TicketRoute::Demo => self.demo_block_reason(m),
            _ if !self.live_routable(m.venue) => Some("live trading is not armed for this venue (Live page)".into()),
            _ if self.live.paper || self.live.dry_run => {
                Some("live trading is armed for the paper endpoint or as a dry run. Use the demo route, or arm for real money".into())
            }
            // An exit needs the arm and nothing more.
            _ if buy && !self.hand.live_on.contains(&m.venue) => {
                Some(format!("real orders by hand are off for this venue. Switch them on by typing {HAND_PHRASE}"))
            }
            _ => None,
        };
        let bad = bad.or_else(|| self.hand_elsewhere(book, m));
        p.check("Account", bad, if demo { "demo account connected" } else { "armed for real money" });
        if m.venue == Venue::Alpaca && buy && !waits_here {
            p.check("Trading hours", self.live_block_reason_for(m), "open");
        }
        let after_stop = self.hand.saved.held.iter().any(|t| t.after_stop.is_some() && t.request.key() == key);
        let stop = self.stop_out(key).map(|(_, f)| f.hand.as_ref().is_some_and(|h| h.blind_ms > h.seen_ms));
        let busy = if self.in_flight_markets.contains(key) && stop.is_none() || after_stop && !self.hand.firing {
            Some("an order of yours in this market is still open. Cancel it or wait for it".into())
        } else if stop == Some(true) {
            Some("Chartaurus cannot read your stop at the exchange right now, and it holds the coins. Remove the stop first".into())
        } else if self.backing_off(m, demo, book) {
            Some("the exchange turned an order in this market away a moment ago; Chartaurus waits before it asks again".into())
        } else if self.opposite_order_elsewhere(book, m, r.side, demo, basis).is_some() {
            Some("another part of Chartaurus has an order on the other side of this market open. Try again when it is done".into())
        } else {
            None
        };
        // A stop order is only sent later and meets this check again then.
        if !waits_here {
            p.check("No order in the way", busy, "free");
            if stop == Some(false) {
                p.warnings.push(if r.kind == TicketKind::Limit {
                    "Your stop at the exchange is taken back for this order. While this limit order waits there, Chartaurus watches the stop itself, and that only works while Chartaurus runs.".into()
                } else {
                    "Your stop at the exchange is taken back first, then this order goes out. That takes a few seconds. For what you still hold afterwards the stop goes back.".to_string()
                });
            }
        }
        if r.route == TicketRoute::Live && buy {
            let rights = self.hand.rights.get(&m.venue).and_then(|x| x.0);
            let bad = match rights.and_then(|x| x.withdraw) {
                Some(true) => Some("this API key may withdraw or transfer money. Make a new key without that right and connect it".to_string()),
                Some(false) => rights
                    .and_then(|x| x.trade)
                    .filter(|t| !t)
                    .map(|_| "this API key may not trade. Make one with the right to trade".to_string()),
                None => {
                    p.needs_key_consent = true;
                    (!r.accept_unchecked_key).then(|| {
                        "Chartaurus could not check whether this API key may withdraw money. Look at the exchange, then tick the box".to_string()
                    })
                }
            };
            let ok = if p.needs_key_consent { "not checked, you confirmed it" } else { "may trade, may not withdraw" };
            p.check("API key", bad, ok);
        }
    }

    fn ticket_check_money(&self, r: &TicketRequest, venue: Venue, now: i64, money: Money, p: &mut TicketPreview) {
        let live = r.route == TicketRoute::Live;
        if live {
            let l = self.hand.saved.limits;
            let spent = self.hand_spent_today();
            let bad = if p.total > l.per_order_usd {
                Some(format!("${:.2} is over your limit of ${} per order", p.total, l.per_order_usd))
            } else if spent + p.total > l.per_day_usd {
                Some(format!("you bought for ${spent:.2} by hand today; with this order it is over your limit of ${} per day", l.per_day_usd))
            } else {
                None
            };
            p.check("Your limits", bad, format!("${spent:.2} of ${} used today", l.per_day_usd));
        }
        let read = if r.route == TicketRoute::Paper {
            Some((self.cash.max(0.0), now))
        } else {
            self.hand.cash.get(&(venue, !live)).map(|&(c, at)| {
                let own = if r.currency == Currency::Eur { c.eur } else { c.usd };
                ((own - self.hand_reserved(venue, !live, at, r.currency)).max(0.0) * money.rate, at)
            })
        };
        let fresh = read.filter(|(_, at)| now - at <= CASH_MS).map(|c| c.0);
        p.free_cash = fresh;
        let total = p.total;
        let bad = match fresh {
            Some(c) if c < total => {
                let other = self.other_money(r, venue, total);
                Some(format!("{} is free in the account, the order needs {}{other}", money.text(c), money.text(total)))
            }
            Some(_) => None,
            None => Some("the free cash in the account could not be read just now".into()),
        };
        p.check("Free cash", bad, "enough");
        if let Some(c) = fresh.filter(|c| *c > 0.0 && total > c * 0.25) {
            p.warnings.push(format!("This order takes {:.0}% of the free cash in this account.", total / c * 100.0));
        }
    }

    /// The account holds enough of the other money: say so, instead of
    /// leaving the user with a full account and a refused order.
    fn other_money(&self, r: &TicketRequest, venue: Venue, total: f64) -> String {
        let Some((c, _)) = self.hand.cash.get(&(venue, r.route != TicketRoute::Live)).filter(|_| r.route != TicketRoute::Paper) else {
            return String::new();
        };
        let rate = self.hand_rate(Currency::Eur);
        match r.currency {
            // Without a rate yet, one to one is close enough to give the hint.
            Currency::Usd if venue == Venue::Crypto && c.eur * rate.max(1.0) >= total => {
                format!(". There are €{:.2} in it: switch this order to euros to use them", c.eur)
            }
            // Most coins have no dollar pair at Bitvavo.
            Currency::Eur if c.usd >= total && !(r.route == TicketRoute::Live && self.crypto_venue == CostVenue::Bitvavo) => format!(". There are ${:.2} in it: switch this order to dollars to use them", c.usd),
            _ => String::new(),
        }
    }

    // ── sending ─────────────────────────────────────────────────────────────

    /// Route a checked order. Only called right after [`Engine::ticket_check`]
    /// passed, under the same lock.
    fn hand_send(&mut self, r: &TicketRequest, qty: f64, total: f64) -> Result<String, String> {
        let m = self.markets.iter().find(|m| m.id == r.market_id).cloned().ok_or("unknown market")?;
        // `RouteIntent::Live` simulates when nothing is armed. A hand order
        // that says real money must never turn into that.
        if r.route == TicketRoute::Live && !self.live_routable(m.venue) {
            return Err("live trading is not armed for this venue".into());
        }
        let book = r.book();
        let key = pos_key(book, &m.id);
        if r.side == Side::Buy && r.route != TicketRoute::Paper {
            let at = self.hand_account(&m, r.route == TicketRoute::Demo);
            self.hand.saved.accounts.insert(key.clone(), at);
        }
        // A practice order fills right here; one at a venue brings its levels
        // along and puts them on with its first fill.
        let levels = (r.side == Side::Buy).then(|| typed_levels(r));
        let had_levels = self.hand.saved.levels.get(&key).copied();
        let had_parts = self.hand.saved.parts.get(&key).cloned();
        if let Some(l) = levels.filter(|_| r.route == TicketRoute::Paper) {
            self.hand_merge_levels(&key, l, &r.targets);
        }
        let limit = positive(r.price).filter(|_| r.kind == TicketKind::Limit);
        let idx = self.ensure_manual_strategy();
        let newest = self.orders.first().map(|o| o.id.clone());
        self.hand.next = (r.route != TicketRoute::Paper).then(|| HandOrder {
            limit,
            good_until: if limit.is_some() { self.now() + LIMIT_GOOD_MS } else { 0 },
            levels,
            targets: r.targets.clone(),
            ..HandOrder::default()
        });
        self.urgent_exit = r.side == Side::Sell && limit.is_none();
        self.route_fill_in(book, idx, &m, r.side, qty, m.price, r.route.intent(r.side));
        self.urgent_exit = false;
        self.hand.next = None;
        let sent = match self.orders.first().filter(|o| Some(&o.id) != newest.as_ref() && o.market_id == m.id) {
            Some(o) if o.status == OrderStatus::Rejected => Err(o.reject_reason.clone().unwrap_or_else(|| "refused".into())),
            Some(o) => Ok(o.id.clone()),
            None => Err("nothing was sent: another order is in the way, or the exchange asked for a pause. The journal says which".into()),
        };
        match &sent {
            Ok(id) if r.route == TicketRoute::Live && r.side == Side::Buy => {
                let (today, open) = (self.now() / 86_400_000, &self.inflight);
                self.hand.saved.spent.retain(|(ts, id, _)| ts / 86_400_000 == today || open.contains_key(id));
                self.hand.saved.spent.push((self.now(), id.clone(), total));
            }
            Err(_) if r.route == TicketRoute::Paper => {
                match had_parts {
                    Some(p) => self.hand.saved.parts.insert(key.clone(), p),
                    None => self.hand.saved.parts.remove(&key),
                };
                match had_levels {
                    Some(l) => self.hand.saved.levels.insert(key, l),
                    None => self.hand.saved.levels.remove(&key),
                };
            }
            _ => {}
        }
        if let (Ok(id), Side::Buy) = (&sent, r.side) {
            self.day_note_buy(r.route, id);
        }
        sent
    }

    /// The venue will not say any more what became of this order. It is
    /// closed here, still counts against the day, and is not sent again.
    pub(super) fn hand_lost(&mut self, id: &str, why: &str) {
        self.hand_mark_unclear(id);
        let reason = format!("status unknown: {why}. Check your orders at the exchange; a fill there is not in Chartaurus's books");
        self.close_unacknowledged(id, &reason, JournalKind::Risk);
    }

    pub(super) fn hand_mark_unclear(&mut self, id: &str) {
        self.hand_stop_lost(id);
        let u = &mut self.hand.saved.unclear;
        if !u.iter().any(|x| x == id) {
            if u.len() >= MAX_UNCLEAR {
                u.remove(0);
            }
            u.push(id.to_string());
        }
    }

    /// A real buy by hand filled just now: it counts against the day of its
    /// fill, not the day it was placed.
    pub(super) fn hand_note_spent_now(&mut self, id: &str) {
        let now = self.now();
        if let Some(s) = self.hand.saved.spent.iter_mut().find(|s| s.1 == id) {
            s.0 = now;
        }
    }

    /// Real buys by hand today, in USD, fees included. One from yesterday
    /// that is still open counts too: it can fill today. An order only stops
    /// counting when the venue said that nothing filled.
    fn hand_spent_today(&self) -> f64 {
        let today = self.now() / 86_400_000;
        self.hand
            .saved
            .spent
            .iter()
            .filter(|(ts, id, _)| ts / 86_400_000 == today || self.inflight.contains_key(id))
            .filter(|(_, id, _)| {
                self.hand.saved.unclear.contains(id)
                    || !self
                    .orders
                    .iter()
                    .any(|o| &o.id == id && o.filled_qty <= 0.0 && matches!(o.status, OrderStatus::Rejected | OrderStatus::Cancelled))
            })
            // `sum` of nothing is -0.0, which reads as a loss.
            .fold(0.0, |a, s| a + s.2)
    }

    /// Once per tick: held orders whose price came go out, and the kill
    /// switch takes open buys down.
    pub(super) fn hand_tick(&mut self) {
        if self.limits.kill_switch {
            self.hand_cancel_resting(None, None, Some(Side::Buy), "the kill switch is on");
            while let Some(i) = self.hand.saved.held.iter().position(|t| t.request.side == Side::Buy) {
                self.hand_drop(i, "the kill switch is on");
            }
        }
        self.day_tick();
        self.hand_write_off_dust();
        let now = self.now();
        self.hand_check_accounts(now);
        if !self.hand.saved.held.is_empty() {
            self.hand_follow_stops();
            self.hand_fire_due(now);
        }
        self.hand_keep_stops(now);
    }

    /// Market, low and high of the hand orders that wait here for their price
    /// (see [`Engine::stream_levels`]).
    pub(super) fn hand_levels_waiting(&self) -> impl Iterator<Item = (&str, f64, f64)> {
        self.hand.saved.held.iter().filter(|t| t.out.is_none() && t.after_stop.is_none() && !is_euro_book(t.request.book())).filter_map(|t| {
            let r = &t.request;
            let at = r.price.filter(|p| *p > 0.0)?;
            Some(match (r.kind, r.side) {
                (TicketKind::Stop, Side::Buy) | (TicketKind::Limit, Side::Sell) => (r.market_id.as_str(), 0.0, at),
                _ => (r.market_id.as_str(), at, f64::INFINITY),
            })
        })
    }

    fn hand_fire_due(&mut self, now: i64) {
        let due: Vec<String> = self
            .hand
            .saved
            .held
            .iter()
            .filter(|t| t.out.is_none())
            .filter(|t| {
                if t.after_stop.is_some() {
                    return true;
                }
                let r = &t.request;
                let Some(m) = self.markets.iter().find(|m| m.id == r.market_id) else { return false };
                if self.exit_price_stale(&m.id, now).is_some() || m.price <= 0.0 {
                    return false;
                }
                let at = r.price.unwrap_or(0.0);
                let price = self.hand_price(r.book(), &m.id);
                if price <= 0.0 {
                    return false;
                }
                match (r.kind, r.side) {
                    (TicketKind::Stop, Side::Buy) | (TicketKind::Limit, Side::Sell) => price >= at,
                    _ => price <= at,
                }
            })
            .map(|t| t.id.clone())
            .collect();
        for id in due {
            self.hand_fire(&id, now);
        }
    }

    /// Say once an hour that open hand orders are at an exchange Chartaurus is not
    /// connected to, and forget where closed positions were bought.
    fn hand_check_accounts(&mut self, now: i64) {
        if !self.hand.saved.accounts.is_empty() {
            let (positions, open) = (&self.positions, &self.in_flight_markets);
            self.hand.saved.accounts.retain(|k, _| positions.contains_key(k) || open.contains(k));
        }
        self.euro_tidy();
        let at = self.inflight.values().filter(|f| f.hand.is_some()).find_map(|f| self.order_elsewhere(f));
        let Some(at) = at else { return };
        let key = "hand-elsewhere".to_string();
        if self.live_warned_at.get(&key).is_none_or(|&t| now - t >= 3_600_000) {
            self.live_warned_at.insert(key, now);
            let why = format!(
                "An order placed by hand is still at {}, and Chartaurus is connected to another exchange now. It can neither follow nor \
                 cancel it until {} is connected again",
                at.id(),
                at.id()
            );
            self.log(JournalKind::Risk, why, Some("manual".into()), None);
        }
    }

    /// What became of stop sells that went out: a filled one is done, a
    /// refused or partly filled one waits on with the rest.
    fn hand_follow_stops(&mut self) {
        for i in (0..self.hand.saved.held.len()).rev() {
            let t = &self.hand.saved.held[i];
            let Some(out) = t.out.clone().filter(|o| !self.inflight.contains_key(o)) else { continue };
            if self.hand.saved.unclear.contains(&out) {
                self.hand_drop(i, "the exchange never said whether its order went through. Look there before you place a new stop");
                continue;
            }
            let order = self.orders.iter().find(|o| o.id == out);
            if order.is_none() {
                // A stop that came back from the exchange with nothing sold.
                self.hand.saved.held[i].out = None;
                continue;
            }
            let got = order.map_or(0.0, |o| o.filled_qty);
            let left = t.qty - got;
            let price = self.price_of(&t.request.market_id);
            // All of it was sold, less what rounding to the exchange's steps left.
            let done = order.is_some_and(|o| o.status == OrderStatus::Filled) && left * price < 1.0;
            if done || left <= 1e-9 || left * price < DUST_USD {
                self.hand.saved.held.remove(i);
                continue;
            }
            let why = order.and_then(|o| o.reject_reason.clone()).unwrap_or_else(|| "it ended early".into());
            let (word, symbol, market) = (t.request.route.word(), t.symbol.clone(), t.request.market_id.clone());
            let t = &mut self.hand.saved.held[i];
            t.out = None;
            t.qty = left;
            self.log(
                JournalKind::Risk,
                format!("{word} stop sell of {symbol}: {got} sold, {left} not ({why}). The stop stays on for the rest"),
                Some("manual".into()),
                Some(market),
            );
        }
    }

    /// What a "sell all" rounded down to the venue's decimals leaves behind is
    /// under a cent and cannot be sold. It is written off, with its stop and
    /// target, once no order of the position is open any more.
    fn hand_write_off_dust(&mut self) {
        let dust = |(key, p): (&String, &PositionInternal)| {
            let price = || self.markets.iter().find(|m| m.id == p.market).map_or(0.0, |m| m.price);
            let small = is_hand_book(&p.book) && !self.in_flight_markets.contains(key) && {
                let value = p.qty.abs() * price();
                value > 0.0 && value < DUST_USD
            };
            small.then(|| key.clone())
        };
        let keys: Vec<String> = self.positions.iter().filter_map(dust).collect();
        for key in keys {
            self.close_position(&key, "rounding");
            self.hand_apply_levels(&key);
        }
    }

    fn hand_fire(&mut self, id: &str, now: i64) {
        let Some(i) = self.hand.saved.held.iter().position(|t| t.id == id) else { return };
        if self.hand.saved.held[i].due_ms == 0 {
            self.hand.saved.held[i].due_ms = now;
        }
        let t = self.hand.saved.held[i].clone();
        let stop_key = t.request.key();
        if t.after_stop.is_some() {
            // Also after a restart: an old confirmation does not count.
            if now - t.created_ms > super::stops::BACK_MS {
                return self.hand_drop(i, "the exchange has not confirmed in time that your stop there is taken back, so nothing was sent");
            }
            if self.stop_out(&stop_key).is_some() {
                return;
            }
        } else if self.hand_stops_resting().get(&stop_key) == Some(&super::stops::Resting::AndNothingSells) {
            return; // the higher stop at the exchange is all there is right now
        }
        // The cash is read when the order is due, not all day long.
        let reads = self.hand_reads(&t.request).1;
        if (reads.cash || reads.quote && t.request.side == Side::Buy && t.request.route != TicketRoute::Paper) && now - t.due_ms < 30_000 {
            return;
        }
        let mut r = t.request.clone();
        let paper_limit = r.kind == TicketKind::Limit && r.route == TicketRoute::Paper;
        if r.kind == TicketKind::Stop {
            r.kind = TicketKind::Market;
            r.price = None;
        }
        r.notional = None;
        // A sell closes what is still there.
        let held = self.positions.get(&r.key()).map_or(0.0, |p| p.qty);
        if r.side == Side::Sell && held <= 0.0 {
            return self.hand_drop(i, "there is nothing left to sell");
        }
        r.qty = Some(if r.side == Side::Sell { t.qty.min(held) } else { t.qty });
        let demo = r.route == TicketRoute::Demo;
        // A limit of the user's own rests in the way of this stop. It is
        // cancelled first; the stop goes out once that is done.
        if r.side == Side::Sell && t.after_stop.is_none() && r.route != TicketRoute::Paper {
            let key = r.key();
            let resting = |f: &InFlight| f.hand.as_ref().is_some_and(HandOrder::rests) && pos_key(&f.book, &f.market_id) == key;
            if self.inflight.values().any(resting) {
                return self.hand_stand_down(r.book(), &r.market_id, demo, "the price of your stop came");
            }
        }
        self.hand.firing = true;
        let p = self.ticket_check(&r);
        self.hand.firing = false;
        let ran = t.after_stop.is_some_and(|at| r.side == Side::Buy && (p.price / at - 1.0).abs() > MAX_MOVE);
        let account = self.markets.iter().find(|m| m.id == r.market_id).map(|m| self.hand_account(m, demo));
        let moved = t.account.filter(|a| Some(*a) != account);
        let sent = match p.blocked {
            _ if moved.is_some() => {
                Err(format!("it was placed for {}, and Chartaurus is connected to another exchange now", moved.map_or("", |a| a.id())))
            }
            Some(why) => Err(why),
            None if ran => Err("the price moved too far while the stop came back".into()),
            None if paper_limit => Ok(self.hand_fill_paper_limit(&t, p.qty, now)),
            None => self.hand_send(&r, p.qty, p.total * self.hand_rate(r.currency)),
        };
        match sent {
            Ok(order) => {
                let waits_on = r.side == Side::Sell && r.route != TicketRoute::Paper && t.after_stop.is_none();
                match self.hand.saved.held.iter().position(|x| x.id == id) {
                    Some(i) if waits_on => self.hand.saved.held[i].out = Some(order.clone()),
                    Some(i) => {
                        self.hand.saved.held.remove(i);
                    }
                    None => {}
                }
                self.log(
                    JournalKind::Order,
                    format!(
                        "By hand, {}: {}, order {order} went out",
                        r.route.word(),
                        if t.after_stop.is_some() { format!("the stop of {} is back from the exchange", t.symbol) } else { format!("the price for {} came", t.symbol) }
                    ),
                    Some("manual".into()),
                    Some(r.market_id),
                );
            }
            // A sell keeps trying: a position nobody closes is the worse end.
            Err(why) if r.side == Side::Sell && t.after_stop.is_none() => {
                let key = format!("hold:{id}");
                if self.live_warned_at.get(&key).is_none_or(|&at| now - at >= 60_000) {
                    self.live_warned_at.insert(key, now);
                    self.log(
                        JournalKind::Risk,
                        format!("{} stop sell of {} is due but cannot go out yet: {why}", r.route.word(), t.symbol),
                        Some("manual".into()),
                        Some(r.market_id),
                    );
                }
            }
            Err(why) => {
                if let Some(i) = self.hand.saved.held.iter().position(|x| x.id == id) {
                    self.hand_drop(i, &format!("it was due but not sent: {why}"));
                }
            }
        }
    }

    /// A practice limit that had to wait fills at its own price, never
    /// better, at the maker fee. One that crossed when it was placed pays
    /// the spread and the taker fee, up to its limit.
    fn hand_fill_paper_limit(&mut self, t: &HeldTicket, qty: f64, now: i64) -> String {
        let r = &t.request;
        let limit = r.price.unwrap_or(0.0) * self.hand_rate(r.currency);
        let Some(m) = self.markets.iter().find(|m| m.id == r.market_id).cloned() else { return String::new() };
        let cost = self.exec_cost(&m, r.side);
        let at_once = now - t.created_ms < 3_000;
        let (px, bps) = if at_once {
            let f = paper_fill_detail(&cost, m.kind, r.side, qty, m.price).price;
            (if r.side == Side::Buy { f.min(limit) } else { f.max(limit) }, cost.model.taker_bps)
        } else {
            (limit, cost.model.maker_bps)
        };
        let fee = px * qty * bps / 10_000.0;
        let key = r.key();
        if r.side == Side::Buy {
            self.hand_merge_levels(&key, typed_levels(r), &r.targets);
        }
        let idx = self.ensure_manual_strategy();
        self.settle_fill_on(r.book(), idx, &m, r.side, qty, px, fee, px, false, false, true);
        let Some(o) = self.orders.first_mut() else { return String::new() };
        o.order_type = OrderType::Limit;
        o.limit_price = Some(limit);
        o.route = FillRoute::Paper;
        o.fee = Some(fee);
        let id = o.id.clone();
        if r.side == Side::Buy {
            self.day_note_buy(TicketRoute::Paper, &id);
        }
        id
    }

    pub(super) fn hand_drop(&mut self, i: usize, why: &str) {
        let t = self.hand.saved.held.remove(i);
        let real = t.request.route == TicketRoute::Live;
        self.log(
            if real { JournalKind::Risk } else { JournalKind::Order },
            format!("By hand, {}: the waiting {:?} order for {} is gone: {why}", t.request.route.word(), t.request.side, t.symbol),
            Some("manual".into()),
            Some(t.request.market_id),
        );
    }

    /// A real buy never waits across a disarm: it would go out on an arm
    /// made for something else.
    fn hand_drop_live_buys(&mut self, venue: Option<Venue>, why: &str) {
        let of: HashSet<String> =
            self.markets.iter().filter(|m| venue.is_none_or(|v| m.venue == v)).map(|m| m.id.clone()).collect();
        while let Some(i) = self.hand.saved.held.iter().position(|t| {
            t.request.route == TicketRoute::Live && t.request.side == Side::Buy && of.contains(&t.request.market_id)
        }) {
            self.hand_drop(i, why);
        }
    }

    /// Every buy of one account that has not filled yet.
    pub(super) fn hand_take_back_buys(&mut self, route: TicketRoute, why: &str) {
        if route != TicketRoute::Paper {
            self.hand_cancel_resting(None, Some(route == TicketRoute::Demo), Some(Side::Buy), why);
        }
        while let Some(i) = self.hand.saved.held.iter().position(|t| t.request.route == route && t.request.side == Side::Buy) {
            self.hand_drop(i, why);
        }
    }

    /// Ask for the cancellation of hand orders resting at a venue.
    fn hand_cancel_resting(&mut self, market: Option<&str>, demo: Option<bool>, side: Option<Side>, why: &str) {
        for f in self.inflight.values_mut() {
            if market.is_some_and(|m| m != f.market_id) || demo.is_some_and(|d| d != f.demo) || side.is_some_and(|s| s != f.side) {
                continue;
            }
            if let Some(h) = f.hand.as_mut().filter(|h| h.rests()) {
                h.cancel.get_or_insert_with(|| why.into());
            }
        }
    }

    // ── hooks in the engine ─────────────────────────────────────────────────

    /// An exit of `book` needs this market: hand orders resting there in the
    /// same account make way. A stop only for its own book; it is in nobody
    /// else's way.
    pub(super) fn hand_stand_down(&mut self, book: &str, market: &str, demo: bool, why: &str) {
        self.hand_make_way(book, true, market, demo, why);
    }

    /// [`Engine::hand_stand_down`], with the book's own stop left in place on
    /// request. The euro pair is a market of its own there, so orders in the
    /// other currency are in nobody's way.
    pub(super) fn hand_make_way(&mut self, book: &str, own_stop: bool, market: &str, demo: bool, why: &str) {
        let mut any = false;
        let euro = is_euro_book(book);
        for f in self.inflight.values_mut().filter(|f| f.market_id == market && f.demo == demo && f.euro.is_some() == euro) {
            let stops = own_stop && f.book == book;
            if let Some(h) = f.hand.as_mut().filter(|h| h.rests() && h.cancel.is_none() && (h.stop.is_none() || stops)) {
                h.cancel = Some(why.into());
                any = true;
            }
        }
        if any {
            self.log(
                JournalKind::Order,
                format!("Your order that rests at the exchange in {market} is taken back: {why}"),
                Some("manual".into()),
                Some(market.into()),
            );
        }
    }

    /// A buy is filling: what was typed with it replaces that field of the
    /// position it adds to, and a field left empty keeps what is there. A new
    /// position starts with exactly what was typed.
    pub(super) fn hand_merge_levels(&mut self, key: &str, typed: (f64, f64), targets: &[TargetPart]) {
        let old = if self.positions.contains_key(key) {
            self.hand.saved.levels.get(key).copied().unwrap_or_default()
        } else {
            self.hand.saved.alone.remove(key);
            self.hand_put_parts(key, &[]);
            (0.0, 0.0)
        };
        let mut new = merged(old, typed);
        if !targets.is_empty() {
            self.hand_put_parts(key, targets);
            new.1 = 0.0;
        } else if typed.1 > 0.0 {
            self.hand_put_parts(key, &[]);
        }
        if new == (0.0, 0.0) {
            self.hand.saved.levels.remove(key);
        } else {
            self.hand.saved.levels.insert(key.to_string(), new);
        }
    }

    /// Put the user's stop and target on a hand position after a fill, or
    /// forget them once it is closed.
    pub(super) fn hand_apply_levels(&mut self, key: &str) {
        let Some(p) = self.positions.get_mut(key) else {
            self.hand.saved.levels.remove(key);
            self.hand.saved.alone.remove(key);
            self.hand_put_parts(key, &[]);
            return;
        };
        let (stop, target) = self.hand.saved.levels.get(key).copied().unwrap_or_default();
        // The nearest of several wakes the check; what it sells is decided there.
        let target = self.hand.saved.parts.get(key).and_then(|p| p.list.first()).map_or(target, |t| t.price);
        // The levels are in the money of the book, the position in dollars.
        let rate = if is_euro_book(&p.book) { self.hand.saved.euro.rate() } else { 1.0 };
        p.stop = stop * rate;
        p.target = target * rate;
    }

    /// The arm changed: real hand orders stay on only where it still routes
    /// real money.
    pub(super) fn hand_after_arm(&mut self) {
        for v in self.hand.live_on.clone() {
            if !self.live_routable(v) || self.live.paper || self.live.dry_run {
                let _ = self.hand_set_live(v, false, "");
            }
        }
        if !self.live.armed {
            self.hand_drop_live_buys(None, "live trading was disarmed");
            let resting = |stop: bool| self.inflight.values().filter(|f| !f.demo && f.hand.as_ref().is_some_and(|h| h.rests() && h.stop.is_some() == stop)).count();
            let (n, stops) = (resting(false), resting(true));
            if stops > 0 {
                self.log(
                    JournalKind::Risk,
                    format!(
                        "{stops} stop(s) of positions bought by hand rest at the exchange and still work there. Disarmed, Chartaurus cannot put a \
                         new one there or sell anything itself"
                    ),
                    None,
                    None,
                );
            }
            if n > 0 {
                self.log(
                    JournalKind::Risk,
                    format!("{n} limit order(s) placed by hand still rest at the exchange. Disarming does not cancel them; cancel them on the Orders page"),
                    None,
                    None,
                );
            }
        }
    }

    pub(super) fn hand_saved(&self) -> HandSaved {
        self.hand.saved.clone()
    }

    pub(super) fn hand_restore(&mut self, s: HandSaved) {
        self.hand.saved = s;
        self.hand_drop_live_buys(None, "Chartaurus was restarted, and real hand trading is off after a restart");
    }

    pub(super) fn hand_status(&self) -> HandStatus {
        let route = |f: &InFlight| if f.demo { TicketRoute::Demo } else { TicketRoute::Live };
        let mut resting: Vec<RestingTicket> = self
            .inflight
            .iter()
            .filter_map(|(id, f)| {
                let h = f.hand.as_ref().filter(|h| h.stop.is_none())?;
                Some(RestingTicket {
                    id: id.clone(),
                    market_id: f.market_id.clone(),
                    symbol: f.symbol.clone(),
                    side: f.side,
                    route: route(f),
                    qty: f.qty,
                    filled_qty: f.booked_qty,
                    limit: h.limit,
                    good_until_ms: h.good_until,
                    cancelling: h.cancel.is_some() || f.cancel_sent,
                    unclear: f.lookup,
                    elsewhere: self.order_elsewhere(f).map(|v| v.id().to_string()),
                })
            })
            .collect();
        resting.sort_by(|a, b| a.id.cmp(&b.id));
        let mut live_on: Vec<Venue> = self.hand.live_on.iter().copied().collect();
        live_on.sort_by_key(|v| format!("{v:?}"));
        let several = |k: &String| self.hand.saved.parts.get(k).map(|p| p.list.clone()).unwrap_or_default();
        let only = self.hand.saved.parts.keys().filter(|k| !self.hand.saved.levels.contains_key(*k)).map(|k| (k, (0.0, 0.0)));
        let mut levels: Vec<HandLevels> = self
            .hand
            .saved
            .levels
            .iter()
            .map(|(k, l)| (k, *l))
            .chain(only)
            .filter(|(k, _)| self.positions.contains_key(*k))
            .map(|(k, l)| HandLevels { key: k.clone(), stop_loss: l.0, take_profit: l.1, targets: several(k) })
            .collect();
        levels.sort_by(|a, b| a.key.cmp(&b.key));
        HandStatus {
            limits: self.hand.saved.limits,
            spent_today_usd: self.hand_spent_today(),
            live_on,
            held: self.hand.saved.held.clone(),
            resting,
            levels,
            stops: self.hand_stops(),
            stops_here: self.hand.saved.stops_here,
            euro: self.euro_status(),
            drafts: self.drafts_waiting(),
            day: self.day_status(),
        }
    }
}

/// The stop-loss and target typed with an order, 0 where none was.
fn typed_levels(r: &TicketRequest) -> (f64, f64) {
    (positive(r.stop_loss).unwrap_or(0.0), positive(r.take_profit).unwrap_or(0.0))
}

/// Each field on its own: the new one where there is one.
fn merged(old: (f64, f64), new: (f64, f64)) -> (f64, f64) {
    let one = |old: f64, new: f64| if new > 0.0 { new } else { old };
    (one(old.0, new.0), one(old.1, new.1))
}

/// Stop below, target above: the order of a long position.
fn level_error(c: Currency, entry: f64, stop: Option<f64>, target: Option<f64>) -> Option<String> {
    if stop.is_some_and(|s| s >= entry) {
        return Some(format!("the stop-loss must be below {}", c.price(entry)));
    }
    if target.is_some_and(|t| t <= entry) {
        return Some(format!("the target must be above {}", c.price(entry)));
    }
    None
}

/// What buying more does to the stop-loss and target of the position: they
/// belong to all of it, so the old values and the new ones are both named.
fn add_words(c: Currency, old: (f64, f64), typed: (f64, f64)) -> Option<String> {
    let new = merged(old, typed);
    let part = |name: &str, old: f64, new: f64| match (old > 0.0, new > 0.0) {
        (_, false) => None,
        (false, true) => Some(format!("{name} {} (none before)", c.price(new))),
        (true, _) if old == new => Some(format!("{name} stays at {}", c.price(new))),
        _ => Some(format!("{name} {} becomes {}", c.price(old), c.price(new))),
    };
    let parts: Vec<String> = [part("stop-loss", old.0, new.0), part("target", old.1, new.1)].into_iter().flatten().collect();
    (!parts.is_empty()).then(|| format!("You already hold this. Once this buy fills, for the whole position: {}.", parts.join(", ")))
}
