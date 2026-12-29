//! Orders placed by hand: the two steps, the rules for real money, and what
//! happens when a venue does not answer.

use super::ticket::*;
use super::euro::{Currency, HandCash};
use super::*;
use crate::connectors::{BrokerOrder, ConnectorError, Environment, FeeRates, KeyRights, MarketConnector};
use crate::execution::{self, ConnectorSource};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

const BTC: &str = "crypto:BTC/USD";

fn engine(price: f64) -> Engine {
    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    set_price(&mut e, price);
    e
}

fn set_price(e: &mut Engine, price: f64) {
    let now = e.now();
    let m = e.markets.iter_mut().find(|m| m.id == BTC).unwrap();
    m.price = price;
    m.updated_at = now;
}

fn buy(route: TicketRoute, kind: TicketKind, usd: f64, price: Option<f64>) -> TicketRequest {
    TicketRequest {
        market_id: BTC.into(),
        currency: Currency::Usd,
        side: Side::Buy,
        kind,
        route,
        qty: None,
        notional: Some(usd),
        price,
        stop_loss: None,
        take_profit: None,
        targets: Vec::new(),
        accept_unchecked_key: false,
    }
}

fn sell_all(route: TicketRoute) -> TicketRequest {
    TicketRequest { side: Side::Sell, notional: None, ..buy(route, TicketKind::Market, 0.0, None) }
}

/// Preview and confirm in one go.
fn send(e: &mut Engine, r: TicketRequest) -> Result<TicketSent, String> {
    let p = e.ticket_preview(r);
    match p.token {
        Some(t) => e.ticket_confirm(&t),
        None => Err(p.blocked.unwrap()),
    }
}

fn demo(price: f64) -> Engine {
    let mut e = engine(price);
    e.set_demo_venues([Venue::Crypto].into_iter().collect(), Some(CostVenue::Bybit), true);
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: 50_000.0, eur: 0.0 }, e.hand_stamp());
    e
}

/// Everything a real hand order needs: armed, switched on, key checked, cash read.
fn live(price: f64) -> Engine {
    let mut e = engine(price);
    e.set_live(LiveConfig { armed: true, paper: false, dry_run: false, venues: [Venue::Crypto].into_iter().collect(), ..LiveConfig::default() });
    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    e.note_hand_rights(Venue::Crypto, Some(KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(true) }), e.hand_stamp());
    e.hand_set_live(Venue::Crypto, true, HAND_PHRASE).unwrap();
    e
}

fn filled(e: &mut Engine, id: &str, qty: f64, px: f64) {
    e.apply_live_ack(id, "v1");
    let mut bo = BrokerOrder::acknowledged("v1", None);
    bo.status = BrokerOrderStatus::Filled;
    bo.filled_qty = qty;
    bo.avg_price = Some(px);
    e.apply_live_update(id, LiveUpdate::from(bo));
}

// ── preview and confirmation ───────────────────────────────────────────────

#[test]
fn a_preview_sends_nothing_and_its_token_works_once() {
    let mut e = engine(50_000.0);
    let p = e.ticket_preview(buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None));
    assert!(p.blocked.is_none(), "{:?}", p.blocked);
    assert!(p.fee > 0.0 && p.est_price >= 50_000.0 && (p.total - p.notional - p.fee).abs() < 1e-9);
    assert!(e.positions.is_empty() && e.orders.is_empty(), "a preview only looks");

    let t = p.token.unwrap();
    assert!(!e.ticket_confirm(&t).unwrap().held);
    let pos = e.positions.get("hand-paper|crypto:BTC/USD").expect("booked to the practice book of its own");
    assert!(!pos.live && !pos.demo && (pos.qty - p.qty).abs() < 1e-12);
    assert_eq!((pos.stop, pos.target), (0.0, 0.0), "no levels the user did not set");
    assert!(e.ticket_confirm(&t).is_err(), "a second click finds nothing to send");
    assert_eq!(e.orders.len(), 1);
}

#[test]
fn an_old_preview_or_a_moved_price_needs_a_new_one() {
    let mut e = engine(50_000.0);
    let t = e.ticket_preview(buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None)).token.unwrap();
    e.advance_clock_for_test(TOKEN_MS + 1);
    set_price(&mut e, 50_000.0);
    assert!(e.ticket_confirm(&t).unwrap_err().contains("30 seconds"));

    let t = e.ticket_preview(buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None)).token.unwrap();
    set_price(&mut e, 50_400.0);
    assert!(e.ticket_confirm(&t).unwrap_err().contains("price moved"));
    assert!(e.orders.is_empty());
}

#[test]
fn the_risk_manager_judges_hand_buys_and_never_an_exit() {
    let mut e = engine(50_000.0);
    // 15 % of 100,000 is the most in one market: the preview shows the cut size.
    let p = e.ticket_preview(buy(TicketRoute::Paper, TicketKind::Market, 30_000.0, None));
    assert!(p.qty * 50_000.0 <= 15_000.0 + 1.0, "{}", p.qty);
    assert!(p.warnings.iter().any(|w| w.contains("cut")));

    send(&mut e, buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None)).unwrap();
    e.limits.kill_switch = true;
    assert!(send(&mut e, buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None)).unwrap_err().contains("kill switch"));
    send(&mut e, sell_all(TicketRoute::Paper)).expect("closing always passes");
    assert!(e.positions.is_empty());
}

