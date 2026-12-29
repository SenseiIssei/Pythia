//! The way of a real order, where it could lose money or a position: the
//! endpoint it goes to, an exchange that does not answer, the levels of a
//! position that is added to, two Alpaca accounts, and how long it takes.

use super::euro::{Currency, HandCash};
use super::ticket::*;
use super::*;
use crate::connectors::cex::Exchange;
use crate::connectors::{BrokerOrder, ConnectorError, Environment, KeyRights, MarketConnector, OrderRequest};
use crate::execution::{self, ConnectorSource, Credentials};
use std::sync::{Arc, Mutex};
use std::time::Duration;

const BTC: &str = "crypto:BTC/USD";
const AAPL: &str = "alpaca:AAPL";
const HAND: &str = "hand|crypto:BTC/USD";

fn set_price(e: &mut Engine, id: &str, price: f64) {
    let now = e.now();
    let m = e.markets.iter_mut().find(|m| m.id == id).unwrap();
    m.price = price;
    m.updated_at = now;
}

fn arm(paper: bool, venue: Venue) -> LiveConfig {
    LiveConfig { armed: true, paper, dry_run: false, venues: vec![venue], ..LiveConfig::default() }
}

/// Real money by hand at a crypto exchange, everything switched on.
fn live() -> Engine {
    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    set_price(&mut e, BTC, 50_000.0);
    e.set_live(arm(false, Venue::Crypto));
    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    e.note_hand_rights(Venue::Crypto, Some(KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(true) }), e.hand_stamp());
    e.hand_set_live(Venue::Crypto, true, HAND_PHRASE).unwrap();
    e
}

fn buy(limit: Option<f64>, stop: Option<f64>, target: Option<f64>) -> TicketRequest {
    TicketRequest {
        market_id: BTC.into(),
        currency: Currency::Usd,
        side: Side::Buy,
        kind: if limit.is_some() { TicketKind::Limit } else { TicketKind::Market },
        route: TicketRoute::Live,
        qty: None,
        notional: Some(50.0),
        price: limit,
        stop_loss: stop,
        take_profit: target,
        targets: Vec::new(),
        accept_unchecked_key: false,
    }
}

fn send(e: &mut Engine, r: TicketRequest) -> String {
    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    let p = e.ticket_preview(r);
    let token = p.token.unwrap_or_else(|| panic!("{:?}", p.blocked));
    e.ticket_confirm(&token).unwrap().id
}

fn report(status: BrokerOrderStatus, qty: f64, px: Option<f64>) -> LiveUpdate {
    let mut bo = BrokerOrder::acknowledged("v1", None);
    bo.status = status;
    bo.filled_qty = qty;
    bo.avg_price = px;
    LiveUpdate::from(bo)
}

fn fill(e: &mut Engine, id: &str, px: f64) {
    let qty = e.inflight[id].qty;
    e.apply_live_ack(id, "v1");
    e.apply_live_update(id, report(BrokerOrderStatus::Filled, qty, Some(px)));
}

fn levels(e: &Engine) -> (f64, f64) {
    e.hand.saved.levels.get(HAND).copied().unwrap_or_default()
}

// ── 1: the paper endpoint ──────────────────────────────────────────────────

#[test]
fn the_paper_endpoint_never_reaches_a_crypto_exchange() {
    let creds = Credentials { exchange: Some((Exchange::Kraken, "k".into(), "s".into(), String::new())), ..Default::default() };
    assert!(creds.connector(Venue::Crypto, false).is_ok());
    let why = creds.connector_env(Venue::Crypto, Environment::Live, true, false).err().expect("no connector for real orders");
    assert!(why.contains("no paper endpoint"), "{why}");
    assert!(creds.connected_venues().contains(&Venue::Crypto), "the keys still count as connected");
}

