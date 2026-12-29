//! Auto plans: every order goes through the hand ticket, the plan's caps, the
//! kill switch, a restart and the rules for real money. Everything runs
//! against the engine's own paper fills and recorded venues: no real order.

use super::auto_plan::*;
use super::euro::{Currency, HandCash};
use super::ticket::*;
use super::*;
use crate::connectors::{BrokerOrder, KeyRights};

const BTC: &str = "crypto:BTC/USD";
const ETH: &str = "crypto:ETH/USD";
const DAY: i64 = 86_400_000;

fn engine() -> Engine {
    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    price(&mut e, BTC, 50_000.0);
    price(&mut e, ETH, 2_500.0);
    e
}

fn price(e: &mut Engine, id: &str, p: f64) {
    let now = e.now();
    let m = e.markets.iter_mut().find(|m| m.id == id).unwrap();
    m.price = p;
    m.updated_at = now;
}

/// Move the clock and keep the prices fresh.
fn later(e: &mut Engine, ms: i64) {
    e.advance_clock_for_test(ms);
    e.fresh_crypto_prices_for_test();
}

fn live() -> Engine {
    let mut e = engine();
    e.set_live(LiveConfig { armed: true, paper: false, dry_run: false, venues: [Venue::Crypto].into_iter().collect(), ..LiveConfig::default() });
    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, e.hand_stamp());
    e.note_hand_rights(Venue::Crypto, Some(KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(true) }), e.hand_stamp());
    e.hand_set_live(Venue::Crypto, true, HAND_PHRASE).unwrap();
    e
}

fn caps(order: f64, day: f64, month: f64) -> PlanCaps {
    PlanCaps { per_order_usd: order, per_day_usd: day, per_month_usd: month }
}

fn buy_plan(route: TicketRoute, usd: f64, c: PlanCaps) -> PlanSpec {
    PlanSpec { name: String::new(), kind: PlanKind::Buy { market_id: BTC.into(), usd, every: Every::Day }, route, caps: c, phrase: String::new() }
}

fn hand_buy(e: &mut Engine, id: &str, usd: f64) {
    let r = TicketRequest {
        market_id: id.into(),
        currency: Currency::Usd,
        side: Side::Buy,
        kind: TicketKind::Market,
        route: TicketRoute::Paper,
        qty: None,
        notional: Some(usd),
        price: None,
        stop_loss: None,
        take_profit: None,
        targets: Vec::new(),
        accept_unchecked_key: false,
    };
    let p = e.ticket_preview(r);
    e.ticket_confirm(&p.token.unwrap()).unwrap();
}

/// What the host does each pass, without the account reads.
fn run(e: &mut Engine) -> Vec<Result<String, String>> {
    let due = e.auto_due();
    due.iter()
        .map(|s| {
            let p = e.ticket_preview(s.request.clone());
            e.auto_send(s, p)
        })
        .collect()
}

fn held(e: &Engine, book: &str, id: &str) -> f64 {
    e.positions.get(&pos_key(book, id)).map_or(0.0, |p| p.qty)
}

fn plan(e: &Engine) -> PlanView {
    e.state().auto.plans.remove(0)
}

// ── buying on a schedule ───────────────────────────────────────────────────

#[test]
fn a_buy_plan_buys_once_a_period_through_the_hand_ticket() {
    let mut e = engine();
    e.auto_create(buy_plan(TicketRoute::Paper, 50.0, caps(60.0, 60.0, 2_000.0))).unwrap();
    let r = run(&mut e);
    assert_eq!(r.len(), 1);
    assert!(r[0].as_ref().unwrap().starts_with("Bought"), "{r:?}");
    let q = held(&e, "hand-paper", BTC);
    assert!((q * 50_000.0 - 50.0).abs() < 1.0, "about $50 of BTC in the practice hand book: {q}");
    assert!(run(&mut e).is_empty(), "nothing more today");
    let p = plan(&e);
    assert!((p.spent_today_usd - 50.0).abs() < 1.0 && p.plan.runs.last().unwrap().usd > 49.0);

    later(&mut e, DAY);
    assert_eq!(run(&mut e).len(), 1);
    assert!(held(&e, "hand-paper", BTC) > q * 1.9);
}