#[test]
fn a_sell_only_closes_what_was_bought_by_hand_on_the_same_route() {
    let mut e = demo(50_000.0);
    assert!(send(&mut e, sell_all(TicketRoute::Paper)).unwrap_err().contains("hold no"));
    send(&mut e, buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None)).unwrap();
    assert!(send(&mut e, sell_all(TicketRoute::Demo)).unwrap_err().contains("hold no"), "practice coins are not at the demo venue");
    let mut r = sell_all(TicketRoute::Paper);
    r.qty = Some(1.0);
    assert!(send(&mut e, r).unwrap_err().contains("less than you want"));
}

#[test]
fn typing_errors_are_stopped() {
    let mut e = engine(50_000.0);
    let mut no = |r: TicketRequest, what: &str| {
        let why = e.ticket_preview(r).blocked.expect(what);
        assert!(why.contains(what), "{why}");
    };
    no(buy(TicketRoute::Paper, TicketKind::Limit, 100.0, Some(500_000.0)), "typo");
    no(buy(TicketRoute::Paper, TicketKind::Limit, 100.0, None), "enter a price");
    no(buy(TicketRoute::Paper, TicketKind::Stop, 100.0, Some(49_000.0)), "waits above");
    no(buy(TicketRoute::Paper, TicketKind::Market, 0.0, None), "enter an amount");
    no(buy(TicketRoute::Paper, TicketKind::Market, f64::NAN, None), "enter an amount");
    no(TicketRequest { stop_loss: Some(51_000.0), ..buy(TicketRoute::Paper, TicketKind::Market, 100.0, None) }, "must be below");
    no(TicketRequest { take_profit: Some(49_000.0), ..buy(TicketRoute::Paper, TicketKind::Market, 100.0, None) }, "must be above");
    no(TicketRequest { market_id: "crypto:NOPE/USD".into(), ..buy(TicketRoute::Paper, TicketKind::Market, 100.0, None) }, "unknown market");
}

// ── levels and waiting orders ──────────────────────────────────────────────

#[test]
fn the_users_stop_closes_the_position_and_never_trails() {
    let mut e = engine(50_000.0);
    let r = TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(60_000.0), ..buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None) };
    let p = e.ticket_preview(r.clone());
    assert!(p.at_stop.unwrap() < -20.0 && p.at_target.unwrap() > 180.0, "{p:?}");
    send(&mut e, r).unwrap();
    set_price(&mut e, 55_000.0);
    e.check_position_exits();
    let key = "hand-paper|crypto:BTC/USD";
    assert_eq!(e.positions[key].stop, 49_000.0, "the stop stays where the user put it");
    e.hand_set_levels(key, Some(54_000.0), None).unwrap();
    assert!(e.hand_set_levels(key, Some(56_000.0), None).is_err(), "above the price it would sell at once");
    assert!(e.hand_set_levels("crypto:BTC/USD", Some(1.0), None).is_err(), "only positions opened by hand");
    set_price(&mut e, 53_900.0);
    e.check_position_exits();
    assert!(e.positions.is_empty());
    assert!(e.state().hand.levels.is_empty());
}

#[test]
fn a_rounding_leftover_is_written_off_with_its_levels_but_not_while_an_order_is_open() {
    let mut e = engine(50_000.0);
    send(&mut e, TicketRequest { stop_loss: Some(49_000.0), ..buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None) }).unwrap();
    let key = "hand-paper|crypto:BTC/USD";
    e.hand_tick();
    assert!(e.positions.contains_key(key), "a real position stays");
    let orders = e.orders.len();
    e.positions.get_mut(key).unwrap().qty = 9e-9;
    e.in_flight_markets.insert(key.into());
    e.hand_tick();
    assert!(e.positions.contains_key(key), "its order may still fill");
    e.in_flight_markets.remove(key);
    e.hand_tick();
    assert!(e.positions.is_empty() && e.state().hand.levels.is_empty());
    assert_eq!(e.orders.len(), orders, "nothing was sold");
}

#[test]
fn a_practice_limit_waits_for_its_price_and_fills_there() {
    let mut e = engine(50_000.0);
    let s = send(&mut e, buy(TicketRoute::Paper, TicketKind::Limit, 1_000.0, Some(49_000.0))).unwrap();
    assert!(s.held && e.orders.is_empty());
    e.hand_tick();
    assert_eq!(e.state().hand.held.len(), 1, "the price is not there yet");
    e.advance_clock_for_test(10_000);
    e.fresh_crypto_prices_for_test();
    set_price(&mut e, 48_000.0);
    e.hand_tick();
    let o = &e.orders[0];
    assert_eq!((o.avg_fill_price, o.order_type), (Some(49_000.0), OrderType::Limit), "at its limit, not better");
    assert!(e.state().hand.held.is_empty());
}