#[tokio::test]
async fn arming_refuses_crypto_on_the_paper_endpoint() {
    let creds = Credentials { exchange: Some((Exchange::Kraken, "k".into(), "s".into(), String::new())), ..Default::default() };
    assert!(execution::verify(&creds, Venue::Crypto, true).await.unwrap_err().contains("no paper endpoint"));

    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    e.set_live(LiveConfig { venues: vec![Venue::Alpaca, Venue::Crypto], ..arm(true, Venue::Alpaca) });
    assert_eq!(e.live_config().venues, vec![Venue::Alpaca]);
    assert!(e.journal.iter().any(|j| j.message.contains("Crypto left out of the live arm")));
    e.live_order_for_test(BTC, Side::Buy, 100.0);
    assert!(e.drain_live_orders().is_empty(), "nothing is on its way to the exchange");
    // A dry run sends nothing, so it may keep both.
    e.set_live(LiveConfig { dry_run: true, ..arm(true, Venue::Crypto) });
    assert_eq!(e.live_config().venues, vec![Venue::Crypto]);
}

#[test]
fn a_real_position_says_why_the_paper_endpoint_does_not_close_it() {
    let mut e = live();
    let id = send(&mut e, buy(None, None, None));
    e.drain_live_orders();
    fill(&mut e, &id, 50_000.0);
    e.set_live(arm(true, Venue::Crypto));
    e.flatten(HAND);
    assert!(e.drain_live_orders().is_empty() && e.positions.contains_key(HAND));
    assert!(e.journal.iter().any(|j| j.message.contains("armed for the paper endpoint, where it does not exist")));
}

// ── 2: an exchange that refuses to answer ──────────────────────────────────

/// Fills nothing and answers every read with the next scripted error.
#[derive(Clone)]
struct Venue2 {
    error: Arc<Mutex<Option<fn() -> ConnectorError>>>,
    keys: Arc<Mutex<bool>>,
    cancels: Arc<Mutex<usize>>,
    sent: Arc<Mutex<Vec<String>>>,
    delay: Duration,
}

impl Venue2 {
    fn new() -> Self {
        Venue2 { error: Arc::default(), keys: Arc::new(Mutex::new(true)), cancels: Arc::default(), sent: Arc::default(), delay: Duration::ZERO }
    }
    fn says(&self, e: Option<fn() -> ConnectorError>) {
        *self.error.lock().unwrap() = e;
    }
}

#[async_trait::async_trait]
impl MarketConnector for Venue2 {
    fn venue(&self) -> Venue {
        Venue::Crypto
    }
    fn is_live_ready(&self) -> bool {
        true
    }
    async fn verify(&self) -> Result<String, ConnectorError> {
        Ok("mock".into())
    }
    async fn submit_order(&self, r: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
        tokio::time::sleep(self.delay).await;
        self.sent.lock().unwrap().push(r.symbol);
        Ok(BrokerOrder::acknowledged("v1", None))
    }
    async fn order_status(&self, id: &str, _: &str) -> Result<BrokerOrder, ConnectorError> {
        match *self.error.lock().unwrap() {
            Some(e) => Err(e()),
            None => Ok(BrokerOrder::acknowledged(id, None)),
        }
    }
    async fn cancel_order(&self, _: &str, _: &str) -> Result<(), ConnectorError> {
        *self.cancels.lock().unwrap() += 1;
        Ok(())
    }
    async fn order_by_client_id(&self, _: &str, _: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
        self.order_status("v1", "").await.map(Some)
    }
}

impl ConnectorSource for Venue2 {
    fn connector_for(&self, _: Venue, _: Environment, _: bool, _: bool) -> Result<Box<dyn MarketConnector>, String> {
        if *self.keys.lock().unwrap() { Ok(Box::new(self.clone())) } else { Err("no keys".into()) }
    }
    fn maker_venue(&self) -> Option<Box<dyn MarketConnector>> {
        None
    }
}

fn odd() -> ConnectorError {
    ConnectorError::Rejected("order 400: bad request".into())
}
fn gone() -> ConnectorError {
    ConnectorError::Rejected("order 404: order not found".into())
}