#[test]
fn the_plans_caps_stop_a_buy_and_it_does_not_try_again_in_a_loop() {
    let mut e = engine();
    assert!(e.auto_create(buy_plan(TicketRoute::Paper, 50.0, caps(40.0, 60.0, 100.0))).unwrap_err().contains("per order"));
    assert!(e.auto_create(buy_plan(TicketRoute::Paper, 50.0, caps(60.0, 50.0, 100.0))).unwrap_err().contains("grow"));
    let id = e.auto_create(buy_plan(TicketRoute::Paper, 50.0, caps(60.0, 60.0, 1_000.0))).unwrap();
    run(&mut e);
    // Due again on the same day: the day's cap holds.
    let now = e.now();
    e.auto.plans[0].next_ms = now;
    let r = run(&mut e);
    assert!(r[0].as_ref().unwrap_err().contains("today"), "{r:?}");
    assert!(run(&mut e).is_empty(), "the next try is at the next slot, not the next tick");
    assert!(!plan(&e).plan.runs.last().unwrap().ok);
    // The month's cap, with room left for the day.
    e.auto.plans[0].caps.per_day_usd = 2_000.0;
    e.auto.plans[0].spent.push((now, 960.0));
    e.auto.plans[0].next_ms = now;
    assert!(run(&mut e)[0].as_ref().unwrap_err().contains("this month"));
    let q = held(&e, "hand-paper", BTC);
    assert!((q * 50_000.0 - 50.0).abs() < 1.0, "only the first buy went out");
    e.auto_delete(&id).unwrap();
    assert!(e.state().auto.plans.is_empty() && held(&e, "hand-paper", BTC) == q, "what it bought stays");
}

#[test]
fn the_kill_switch_holds_every_plan_at_once() {
    let mut e = engine();
    let id = e.auto_create(buy_plan(TicketRoute::Paper, 50.0, caps(60.0, 60.0, 2_000.0))).unwrap();
    let due = e.auto_due();
    let p = e.ticket_preview(due[0].request.clone());
    e.set_kill(true);
    assert!(e.auto_send(&due[0], p).unwrap_err().contains("kill switch"), "a step already previewed is not sent");
    assert_eq!(held(&e, "hand-paper", BTC), 0.0);
    later(&mut e, DAY);
    assert!(e.auto_due().is_empty() && e.state().auto.held);
    e.auto_pause(&id).unwrap();
    assert!(e.auto_resume(&id, "").unwrap_err().contains("kill switch"));
}

#[test]
fn a_blocked_preview_is_recorded_with_its_reason() {
    let mut e = live();
    e.auto_create(PlanSpec { phrase: PLAN_PHRASE.into(), ..buy_plan(TicketRoute::Live, 50.0, caps(60.0, 60.0, 500.0)) }).unwrap();
    e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 10.0, eur: 0.0 }, e.hand_stamp());
    let r = run(&mut e);
    assert!(r[0].as_ref().unwrap_err().contains("free in the account"), "{r:?}");
    assert!(e.drain_live_orders().is_empty());
    let p = plan(&e);
    assert!(p.plan.next_ms > e.now() && p.spent_today_usd == 0.0);
}

// ── a restart ──────────────────────────────────────────────────────────────

#[test]
fn after_a_restart_plans_wait_and_missed_buys_are_not_made_up() {
    let mut e = engine();
    let id = e.auto_create(buy_plan(TicketRoute::Paper, 50.0, caps(60.0, 60.0, 2_000.0))).unwrap();
    run(&mut e);
    let json = serde_json::to_string(&e.to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&json).unwrap());
    back.fresh_crypto_prices_for_test();
    let p = plan(&back);
    assert_eq!(p.plan.state, PlanState::Paused);
    assert!(p.plan.note.contains("not made up"), "{}", p.plan.note);
    later(&mut back, 3 * DAY + 1);
    assert!(back.auto_due().is_empty(), "nothing runs until the user resumes");
    let text = back.auto_resume(&id, "").unwrap();
    assert!(text.contains("not made up"), "{text}");
    assert!(back.auto_due().is_empty(), "three missed days are not bought at once");
    let p = plan(&back);
    assert!(p.plan.next_ms > back.now() && p.plan.next_ms - back.now() < DAY);
}

// ── real money ─────────────────────────────────────────────────────────────