#[test]
fn a_waiting_stop_fires_through_the_same_check_and_a_stale_price_never_fires_it() {
    let mut e = demo(50_000.0);
    let s = send(&mut e, buy(TicketRoute::Demo, TicketKind::Stop, 1_000.0, Some(51_000.0))).unwrap();
    assert!(s.held && e.drain_live_orders().is_empty(), "nothing is at the venue yet");
    set_price(&mut e, 51_500.0);
    e.advance_clock_for_test(3_600_000);
    e.hand_tick();
    assert!(e.drain_live_orders().is_empty(), "an hour old price is not the market");

    set_price(&mut e, 51_500.0);
    e.hand_tick();
    assert!(e.drain_live_orders().is_empty(), "the free cash is read first");
    assert_eq!(e.hand_due_reads().iter().map(|r| r.route).collect::<Vec<_>>(), vec![TicketRoute::Demo]);
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: 50_000.0, eur: 0.0 }, e.hand_stamp());
    e.hand_tick();
    let out = e.drain_live_orders();
    assert!(out.len() == 1 && out[0].demo && out[0].limit_price.is_none());
    assert!(e.state().hand.held.is_empty());
}

#[test]
fn the_kill_switch_takes_waiting_and_resting_buys_down() {
    let mut e = demo(50_000.0);
    send(&mut e, buy(TicketRoute::Demo, TicketKind::Limit, 1_000.0, Some(49_000.0))).unwrap();
    send(&mut e, buy(TicketRoute::Paper, TicketKind::Stop, 1_000.0, Some(51_000.0))).unwrap();
    let id = e.drain_live_orders()[0].order_id.clone();
    e.apply_live_ack(&id, "v1");
    assert!(!e.live_polls()[0].cancel);
    e.limits.kill_switch = true;
    e.hand_tick();
    assert!(e.live_polls()[0].cancel, "the resting buy is cancelled at the venue");
    assert!(e.state().hand.held.is_empty());
}

#[test]
fn waiting_orders_and_levels_survive_a_restart_but_a_real_buy_does_not() {
    let mut e = live(50_000.0);
    let r = TicketRequest { stop_loss: Some(49_000.0), ..buy(TicketRoute::Paper, TicketKind::Market, 1_000.0, None) };
    send(&mut e, r).unwrap();
    send(&mut e, buy(TicketRoute::Paper, TicketKind::Limit, 1_000.0, Some(49_500.0))).unwrap();
    send(&mut e, buy(TicketRoute::Live, TicketKind::Stop, 50.0, Some(51_000.0))).unwrap();
    assert_eq!(e.state().hand.held.len(), 2);
    let json = serde_json::to_string(&e.to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&json).unwrap());
    let h = back.state().hand;
    assert!(h.held.len() == 1 && h.held[0].request.route == TicketRoute::Paper, "{:?}", h.held);
    assert!(h.live_on.is_empty(), "real hand trading is off after a restart");
    assert_eq!(h.levels[0].stop_loss, 49_000.0);
}

// ── real money ─────────────────────────────────────────────────────────────

#[test]
fn a_new_install_sends_no_real_hand_order() {
    let mut e = engine(50_000.0);
    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    let real = || buy(TicketRoute::Live, TicketKind::Market, 50.0, None);
    assert!(send(&mut e, real()).unwrap_err().contains("not armed"));
    assert!(e.hand_set_live(Venue::Crypto, true, HAND_PHRASE).is_err(), "the arm comes first");

    e.set_live(LiveConfig { armed: true, paper: false, dry_run: false, venues: [Venue::Crypto].into_iter().collect(), ..LiveConfig::default() });
    assert!(send(&mut e, real()).unwrap_err().contains("off for this venue"), "the arm alone is not enough");
    assert!(e.hand_set_live(Venue::Crypto, true, "yes").is_err());
    e.hand_set_live(Venue::Crypto, true, HAND_PHRASE).unwrap();
    let p = e.ticket_preview(real());
    assert!(p.needs_key_consent && p.blocked.unwrap().contains("could not check"));
    assert!(e.drain_live_orders().is_empty() && e.positions.is_empty());
}

#[test]
fn a_real_hand_order_goes_out_once_with_everything_in_place() {
    let mut e = live(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap().id;
    let out = e.drain_live_orders();
    assert_eq!(out.len(), 1);
    assert!(!out[0].demo && !out[0].paper && !out[0].reduce_only && !out[0].client_order_id.is_empty());
    assert!(send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 10.0, None)).unwrap_err().contains("still open"));
    filled(&mut e, &id, out[0].qty, 50_010.0);
    let p = &e.positions["hand|crypto:BTC/USD"];
    assert!(p.live && p.stop == 0.0);
    assert!(e.state().positions.iter().any(|p| p.book_name.as_deref() == Some("By hand")));
    // The exit needs the arm only: neither the switch, nor cash, nor limits.
    e.hand_set_live(Venue::Crypto, false, "").unwrap();
    send(&mut e, sell_all(TicketRoute::Live)).unwrap();
    assert!(e.drain_live_orders()[0].reduce_only);
}