/// A limit that rests, last heard of an hour ago: the computer slept.
async fn slept(v: &Venue2) -> (Mutex<Engine>, String) {
    let mut e = live();
    let id = send(&mut e, buy(Some(49_000.0), None, None));
    let e = Mutex::new(e);
    execution::cycle_orders(&e, v).await;
    {
        let mut g = e.lock().unwrap();
        let f = g.inflight.get_mut(&id).unwrap();
        f.submitted_at -= 3_600_000;
        f.hand.as_mut().unwrap().seen_ms -= 3_600_000;
    }
    (e, id)
}

#[tokio::test]
async fn one_refused_read_never_gives_a_resting_order_up() {
    let v = Venue2::new();
    let (e, id) = slept(&v).await;
    v.says(Some(odd));
    // Refused again and again for four minutes, then missing keys, then fine.
    for _ in 0..16 {
        execution::cycle_orders(&e, &v).await;
        e.lock().unwrap().advance_clock_for_test(15_000);
    }
    *v.keys.lock().unwrap() = false;
    execution::cycle_orders(&e, &v).await;
    *v.keys.lock().unwrap() = true;
    assert!(e.lock().unwrap().inflight.contains_key(&id), "not given up");
    v.says(None);
    execution::cycle_orders(&e, &v).await;
    assert!(e.lock().unwrap().inflight[&id].unreadable.is_none(), "one good answer starts the count anew");

    // For good: given up after minutes, and loudly.
    e.lock().unwrap().inflight.get_mut(&id).unwrap().hand.as_mut().unwrap().seen_ms -= 3_600_000;
    v.says(Some(odd));
    for _ in 0..22 {
        execution::cycle_orders(&e, &v).await;
        e.lock().unwrap().advance_clock_for_test(15_000);
    }
    let g = e.lock().unwrap();
    assert!(!g.inflight.contains_key(&id));
    assert!(g.orders.iter().find(|o| o.id == id).unwrap().reject_reason.as_ref().unwrap().contains("status unknown"));
}

#[tokio::test]
async fn failures_with_a_long_pause_between_them_are_not_in_a_row() {
    let v = Venue2::new();
    let (e, id) = slept(&v).await;
    v.says(Some(odd));
    for _ in 0..8 {
        execution::cycle_orders(&e, &v).await;
        e.lock().unwrap().advance_clock_for_test(3_600_000);
    }
    assert!(e.lock().unwrap().inflight.contains_key(&id));
}

#[tokio::test]
async fn only_no_such_order_is_final_at_once() {
    let v = Venue2::new();
    let (e, id) = slept(&v).await;
    v.says(Some(gone));
    execution::cycle_orders(&e, &v).await;
    assert!(!e.lock().unwrap().inflight.contains_key(&id));
}

#[tokio::test]
async fn a_lookup_is_not_ended_by_one_refusal_either() {
    let v = Venue2::new();
    let mut e = live();
    let id = send(&mut e, buy(None, None, None));
    e.drain_live_orders();
    e.apply_submit_unknown(&id, "timed out");
    let e = Mutex::new(e);
    v.says(Some(odd));
    execution::lookup_unacknowledged(&e, &v).await;
    *v.keys.lock().unwrap() = false;
    execution::lookup_unacknowledged(&e, &v).await;
    assert!(e.lock().unwrap().inflight[&id].lookup, "still looked for");
    *v.keys.lock().unwrap() = true;
    v.says(None);
    execution::lookup_unacknowledged(&e, &v).await;
    assert_eq!(e.lock().unwrap().inflight[&id].broker_id.as_deref(), Some("v1"));
}