#[test]
fn real_money_needs_the_phrase_the_switch_and_caps_inside_the_hand_limits() {
    let mut e = engine();
    let spec = |phrase: &str, order: f64| PlanSpec { phrase: phrase.into(), ..buy_plan(TicketRoute::Live, 50.0, caps(order, order, 1_000.0)) };
    assert!(e.auto_create(spec("yes", 60.0)).unwrap_err().contains(PLAN_PHRASE));
    assert!(e.auto_create(spec(PLAN_PHRASE, 60.0)).unwrap_err().contains("real orders by hand"), "the hand switch comes first");
    let mut e = live();
    assert!(e.auto_create(spec(PLAN_PHRASE, 150.0)).unwrap_err().contains("your limits for real orders by hand"), "default hand limit $100 per order");
    let id = e.auto_create(spec(PLAN_PHRASE, 60.0)).unwrap();
    run(&mut e);
    let out = e.drain_live_orders();
    assert_eq!(out.len(), 1, "one real order, sent by the hand ticket");
    assert!(!out[0].demo && !out[0].paper);
    assert!((e.state().hand.spent_today_usd - 50.0).abs() < 1.0, "it counts against the hand day limit too");

    // Resume asks for the phrase again, and the switch must still be on.
    e.auto_pause(&id).unwrap();
    assert!(e.auto_resume(&id, "").unwrap_err().contains(PLAN_PHRASE));
    e.hand_set_live(Venue::Crypto, false, "").unwrap();
    assert!(e.auto_resume(&id, PLAN_PHRASE).unwrap_err().contains("real orders by hand"));
}

#[test]
fn a_real_plan_restored_after_a_restart_needs_the_switch_again() {
    let mut e = live();
    let id = e.auto_create(PlanSpec { phrase: PLAN_PHRASE.into(), ..buy_plan(TicketRoute::Live, 50.0, caps(60.0, 60.0, 500.0)) }).unwrap();
    let json = serde_json::to_string(&e.to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&json).unwrap());
    assert!(back.auto_resume(&id, PLAN_PHRASE).unwrap_err().contains("real orders by hand"), "real hand trading is off after a restart");
    assert!(back.auto_due().is_empty() && back.drain_live_orders().is_empty());
}

// ── keeping a mix ──────────────────────────────────────────────────────────

#[test]
fn a_mix_sells_what_grew_and_buys_what_fell_behind() {
    let mut e = engine();
    hand_buy(&mut e, BTC, 500.0);
    hand_buy(&mut e, ETH, 500.0);
    let mix = PlanKind::Mix { targets: vec![Target { market_id: BTC.into(), pct: 50.0 }, Target { market_id: ETH.into(), pct: 50.0 }], band_pct: 5.0, every: Every::Week };
    let spec = |kind| PlanSpec { name: "Mix".into(), kind, route: TicketRoute::Paper, caps: caps(500.0, 1_000.0, 2_000.0), phrase: String::new() };
    let bad = PlanKind::Mix { targets: vec![Target { market_id: BTC.into(), pct: 60.0 }, Target { market_id: ETH.into(), pct: 30.0 }], band_pct: 5.0, every: Every::Week };
    assert!(e.auto_create(spec(bad)).unwrap_err().contains("100%"));
    e.auto_create(spec(mix)).unwrap();
    assert!(run(&mut e).is_empty(), "inside the band: nothing to trade");

    later(&mut e, 7 * DAY);
    price(&mut e, BTC, 75_000.0);
    let due = e.auto_due();
    assert_eq!(due.len(), 1, "the sale alone first");
    assert!(due[0].request.side == Side::Sell && due[0].request.market_id == BTC);
    let p = e.ticket_preview(due[0].request.clone());
    e.auto_send(&due[0], p).unwrap();
    // Practice money fills at once: the buy comes on the next pass.
    let due = e.auto_due();
    assert_eq!(due.len(), 1);
    assert!(due[0].request.side == Side::Buy && due[0].request.market_id == ETH);
    let budget = e.auto.plans[0].rebuy.as_ref().unwrap().left;
    let p = e.ticket_preview(due[0].request.clone());
    assert!(p.total <= budget + 0.005, "fee included: {} of {budget}", p.total);
    e.auto_send(&due[0], p).unwrap();
    let (b, x) = (held(&e, "hand-paper", BTC) * 75_000.0, held(&e, "hand-paper", ETH) * 2_500.0);
    assert!((b / (b + x) - 0.5).abs() < 0.01, "back to half and half: {b} {x}");
    let p = plan(&e);
    assert!(p.plan.next_ms > e.now() && p.plan.rebuy.is_none());
}