#[test]
fn the_users_limits_the_cash_and_the_key_each_stop_a_real_buy() {
    let mut e = live(50_000.0);
    let real = |usd| buy(TicketRoute::Live, TicketKind::Market, usd, None);
    assert!(send(&mut e, real(150.0)).unwrap_err().contains("per order"));
    e.hand_set_limits(HandLimits { per_order_usd: 90.0, per_day_usd: 100.0 }).unwrap();
    let id = send(&mut e, real(60.0)).unwrap().id;
    let q = e.drain_live_orders()[0].qty;
    filled(&mut e, &id, q, 50_000.0);
    assert!(send(&mut e, real(60.0)).unwrap_err().contains("per day"));
    assert!((e.state().hand.spent_today_usd - 60.0).abs() < 1.0);

    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 20.0, eur: 0.0 }, e.hand_stamp());
    assert!(send(&mut e, real(30.0)).unwrap_err().contains("free in the account"));
    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    e.advance_clock_for_test(CASH_MS + 1);
    e.fresh_crypto_prices_for_test();
    assert!(send(&mut e, real(30.0)).unwrap_err().contains("could not be read"), "an old reading does not count");

    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    e.note_hand_rights(Venue::Crypto, Some(KeyRights { trade: Some(true), withdraw: Some(true), ip_bound: None }), e.hand_stamp());
    let r = TicketRequest { accept_unchecked_key: true, ..real(30.0) };
    assert!(send(&mut e, r).unwrap_err().contains("may withdraw"), "no tick lets such a key through");
}

#[test]
fn a_rejected_order_does_not_use_up_the_day() {
    let mut e = live(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap().id;
    assert!(e.state().hand.spent_today_usd > 49.0);
    e.apply_live_reject(&id, "insufficient funds");
    assert_eq!(e.state().hand.spent_today_usd, 0.0);
}

#[test]
fn higher_limits_a_disarm_and_another_exchange_switch_it_off() {
    let mut e = live(50_000.0);
    e.hand_set_limits(HandLimits { per_order_usd: 50.0, per_day_usd: 300.0 }).unwrap();
    assert_eq!(e.state().hand.live_on, vec![Venue::Crypto], "a lower limit needs no phrase");
    e.hand_set_limits(HandLimits { per_order_usd: 500.0, per_day_usd: 900.0 }).unwrap();
    assert!(e.state().hand.live_on.is_empty());
    assert!(e.hand_set_limits(HandLimits { per_order_usd: f64::INFINITY, per_day_usd: 1.0 }).is_err());

    let mut e = live(50_000.0);
    send(&mut e, buy(TicketRoute::Live, TicketKind::Stop, 50.0, Some(51_000.0))).unwrap();
    e.set_live(LiveConfig::default());
    assert!(e.state().hand.live_on.is_empty() && e.state().hand.held.is_empty(), "a real buy never waits across a disarm");

    let mut e = live(50_000.0);
    e.set_crypto_cost_venue(Some(CostVenue::Bybit));
    assert!(e.state().hand.live_on.is_empty());
}

// ── at the venue ───────────────────────────────────────────────────────────

#[test]
fn a_limit_rests_at_the_venue_past_the_order_timeout_until_it_is_cancelled() {
    let mut e = demo(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Demo, TicketKind::Limit, 1_000.0, Some(49_000.0))).unwrap().id;
    let out = e.drain_live_orders();
    assert_eq!((out[0].limit_price, out[0].ioc), (Some(49_000.0), false));
    e.apply_live_ack(&id, "v1");
    e.inflight.get_mut(&id).unwrap().submitted_at -= 2 * 3_600_000;
    let p = &e.live_polls()[0];
    assert!(!p.cancel, "two hours is not overdue for a limit order");
    e.note_order_seen(&id);
    assert!(e.live_polls().is_empty(), "asked again in ten seconds, not at every tick");
    e.ticket_cancel(&id).unwrap();
    assert!(e.live_polls()[0].cancel);
    assert!(e.ticket_cancel("ord_none").is_err());
}

#[test]
fn a_resting_hand_order_makes_way_for_an_exit() {
    let mut e = demo(50_000.0);
    // Another book holds a demo position in the same market.
    let i = e.ensure_manual_strategy();
    let m = e.markets.iter().find(|m| m.id == BTC).unwrap().clone();
    e.settle_fill_on("", i, &m, Side::Buy, 0.1, 50_000.0, 0.0, 50_000.0, false, true, false);
    send(&mut e, buy(TicketRoute::Demo, TicketKind::Limit, 1_000.0, Some(49_900.0))).unwrap();
    let id = e.drain_live_orders()[0].order_id.clone();
    e.apply_live_ack(&id, "v1");
    e.flatten(BTC);
    assert!(e.drain_live_orders().is_empty(), "the two could meet at the venue");
    assert!(e.live_polls()[0].cancel, "so the hand order goes first");

    // Far from the market it is in nobody's way.
    let mut e = demo(50_000.0);
    let i = e.ensure_manual_strategy();
    e.settle_fill_on("", i, &m, Side::Buy, 0.1, 50_000.0, 0.0, 50_000.0, false, true, false);
    send(&mut e, buy(TicketRoute::Demo, TicketKind::Limit, 1_000.0, Some(45_000.0))).unwrap();
    e.drain_live_orders();
    e.flatten(BTC);
    assert_eq!(e.drain_live_orders().len(), 1);
}

