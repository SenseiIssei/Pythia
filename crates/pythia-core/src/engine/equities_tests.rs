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
    let id = e.add_equity_market("pltr", 25.5, 0.01).unwrap();
    assert_eq!(id, "alpaca:PLTR");
    let m = e.markets.iter().find(|m| m.id == id).unwrap();
    assert_eq!((m.price, m.kind, m.venue), (25.5, MarketKind::Equity, Venue::Alpaca));
    assert!(e.real_ids.contains(&id), "a real price, not the simulator's");
    assert!(e.alpaca_equity_symbols().contains(&"PLTR".to_string()), "the quote refresh asks for it");
    // Twice is the same market.
    assert_eq!(e.add_equity_market("PLTR", 30.0, 0.0).unwrap(), id);
    assert_eq!(e.markets.iter().filter(|m| m.id == id).count(), 1);
}

#[test]
fn no_market_without_a_price_or_a_ticker() {
    let mut e = Engine::new();
    assert!(e.add_equity_market("PLTR", 0.0, 0.0).is_err());
    assert!(e.add_equity_market("PLTR", f64::NAN, 0.0).is_err());
    assert!(e.add_equity_market("BTC/USD", 10.0, 0.0).is_err());
    assert!(e.add_equity_market("", 10.0, 0.0).is_err());
    assert!(e.add_equity_market("TOOLONGTICKER", 10.0, 0.0).is_err());
    assert!(valid_ticker("BRK.B"));
}

#[test]
fn added_shares_are_capped() {
    let mut e = Engine::new();
    for i in 0..MAX_ADDED {
        e.add_equity_market(&format!("ZZ{i}"), 10.0, 0.0).unwrap();
    }
    assert!(e.add_equity_market("ONEMORE", 10.0, 0.0).unwrap_err().contains("at most"));
}

#[test]
fn added_shares_come_back_after_a_restart_without_a_fresh_price() {
    let mut e = Engine::new();
    let id = e.add_equity_market("PLTR", 25.5, 0.0).unwrap();
    let back = restored(&e);
    let m = back.markets.iter().find(|m| m.id == id).expect("the market is back");
    assert!(back.alpaca_equity_symbols().contains(&"PLTR".to_string()));
    // Until a quote came it does not count as a live price.
    assert!(!back.real_ids.contains(&id) || m.updated_at < back.now(), "not fresh");
    assert_eq!(back.to_persisted().equities, vec!["PLTR".to_string()], "and saved again");
}
