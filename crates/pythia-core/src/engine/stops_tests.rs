//! Stops at the exchange, against a small stand-in for one that holds coins,
//! keeps stops, fills orders and can lose answers. It notes whenever more was
//! offered for sale than the account has.

use super::parts::TargetPart;
use super::stops::*;
use super::ticket::*;
use super::euro::{Currency, HandCash, PairQuote};
use super::*;
use crate::connectors::{BrokerOrder, ConnectorError, Environment, KeyRights, MarketConnector, OrderRequest, SizeRules};
use crate::execution::{self, ConnectorSource};
use std::sync::{Arc, Mutex};

const BTC: &str = "crypto:BTC/USD";

#[derive(Default)]
pub(super) struct Book {
    price: f64,
    /// Dollars per euro, when the price is the euro pair's.
    rate: Option<f64>,
    pub coins: f64,
    pub orders: Vec<(BrokerOrder, OrderRequest)>,
    /// More was sold, or offered at once, than was there.
    too_much: bool,
    /// The next stop is refused.
    refuse_stops: bool,
    /// The next stop does not get there.
    hiccup: bool,
    /// Every stop with a target is refused.
    refuse_pairs: bool,
    /// At a target only half is sold, and that ends the stop (Coinbase).
    thin: bool,
    /// The next order arrives, its answer does not.
    pub lose_answer: bool,
    /// Orders at the market stay open for now.
    pub slow: bool,
    /// The next sale at the market is refused.
    pub refuse_sale: bool,
    /// The next sale at the market ends after this share of it.
    pub cut: f64,
    /// Amounts are counted in this.
    pub step: f64,
    /// A stop does not go off.
    pub asleep: bool,
    /// Reading any order fails for good.
    pub blind: bool,
    /// The key is refused when an order is looked for or read.
    locked_out: bool,
    /// How much of a stop is sold before the cancel arrives.
    pub sold_before_cancel: f64,
}

impl Book {
    pub fn open(&self) -> impl Iterator<Item = &(BrokerOrder, OrderRequest)> {
        self.orders.iter().filter(|o| !o.0.status.is_terminal())
    }
    pub fn stops(&self) -> Vec<(f64, f64)> {
        self.open().filter_map(|o| Some((o.1.stop_price?, o.1.qty))).collect()
    }
    /// (stop, target, amount) of every pair that rests.
    pub fn pairs(&self) -> Vec<(f64, f64, f64)> {
        self.open().filter_map(|o| Some((o.1.stop_price?, o.1.target_price?, o.1.qty))).collect()
    }
    /// Sells that are not a stop.
    pub fn sales(&self) -> usize {
        self.orders.iter().filter(|o| o.1.side == Side::Sell && o.1.stop_price.is_none()).count()
    }
    /// The price of the pair an order is for.
    fn price_for(&self, symbol: &str) -> f64 {
        self.price * self.rate.filter(|_| symbol.ends_with("/USD")).unwrap_or(1.0)
    }
    fn fill(&mut self, i: usize, qty: f64) {
        let price = self.price_for(&self.orders[i].1.symbol);
        let (o, r) = &mut self.orders[i];
        let qty = qty.min(r.qty - o.filled_qty);
        o.filled_qty += qty;
        o.avg_price = Some(price);
        o.status = if o.filled_qty >= r.qty - 1e-12 { BrokerOrderStatus::Filled } else { BrokerOrderStatus::PartiallyFilled };
        self.coins += if r.side == Side::Buy { qty } else { -qty };
        self.too_much |= self.coins < -1e-9;
    }
    fn go(&mut self, price: f64) {
        self.price = price;
        for i in 0..self.orders.len() {
            let (o, r) = &self.orders[i];
            let price = self.price_for(&r.symbol);
            if o.status.is_terminal() || self.asleep {
                continue;
            }
            let half = self.thin && r.target_price.is_some() && o.filled_qty > 0.0;
            if r.stop_price.is_some_and(|s| price <= s) && !half {
                self.fill(i, f64::MAX);
            } else if r.target_price.is_some_and(|t| price >= t) && !half {
                let part = if self.thin { r.qty / 2.0 } else { f64::MAX };
                self.fill(i, part);
            }
        }
    }
}

#[derive(Clone, Default)]
struct Mock(Arc<Mutex<Book>>);