/// A venue that takes the order and loses the answer.
#[derive(Clone)]
struct Lossy {
    submits: Arc<AtomicUsize>,
    /// What the lookup says.
    known: Arc<std::sync::Mutex<Result<Option<BrokerOrder>, &'static str>>>,
    error: fn() -> ConnectorError,
    /// The lookup gets no answer either.
    outage: Arc<std::sync::Mutex<bool>>,
}

impl Lossy {
    fn new(error: fn() -> ConnectorError) -> Self {
        Lossy { submits: Arc::default(), known: Arc::new(std::sync::Mutex::new(Ok(None))), error, outage: Arc::default() }
    }
}

#[async_trait::async_trait]
impl MarketConnector for Lossy {
    fn venue(&self) -> Venue {
        Venue::Crypto
    }
    fn is_live_ready(&self) -> bool {
        true
    }
    async fn verify(&self) -> Result<String, ConnectorError> {
        Ok("mock".into())
    }
    async fn submit_order(&self, _: crate::connectors::OrderRequest) -> Result<BrokerOrder, ConnectorError> {
        self.submits.fetch_add(1, Ordering::SeqCst);
        Err((self.error)())
    }
    async fn order_status(&self, id: &str, _: &str) -> Result<BrokerOrder, ConnectorError> {
        Ok(BrokerOrder::acknowledged(id, None))
    }
    async fn cancel_order(&self, _: &str, _: &str) -> Result<(), ConnectorError> {
        Ok(())
    }
    async fn order_by_client_id(&self, _: &str, _: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
        if *self.outage.lock().unwrap() {
            return Err(timed_out());
        }
        self.known.lock().unwrap().clone().map_err(ConnectorError::Unimplemented)
    }
}

impl ConnectorSource for Lossy {
    fn connector_for(&self, _: Venue, _: Environment, _: bool, _: bool) -> Result<Box<dyn MarketConnector>, String> {
        Ok(Box::new(self.clone()))
    }
    fn maker_venue(&self) -> Option<Box<dyn MarketConnector>> {
        None
    }
}

fn timed_out() -> ConnectorError {
    ConnectorError::Network("timed out".into())
}