#[test]
fn plans_buy_spot_only() {
    let mut e = engine();
    let perp = e.markets.iter().find(|m| m.venue == Venue::Perps).map(|m| m.id.clone());
    if let Some(id) = perp {
        let s = PlanSpec { kind: PlanKind::Buy { market_id: id, usd: 10.0, every: Every::Day }, ..buy_plan(TicketRoute::Paper, 10.0, caps(20.0, 20.0, 100.0)) };
        assert!(e.auto_create(s).unwrap_err().contains("spot"));
    }
    let s = PlanSpec { kind: PlanKind::Buy { market_id: "polymarket:btc-100k-2026".into(), usd: 10.0, every: Every::Day }, ..buy_plan(TicketRoute::Paper, 10.0, caps(20.0, 20.0, 100.0)) };
    assert!(e.auto_create(s).unwrap_err().contains("spot"));
}

// ── a trailing stop ────────────────────────────────────────────────────────

#[test]
fn a_trailing_stop_follows_the_price_up_and_never_down() {
    let mut e = engine();
    let spec = PlanSpec { name: String::new(), kind: PlanKind::Trail { market_id: BTC.into(), pct: 10.0 }, route: TicketRoute::Paper, caps: caps(0.0, 0.0, 0.0), phrase: String::new() };
    assert!(e.auto_create(spec.clone()).unwrap_err().contains("holding"));
    hand_buy(&mut e, BTC, 1_000.0);
    e.auto_create(spec.clone()).unwrap();
    assert!(e.auto_create(spec).unwrap_err().contains("already"));
    let key = pos_key("hand-paper", BTC);
    let stop = |e: &Engine| e.hand.saved.levels.get(&key).map_or(0.0, |l| l.0);
    assert!(run(&mut e).is_empty(), "a stop moves, nothing is bought");
    assert!((stop(&e) - 45_000.0).abs() < 1.0, "{}", stop(&e));

    later(&mut e, 61_000);
    price(&mut e, BTC, 60_000.0);
    run(&mut e);
    assert!((stop(&e) - 54_000.0).abs() < 1.0, "{}", stop(&e));
    later(&mut e, 61_000);
    price(&mut e, BTC, 56_000.0);
    run(&mut e);
    assert!((stop(&e) - 54_000.0).abs() < 1.0, "never down");
    later(&mut e, 61_000);
    price(&mut e, BTC, 60_050.0);
    run(&mut e);
    assert!((stop(&e) - 54_000.0).abs() < 1.0, "a tiny move does not replace the stop");
}

// ── the honest preview ─────────────────────────────────────────────────────

fn days(prices: &[f64]) -> Vec<(i64, f64)> {
    prices.iter().enumerate().map(|(i, p)| (1_700_000_000_000 + i as i64 * DAY, *p)).collect()
}

#[test]
fn buying_at_flat_prices_loses_exactly_the_costs() {
    let c = days(&[100.0; 30]);
    let s = sim_buy(&c, 10.0, Every::Day, 20.0).unwrap();
    assert_eq!(s.trades, 30);
    assert!((s.paid_usd - 300.0).abs() < 1e-9);
    assert!((s.value_usd - 300.0 * 0.998).abs() < 1e-9 && (s.costs_usd - 0.6).abs() < 1e-9);
    let w = sim_buy(&c, 10.0, Every::Week, 0.0).unwrap();
    assert_eq!(w.trades, 5);
}

#[test]
fn the_worst_moment_and_the_worst_year_are_shown() {
    // Down by half, then back.
    let mut p: Vec<f64> = (0..100).map(|i| 100.0 - i as f64 * 0.5).collect();
    p.extend((0..100).map(|i| 50.0 + i as f64 * 0.5));
    let c = days(&p);
    let s = sim_buy(&c, 10.0, Every::Day, 0.0).unwrap();
    assert!(s.worst_pct < -20.0 && s.max_fall_pct <= s.worst_pct + 1e-9, "new money does not hide the fall: {s:?}");
    assert!(s.value_usd > s.paid_usd, "buying on the way down pays back on the way up");

    let long = days(&(0..800).map(|i| if i < 400 { 100.0 + i as f64 } else { 500.0 - (i - 400) as f64 * 0.8 }).collect::<Vec<_>>());
    let w = worst_year(&long, |c| sim_buy(c, 10.0, Every::Week, 0.0).map(|s| s.value_usd / s.paid_usd - 1.0)).unwrap();
    assert!(w.result_pct < 0.0 && w.from_ms >= long[300].0, "{w:?}");
}

