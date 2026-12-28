//! US shares added from the search (see `engine::equities`).

use super::equities::*;
use super::*;

fn restored(e: &Engine) -> Engine {
    let json = serde_json::to_string(&e.to_persisted()).unwrap();
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_str(&json).unwrap());
    back
}

#[test]
fn a_share_from_the_search_becomes_a_market_at_its_real_price() {
    let mut e = Engine::new();
    assert!(!e.alpaca_equity_symbols().contains(&"PLTR".to_string()), "not seeded");
    let id = e.add_equity_market("pltr", 25.5, 0.01, &[]).unwrap();
    assert_eq!(id, "alpaca:PLTR");
    let m = e.markets.iter().find(|m| m.id == id).unwrap();
    assert_eq!((m.price, m.kind, m.venue), (25.5, MarketKind::Equity, Venue::Alpaca));
    assert!(e.real_ids.contains(&id), "a real price, not the simulator's");
    assert!(e.alpaca_equity_symbols().contains(&"PLTR".to_string()), "the quote refresh asks for it");
    // Twice is the same market.
    assert_eq!(e.add_equity_market("PLTR", 30.0, 0.0, &[]).unwrap(), id);
    assert_eq!(e.markets.iter().filter(|m| m.id == id).count(), 1);
}

#[test]
fn no_market_without_a_price_or_a_ticker() {
    let mut e = Engine::new();
    assert!(e.add_equity_market("PLTR", 0.0, 0.0, &[]).is_err());
    assert!(e.add_equity_market("PLTR", f64::NAN, 0.0, &[]).is_err());
    assert!(e.add_equity_market("BTC/USD", 10.0, 0.0, &[]).is_err());
    assert!(e.add_equity_market("", 10.0, 0.0, &[]).is_err());
    assert!(e.add_equity_market("TOOLONGTICKER", 10.0, 0.0, &[]).is_err());
    assert!(valid_ticker("BRK.B"));
}

/// All places taken: ZZ0 to ZZ39, ZZ0 looked at longest ago.
fn full() -> Engine {
    let mut e = Engine::new();
    for i in 0..MAX_ADDED {
        e.add_equity_market(&format!("ZZ{i}"), 10.0, 0.0, &[]).unwrap();
        e.equity_seen.insert(format!("alpaca:ZZ{i}"), 1_000 + i as i64);
    }
    e
}

const OLDEST: &str = "alpaca:ZZ0";
const NEXT: &str = "alpaca:ZZ1";

/// A new share comes in; says which of the first two had to go.
fn add_one(e: &mut Engine, keep: &[String]) -> &'static str {
    e.add_equity_market("NEW", 10.0, 0.0, keep).unwrap();
    assert!(e.has_market("alpaca:NEW"));
    assert_eq!(e.added_equities().len(), MAX_ADDED, "still at most {MAX_ADDED}");
    match (e.has_market(OLDEST), e.has_market(NEXT)) {
        (false, true) => "oldest",
        (true, false) => "next",
        other => panic!("{other:?}"),
    }
}

fn position(e: &mut Engine, key: String, market: &str) {
    e.positions.insert(
        key,
        PositionInternal {
            market: market.into(),
            book: String::new(),
            venue: Venue::Alpaca,
            symbol: market.trim_start_matches("alpaca:").into(),
            qty: 1.0,
            avg_price: 10.0,
            strategy_id: "manual".into(),
            stop: 0.0,
            target: 0.0,
            trail_ref: 10.0,
            live: false,
            demo: false,
        },
    );
}

#[test]
fn with_all_places_taken_the_share_looked_at_longest_ago_makes_room() {
    let mut e = full();
    // Its chart is open again: now ZZ1 is the oldest.
    e.equity_seen.insert(OLDEST.into(), 5_000);
    assert_eq!(add_one(&mut e, &[]), "next");
    let mut e = full();
    assert_eq!(add_one(&mut e, &[]), "oldest");
}

#[test]
fn a_share_that_makes_room_leaves_nothing_behind() {
    let mut e = full();
    e.ohlc.insert(OLDEST.into(), vec![]);
    e.history.insert(OLDEST.into(), vec![10.0]);
    e.last_bar_ts.insert(OLDEST.into(), 1);
    add_one(&mut e, &[]);
    assert!(!e.sim.contains_key(OLDEST));
    assert!(!e.real_ids.contains(OLDEST));
    assert!(!e.ohlc.contains_key(OLDEST) && !e.history.contains_key(OLDEST) && !e.last_bar_ts.contains_key(OLDEST));
    assert!(!e.equity_seen.contains_key(OLDEST));
    assert!(e.forecasts.iter().all(|f| f.market_id != OLDEST));
    assert!(!e.to_persisted().equities.contains(&"ZZ0".to_string()), "not saved either");
}

#[test]
fn a_share_with_a_position_in_any_account_never_makes_room() {
    for key in [OLDEST.to_string(), format!("hand|{OLDEST}"), format!("hand-demo|{OLDEST}"), format!("pilot-a|{OLDEST}")] {
        let mut e = full();
        position(&mut e, key.clone(), OLDEST);
        assert_eq!(add_one(&mut e, &[]), "next", "{key}");
    }
}