#[tokio::test]
async fn a_lost_answer_is_looked_up_and_booked_never_sent_again() {
    let v = Lossy::new(timed_out);
    let mut e = live(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap().id;
    let qty = e.pending_live[0].qty;
    let e = std::sync::Mutex::new(e);
    execution::cycle_orders(&e, &v).await;
    execution::cycle_orders(&e, &v).await;
    {
        let mut g = e.lock().unwrap();
        assert_eq!(g.client_lookups().len(), 1, "\"no such order\" right away is not believed");
        assert!(g.state().hand.resting[0].unclear);
        assert!(send(&mut g, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).is_err(), "the market stays blocked");
    }
    let mut bo = BrokerOrder::acknowledged("v9", None);
    bo.status = BrokerOrderStatus::Filled;
    bo.filled_qty = qty;
    bo.avg_price = Some(50_020.0);
    *v.known.lock().unwrap() = Ok(Some(bo));
    execution::cycle_orders(&e, &v).await;
    let g = e.lock().unwrap();
    assert!(g.positions["hand|crypto:BTC/USD"].live && g.orders.iter().any(|o| o.id == id && o.status == OrderStatus::Filled));
    assert!(g.client_lookups().is_empty() && !g.in_flight_markets.contains("hand|crypto:BTC/USD"));
    assert_eq!(v.submits.load(Ordering::SeqCst), 1);
}

#[tokio::test]
async fn an_order_nobody_can_find_is_closed_loudly() {
    for (known, says) in [(Ok(None), "never reached the venue"), (Err("no lookup"), "Check the account at the exchange")] {
        let v = Lossy::new(timed_out);
        *v.known.lock().unwrap() = known;
        let mut e = live(50_000.0);
        let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap().id;
        let e = std::sync::Mutex::new(e);
        execution::submit_pending(&e, &v).await;
        e.lock().unwrap().advance_clock_for_test(16_000);
        execution::cycle_orders(&e, &v).await;
        let g = e.lock().unwrap();
        let o = g.orders.iter().find(|o| o.id == id).unwrap();
        assert!(o.status == OrderStatus::Rejected && o.reject_reason.as_deref().unwrap().contains(says), "{o:?}");
        assert!(g.positions.is_empty() && g.inflight.is_empty());
        assert_eq!(v.submits.load(Ordering::SeqCst), 1);
    }
}

#[tokio::test]
async fn an_order_that_was_not_sent_is_simply_refused() {
    let v = Lossy::new(|| ConnectorError::NotSent("connection refused".into()));
    let mut e = live(50_000.0);
    send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap();
    let e = std::sync::Mutex::new(e);
    execution::cycle_orders(&e, &v).await;
    let g = e.lock().unwrap();
    assert!(g.client_lookups().is_empty() && g.inflight.is_empty());
    assert_eq!(g.orders[0].status, OrderStatus::Rejected);
}

// ── found by a second pair of eyes ─────────────────────────────────────────

/// A demo position bought by hand, and the id of nothing in the way.
fn holding(price: f64) -> Engine {
    let mut e = demo(price);
    let id = send(&mut e, buy(TicketRoute::Demo, TicketKind::Market, 1_000.0, None)).unwrap().id;
    let qty = e.drain_live_orders()[0].qty;
    filled(&mut e, &id, qty, price);
    assert!(e.positions.contains_key("hand-demo|crypto:BTC/USD"));
    e
}

fn stop_sell(route: TicketRoute, price: f64) -> TicketRequest {
    TicketRequest { kind: TicketKind::Stop, price: Some(price), ..sell_all(route) }
}

#[test]
fn a_refused_stop_sell_stays_on_until_the_coins_are_sold() {
    let mut e = holding(50_000.0);
    send(&mut e, stop_sell(TicketRoute::Demo, 49_000.0)).unwrap();
    set_price(&mut e, 48_900.0);
    e.hand_tick();
    let first = e.drain_live_orders().remove(0);
    assert_eq!(e.state().hand.held[0].out.as_ref(), Some(&first.order_id));
    e.hand_tick();
    assert!(e.drain_live_orders().is_empty(), "one order at a time");

    e.apply_live_reject(&first.order_id, "rate limited");
    e.hand_tick();
    assert!(e.state().hand.held[0].out.is_none(), "refused: the stop is still there");
    e.live_backoff_until.clear();
    e.route_backoff_until.clear();
    e.hand_tick();
    let second = e.drain_live_orders().remove(0);

    // Half of it fills, then the venue ends the order.
    e.apply_live_ack(&second.order_id, "v2");
    let mut bo = BrokerOrder::acknowledged("v2", None);
    bo.status = BrokerOrderStatus::Canceled;
    bo.filled_qty = second.qty / 2.0;
    bo.avg_price = Some(48_900.0);
    e.apply_live_update(&second.order_id, LiveUpdate::from(bo));
    e.hand_tick();
    let third = e.drain_live_orders().remove(0);
    assert!((third.qty - second.qty / 2.0).abs() < 1e-7, "only the rest: {} of {}", third.qty, second.qty);
    filled(&mut e, &third.order_id, third.qty, 48_900.0);
    e.hand_tick();
    assert!(e.state().hand.held.is_empty() && e.drain_live_orders().is_empty());
}

#[test]
fn a_stop_sell_whose_order_got_lost_is_not_sent_again() {
    let mut e = holding(50_000.0);
    send(&mut e, stop_sell(TicketRoute::Demo, 49_000.0)).unwrap();
    set_price(&mut e, 48_900.0);
    e.hand_tick();
    let id = e.drain_live_orders().remove(0).order_id;
    e.apply_submit_unknown(&id, "timed out");
    e.apply_lookup_failed(&id, "keys removed");
    e.hand_tick();
    assert!(e.state().hand.held.is_empty() && e.drain_live_orders().is_empty());
}

#[test]
fn a_due_stop_sell_takes_the_users_own_limit_out_of_the_way() {
    let mut e = holding(50_000.0);
    let limit = TicketRequest { kind: TicketKind::Limit, price: Some(52_000.0), ..sell_all(TicketRoute::Demo) };
    send(&mut e, stop_sell(TicketRoute::Demo, 49_000.0)).unwrap();
    let id = send(&mut e, limit).unwrap().id;
    e.drain_live_orders();
    e.apply_live_ack(&id, "v2");
    e.hand_tick();
    assert!(!e.live_polls()[0].cancel, "the stop is not due yet");
    set_price(&mut e, 48_900.0);
    e.hand_tick();
    assert!(e.live_polls()[0].cancel && e.drain_live_orders().is_empty(), "first the limit goes");
    let mut bo = BrokerOrder::acknowledged("v2", None);
    bo.status = BrokerOrderStatus::Canceled;
    e.apply_live_update(&id, LiveUpdate::from(bo));
    e.hand_tick();
    assert_eq!(e.drain_live_orders().len(), 1, "then the stop");
}

#[test]
fn an_exit_on_the_demo_leaves_a_real_resting_order_alone() {
    let mut e = live(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Limit, 50.0, Some(49_900.0))).unwrap().id;
    e.drain_live_orders();
    e.apply_live_ack(&id, "v1");
    e.hand_stand_down("", BTC, true, "a demo exit");
    assert!(!e.live_polls()[0].cancel);
    e.hand_stand_down("", BTC, false, "a real exit");
    assert!(e.live_polls()[0].cancel);
}