#[async_trait::async_trait]
impl MarketConnector for Mock {
    fn venue(&self) -> Venue {
        Venue::Crypto
    }
    fn is_live_ready(&self) -> bool {
        true
    }
    fn takes_stops(&self) -> bool {
        true
    }
    fn takes_targets(&self) -> bool {
        true
    }
    async fn verify(&self) -> Result<String, ConnectorError> {
        Ok("mock".into())
    }
    async fn submit_order(&self, mut r: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
        let mut b = self.0.lock().unwrap();
        if b.step > 0.0 {
            r.qty = (r.qty / b.step + 1e-6).floor() * b.step;
        }
        let sale = r.side == Side::Sell && r.stop_price.is_none();
        if sale && std::mem::take(&mut b.refuse_sale) {
            return Err(ConnectorError::Rejected("not now".into()));
        }
        if r.stop_price.is_some() && std::mem::take(&mut b.refuse_stops) {
            return Err(ConnectorError::Rejected("no stops today".into()));
        }
        if r.stop_price.is_some() && std::mem::take(&mut b.hiccup) {
            return Err(ConnectorError::NotSent("no connection".into()));
        }
        if r.target_price.is_some() && b.refuse_pairs {
            return Err(ConnectorError::Rejected("no pairs here".into()));
        }
        if r.target_price.is_some_and(|t| t <= b.price_for(&r.symbol)) {
            return Err(ConnectorError::Rejected("the target is below the price".into()));
        }
        if r.stop_price.is_some_and(|s| s >= b.price_for(&r.symbol)) {
            return Err(ConnectorError::Rejected("the trigger is above the price".into()));
        }
        let offered: f64 = b.open().filter(|o| o.1.side == Side::Sell).map(|o| o.1.qty - o.0.filled_qty).sum();
        if r.side == Side::Sell && offered + r.qty > b.coins + 1e-9 {
            b.too_much = true;
        }
        let o = BrokerOrder::acknowledged(format!("v{}", b.orders.len()), r.client_order_id.clone());
        let now = r.stop_price.is_none() && r.limit_price.is_none();
        b.orders.push((o.clone(), r));
        if now && !b.slow {
            let i = b.orders.len() - 1;
            let cut = if sale { std::mem::take(&mut b.cut) } else { 0.0 };
            let part = if cut > 0.0 { b.orders[i].1.qty * cut } else { f64::MAX };
            b.fill(i, part);
            if cut > 0.0 {
                b.orders[i].0.status = BrokerOrderStatus::Canceled;
            }
        }
        if std::mem::take(&mut b.lose_answer) {
            return Err(ConnectorError::Network("timed out".into()));
        }
        Ok(o)
    }
    async fn order_status(&self, id: &str, _: &str) -> Result<BrokerOrder, ConnectorError> {
        let b = self.0.lock().unwrap();
        if b.locked_out {
            return Err(ConnectorError::Auth("this address is not on the list".into()));
        }
        if b.blind {
            return Err(ConnectorError::Rejected("no such order".into()));
        }
        b.orders.iter().find(|o| o.0.id == id).map(|o| o.0.clone()).ok_or_else(|| ConnectorError::Rejected("unknown".into()))
    }
    async fn cancel_order(&self, id: &str, _: &str) -> Result<(), ConnectorError> {
        let mut b = self.0.lock().unwrap();
        let i = b.orders.iter().position(|o| o.0.id == id).unwrap();
        if b.orders[i].0.status.is_terminal() || b.blind {
            return Err(ConnectorError::Rejected("already closed".into()));
        }
        let early = std::mem::take(&mut b.sold_before_cancel);
        if early > 0.0 {
            b.fill(i, early);
        }
        if !b.orders[i].0.status.is_terminal() {
            b.orders[i].0.status = BrokerOrderStatus::Canceled;
        }
        Ok(())
    }
    async fn order_by_client_id(&self, cid: &str, _: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
        let b = self.0.lock().unwrap();
        if b.locked_out {
            return Err(ConnectorError::Auth("this address is not on the list".into()));
        }
        Ok(b.orders.iter().find(|o| o.1.client_order_id.as_deref() == Some(cid)).map(|o| o.0.clone()))
    }
}

impl ConnectorSource for Mock {
    fn connector_for(&self, _: Venue, _: Environment, _: bool, _: bool) -> Result<Box<dyn MarketConnector>, String> {
        Ok(Box::new(self.clone()))
    }
    fn maker_venue(&self) -> Option<Box<dyn MarketConnector>> {
        None
    }
}

pub(super) struct Desk {
    pub e: Mutex<Engine>,
    v: Mock,
    pub route: TicketRoute,
    /// What the orders are paid in. The exchange's prices are in it too.
    currency: Currency,
    /// How far Chartaurus's converted price is from the exchange's own.
    pub skew: f64,
}

impl Desk {
    pub(super) fn new(route: TicketRoute) -> Desk {
        Desk::paid_in(route, Currency::Usd)
    }