#[test]
fn a_trailing_stop_on_past_prices_sells_at_the_first_fall_below_it() {
    let c = days(&[100.0, 110.0, 120.0, 115.0, 107.0, 130.0]);
    let s = sim_trail(&c, 0.1, 1_000.0, 0.0).unwrap();
    assert_eq!(s.exit_ms, Some(c[4].0));
    assert!((s.value_usd - 1_070.0).abs() < 1e-6 && (s.hold_value_usd.unwrap() - 1_300.0).abs() < 1e-6);
}

#[test]
fn a_mix_on_past_prices_trades_only_outside_the_band() {
    let a = days(&[100.0, 100.0, 100.0, 200.0, 200.0]);
    let b = days(&[100.0; 5]);
    let rows = align(&[a, b]);
    let s = sim_mix(&rows, &[0.5, 0.5], 0.05, Every::Day, 1_000.0, 0.0).unwrap();
    assert_eq!(s.trades, 4, "two at the start, two when one coin doubled");
    assert!((s.value_usd - 1_500.0).abs() < 1e-6 && (s.hold_value_usd.unwrap() - 1_500.0).abs() < 1e-6);
}

#[test]
fn the_forecast_names_a_yearly_cost() {
    let e = engine();
    let k = PlanKind::Buy { market_id: BTC.into(), usd: 50.0, every: Every::Week };
    let s = Series { market_id: BTC.into(), closes: days(&[100.0; 60]) };
    let f = e.auto_forecast(&k, TicketRoute::Paper, 0.0, &[s]).unwrap();
    assert_eq!(f.runs_per_year, 52.0);
    assert!(f.cost_bps > 0.0 && (f.cost_year_usd - 50.0 * 52.0 * f.cost_bps / 1e4).abs() < 1e-9);
    assert!(f.sim.is_some());
}

// ── what it costs to carry ─────────────────────────────────────────────────

/// Twenty plans with full run lists: what a tick spends on them and what the
/// state sent to the page carries. Printed for the report; the bounds hold.
#[test]
fn twenty_full_plans_stay_small_and_quick() {
    let mut e = engine();
    for _ in 0..20 {
        e.auto_create(buy_plan(TicketRoute::Paper, 10.0, caps(20.0, 20.0, 1_000.0))).unwrap();
    }
    for p in e.auto.plans.iter_mut() {
        for i in 0..40 {
            p.record(i, true, "Bought $10.00 BTC/USD (hand_123)".into(), 10.0);
            p.spent.push((i, 10.0));
        }
        p.next_ms = i64::MAX / 2;
    }
    let t = std::time::Instant::now();
    for _ in 0..10_000 {
        assert!(e.auto_due().is_empty());
    }
    let idle_ns = t.elapsed().as_nanos() / 10_000;
    let json = serde_json::to_string(&e.state().auto).unwrap();
    let saved = serde_json::to_string(&e.auto_saved()).unwrap();
    // Three years of daily closes for a mix of 8 coins, worst year included.
    let series: Vec<Series> = (0..8)
        .map(|k| Series { market_id: format!("m{k}"), closes: (0..1095).map(|i| (1_700_000_000_000 + i as i64 * DAY, 100.0 + ((i * (k + 3)) % 37) as f64)).collect() })
        .collect();
    let rows = align(&series.iter().map(|s| s.closes.clone()).collect::<Vec<_>>());
    let t = std::time::Instant::now();
    let shares = [0.125; 8];
    let w = worst_year(&series[0].closes, |c| sim_buy(c, 10.0, Every::Week, 20.0).map(|s| s.value_usd / s.paid_usd - 1.0));
    let m = sim_mix(&rows, &shares, 0.05, Every::Week, 1_000.0, 20.0);
    let forecast_us = t.elapsed().as_micros();
    println!("auto plans: idle pass {idle_ns} ns, state {} bytes, saved {} bytes, forecast {forecast_us} us", json.len(), saved.len());
    assert!(w.is_some() && m.is_some());
    assert!(e.auto.plans.iter().all(|p| p.runs.len() <= 30), "run lists are bounded");
    assert!(json.len() < 24 * 1024, "the page gets the last runs only: {}", json.len());
    assert!(saved.len() < 128 * 1024);
}


// ── what the review found ──────────────────────────────────────────────────

