//! Stops at the exchange, against a small stand-in for one that holds coins,
//! keeps stops, fills orders and can lose answers. It notes whenever more was
//! offered for sale than the account has.

use super::stops::*;
use super::ticket::*;
use super::*;
use crate::connectors::{BrokerOrder, ConnectorError, Environment, KeyRights, MarketConnector, OrderRequest};
use crate::execution::{self, ConnectorSource};
use std::sync::{Arc, Mutex};

const BTC: &str = "crypto:BTC/USD";

#[derive(Default)]
struct Book {
    price: f64,
    coins: f64,
    orders: Vec<(BrokerOrder, OrderRequest)>,
    /// More was sold, or offered at once, than was there.
    too_much: bool,
    /// The next stop is refused.
    refuse_stops: bool,
    /// The next order arrives, its answer does not.
    lose_answer: bool,
    /// A stop does not go off.
    asleep: bool,
    /// Reading any order fails for good.
    blind: bool,
    /// How much of a stop is sold before the cancel arrives.
    sold_before_cancel: f64,
}

impl Book {
    fn open(&self) -> impl Iterator<Item = &(BrokerOrder, OrderRequest)> {
        self.orders.iter().filter(|o| !o.0.status.is_terminal())
    }
    fn stops(&self) -> Vec<(f64, f64)> {
        self.open().filter_map(|o| Some((o.1.stop_price?, o.1.qty))).collect()
    }
    /// Sells that are not a stop.
    fn sales(&self) -> usize {
        self.orders.iter().filter(|o| o.1.side == Side::Sell && o.1.stop_price.is_none()).count()
    }
    fn fill(&mut self, i: usize, qty: f64) {
        let price = self.price;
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
            if !o.status.is_terminal() && !self.asleep && r.stop_price.is_some_and(|s| price <= s) {
                self.fill(i, f64::MAX);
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
    async fn verify(&self) -> Result<String, ConnectorError> {
        Ok("mock".into())
    }
    async fn submit_order(&self, r: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
        let mut b = self.0.lock().unwrap();
        if r.stop_price.is_some() && std::mem::take(&mut b.refuse_stops) {
            return Err(ConnectorError::Rejected("no stops today".into()));
        }
        if r.stop_price.is_some_and(|s| s >= b.price) {
            return Err(ConnectorError::Rejected("the trigger is above the price".into()));
        }
        let offered: f64 = b.open().filter(|o| o.1.side == Side::Sell).map(|o| o.1.qty - o.0.filled_qty).sum();
        if r.side == Side::Sell && offered + r.qty > b.coins + 1e-9 {
            b.too_much = true;
        }
        let o = BrokerOrder::acknowledged(format!("v{}", b.orders.len()), r.client_order_id.clone());
        let now = r.stop_price.is_none() && r.limit_price.is_none();
        b.orders.push((o.clone(), r));
        if now {
            let i = b.orders.len() - 1;
            b.fill(i, f64::MAX);
        }
        if std::mem::take(&mut b.lose_answer) {
            return Err(ConnectorError::Network("timed out".into()));
        }
        Ok(o)
    }
    async fn order_status(&self, id: &str, _: &str) -> Result<BrokerOrder, ConnectorError> {
        let b = self.0.lock().unwrap();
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

struct Desk {
    e: Mutex<Engine>,
    v: Mock,
    route: TicketRoute,
}

impl Desk {
    fn new(route: TicketRoute) -> Desk {
        let mut e = Engine::new();
        if route == TicketRoute::Demo {
            e.set_demo_venues([Venue::Crypto].into_iter().collect(), Some(CostVenue::Bybit), true);
        } else {
            e.fresh_crypto_prices_for_test();
            e.set_live(armed(true));
            e.note_hand_rights(Venue::Crypto, Some(KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(true) }), e.hand_stamp());
            e.hand_set_live(Venue::Crypto, true, HAND_PHRASE).unwrap();
        }
        let d = Desk { e: Mutex::new(e), v: Mock::default(), route };
        d.price(50_000.0);
        d
    }

    fn eng(&self) -> std::sync::MutexGuard<'_, Engine> {
        self.e.lock().unwrap()
    }

    fn book(&self) -> std::sync::MutexGuard<'_, Book> {
        self.v.0.lock().unwrap()
    }

    fn key(&self) -> String {
        pos_key(self.route.book(), BTC)
    }

    fn held(&self) -> f64 {
        self.eng().positions.get(&self.key()).map_or(0.0, |p| p.qty)
    }

    /// The price moves, first at the exchange, then in Pythia.
    fn price(&self, p: f64) {
        self.book().go(p);
        self.quote(p);
    }

    /// Only Pythia sees this price.
    fn quote(&self, p: f64) {
        let mut e = self.eng();
        e.fresh_crypto_prices_for_test();
        e.markets.iter_mut().find(|m| m.id == BTC).unwrap().price = p;
        let stamp = e.hand_stamp();
        e.note_hand_cash(Venue::Crypto, self.route == TicketRoute::Demo, 50_000.0, stamp);
    }

    fn request(&self, side: Side, kind: TicketKind, price: Option<f64>) -> TicketRequest {
        TicketRequest {
            market_id: BTC.into(),
            side,
            kind,
            route: self.route,
            qty: None,
            notional: (side == Side::Buy).then_some(90.0),
            price,
            stop_loss: None,
            take_profit: None,
            accept_unchecked_key: false,
        }
    }

    fn send(&self, r: TicketRequest) -> Result<TicketSent, String> {
        let mut e = self.eng();
        let p = e.ticket_preview(r);
        p.token.ok_or_else(|| p.blocked.unwrap()).and_then(|t| e.ticket_confirm(&t))
    }

    fn sell_all(&self) -> Result<TicketSent, String> {
        self.send(self.request(Side::Sell, TicketKind::Market, None))
    }

    /// One tick of the engine and one round with the exchange. Every resting
    /// order is due to be asked for.
    async fn turn(&self) {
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

    async fn turns(&self, n: usize) {
        for _ in 0..n {
            self.turn().await;
        }
    }

    /// Bought, with a stop-loss that rests at the exchange.
    async fn with_stop(route: TicketRoute, stop: f64) -> Desk {
        let d = Desk::new(route);
        d.send(TicketRequest { stop_loss: Some(stop), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
        d.turns(3).await;
        let stops = d.book().stops();
        assert_eq!(stops.len(), 1, "one stop at the exchange");
        assert!(stops[0].0 == stop && (stops[0].1 - d.held()).abs() < 1e-12, "for the whole position");
        d
    }

    fn stop(&self) -> HandStop {
        self.eng().state().hand.stops[0].clone()
    }

    fn journal(&self, words: &str) -> bool {
        self.eng().journal.iter().any(|j| j.message.contains(words))
    }

    /// The books agree with the exchange and nothing is left over.
    fn flat(&self) {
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
        assert_eq!(d.book().sales(), 0, "Pythia sent no sale of its own");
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
    assert_eq!(d.book().sales(), 1, "Pythia sold at once, no pause in the way");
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
    assert_eq!(d.book().stops().len(), 1, "Pythia could not sell, so it leaves it alone");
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
    // It went off while Pythia was closed.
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
    let (mut went_off, mut came_back, mut sold_here) = (0, 0, 0);
    for seed in 1..=300u64 {
        let d = Desk::new(if seed % 2 == 0 { TicketRoute::Live } else { TicketRoute::Demo });
        let mut x = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15);
        let mut dice = |n: u64| {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            x % n
        };
        let mut px = 50_000.0;
        for _ in 0..80 {
            match dice(18) {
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
                    let _ = d.eng().hand_set_levels(&d.key(), stop, None);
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
                12 => {
                    let key = d.key();
                    d.eng().flatten_key(&key);
                }
                _ => px *= 0.985 + dice(31) as f64 / 1_000.0,
            }
            d.price(px);
            d.turn().await;
            assert!(d.book().open().count() <= 1, "seed {seed}");
        }
        d.book().asleep = false;
        d.book().sold_before_cancel = 0.0;
        for _ in 0..20 {
            d.eng().advance_clock_for_test(61_000);
            d.price(px);
            d.turn().await;
        }
        assert!((d.held() - d.book().coins).abs() < 1e-9, "seed {seed}: {} in Pythia, {} at the exchange", d.held(), d.book().coins);
        let b = d.book();
        let stops = |s: BrokerOrderStatus| b.orders.iter().filter(|o| o.1.stop_price.is_some() && o.0.status == s).count();
        went_off += stops(BrokerOrderStatus::Filled);
        came_back += stops(BrokerOrderStatus::Canceled);
        sold_here += b.sales();
    }
    assert!(went_off > 80 && came_back > 300 && sold_here > 300, "the days were too quiet: {went_off}, {came_back}, {sold_here}");
}