#[test]
fn a_share_with_an_open_or_travelling_order_never_makes_room() {
    let mut e = full();
    e.in_flight_markets.insert(format!("hand|{OLDEST}"));
    assert_eq!(e.equity_needed(OLDEST, &[]), Some("an open order"));
    assert_eq!(add_one(&mut e, &[]), "next");
}

#[test]
fn a_share_with_a_stop_or_target_never_makes_room() {
    let mut e = full();
    e.hand.saved.alone.insert(format!("hand|{OLDEST}"), (12.0, "the exchange took only the stop".into()));
    assert_eq!(e.equity_needed(OLDEST, &[]), Some("a stop or target"));
    assert_eq!(add_one(&mut e, &[]), "next");
}

#[test]
fn a_share_with_an_order_waiting_for_confirmation_never_makes_room() {
    let mut e = full();
    e.drafts.push(assistant::Draft {
        id: "d1".into(),
        created_ms: 1,
        client: "test".into(),
        own: true,
        reason: "test".into(),
        market_id: OLDEST.into(),
        symbol: "ZZ0".into(),
        side: Side::Buy,
        kind: ticket::TicketKind::Market,
        notional: Some(10.0),
        qty: None,
        price: None,
        stop_loss: None,
        take_profit: None,
    });
    assert_eq!(add_one(&mut e, &[]), "next");
}

#[test]
fn a_share_a_running_autopilot_holds_never_makes_room() {
    let mut e = super::autopilot_tests::engine();
    for i in 0..MAX_ADDED {
        e.add_equity_market(&format!("ZZ{i}"), 10.0, 0.0, &[]).unwrap();
        e.equity_seen.insert(format!("alpaca:ZZ{i}"), 1_000 + i as i64);
    }
    let cfg = super::autopilot_tests::config("a", 1_000.0, &[("ema-cross-1", 1.0)], autopilot::StopRules::default());
    super::autopilot_tests::start(&mut e, cfg);
    e.autopilots[0].owned.insert(OLDEST.into(), "ema-cross-1".into());
    assert_eq!(e.equity_needed(OLDEST, &[]), Some("a running autopilot"));
    assert_eq!(add_one(&mut e, &[]), "next");
}

#[test]
fn a_share_with_a_price_alarm_never_makes_room() {
    let mut e = full();
    assert_eq!(add_one(&mut e, &[OLDEST.to_string()]), "next");
}

#[test]
fn a_share_in_an_auto_plan_never_makes_room() {
    use crate::engine::auto_plan::{Every, PlanCaps, PlanKind, PlanSpec};
    use crate::engine::ticket::TicketRoute;
    let mut e = full();
    let id = e
        .auto_create(PlanSpec {
            name: String::new(),
            kind: PlanKind::Buy { market_id: OLDEST.into(), usd: 10.0, every: Every::Week },
            route: TicketRoute::Paper,
            caps: PlanCaps { per_order_usd: 10.0, per_day_usd: 10.0, per_month_usd: 50.0 },
            phrase: String::new(),
        })
        .unwrap();
    e.auto_pause(&id).unwrap();
    assert_eq!(e.equity_needed(OLDEST, &[]), Some("an auto plan"), "also while paused");
    assert_eq!(add_one(&mut e, &[]), "next");
}

#[test]
fn a_share_on_a_strategy_list_never_makes_room() {
    let mut e = full();
    e.strategies[0].universe.push(OLDEST.into());
    assert_eq!(add_one(&mut e, &[]), "next");
}

#[test]
fn when_every_added_share_is_needed_nothing_goes_and_the_answer_says_what_to_do() {
    let mut e = full();
    let keep: Vec<String> = (0..MAX_ADDED).map(|i| format!("alpaca:ZZ{i}")).collect();
    let why = e.add_equity_market("NEW", 10.0, 0.0, &keep).unwrap_err();
    assert!(why.contains("Close or remove one of those"), "{why}");
    assert!(!e.has_market("alpaca:NEW"));
    assert_eq!(e.added_equities().len(), MAX_ADDED);
}

#[test]
fn when_a_share_was_last_looked_at_survives_a_restart() {
    let mut e = full();
    e.equity_seen.insert(OLDEST.into(), 9_000);
    let mut back = restored(&e);
    assert_eq!(back.equity_seen.get(OLDEST), Some(&9_000));
    assert_eq!(add_one(&mut back, &[]), "next");
}

#[test]
fn added_shares_come_back_after_a_restart_without_a_fresh_price() {
    let mut e = Engine::new();
    let id = e.add_equity_market("PLTR", 25.5, 0.0, &[]).unwrap();
    let back = restored(&e);
    let m = back.markets.iter().find(|m| m.id == id).expect("the market is back");
    assert!(back.alpaca_equity_symbols().contains(&"PLTR".to_string()));
    // Until a quote came it does not count as a live price.
    assert!(!back.real_ids.contains(&id) || m.updated_at < back.now(), "not fresh");
    assert_eq!(back.to_persisted().equities, vec!["PLTR".to_string()], "and saved again");
}