/// Put the engine's clock at a fixed time, prices fresh.
fn at(e: &mut Engine, iso: &str) {
    let t = chrono::DateTime::parse_from_rfc3339(iso).unwrap().timestamp_millis();
    let now = e.now();
    later(e, t - now);
}

#[test]
fn a_buy_plan_with_the_caps_the_page_suggests_buys_every_time() {
    // capsFor in src/auto.ts: the amount per order and day, 31, 5 or 1 buys a month.
    for (every, n, step) in [(Every::Day, 31, DAY), (Every::Week, 5, 7 * DAY), (Every::Month, 1, DAY)] {
        let mut e = engine();
        at(&mut e, "2027-01-01T12:00:00Z");
        let per_month = n as f64 * 50.0;
        let s = PlanSpec { kind: PlanKind::Buy { market_id: BTC.into(), usd: 50.0, every }, ..buy_plan(TicketRoute::Paper, 50.0, caps(50.0, 50.0, per_month)) };
        e.auto_create(s).unwrap();
        for k in 0..n {
            if k > 0 {
                later(&mut e, step);
            }
            let r = run(&mut e);
            assert!(r.len() == 1 && r[0].is_ok(), "{every:?}, buy {}: {r:?}", k + 1);
        }
        let p = plan(&e);
        assert!((p.spent_month_usd - per_month).abs() < 0.05, "{every:?}: {}", p.spent_month_usd);
        // One more in the same month does not fit.
        let now = e.now();
        e.auto.plans[0].next_ms = now;
        let r = run(&mut e);
        assert!(r[0].is_err(), "{every:?}: {r:?}");
    }
}

#[test]
fn real_money_caps_must_fit_the_hand_limits_with_the_fee() {
    let mut e = live();
    let spec = |usd: f64, day: f64| PlanSpec { phrase: PLAN_PHRASE.into(), ..buy_plan(TicketRoute::Live, usd, caps(usd, day, 1_000.0)) };
    // $100 per order is the default hand limit; $100 plus fee is more.
    assert!(e.auto_create(spec(100.0, 100.0)).unwrap_err().contains("fee and spread"));
    assert!(e.auto_create(spec(90.0, 300.0)).unwrap_err().contains("fee and spread"), "the day as well");
    e.auto_create(spec(90.0, 250.0)).unwrap();
    let r = run(&mut e);
    assert!(r[0].is_ok(), "{r:?}");
    assert_eq!(e.drain_live_orders().len(), 1);
}

fn trail_spec() -> PlanSpec {
    PlanSpec { name: String::new(), kind: PlanKind::Trail { market_id: BTC.into(), pct: 10.0 }, route: TicketRoute::Paper, caps: caps(0.0, 0.0, 0.0), phrase: String::new() }
}

#[test]
fn a_trailing_stop_and_a_buy_plan_on_the_same_coin_go_together() {
    for trail_first in [false, true] {
        let mut e = engine();
        hand_buy(&mut e, BTC, 1_000.0);
        let buy = || buy_plan(TicketRoute::Paper, 50.0, caps(60.0, 60.0, 2_000.0));
        if trail_first {
            e.auto_create(trail_spec()).unwrap();
            e.auto_create(buy()).unwrap();
        } else {
            e.auto_create(buy()).unwrap();
            e.auto_create(trail_spec()).unwrap();
        }
        assert!(e.auto_create(trail_spec()).unwrap_err().contains("already"), "a second trailing stop is still refused");
    }
}

#[test]
fn a_stop_that_cannot_move_is_noted_once() {
    let mut e = engine();
    hand_buy(&mut e, BTC, 1_000.0);
    let key = pos_key("hand-paper", BTC);
    e.hand_set_levels(&key, None, Some(55_000.0)).unwrap();
    e.auto_create(trail_spec()).unwrap();
    run(&mut e);
    // Above the target the stop is refused, every minute again.
    for _ in 0..5 {
        later(&mut e, 61_000);
        price(&mut e, BTC, 56_000.0);
        run(&mut e);
    }
    let runs = &e.auto.plans[0].runs;
    assert_eq!(runs.iter().filter(|r| r.text.starts_with("Stop not moved")).count(), 1, "{runs:?}");
}

// ── a mix at a venue: the sale first, the buy once it is done ──────────────

fn demo() -> Engine {
    let mut e = engine();
    e.set_demo_venues([Venue::Crypto].into_iter().collect(), Some(CostVenue::Bybit), true);
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: 50_000.0, eur: 0.0 }, e.hand_stamp());
    e
}