#[test]
fn a_real_order_of_a_strategy_that_gets_lost_is_not_called_unsent() {
    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    e.set_live(arm(false, Venue::Crypto));
    e.live_order_for_test(BTC, Side::Buy, 100.0);
    let id = e.drain_live_orders().pop().unwrap().order_id;
    e.apply_live_ack(&id, "v77");
    e.drain_alerts();
    e.apply_live_reject(&id, "could not read order v77 from the venue");
    assert!(e.orders.iter().find(|o| o.id == id).unwrap().reject_reason.as_ref().unwrap().contains("status unknown"));
    assert!(e.drain_alerts().iter().any(|a| a.contains("v77")));
    assert!(!e.journal.iter().any(|j| j.message.contains("order not sent")));
}

// ── 5: the cancel after 24 hours ───────────────────────────────────────────

#[tokio::test]
async fn an_old_limit_is_cancelled_until_the_cancel_works() {
    let v = Venue2::new();
    let (e, id) = slept(&v).await;
    e.lock().unwrap().inflight.get_mut(&id).unwrap().hand.as_mut().unwrap().good_until = 1;
    execution::cycle_orders(&e, &v).await;
    execution::cycle_orders(&e, &v).await;
    assert_eq!(*v.cancels.lock().unwrap(), 1, "not with every tick");
    e.lock().unwrap().inflight.get_mut(&id).unwrap().cancel_ms -= 11_000;
    execution::cycle_orders(&e, &v).await;
    assert_eq!(*v.cancels.lock().unwrap(), 2, "it still rests, so it is asked again");
}

// ── 3: buying more ─────────────────────────────────────────────────────────

/// Holds coins with a stop at 45,000 and a target at 60,000.
fn holding() -> Engine {
    let mut e = live();
    let id = send(&mut e, buy(None, Some(45_000.0), Some(60_000.0)));
    e.drain_live_orders();
    assert_eq!(levels(&e), (0.0, 0.0), "nothing to protect before the first fill");
    fill(&mut e, &id, 50_000.0);
    assert_eq!(levels(&e), (45_000.0, 60_000.0));
    e.hand.saved.stops_here = true;
    e
}

#[test]
fn buying_more_changes_only_the_level_that_was_typed_and_only_once_it_fills() {
    let mut e = holding();
    let r = buy(Some(49_000.0), Some(47_000.0), None);
    let p = e.ticket_preview(r.clone());
    let words = p.warnings.iter().find(|w| w.contains("You already hold this")).expect("the preview says it");
    assert!(words.contains("stop-loss $45,000.00 becomes $47,000.00") && words.contains("target stays at $60,000.00"), "{words}");

    let id = send(&mut e, r);
    e.drain_live_orders();
    assert_eq!(levels(&e), (45_000.0, 60_000.0), "it only rests so far");
    let q = e.inflight[&id].qty;
    e.apply_live_ack(&id, "v1");
    e.apply_live_update(&id, report(BrokerOrderStatus::PartiallyFilled, q / 2.0, Some(49_000.0)));
    assert_eq!(levels(&e), (47_000.0, 60_000.0));
    assert_eq!((e.positions[HAND].stop, e.positions[HAND].target), (47_000.0, 60_000.0));
}

#[test]
fn a_buy_that_never_fills_leaves_the_levels_alone() {
    let mut e = holding();
    let id = send(&mut e, buy(Some(49_000.0), Some(47_000.0), Some(70_000.0)));
    e.drain_live_orders();
    e.apply_live_ack(&id, "v1");
    e.apply_live_update(&id, report(BrokerOrderStatus::Canceled, 0.0, None));
    assert_eq!(levels(&e), (45_000.0, 60_000.0));
    assert_eq!(e.positions[HAND].stop, 45_000.0);
}