#[test]
fn another_exchange_never_gets_the_orders_of_the_first() {
    let bybit = |e: &mut Engine| e.set_demo_venues([Venue::Crypto].into_iter().collect(), Some(CostVenue::Bybit), true);
    let okx = |e: &mut Engine| e.set_demo_venues([Venue::Crypto].into_iter().collect(), Some(CostVenue::Okx), true);
    let mut e = holding(50_000.0);
    e.hand_set_levels("hand-demo|crypto:BTC/USD", Some(49_500.0), None).unwrap();
    send(&mut e, stop_sell(TicketRoute::Demo, 49_000.0)).unwrap();
    send(&mut e, buy(TicketRoute::Demo, TicketKind::Stop, 100.0, Some(51_000.0))).unwrap();
    okx(&mut e);
    assert!(send(&mut e, sell_all(TicketRoute::Demo)).unwrap_err().contains("bought this at"));
    e.flatten("hand-demo|crypto:BTC/USD");
    set_price(&mut e, 48_900.0);
    e.hand_tick();
    assert!(e.drain_live_orders().is_empty(), "no stop, no sell all: those coins are elsewhere");
    set_price(&mut e, 51_100.0);
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: 50_000.0, eur: 0.0 }, e.hand_stamp());
    e.hand_tick();
    assert!(e.drain_live_orders().is_empty(), "nor the waiting buy");
    assert_eq!(e.state().hand.held.len(), 1, "the stop sell waits for its exchange");
    bybit(&mut e);
    set_price(&mut e, 48_900.0);
    e.hand_tick();
    assert_eq!(e.drain_live_orders().len(), 1);

    // An order resting there is neither asked for nor called missing.
    let mut e = demo(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Demo, TicketKind::Limit, 100.0, Some(49_000.0))).unwrap().id;
    e.drain_live_orders();
    e.apply_submit_unknown(&id, "timed out");
    assert_eq!(e.client_lookups().len(), 1);
    okx(&mut e);
    assert!(e.client_lookups().is_empty() && e.live_polls().is_empty());
    assert_eq!(e.state().hand.resting[0].elsewhere.as_deref(), Some("bybit"));
    e.ticket_cancel(&id).unwrap();
    assert!(e.orders[0].reject_reason.as_ref().unwrap().contains("status unknown"));
}

#[test]
fn an_order_with_an_unknown_end_still_counts_against_the_day() {
    let mut e = live(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap().id;
    e.apply_submit_unknown(&id, "timed out");
    e.apply_lookup_failed(&id, "no answer");
    let spent = e.state().hand.spent_today_usd;
    assert!(spent > 50.0, "with its fee: {spent}");

    let mut e = live(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap().id;
    e.apply_live_ack(&id, "v1");
    e.apply_live_reject(&id, "could not read order v1 from the venue");
    assert!(e.state().hand.spent_today_usd > 50.0);
    assert!(e.orders[0].reject_reason.as_ref().unwrap().contains("status unknown"));
    let json = serde_json::to_string(&e.to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&json).unwrap());
    assert!(back.state().hand.spent_today_usd > 50.0, "after a restart too");
}

#[test]
fn money_in_open_buys_is_not_free_and_an_old_reading_is_thrown_away() {
    let mut e = demo(50_000.0);
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    let id = send(&mut e, buy(TicketRoute::Demo, TicketKind::Market, 800.0, None)).unwrap().id;
    let p = e.ticket_preview(buy(TicketRoute::Demo, TicketKind::Limit, 100.0, Some(49_000.0)));
    assert!(p.free_cash.unwrap() < 201.0, "{:?}", p.free_cash);

    let before = e.hand_stamp();
    let qty = e.drain_live_orders()[0].qty;
    filled(&mut e, &id, qty, 50_000.0);
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: 1_000.0, eur: 0.0 }, before);
    let r = buy(TicketRoute::Demo, TicketKind::Limit, 100.0, Some(49_000.0));
    assert!(e.ticket_preview(r.clone()).free_cash.unwrap() < 201.0, "a reading from before the fill");
    assert!(e.hand_reads(&r).1.cash, "the next preview reads again");

    let mut e = live(50_000.0);
    let before = e.hand_stamp();
    e.hand_keys_changed(Venue::Crypto);
    e.note_hand_rights(Venue::Crypto, Some(KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: None }), before);
    assert!(e.hand_reads(&buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).1.rights, "that was the old key");
}