fn fill(e: &mut Engine, id: &str, qty: f64, px: f64) {
    e.apply_live_ack(id, "v1");
    let mut bo = BrokerOrder::acknowledged("v1", None);
    bo.status = BrokerOrderStatus::Filled;
    bo.filled_qty = qty;
    bo.avg_price = Some(px);
    e.apply_live_update(id, LiveUpdate::from(bo));
}

fn demo_buy(e: &mut Engine, id: &str, usd: f64, px: f64) {
    let r = TicketRequest {
        market_id: id.into(),
        currency: Currency::Usd,
        side: Side::Buy,
        kind: TicketKind::Market,
        route: TicketRoute::Demo,
        qty: None,
        notional: Some(usd),
        price: None,
        stop_loss: None,
        take_profit: None,
        targets: Vec::new(),
        accept_unchecked_key: false,
    };
    let p = e.ticket_preview(r);
    let sent = e.ticket_confirm(&p.token.unwrap()).unwrap();
    let o = e.drain_live_orders().remove(0);
    fill(e, &sent.id, o.qty, px);
}

/// A demo mix of BTC and ETH, half and half, then BTC up by half: due to sell.
fn demo_mix() -> Engine {
    let mut e = demo();
    demo_buy(&mut e, BTC, 500.0, 50_000.0);
    demo_buy(&mut e, ETH, 500.0, 2_500.0);
    let mix = PlanKind::Mix { targets: vec![Target { market_id: BTC.into(), pct: 50.0 }, Target { market_id: ETH.into(), pct: 50.0 }], band_pct: 5.0, every: Every::Week };
    e.auto_create(PlanSpec { name: "Mix".into(), kind: mix, route: TicketRoute::Demo, caps: caps(500.0, 1_000.0, 2_000.0), phrase: String::new() }).unwrap();
    assert!(run(&mut e).is_empty());
    later(&mut e, 7 * DAY);
    price(&mut e, BTC, 75_000.0);
    e
}

/// Send the sale and fill it at the venue, late. What it brought, gross.
fn sell_late(e: &mut Engine) -> f64 {
    let r = run(e);
    assert!(r.len() == 1 && r[0].is_ok(), "{r:?}");
    let o = e.drain_live_orders().remove(0);
    assert!(o.side == Side::Sell && o.demo);
    later(e, 30_000);
    assert!(run(e).is_empty(), "no buy while the sale is open");
    assert!(e.auto.plans[0].rebuy.is_some());
    fill(e, &o.order_id, o.qty, 75_000.0);
    o.qty * 75_000.0
}

#[test]
fn a_mix_buys_back_only_after_the_sale_and_for_at_most_what_it_brought() {
    let mut e = demo_mix();
    let gross = sell_late(&mut e);
    let due = e.auto_due();
    assert!(due.len() == 1 && due[0].request.side == Side::Buy && due[0].request.market_id == ETH);
    let left = e.auto.plans[0].rebuy.as_ref().unwrap().left;
    assert!(left > 0.0 && left <= gross, "after fees: {left} of {gross}");
    // The host reads the account again: the sale's money is there, nothing else.
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: left, eur: 0.0 }, e.hand_stamp());
    let p = e.ticket_preview(due[0].request.clone());
    assert!(p.blocked.is_none(), "{:?}", p.blocked);
    assert!(p.total <= left + 0.005, "the buy with its fee fits what the sale brought: {} of {left}", p.total);
    e.auto_send(&due[0], p).unwrap();
    assert_eq!(e.drain_live_orders()[0].side, Side::Buy);
    let pl = plan(&e);
    assert!(pl.plan.rebuy.is_none() && pl.plan.next_ms > e.now());
}

#[test]
fn a_mix_without_free_money_says_it_sold_and_did_not_buy_back() {
    let mut e = demo_mix();
    sell_late(&mut e);
    let due = e.auto_due();
    e.note_hand_cash(Venue::Crypto, true, HandCash { usd: 0.0, eur: 0.0 }, e.hand_stamp());
    let p = e.ticket_preview(due[0].request.clone());
    assert!(e.auto_send(&due[0], p).is_err());
    assert!(e.drain_live_orders().is_empty());
    let pl = plan(&e);
    let last = &pl.plan.runs.last().unwrap().text;
    assert!(last.contains("not bought back yet"), "{last}");
    assert!(pl.plan.rebuy.is_none() && pl.plan.next_ms > e.now(), "not tried again before the next run");
}