    pub fn paid_in(route: TicketRoute, currency: Currency) -> Desk {
        let mut e = Engine::new();
        if route == TicketRoute::Demo {
            e.set_demo_venues([Venue::Crypto].into_iter().collect(), Some(CostVenue::Bybit), true);
        } else {
            e.fresh_crypto_prices_for_test();
            e.set_live(armed(true));
            e.note_hand_rights(Venue::Crypto, Some(KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(true) }), e.hand_stamp());
            e.hand_set_live(Venue::Crypto, true, HAND_PHRASE).unwrap();
        }
        if currency == Currency::Eur {
            e.note_euro_rate(1.10);
        }
        let d = Desk { e: Mutex::new(e), v: Mock::default(), route, currency, skew: 1.0 };
        d.book().rate = (currency == Currency::Eur).then_some(1.10);
        d.price(50_000.0);
        d.sizes(SizeRules { step: 1e-8, min_qty: 0.00006, min_value: 0.5 });
        d
    }

    /// What was slow goes through.
    pub fn release(&self) {
        let mut b = self.book();
        b.slow = false;
        for i in 0..b.orders.len() {
            if b.orders[i].1.stop_price.is_none() && !b.orders[i].0.status.is_terminal() {
                b.fill(i, f64::MAX);
            }
        }
    }

    /// The smallest order there, as the host reads it before a preview.
    pub fn sizes(&self, s: SizeRules) {
        let r = self.request(Side::Buy, TicketKind::Market, None);
        let mut e = self.eng();
        let stamp = e.hand_stamp();
        e.note_hand_sizes(&r, Some(s), stamp);
    }

    /// Chartaurus is closed and opened again.
    pub fn restart(&self) {
        let saved = serde_json::to_string(&self.eng().to_persisted()).unwrap();
        let mut back = Engine::new();
        back.apply_persisted(serde_json::from_str(&saved).unwrap());
        if self.route == TicketRoute::Demo {
            back.set_demo_venues([Venue::Crypto].into_iter().collect(), Some(CostVenue::Bybit), true);
        } else {
            back.set_live(armed(true));
        }
        *self.eng() = back;
        let price = self.book().price;
        self.quote(price);
    }

    pub fn eng(&self) -> std::sync::MutexGuard<'_, Engine> {
        self.e.lock().unwrap()
    }

    pub fn book(&self) -> std::sync::MutexGuard<'_, Book> {
        self.v.0.lock().unwrap()
    }

    pub fn key(&self) -> String {
        pos_key(self.route.book_in(self.currency), BTC)
    }

    pub fn held(&self) -> f64 {
        self.eng().positions.get(&self.key()).map_or(0.0, |p| p.qty)
    }

    /// The price moves, first at the exchange, then in Chartaurus.
    pub fn price(&self, p: f64) {
        self.book().go(p);
        self.quote(p);
    }

    pub fn market_price(&self) -> f64 {
        self.book().price
    }

    /// Only Chartaurus sees this price.
    pub fn quote(&self, p: f64) {
        let mut e = self.eng();
        e.fresh_crypto_prices_for_test();
        let rate = e.hand_rate(self.currency);
        e.markets.iter_mut().find(|m| m.id == BTC).unwrap().price = p * rate * self.skew;
        let stamp = e.hand_stamp();
        let demo = self.route == TicketRoute::Demo;
        let cash = match self.currency {
            Currency::Usd => HandCash { usd: 50_000.0, eur: 0.0 },
            Currency::Eur => HandCash { usd: 0.0, eur: 50_000.0 },
        };
        e.note_hand_cash(Venue::Crypto, demo, cash, stamp);
        e.note_hand_quote(demo, BTC, Some(PairQuote { bid: p, ask: p }));
    }

    pub fn request(&self, side: Side, kind: TicketKind, price: Option<f64>) -> TicketRequest {
        TicketRequest {
            market_id: BTC.into(),
            currency: self.currency,
            side,
            kind,
            route: self.route,
            qty: None,
            notional: (side == Side::Buy).then_some(90.0),
            price,
            stop_loss: None,
            take_profit: None,
            targets: Vec::new(),
            accept_unchecked_key: false,
        }
    }

    pub fn send(&self, r: TicketRequest) -> Result<TicketSent, String> {
        let mut e = self.eng();
        let p = e.ticket_preview(r);
        p.token.ok_or_else(|| p.blocked.unwrap()).and_then(|t| e.ticket_confirm(&t))
    }

    pub fn sell_all(&self) -> Result<TicketSent, String> {
        self.send(self.request(Side::Sell, TicketKind::Market, None))
    }

    /// One tick of the engine and one round with the exchange. Every resting
    /// order is due to be asked for.
    pub async fn turn(&self) {
        {
            let mut e = self.eng();
            e.check_position_exits();
            e.hand_tick();
            for f in e.inflight.values_mut() {
                if let Some(h) = f.hand.as_mut().filter(|h| h.rests()) {
                    h.seen_ms = (h.seen_ms - 61_000).max(0);
                    h.blind_ms = 0;
                    f.submitted_at -= 61_000;
                }
            }
        }
        execution::cycle_orders(&self.e, &self.v).await;
        assert!(!self.book().too_much, "more was offered for sale than is there");
    }

    pub async fn turns(&self, n: usize) {
        for _ in 0..n {
            self.turn().await;
        }
    }

    /// Bought, with a stop-loss that rests at the exchange.
    async fn with_stop(route: TicketRoute, stop: f64) -> Desk {
        Desk::with_stop_in(route, Currency::Usd, stop).await
    }

    pub async fn with_stop_in(route: TicketRoute, currency: Currency, stop: f64) -> Desk {
        let d = Desk::paid_in(route, currency);
        d.send(TicketRequest { stop_loss: Some(stop), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
        d.turns(3).await;
        let stops = d.book().stops();
        assert_eq!(stops.len(), 1, "one stop at the exchange");
        assert!(stops[0].0 == stop && (stops[0].1 - d.held()).abs() < 1e-12, "for the whole position");
        d
    }

    pub fn stop(&self) -> HandStop {
        self.eng().state().hand.stops[0].clone()
    }

    pub fn journal(&self, words: &str) -> bool {
        self.eng().journal.iter().any(|j| j.message.contains(words))
    }

    /// The books agree with the exchange and nothing is left over.
    pub fn flat(&self) {
        assert_eq!(self.held(), 0.0);
        assert!(self.book().coins.abs() < 1e-9 && self.book().open().count() == 0);
        let e = self.eng();
        assert!(e.inflight.is_empty() && e.in_flight_markets.is_empty() && e.state().hand.stops.is_empty());
    }
}

fn armed(on: bool) -> LiveConfig {
    LiveConfig { armed: on, paper: false, dry_run: false, venues: [Venue::Crypto].into_iter().collect(), ..LiveConfig::default() }
}

#[tokio::test]
async fn a_stop_rests_at_the_exchange_and_sells_there_once() {
    for route in [TicketRoute::Demo, TicketRoute::Live] {
        let d = Desk::with_stop(route, 49_000.0).await;
        let s = d.stop();
        assert_eq!((s.place, s.price, s.until_close), (StopPlace::Exchange, 49_000.0, false));
        d.price(49_500.0);
        d.turns(5).await;
        assert_eq!(d.book().orders.len(), 2, "the buy and one stop, nothing sent again");
        assert!(d.eng().state().hand.resting.is_empty(), "a stop is no limit order of the user's");

        d.price(48_950.0);
        d.turns(3).await;
        d.flat();
        assert_eq!(d.book().sales(), 0, "Chartaurus sent no sale of its own");
        assert!(d.journal("the exchange sold"));
    }
}

#[tokio::test]
async fn a_new_stop_is_looked_at_right_away_and_then_only_now_and_then() {
    let d = Desk::new(TicketRoute::Demo);
    d.send(TicketRequest { stop_loss: Some(49_000.0), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
    execution::cycle_orders(&d.e, &d.v).await;
    d.eng().hand_tick();
    execution::cycle_orders(&d.e, &d.v).await;
    assert_eq!(d.stop().place, StopPlace::Exchange, "said only once the exchange showed it");
    assert!(d.eng().live_polls().is_empty(), "far from its price it is left alone for a minute");
    d.quote(48_900.0);
    d.eng().inflight.values_mut().for_each(|f| {
        f.submitted_at -= 2_000;
        f.hand.as_mut().unwrap().seen_ms -= 2_000;
    });
    assert_eq!(d.eng().live_polls().len(), 1, "at its price every second");
}

#[tokio::test]
async fn practice_money_never_sends_a_stop() {
    let d = Desk::new(TicketRoute::Paper);
    d.send(TicketRequest { stop_loss: Some(49_000.0), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
    d.turns(3).await;
    assert!(d.held() > 0.0 && d.book().orders.is_empty());
    d.quote(48_900.0);
    d.turn().await;
    assert_eq!(d.held(), 0.0);
}

#[tokio::test]
async fn a_moved_stop_is_taken_back_before_the_new_one_goes_out() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.eng().hand_set_levels(&d.key(), Some(49_500.0), None).unwrap();
    d.turn().await;
    assert!(d.book().open().count() == 0, "first the old one goes");
    d.turns(2).await;
    assert_eq!(d.book().stops()[0].0, 49_500.0);
    d.eng().hand_set_levels(&d.key(), None, None).unwrap();
    d.turns(3).await;
    assert!(d.book().stops().is_empty() && d.held() > 0.0, "removed means removed");
}

#[tokio::test]
async fn an_order_of_the_users_waits_until_the_stop_is_back() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    let p = d.eng().ticket_preview(d.request(Side::Sell, TicketKind::Market, None));
    assert!(p.blocked.is_none() && p.warnings.iter().any(|w| w.contains("taken back first")), "{p:?}");
    let sent = d.sell_all().unwrap();
    assert!(sent.held && sent.after_stop);
    assert!(d.sell_all().unwrap_err().contains("still open"), "one at a time");
    d.turns(4).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn half_is_sold_and_the_stop_comes_back_for_the_rest() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    let half = d.held() / 2.0;
    d.send(TicketRequest { qty: Some(half), ..d.request(Side::Sell, TicketKind::Market, None) }).unwrap();
    d.turns(6).await;
    assert!((d.held() - half).abs() < 1e-9);
    let s = d.book().stops();
    assert!(s.len() == 1 && (s[0].1 - half).abs() < 1e-9, "{s:?}");
}

#[tokio::test]
async fn a_stop_that_sells_while_it_is_taken_back_leaves_nothing_to_sell_twice() {
    for part in [1.0, 0.4] {
        let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
        d.book().sold_before_cancel = d.held() * part;
        d.sell_all().unwrap();
        d.turns(5).await;
        d.flat();
        assert_eq!(d.book().sales(), usize::from(part < 1.0), "only the rest is sold");
    }
}

#[tokio::test]
async fn an_order_does_not_wait_for_ever() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.sell_all().unwrap();
    d.book().blind = true;
    d.eng().hand_tick();
    d.eng().advance_clock_for_test(BACK_MS + 1);
    d.quote(50_000.0);
    d.turn().await;
    assert!(d.eng().state().hand.held.is_empty() && d.book().sales() == 0);
    assert!(d.journal("has not confirmed in time"));
}

#[tokio::test]
async fn the_target_takes_the_stop_back_and_sells() {
    let d = Desk::new(TicketRoute::Demo);
    let r = d.request(Side::Buy, TicketKind::Market, None);
    d.send(TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..r }).unwrap();
    d.turns(3).await;
    assert_eq!(d.book().stops().len(), 1);
    d.price(52_100.0);
    d.turns(5).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

/// Bought at an exchange that keeps both (Kraken, the default), with a stop and a target.
async fn with_pair(currency: Currency) -> Desk {
    let d = Desk::paid_in(TicketRoute::Live, currency);
    let r = d.request(Side::Buy, TicketKind::Market, None);
    let p = d.eng().ticket_preview(TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..r.clone() });
    assert!(format!("{p:?}").contains("cancels the other"), "{p:?}");
    d.send(TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..r }).unwrap();
    d.turns(3).await;
    let pairs = d.book().pairs();
    assert!(pairs.len() == 1 && d.book().stops().len() == 1, "one order for both");
    assert!((pairs[0].0, pairs[0].1) == (49_000.0, 52_000.0) && (pairs[0].2 - d.held()).abs() < 1e-12);
    d
}