#[test]
fn a_hand_book_never_takes_over_what_the_user_already_had() {
    let mut e = engine(50_000.0);
    let i = e.ensure_manual_strategy();
    let m = e.markets.iter().find(|m| m.venue == Venue::Alpaca && !m.symbol.contains('/')).unwrap().clone();
    let at = |qty: f64| [crate::connectors::BrokerPosition { symbol: m.symbol.clone(), qty, avg_price: 90.0, market_value: 0.0 }];
    let (paper, hand) = (format!("hand-paper|{}", m.id), format!("hand|{}", m.id));
    e.settle_fill_on("hand-paper", i, &m, Side::Buy, 1.0, 100.0, 0.0, 100.0, false, false, false);
    e.reconcile_positions(Venue::Alpaca, &at(100.0), false);
    assert!(e.positions[&paper].qty == 1.0 && !e.positions[&paper].live, "practice shares are only here");

    e.settle_fill_on("hand", i, &m, Side::Buy, 2.0, 100.0, 0.0, 100.0, true, false, false);
    e.reconcile_positions(Venue::Alpaca, &at(102.0), false);
    assert_eq!((e.positions[&hand].qty, e.positions[&hand].avg_price), (2.0, 100.0), "not the 100 from before");
    assert_eq!(e.positions[&paper].qty, 1.0);
    e.reconcile_positions(Venue::Alpaca, &at(1.0), false);
    assert_eq!(e.positions[&hand].qty, 1.0, "less at the venue is believed");

    // Next to the main book, the main book takes the difference.
    e.settle_fill_on("", i, &m, Side::Buy, 10.0, 100.0, 0.0, 100.0, true, false, false);
    e.reconcile_positions(Venue::Alpaca, &at(15.0), false);
    assert!(e.positions[&hand].qty == 1.0 && (e.positions[&m.id].qty - 14.0).abs() < 1e-9);
}

#[tokio::test]
async fn a_hand_order_is_looked_up_for_as_long_as_the_outage_lasts() {
    let v = Lossy::new(timed_out);
    let mut e = live(50_000.0);
    let id = send(&mut e, buy(TicketRoute::Live, TicketKind::Market, 50.0, None)).unwrap().id;
    e.drain_live_orders();
    e.apply_submit_unknown(&id, "timed out");
    e.inflight.get_mut(&id).unwrap().submitted_at -= 3_600_000;
    let e = std::sync::Mutex::new(e);
    *v.outage.lock().unwrap() = true;
    execution::lookup_unacknowledged(&e, &v).await;
    assert!(e.lock().unwrap().inflight.contains_key(&id), "an hour without an answer is still no answer");
    assert!(e.lock().unwrap().client_lookups().is_empty(), "asked again in ten seconds");

    // Back again, but the order is older than the list the venue searches.
    *v.outage.lock().unwrap() = false;
    {
        let mut g = e.lock().unwrap();
        g.inflight.get_mut(&id).unwrap().hand.as_mut().unwrap().seen_ms = 0;
        g.orders.iter_mut().find(|o| o.id == id).unwrap().ts -= 3 * 86_400_000;
    }
    execution::lookup_unacknowledged(&e, &v).await;
    let g = e.lock().unwrap();
    assert!(g.orders[0].reject_reason.as_ref().unwrap().contains("status unknown"), "{:?}", g.orders[0].reject_reason);
}

/// A real order shows the fee of the account's own tier once its exchange
/// named it, and the lowest tier of the exchange's fee page before. Practice
/// money keeps the cost model its fills use. Next to it: the same order at
/// every exchange, worked out.
#[test]
fn a_real_order_shows_the_fee_the_account_pays_and_says_where_it_comes_from() {
    let mut e = live(50_000.0);
    let r = buy(TicketRoute::Live, TicketKind::Market, 100.0, None);
    assert_eq!(e.hand_reads(&r).1.fees.as_deref(), Some("BTC/USD"), "the account's tier is asked for");
    let p = e.ticket_preview(r.clone());
    assert!((p.fee / p.notional - 0.008).abs() < 1e-9, "Kraken's tier 1 since 2026-07-09: {} of {}", p.fee, p.notional);
    assert!(p.fee_source.contains("lowest tier"), "{}", p.fee_source);
    assert_eq!(p.fee_elsewhere.len(), 6);
    let here: Vec<_> = p.fee_elsewhere.iter().filter(|f| f.this).collect();
    assert!(here.len() == 1 && here[0].exchange == "Kraken" && (here[0].fee - p.fee).abs() < 1e-9, "{:?}", p.fee_elsewhere);
    let bitvavo = p.fee_elsewhere.iter().find(|f| f.exchange == "Bitvavo").unwrap();
    assert!((bitvavo.fee - p.notional * 0.0025).abs() < 1e-9, "{bitvavo:?}");

    e.note_hand_fees(BTC, Some(FeeRates { maker: 0.002, taker: 0.004 }), e.hand_stamp());
    assert!(e.hand_reads(&r).1.fees.is_none(), "once a day");
    let p = e.ticket_preview(r);
    assert!((p.fee / p.notional - 0.004).abs() < 1e-9, "{}", p.fee);
    assert!(p.fee_source.contains("own rate"), "{}", p.fee_source);
    let p = e.ticket_preview(buy(TicketRoute::Live, TicketKind::Limit, 100.0, Some(49_000.0)));
    assert!((p.fee / p.notional - 0.002).abs() < 1e-9, "a resting limit pays the maker rate: {}", p.fee);

    let mut e = engine(50_000.0);
    let p = e.ticket_preview(buy(TicketRoute::Paper, TicketKind::Market, 100.0, None));
    let model = e.cost_model(e.markets.iter().find(|m| m.id == BTC).unwrap());
    assert!((p.fee / p.notional - model.taker_bps / 10_000.0).abs() < 1e-9, "practice money is not repriced");
    assert!(p.fee_source.contains("Practice") && p.fee_elsewhere.iter().all(|f| !f.this));
}