#[test]
fn levels_set_while_the_buy_rests_win_but_a_new_position_gets_its_own() {
    let mut e = holding();
    let id = send(&mut e, buy(Some(49_000.0), Some(47_000.0), None));
    e.drain_live_orders();
    e.hand_set_levels(HAND, Some(48_000.0), None).unwrap();
    fill(&mut e, &id, 49_000.0);
    assert_eq!(levels(&e), (48_000.0, 0.0), "the user's last word");

    let mut e = holding();
    let id = send(&mut e, buy(Some(49_000.0), Some(47_000.0), None));
    e.drain_live_orders();
    e.hand_set_levels(HAND, Some(48_000.0), Some(65_000.0)).unwrap();
    // Sold meanwhile.
    let (m, i, q) = (e.markets.iter().find(|m| m.id == BTC).cloned().unwrap(), e.ensure_manual_strategy(), e.positions[HAND].qty);
    e.settle_fill_on("hand", i, &m, Side::Sell, q, 50_000.0, 0.0, 50_000.0, true, false, false);
    assert!(!e.positions.contains_key(HAND));
    fill(&mut e, &id, 49_000.0);
    assert_eq!(levels(&e), (47_000.0, 0.0), "never without the stop it was sent with, and nothing of the old one");
}

#[test]
fn a_practice_buy_merges_the_same_way() {
    let mut e = live();
    let paper = |stop, target| TicketRequest { route: TicketRoute::Paper, ..buy(None, stop, target) };
    send(&mut e, paper(Some(45_000.0), Some(60_000.0)));
    send(&mut e, paper(None, Some(65_000.0)));
    assert_eq!(e.hand.saved.levels["hand-paper|crypto:BTC/USD"], (45_000.0, 65_000.0));
}

#[test]
fn messages_name_a_price_the_way_the_preview_does() {
    let mut e = live();
    set_price(&mut e, BTC, 48_447.5);
    let mut why = |r: TicketRequest| e.ticket_preview(r).blocked.unwrap();
    assert!(why(buy(None, None, Some(40_000.0))).ends_with("the target must be above $48,447.50"));
    assert!(why(buy(None, Some(50_000.0), None)).ends_with("the stop-loss must be below $48,447.50"));
    assert!(why(buy(Some(90_000.0), None, None)).contains("beyond the last price $48,447.50."));
    for (x, says) in [(1.5, "€1.50"), (0.12345, "€0.1235"), (0.00012, "€0.000120"), (1_234_567.0, "€1,234,567.00")] {
        assert_eq!(Currency::Eur.price(x), says, "as in format.ts");
    }
}

// ── 4: two Alpaca accounts ─────────────────────────────────────────────────

fn hold_aapl(e: &mut Engine, book: &str, qty: f64) -> String {
    let m = e.markets.iter().find(|m| m.id == AAPL).cloned().unwrap();
    let i = e.ensure_manual_strategy();
    e.settle_fill_on(book, i, &m, Side::Buy, qty, 200.0, 0.0, 200.0, true, false, false);
    pos_key(book, AAPL)
}

fn at_alpaca(qty: f64) -> [BrokerPosition; 1] {
    [BrokerPosition { symbol: "AAPL".into(), qty, avg_price: 200.0, market_value: qty * 200.0 }]
}

#[test]
fn the_paper_account_says_nothing_about_shares_in_the_real_one() {
    let mut e = Engine::new();
    let hand = hold_aapl(&mut e, "hand", 3.0);
    let main = hold_aapl(&mut e, "", 2.0);
    e.at_paper.insert(main.clone(), false);
    e.set_live(arm(true, Venue::Alpaca));
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &[], false), 0, "the paper account has none of them");
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &at_alpaca(9.0), true), 0, "and what it has is not theirs");
    assert_eq!((e.positions[&hand].qty, e.positions[&main].qty), (3.0, 2.0));

    // The account is still known after a restart.
    let saved: Persisted = serde_json::from_value(serde_json::to_value(e.to_persisted()).unwrap()).unwrap();
    let mut e = Engine::new();
    e.apply_persisted(saved);
    e.set_live(arm(true, Venue::Alpaca));
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &[], false), 0);

    // The real account is believed as before.
    e.set_live(arm(false, Venue::Alpaca));
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &at_alpaca(4.0), false), 1);
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &[], false), 2);
    assert!(e.positions.is_empty());
}