#[tokio::test]
async fn stop_and_target_rest_together_and_one_of_them_sells_once() {
    for currency in [Currency::Usd, Currency::Eur] {
        for end in [52_010.0, 48_950.0] {
            let d = with_pair(currency).await;
            let s = d.stop();
            assert_eq!((s.place, s.price, s.target, s.note), (StopPlace::Exchange, 49_000.0, Some(52_000.0), None));
            d.price(51_000.0);
            d.turns(5).await;
            assert_eq!(d.book().orders.len(), 2, "the buy and the pair, nothing sent again");
            d.price(end);
            d.turns(3).await;
            d.flat();
            assert_eq!(d.book().sales(), 0, "Chartaurus sent no sale of its own");
        }
    }
}

#[tokio::test]
async fn a_lost_answer_never_makes_a_second_pair() {
    let d = Desk::new(TicketRoute::Live);
    let r = d.request(Side::Buy, TicketKind::Market, None);
    d.send(TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..r }).unwrap();
    execution::cycle_orders(&d.e, &d.v).await;
    d.book().lose_answer = true;
    d.turn().await;
    // Nobody knows yet, and the price is at the target.
    d.quote(52_100.0);
    d.turns(4).await;
    assert_eq!(d.book().pairs().len(), 1);
    assert_eq!((d.stop().place, d.stop().target), (StopPlace::Exchange, Some(52_000.0)), "found again by its own id");
    let cid = d.book().orders[1].1.client_order_id.clone().unwrap();
    assert!(cid.ends_with('b'), "{cid}");
    d.price(52_100.0);
    d.turns(3).await;
    d.flat();
    assert_eq!(d.book().sales(), 0);
}