#[test]
fn an_open_buy_back_is_named_after_a_pause_a_restart_or_the_kill_switch() {
    // Pause.
    let mut e = demo_mix();
    sell_late(&mut e);
    let id = e.auto.plans[0].id.clone();
    e.auto_pause(&id).unwrap();
    let p = plan(&e);
    assert!(p.plan.rebuy.is_none() && p.plan.note.contains("not bought back yet"), "{}", p.plan.note);
    e.auto_resume(&id, "").unwrap();
    assert!(e.auto_due().is_empty(), "not made up on resume");

    // Restart: saved while open, named after.
    let mut e = demo_mix();
    sell_late(&mut e);
    let json = serde_json::to_string(&e.to_persisted()).unwrap();
    assert!(json.contains("rebuy"), "the open step is saved");
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&json).unwrap());
    let p = plan(&back);
    assert!(p.plan.rebuy.is_none() && p.plan.note.contains("not bought back yet"), "{}", p.plan.note);

    // Kill switch.
    let mut e = demo_mix();
    sell_late(&mut e);
    e.set_kill(true);
    assert!(e.auto_due().is_empty());
    let p = plan(&e);
    assert!(p.plan.rebuy.is_none() && p.plan.runs.last().unwrap().text.contains("kill switch"));
    e.set_kill(false);
    assert!(e.auto_due().is_empty(), "nothing bought back after the kill switch");
}

#[test]
fn a_mix_never_sells_more_than_its_caps_let_it_buy_back() {
    let mut e = engine();
    at(&mut e, "2026-06-10T08:00:00Z");
    price(&mut e, BTC, 50_000.0);
    price(&mut e, ETH, 2_500.0);
    hand_buy(&mut e, BTC, 500.0);
    hand_buy(&mut e, ETH, 500.0);
    let mix = PlanKind::Mix { targets: vec![Target { market_id: BTC.into(), pct: 50.0 }, Target { market_id: ETH.into(), pct: 50.0 }], band_pct: 1.0, every: Every::Day };
    e.auto_create(PlanSpec { name: "Mix".into(), kind: mix, route: TicketRoute::Paper, caps: caps(50.0, 50.0, 80.0), phrase: String::new() }).unwrap();
    price(&mut e, BTC, 75_000.0);
    let coins = |e: &Engine| held(e, "hand-paper", BTC) * 75_000.0 + held(e, "hand-paper", ETH) * 2_500.0;
    let before = coins(&e);
    // $125 too much is held. $50 of it goes over today, $30 tomorrow, then the month is used up.
    for (day, want) in [(0, 50.0), (1, 30.0)] {
        later(&mut e, day * DAY);
        price(&mut e, BTC, 75_000.0);
        price(&mut e, ETH, 2_500.0);
        let sell = e.auto_due();
        assert_eq!(sell.len(), 1);
        assert!((sell[0].request.qty.unwrap() * 75_000.0 - want).abs() < 1.0, "day {day}: {:?}", sell[0].request.qty);
        let p = e.ticket_preview(sell[0].request.clone());
        e.auto_send(&sell[0], p).unwrap();
        let back = run(&mut e);
        assert!(back.len() == 1 && back[0].is_ok(), "bought back: {back:?}");
    }
    assert!(before - coins(&e) < 2.0, "only the costs are gone: {before} {}", coins(&e));
    later(&mut e, DAY);
    price(&mut e, BTC, 75_000.0);
    price(&mut e, ETH, 2_500.0);
    assert!(run(&mut e).is_empty(), "no room left, so nothing is sold");
    assert!(plan(&e).plan.runs.last().unwrap().text.contains("nothing was sold"));
}

#[test]
fn a_mix_sells_nothing_for_buys_too_small_to_send() {
    let mut e = engine();
    hand_buy(&mut e, BTC, 60.0);
    let part = |id: &str, pct| Target { market_id: id.into(), pct };
    let mix = PlanKind::Mix { targets: vec![part(BTC, 98.0), part(ETH, 1.0), part("crypto:SOL/USD", 1.0)], band_pct: 1.0, every: Every::Day };
    e.auto_create(PlanSpec { name: "Mix".into(), kind: mix, route: TicketRoute::Paper, caps: caps(50.0, 50.0, 80.0), phrase: String::new() }).unwrap();
    assert!(run(&mut e).is_empty());
    assert!(plan(&e).plan.runs.last().unwrap().text.contains("too small"));
}