#[test]
fn an_old_save_without_the_account_is_not_corrected_by_the_paper_account() {
    let mut e = Engine::new();
    let main = hold_aapl(&mut e, "", 2.0);
    e.set_live(arm(true, Venue::Alpaca));
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &[], false), 0);
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &at_alpaca(5.0), false), 0);
    // It holds exactly this: then it is there, and from now on corrected there.
    e.reconcile_positions(Venue::Alpaca, &at_alpaca(2.0), false);
    assert_eq!(e.at_paper.get(&main), Some(&true));
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &[], false), 1);
}

#[test]
fn shares_are_never_sold_in_the_other_account() {
    for (held_at_paper, says) in [(false, "armed for the paper endpoint, where it does not exist"), (true, "held in Alpaca's paper account")] {
        let mut e = Engine::new();
        let main = hold_aapl(&mut e, "", 2.0);
        e.at_paper.insert(main.clone(), held_at_paper);
        e.set_live(arm(!held_at_paper, Venue::Alpaca));
        e.flatten(&main);
        assert!(e.drain_live_orders().is_empty() && e.positions.contains_key(&main));
        assert!(e.journal.iter().any(|j| j.message.contains(says)), "{says}");
    }
}

#[test]
fn a_simulated_position_never_turns_into_the_users_own_shares() {
    let mut e = Engine::new();
    e.live_order_for_test(AAPL, Side::Buy, 1_000.0);
    let had = e.positions[AAPL].qty;
    e.set_live(arm(false, Venue::Alpaca));
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &at_alpaca(500.0), false), 0);
    assert_eq!(e.reconcile_positions(Venue::Alpaca, &at_alpaca(had), false), 0);
    assert!(!e.positions[AAPL].live && e.positions[AAPL].qty == had);
}

// ── 6: a fill without a price, and the day it counts for ───────────────────

#[test]
fn a_final_fill_without_a_price_is_asked_again_and_then_booked() {
    let mut e = live();
    let id = send(&mut e, buy(None, Some(45_000.0), None));
    e.drain_live_orders();
    let q = e.inflight[&id].qty;
    e.apply_live_ack(&id, "v1");
    e.apply_live_update(&id, report(BrokerOrderStatus::Filled, q, None));
    assert!(e.inflight.contains_key(&id) && e.positions.is_empty(), "asked again first");
    // The price comes: booked with it.
    let mut good = Engine::new();
    good.apply_persisted(serde_json::from_value(serde_json::to_value(e.to_persisted()).unwrap()).unwrap());
    good.apply_live_update(&id, report(BrokerOrderStatus::Filled, q, Some(50_100.0)));
    assert!((good.positions[HAND].avg_price - 50_100.0).abs() < 1e-9 && good.inflight.is_empty());
    // It never comes: booked all the same, and said.
    e.advance_clock_for_test(61_000);
    e.apply_live_update(&id, report(BrokerOrderStatus::Filled, q, None));
    let p = &e.positions[HAND];
    assert!((p.qty - q).abs() < 1e-12 && p.avg_price == 50_000.0 && p.stop == 45_000.0, "{} {} {}", p.qty, p.avg_price, p.stop);
    assert!(e.inflight.is_empty() && e.journal.iter().any(|j| j.message.contains("but no price")));
}

#[test]
fn an_order_from_yesterday_counts_on_the_day_it_fills() {
    let mut e = live();
    let id = send(&mut e, buy(Some(49_000.0), None, None));
    e.drain_live_orders();
    let spent = |e: &Engine| e.state().hand.spent_today_usd;
    let used = spent(&e);
    assert!(used > 45.0);
    e.hand.saved.spent[0].0 -= 86_400_000;
    assert_eq!(spent(&e), used, "still open, so it can fill today");
    fill(&mut e, &id, 49_000.0);
    assert_eq!(spent(&e), used, "and it did");
    e.hand.saved.spent[0].0 -= 86_400_000;
    assert_eq!(spent(&e), 0.0, "done yesterday");
}