#[tokio::test]
async fn a_part_sold_at_the_target_gets_a_new_stop_for_the_rest() {
    let d = with_pair(Currency::Usd).await;
    let all = d.held();
    d.book().thin = true;
    d.price(52_010.0);
    d.quote(51_500.0);
    d.turns(2).await;
    assert!((d.held() - all / 2.0).abs() < 1e-9, "the part is booked at once");
    d.eng().advance_clock_for_test(GRACE_MS + 1);
    d.book().thin = false;
    d.price(51_500.0);
    d.turns(4).await;
    let p = d.book().pairs();
    assert!(p.len() == 1 && (p[0].2 - all / 2.0).abs() < 1e-9, "a new pair for the rest: {p:?}");
    d.price(48_900.0);
    d.turns(3).await;
    d.flat();
    assert_eq!(d.book().sales(), 0);

    // The price stays past the target: then Chartaurus sells the rest.
    let d = with_pair(Currency::Usd).await;
    d.book().thin = true;
    d.price(52_500.0);
    d.turns(2).await;
    d.eng().advance_clock_for_test(GRACE_MS + 1);
    d.price(52_500.0);
    d.turns(5).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn an_exchange_that_takes_no_pair_gets_the_stop_alone() {
    let d = Desk::new(TicketRoute::Live);
    d.book().refuse_pairs = true;
    let r = d.request(Side::Buy, TicketKind::Market, None);
    d.send(TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..r }).unwrap();
    d.turns(4).await;
    assert!(d.book().stops().len() == 1 && d.book().pairs().is_empty(), "without a pause");
    let s = d.stop();
    assert!(s.place == StopPlace::Exchange && s.target.is_none() && s.note.as_deref().is_some_and(|n| n.contains("no pairs here")), "{s:?}");
    d.turns(5).await;
    assert_eq!(d.book().orders.len(), 2, "not offered again and again");
    let saved = serde_json::to_string(&d.eng().to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&saved).unwrap());
    back.set_live(armed(true));
    *d.eng() = back;
    d.price(50_000.0);
    d.turns(5).await;
    assert_eq!(d.book().orders.len(), 2, "nor after a restart: the stop that rests is not touched");
    d.price(52_100.0);
    d.turns(5).await;
    d.flat();
    assert_eq!(d.book().sales(), 1, "Chartaurus watched the target");

    // Bybit keeps no pair, and nothing of the kind is tried there.
    let d = Desk::new(TicketRoute::Demo);
    let r = d.request(Side::Buy, TicketKind::Market, None);
    let r = TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..r };
    assert!(format!("{:?}", d.eng().ticket_preview(r.clone())).contains("does not keep both"));
    d.send(r).unwrap();
    d.turns(3).await;
    assert!(d.book().stops().len() == 1 && d.book().pairs().is_empty());
}

#[tokio::test]
async fn a_hiccup_is_no_refusal_of_the_pair() {
    let d = Desk::new(TicketRoute::Live);
    d.book().hiccup = true;
    let r = d.request(Side::Buy, TicketKind::Market, None);
    d.send(TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..r }).unwrap();
    d.turns(3).await;
    assert!(d.book().stops().is_empty() && d.stop().place == StopPlace::Pythia);
    d.eng().advance_clock_for_test(RETRY_MS[0] + 1);
    d.price(50_000.0);
    d.turns(3).await;
    assert_eq!(d.book().pairs().len(), 1, "both go there with the next try");
}

#[tokio::test]
async fn a_pair_nobody_can_read_is_not_sold_over() {
    let d = with_pair(Currency::Usd).await;
    d.book().blind = true;
    d.eng().inflight.values_mut().for_each(|f| f.hand.as_mut().unwrap().seen_ms = 1);
    d.price(51_900.0);
    d.turns(3).await;
    let id = d.stop().id.unwrap();
    assert_eq!(d.stop().place, StopPlace::Unclear);
    assert!(d.eng().hand_remove_stop(&id));
    // The target is still live there as far as anybody knows.
    d.book().asleep = true;
    d.price(52_500.0);
    d.turns(5).await;
    d.price(48_000.0);
    d.turns(5).await;
    assert!(d.book().sales() == 0 && !d.book().too_much, "neither the target nor the stop is sold here");
    assert!(d.journal("no stop and no target"));
}

#[tokio::test]
async fn a_moved_target_takes_the_pair_back_first() {
    let d = with_pair(Currency::Usd).await;
    d.eng().hand_set_levels(&d.key(), Some(49_000.0), Some(53_000.0)).unwrap();
    d.turn().await;
    assert!(d.book().open().count() == 0, "first the old one goes");
    d.turns(2).await;
    assert_eq!(d.book().pairs()[0].1, 53_000.0);
    d.eng().hand_set_levels(&d.key(), Some(49_000.0), None).unwrap();
    d.turns(3).await;
    assert!(d.book().pairs().is_empty() && d.book().stops().len() == 1, "the stop stays, the target is gone");
    // The user's own sale waits for a pair as it does for a stop.
    let d = with_pair(Currency::Usd).await;
    d.book().sold_before_cancel = d.held() * 0.4;
    d.sell_all().unwrap();
    d.turns(5).await;
    d.flat();
    assert_eq!(d.book().sales(), 1, "only the rest is sold");
}

#[tokio::test]
async fn a_target_the_exchange_does_not_sell_at_is_sold_here() {
    let d = with_pair(Currency::Usd).await;
    d.book().asleep = true;
    d.price(52_200.0);
    d.turns(3).await;
    assert!(d.book().pairs().len() == 1 && d.book().sales() == 0, "the exchange gets a few seconds");
    d.eng().advance_clock_for_test(GRACE_MS + 1);
    d.quote(52_200.0);
    d.turns(4).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn a_restart_finds_the_pair_again() {
    let d = with_pair(Currency::Usd).await;
    let saved = serde_json::to_string(&d.eng().to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&saved).unwrap());
    *d.eng() = back;
    // It sold while Chartaurus was closed.
    d.price(52_100.0);
    d.turns(3).await;
    d.flat();
    assert_eq!(d.book().sales(), 0);
}

#[tokio::test]
async fn a_refused_stop_is_watched_here_and_holds_nothing_up() {
    let d = Desk::new(TicketRoute::Live);
    d.book().refuse_stops = true;
    d.send(TicketRequest { stop_loss: Some(49_000.0), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
    d.turns(4).await;
    assert!(d.book().stops().is_empty(), "not tried again at once");
    let s = d.stop();
    assert!(s.place == StopPlace::Pythia && s.note.as_deref().is_some_and(|n| n.contains("no stops today")), "{s:?}");
    assert!(d.journal("tries again in 1 min"));

    d.eng().advance_clock_for_test(61_000);
    d.quote(50_000.0);
    d.turns(2).await;
    assert_eq!(d.book().stops().len(), 1, "a minute later it is taken");
    d.eng().hand_set_levels(&d.key(), Some(49_400.0), None).unwrap();
    d.turn().await;
    d.book().refuse_stops = true;
    d.turn().await;
    d.price(49_300.0);
    d.turns(2).await;
    d.flat();
    assert_eq!(d.book().sales(), 1, "Chartaurus sold at once, no pause in the way");
}

#[tokio::test]
async fn a_stop_that_does_not_go_off_is_replaced_by_a_sale() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.book().asleep = true;
    d.price(48_900.0);
    d.turns(3).await;
    assert!(d.book().stops().len() == 1 && d.book().sales() == 0, "the exchange gets a few seconds");
    d.eng().advance_clock_for_test(GRACE_MS + 1);
    d.quote(48_900.0);
    d.turns(4).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn a_lost_answer_never_makes_a_second_stop() {
    let d = Desk::new(TicketRoute::Live);
    d.send(TicketRequest { stop_loss: Some(49_000.0), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
    execution::cycle_orders(&d.e, &d.v).await;
    d.book().lose_answer = true;
    d.turns(4).await;
    assert_eq!(d.book().stops().len(), 1);
    assert_eq!(d.stop().place, StopPlace::Exchange, "found again by its own id");
    d.price(48_900.0);
    d.turns(2).await;
    d.flat();
}

/// A new internet address at home, and the exchange refuses the key until it
/// is told: what was bought meanwhile must not drop out of the books.
#[tokio::test]
async fn a_key_refused_for_a_while_loses_no_order() {
    let d = Desk::new(TicketRoute::Live);
    d.book().lose_answer = true;
    d.book().locked_out = true;
    d.send(TicketRequest { stop_loss: Some(49_000.0), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
    d.turns(3).await;
    assert!(d.eng().positions.is_empty() && d.eng().inflight.len() == 1, "nobody knows yet");
    d.book().locked_out = false;
    d.eng().inflight.values_mut().for_each(|f| f.hand.as_mut().unwrap().seen_ms = 1);
    d.turns(4).await;
    assert_eq!(d.book().stops().len(), 1, "found, booked and protected");
    assert_eq!(d.book().orders.len(), 2, "and sent once");
}

#[tokio::test]
async fn a_stop_nobody_can_read_is_never_sold_over() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.book().blind = true;
    d.eng().inflight.values_mut().for_each(|f| f.hand.as_mut().unwrap().seen_ms = 1);
    d.turns(2).await;
    d.quote(48_000.0);
    d.eng().advance_clock_for_test(GRACE_MS + 1);
    d.quote(48_000.0);
    d.turns(5).await;
    assert_eq!(d.book().sales(), 0, "it may have sold already");
    assert!(d.journal("says nothing about the stop"));
    let s = d.stop();
    assert_eq!(s.place, StopPlace::Unclear);
    assert!(d.sell_all().is_err());

    // The user looked at the exchange and removes it.
    d.eng().ticket_cancel(&s.id.unwrap()).unwrap();
    assert!(d.eng().inflight.is_empty() && d.eng().state().hand.stops.is_empty(), "no stop is left that could sell on a guess");
    d.turns(2).await;
    assert_eq!(d.book().sales(), 0);
}

#[tokio::test]
async fn disarmed_the_stop_stays_and_still_counts() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.eng().set_live(armed(false));
    d.eng().limits.kill_switch = true;
    let _ = d.eng().hand_set_levels(&d.key(), Some(49_500.0), Some(51_000.0));
    d.price(51_500.0);
    d.turns(3).await;
    assert_eq!(d.book().stops()[0].0, 49_000.0, "the old one is better than none");
    let s = d.stop();
    assert!(s.price == 49_000.0 && s.note.is_some_and(|n| n.contains("waits")));
    d.book().asleep = true;
    d.price(48_900.0);
    d.eng().advance_clock_for_test(GRACE_MS + 1);
    d.quote(48_900.0);
    d.turns(3).await;
    assert_eq!(d.book().stops().len(), 1, "Chartaurus could not sell, so it leaves it alone");
    d.book().asleep = false;
    d.price(48_900.0);
    d.turns(2).await;
    d.flat();
}

#[tokio::test]
async fn a_restart_finds_the_stop_again() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    assert!(d.eng().take_save_due() && !d.eng().take_save_due(), "saved at once, not at the next minute");
    d.turns(2).await;
    assert!(!d.eng().take_save_due(), "a stop that only rests saves nothing");
    let saved = serde_json::to_string(&d.eng().to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&saved).unwrap());
    *d.eng() = back;
    // It went off while Chartaurus was closed.
    d.price(48_900.0);
    d.turns(3).await;
    d.flat();
    assert_eq!(d.book().sales(), 0);
}

#[tokio::test]
async fn an_order_that_waited_for_the_stop_does_not_go_out_after_a_restart() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.sell_all().unwrap();
    let saved = serde_json::to_string(&d.eng().to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&saved).unwrap());
    back.set_live(armed(true));
    back.advance_clock_for_test(BACK_MS + 1);
    *d.eng() = back;
    d.quote(50_000.0);
    d.turns(4).await;
    assert!(d.book().sales() == 0 && d.held() > 0.0 && d.eng().state().hand.held.is_empty());
}