// ── 7: how long it takes ───────────────────────────────────────────────────

fn token(e: &Mutex<Engine>) -> String {
    let mut g = e.lock().unwrap();
    let stamp = g.hand_stamp();
    g.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, stamp);
    set_price(&mut g, BTC, 50_000.0);
    let p = g.ticket_preview(TicketRequest { notional: Some(20.0), ..buy(None, None, None) });
    p.token.unwrap_or_else(|| panic!("{:?}", p.blocked))
}

async fn until(what: impl Fn() -> bool) {
    while !what() {
        tokio::time::sleep(Duration::from_millis(1)).await;
    }
}

#[tokio::test]
async fn an_order_confirmed_after_the_last_save_waits_for_the_next_one() {
    let v = Venue2::new();
    let e = Mutex::new(live());
    // The host has just saved and is on its way to sending.
    e.lock().unwrap().take_save_due();
    let t = token(&e);
    let id = e.lock().unwrap().ticket_confirm(&t).unwrap().id;
    execution::submit_pending(&e, &v).await;
    assert_eq!(v.sent.lock().unwrap().len(), 0, "not on disk, not sent");
    // Its next round saves it, then sends it, once.
    assert!(e.lock().unwrap().take_save_due());
    assert!(e.lock().unwrap().to_persisted().inflight.iter().any(|(i, _)| *i == id));
    execution::submit_pending(&e, &v).await;
    e.lock().unwrap().take_save_due();
    execution::submit_pending(&e, &v).await;
    assert_eq!(v.sent.lock().unwrap().len(), 1);
}

/// `cargo test -p pythia-core --release how_long -- --ignored --nocapture`:
/// from "confirm" to the exchange's answer, against an exchange that takes
/// 30 ms, with the state really written to disk. First with a host that
/// sends once a tick, then with one that is woken by the confirmation.
#[tokio::test(flavor = "multi_thread")]
#[ignore = "a measurement of about half a minute"]
async fn how_long_a_confirmed_order_takes() {
    const N: usize = 16;
    for woken in [false, true] {
        let v = Venue2 { delay: Duration::from_millis(30), ..Venue2::new() };
        let e = Arc::new(Mutex::new(live()));
        let wake = Arc::new(tokio::sync::Notify::new());
        let file = std::env::temp_dir().join(format!("pythia-how-long-{}.json", std::process::id()));
        let (e1, v1, f1, w1) = (e.clone(), v.clone(), file.clone(), wake.clone());
        let host = tokio::spawn(async move {
            let mut t = tokio::time::interval(Duration::from_millis(1500));
            loop {
                tokio::select! {
                    _ = t.tick() => {}
                    _ = w1.notified() => {}
                }
                let due = e1.lock().unwrap().take_save_due();
                if due {
                    crate::persist::save_engine(&f1, &e1).unwrap();
                }
                execution::submit_pending(&e1, &v1).await;
            }
        });
        let mut ms = Vec::new();
        for i in 0..N {
            tokio::time::sleep(Duration::from_millis(100 + (i as u64 * 373) % 700)).await;
            let t = token(&e);
            let start = std::time::Instant::now();
            let id = e.lock().unwrap().ticket_confirm(&t).unwrap().id;
            if woken {
                wake.notify_one();
            }
            until(|| e.lock().unwrap().inflight[&id].broker_id.is_some()).await;
            ms.push(start.elapsed().as_secs_f64() * 1000.0);
            e.lock().unwrap().apply_live_update(&id, report(BrokerOrderStatus::Canceled, 0.0, None));
        }
        ms.sort_by(f64::total_cmp);
        println!("woken: {woken}; {N} orders; median {:.0} ms, worst {:.0} ms", ms[N / 2], ms[N - 1]);
        host.abort();
        let _ = std::fs::remove_file(&file);
    }
}