#[tokio::test]
async fn the_user_can_keep_stops_in_pythia() {
    let d = Desk::with_stop(TicketRoute::Demo, 49_000.0).await;
    d.eng().hand_set_stops_here(true);
    d.turns(3).await;
    assert!(d.book().stops().is_empty());
    assert_eq!(d.stop().place, StopPlace::Pythia);
    d.price(48_900.0);
    d.turns(3).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn a_waiting_stop_sell_rests_there_too_and_the_highest_goes_first() {
    let d = Desk::with_stop(TicketRoute::Live, 48_000.0).await;
    let half = d.held() / 2.0;
    d.send(TicketRequest { qty: Some(half), ..d.request(Side::Sell, TicketKind::Stop, Some(49_000.0)) }).unwrap();
    d.turns(4).await;
    let s = d.book().stops();
    assert!(s.len() == 1 && s[0].0 == 49_000.0 && (s[0].1 - half).abs() < 1e-9, "{s:?}");
    assert!(d.stop().held_id.is_some());

    d.price(48_900.0);
    d.turns(4).await;
    assert!((d.held() - half).abs() < 1e-9 && d.eng().state().hand.held.is_empty());
    assert_eq!(d.book().stops()[0].0, 48_000.0, "now the stop-loss takes its place");

    let id = d.stop().id.unwrap();
    d.eng().ticket_cancel(&id).unwrap();
    d.turns(3).await;
    assert!(d.book().stops().is_empty() && d.eng().positions[&d.key()].stop == 0.0 && d.held() > 0.0);
}

#[tokio::test]
async fn flatten_on_another_page_sells_too() {
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.eng().flatten_key(&d.key());
    d.eng().flatten_key(&d.key());
    assert!(!d.journal("Flattened") && d.journal("as soon as its stop is back"), "it says what happens, not that it is done");
    d.turns(4).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);

    // Where nothing can be sold, the stop stays.
    let d = Desk::with_stop(TicketRoute::Live, 49_000.0).await;
    d.eng().set_live(armed(false));
    d.eng().flatten_key(&d.key());
    d.turns(4).await;
    assert!(d.book().stops().len() == 1 && d.held() > 0.0 && d.journal("Its stop stays at the exchange"));
}

#[tokio::test]
async fn a_long_wait_does_not_make_a_sold_stop_sell_again() {
    let d = Desk::with_stop(TicketRoute::Demo, 40_000.0).await;
    let half = d.held() / 2.0;
    d.send(TicketRequest { qty: Some(half), ..d.request(Side::Sell, TicketKind::Stop, Some(49_000.0)) }).unwrap();
    d.turns(4).await;
    // Hundreds of practice orders later its row would be the oldest.
    for _ in 0..230 {
        let paper = |side, kind| TicketRequest { route: TicketRoute::Paper, ..d.request(side, kind, None) };
        d.send(paper(Side::Buy, TicketKind::Market)).unwrap();
        d.send(paper(Side::Sell, TicketKind::Market)).unwrap();
        d.eng().advance_clock_for_test(120_000);
        d.quote(50_000.0);
    }
    assert!(d.eng().orders.len() <= 401);
    d.price(48_900.0);
    d.turns(5).await;
    assert!((d.held() - half).abs() < 1e-9 && d.book().sales() == 0, "only the half was ordered");
}

#[tokio::test]
async fn other_books_leave_the_stop_alone() {
    let d = Desk::with_stop(TicketRoute::Demo, 49_000.0).await;
    d.eng().hand_stand_down("ap_1", BTC, true, "an exit of an autopilot");
    let m = d.eng().markets.iter().find(|m| m.id == BTC).unwrap().clone();
    d.eng().hand_lift_stop(&m, true);
    d.turns(2).await;
    assert_eq!(d.book().orders.len(), 2, "the buy and the one stop");
    // Far from its price it does not hold up the comparison with the account.
    assert!(!d.eng().order_out_in(BTC));
    d.quote(49_100.0);
    assert!(d.eng().order_out_in(BTC));
}

#[tokio::test]
async fn a_leftover_of_rounding_ends_the_stop_order() {
    let d = Desk::with_stop(TicketRoute::Demo, 40_000.0).await;
    let part = d.held() - 0.000_012;
    d.send(TicketRequest { qty: Some(part), ..d.request(Side::Sell, TicketKind::Stop, Some(49_000.0)) }).unwrap();
    d.turns(4).await;
    // As if the exchange's steps had cut the order.
    d.eng().hand.saved.held[0].qty += 0.000_01;
    d.price(48_900.0);
    d.turns(3).await;
    assert!(d.eng().state().hand.held.is_empty() && d.held() > 0.0);
}

/// Whatever comes in whatever order: never more offered than is there, never
/// two orders at once, and at the end the books agree with the exchange.
#[tokio::test]
async fn random_days_never_sell_twice() {
    let (mut went_off, mut came_back, mut sold_here, mut pairs_sold, mut parts_sold) = (0, 0, 0, 0, 0);
    for seed in 1..=600u64 {
        // The second half is paid in euros, at a rate that moves and with a
        // converted price a little off the exchange's own.
        let currency = if seed > 300 { Currency::Eur } else { Currency::Usd };
        let mut d = Desk::paid_in(if seed % 2 == 0 { TicketRoute::Live } else { TicketRoute::Demo }, currency);
        let mut x = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15);
        let mut dice = |n: u64| {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            x % n
        };
        let mut px = 50_000.0;
        let parts = |px: f64, n: u64| {
            let at = |up: f64, pct: f64| TargetPart { price: px * up, pct };
            match n {
                0 => vec![at(1.006, 30.0), at(1.012, 30.0), at(1.02, 40.0)],
                1 => vec![at(1.008, 50.0), at(1.016, 25.0)],
                _ => vec![at(1.01, 50.0)],
            }
        };
        for _ in 0..80 {
            match dice(24) {
                20 | 21 => {
                    let _ = d.send(TicketRequest {
                        stop_loss: (dice(4) > 0).then_some(px * 0.99),
                        targets: parts(px, dice(3)),
                        ..d.request(Side::Buy, TicketKind::Market, None)
                    });
                }
                22 => {
                    let _ = d.eng().hand_set_targets(&d.key(), Some(px * 0.988), &parts(px, dice(3)));
                }
                23 => match dice(3) {
                    0 => d.book().refuse_sale = true,
                    1 => d.book().cut = 0.4,
                    _ => {
                        let _ = d.eng().hand_move_stop(&d.key(), Some(px * 0.992));
                    }
                },
                0 | 1 => {
                    let _ = d.send(TicketRequest {
                        stop_loss: Some(px * 0.99),
                        take_profit: (dice(2) == 0).then_some(px * 1.01),
                        ..d.request(Side::Buy, TicketKind::Market, None)
                    });
                }
                2 => drop(d.sell_all()),
                3 => {
                    let _ = d.send(TicketRequest { qty: Some(d.held() / 2.0), ..d.request(Side::Sell, TicketKind::Market, None) });
                }
                4 => {
                    let _ = d.send(TicketRequest { qty: Some(d.held() / 2.0), ..d.request(Side::Sell, TicketKind::Stop, Some(px * 0.995)) });
                }
                5 => {
                    let stop = Some(px * (0.985 + dice(10) as f64 / 1_000.0));
                    let target = (dice(2) == 0).then_some(px * 1.012);
                    let _ = d.eng().hand_set_levels(&d.key(), stop, target);
                }
                6 => d.book().lose_answer = true,
                7 => d.book().refuse_stops = true,
                8 => {
                    let part = d.held() * dice(11) as f64 / 10.0;
                    d.book().sold_before_cancel = part;
                }
                9 => {
                    let here = dice(8) == 0;
                    d.eng().hand_set_stops_here(here);
                }
                10 => {
                    let on = dice(4) == 0;
                    d.book().asleep = on;
                }
                11 => {
                    let ms = 1_000 * dice(70) as i64;
                    d.eng().advance_clock_for_test(ms);
                }
                13 => {
                    let on = dice(3) == 0;
                    d.book().thin = on;
                }
                14 => {
                    let on = dice(4) == 0;
                    d.book().refuse_pairs = on;
                }
                12 => {
                    let key = d.key();
                    d.eng().flatten_key(&key);
                }
                _ => px *= 0.985 + dice(31) as f64 / 1_000.0,
            }
            if currency == Currency::Eur {
                d.skew = 0.998 + dice(5) as f64 / 1_000.0;
                let rate = d.eng().hand_rate(currency) * (0.999 + dice(3) as f64 / 1_000.0);
                d.eng().note_euro_rate(rate);
            }
            d.price(px);
            d.turn().await;
            assert!(d.book().open().count() <= 1, "seed {seed}");
        }
        d.book().asleep = false;
        d.book().thin = false;
        d.book().sold_before_cancel = 0.0;
        for _ in 0..20 {
            d.eng().advance_clock_for_test(61_000);
            d.price(px);
            d.turn().await;
        }
        parts_sold += d.eng().journal.iter().filter(|j| j.message.starts_with("Target ")).count();
        // Less than a cent of a position is dropped as rounding.
        assert!((d.held() - d.book().coins).abs() * px < 0.01, "seed {seed}: {} in Chartaurus, {} at the exchange", d.held(), d.book().coins);
        let b = d.book();
        let stops = |s: BrokerOrderStatus| b.orders.iter().filter(|o| o.1.stop_price.is_some() && o.0.status == s).count();
        let done = |o: &&(BrokerOrder, OrderRequest)| o.1.target_price.is_some() && o.0.filled_qty > 0.0;
        pairs_sold += b.orders.iter().filter(done).count();
        went_off += stops(BrokerOrderStatus::Filled);
        came_back += stops(BrokerOrderStatus::Canceled);
        sold_here += b.sales();
    }
    assert!(pairs_sold > 30, "too few pairs sold: {pairs_sold}");
    assert!(parts_sold > 200, "too few parts sold: {parts_sold}");
    assert!(went_off > 160 && came_back > 600 && sold_here > 600, "the days were too quiet: {went_off}, {came_back}, {sold_here}");
}

/// Kraken's smallest order is an amount of the coin (0.00006 BTC on XBTUSD).
/// A stop below the market sells that same amount, so its lower value at the
/// stop is no reason to keep it in Chartaurus.
#[tokio::test]
async fn a_kraken_stop_far_below_is_judged_by_its_amount() {
    let d = Desk::new(TicketRoute::Live);
    let r = TicketRequest { notional: Some(3.2), stop_loss: Some(45_000.0), ..d.request(Side::Buy, TicketKind::Market, None) };
    d.send(r).unwrap();
    d.turns(3).await;
    let held = d.held();
    assert!(held >= 0.00006 && held * 45_000.0 < 0.00006 * 50_000.0, "above the amount, under its value at the market: {held}");
    let s = d.stop();
    assert_eq!(s.place, StopPlace::Exchange, "{s:?}");
    assert_eq!(d.book().stops().len(), 1, "the stop rests at the exchange");
}
