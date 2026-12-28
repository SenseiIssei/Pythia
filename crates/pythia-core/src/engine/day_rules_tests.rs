//! "Stop for today" holds in the engine, for each account by itself, and
//! never stands in the way of getting out.

use super::day_rules::*;
use super::euro::Currency;
use super::stops_tests::Desk;
use super::ticket::*;
use super::*;

const BTC: &str = "crypto:BTC/USD";
const DAY: i64 = 86_400_000;

fn loss(v: f64) -> DayRules {
    DayRules { max_loss_usd: Some(v), max_buys: None }
}

fn buys(n: u32) -> DayRules {
    DayRules { max_loss_usd: None, max_buys: Some(n) }
}

fn order(side: Side, kind: TicketKind, route: TicketRoute, price: Option<f64>) -> TicketRequest {
    TicketRequest {
        market_id: BTC.into(),
        side,
        kind,
        route,
        currency: Currency::Usd,
        qty: None,
        notional: (side == Side::Buy).then_some(90.0),
        price,
        stop_loss: None,
        take_profit: None,
        accept_unchecked_key: false,
    }
}

fn practice(side: Side) -> TicketRequest {
    order(side, TicketKind::Market, TicketRoute::Paper, None)
}

fn send(e: &mut Engine, r: TicketRequest) -> Result<TicketSent, String> {
    let p = e.ticket_preview(r);
    match p.token {
        Some(t) => e.ticket_confirm(&t),
        None => Err(p.blocked.unwrap()),
    }
}

fn engine() -> Engine {
    let mut e = Engine::new();
    set_price(&mut e, 50_000.0);
    e
}

fn set_price(e: &mut Engine, p: f64) {
    let now = e.now();
    let m = e.markets.iter_mut().find(|m| m.id == BTC).unwrap();
    m.price = p;
    m.updated_at = now;
}

fn account(e: &Engine, route: TicketRoute) -> DayAccount {
    e.day_status().accounts.into_iter().find(|a| a.route == route).unwrap()
}

#[test]
fn the_number_of_buys_ends_the_day_and_selling_still_works() {
    let mut e = engine();
    e.hand_set_day_rules(buys(2)).unwrap();
    send(&mut e, practice(Side::Buy)).unwrap();
    let p = e.ticket_preview(practice(Side::Buy));
    assert!(p.checks.iter().any(|c| c.label == "Your day" && c.ok && c.detail.contains("buy 2 of 2")), "{:?}", p.checks);
    send(&mut e, practice(Side::Buy)).unwrap();
    let why = send(&mut e, practice(Side::Buy)).unwrap_err();
    assert!(why.contains("2 buys a day"), "{why}");
    assert_eq!(account(&e, TicketRoute::Paper).buys, 2);
    // Another account has its own count.
    assert_eq!(account(&e, TicketRoute::Live).blocked, None);
    send(&mut e, practice(Side::Sell)).unwrap();
    // The next day begins from nothing.
    e.advance_clock_for_test(DAY);
    set_price(&mut e, 50_000.0);
    e.day_tick();
    send(&mut e, practice(Side::Buy)).unwrap();
}

#[test]
fn the_loss_limit_counts_what_is_open_stays_reached_and_takes_waiting_buys_back() {
    let mut e = engine();
    e.day_tick();
    e.hand_set_day_rules(loss(20.0)).unwrap();
    send(&mut e, practice(Side::Buy)).unwrap();
    send(&mut e, order(Side::Buy, TicketKind::Limit, TicketRoute::Paper, Some(30_000.0))).unwrap();
    e.day_tick();
    assert_eq!(e.hand_status().held.len(), 1);
    // 90 dollars of it, a third lower: about 30 dollars lost, nothing sold.
    set_price(&mut e, 33_000.0);
    e.day_tick();
    assert!(account(&e, TicketRoute::Paper).result_usd < -29.0);
    assert!(e.hand_status().held.is_empty(), "the waiting buy is gone");
    assert!(send(&mut e, practice(Side::Buy)).unwrap_err().contains("loss limit"));
    // The price comes back; the day stays over.
    set_price(&mut e, 50_000.0);
    e.day_tick();
    assert!(send(&mut e, practice(Side::Buy)).unwrap_err().contains("loss limit"));
    // A stop may still be set and everything may still be sold.
    e.hand_set_levels(&pos_key("hand-paper", BTC), Some(40_000.0), None).unwrap();
    send(&mut e, practice(Side::Sell)).unwrap();
}

#[test]
fn only_todays_part_of_an_old_loss_counts() {
    let mut e = engine();
    send(&mut e, practice(Side::Buy)).unwrap();
    set_price(&mut e, 33_000.0);
    e.advance_clock_for_test(DAY);
    set_price(&mut e, 33_000.0);
    e.day_tick();
    e.hand_set_day_rules(loss(20.0)).unwrap();
    e.day_tick();
    assert_eq!(account(&e, TicketRoute::Paper).blocked, None, "it was lost yesterday");
    // Selling turns yesterday's open loss into a closed one, not into one of today.
    send(&mut e, practice(Side::Sell)).unwrap();
    let a = account(&e, TicketRoute::Paper);
    assert!(a.result_usd > -1.0 && a.result_usd < 0.0, "only the fee and the spread: {}", a.result_usd);
}

#[test]
fn a_looser_limit_waits_for_the_next_day_a_stricter_one_does_not() {
    let mut e = engine();
    assert_eq!(e.hand_set_day_rules(buys(1)), Ok(true));
    // Nothing traded yet: a typing error can be put right.
    assert_eq!(e.hand_set_day_rules(buys(3)), Ok(true));
    send(&mut e, practice(Side::Buy)).unwrap();
    assert_eq!(e.hand_set_day_rules(DayRules { max_loss_usd: Some(50.0), max_buys: Some(9) }), Ok(false));
    let s = e.day_status();
    assert_eq!(s.rules, DayRules { max_loss_usd: Some(50.0), max_buys: Some(3) });
    assert_eq!(s.next.unwrap().max_buys, Some(9));
    assert_eq!(e.hand_set_day_rules(DayRules::default()), Ok(false));
    assert_eq!(e.day_status().rules.max_buys, Some(3), "taking it away is looser too");
    e.advance_clock_for_test(DAY);
    e.day_tick();
    assert_eq!(e.day_status().rules, DayRules::default());
    for bad in [loss(0.0), loss(f64::NAN), loss(-5.0), buys(0), buys(501)] {
        assert!(e.hand_set_day_rules(bad).is_err());
    }
}

#[test]
fn an_old_price_ends_nobodys_day() {
    let mut e = engine();
    e.day_tick();
    e.hand_set_day_rules(loss(20.0)).unwrap();
    send(&mut e, practice(Side::Buy)).unwrap();
    e.real_ids.insert(BTC.into());
    set_price(&mut e, 33_000.0);
    e.advance_clock_for_test(3_600_000);
    e.day_tick();
    assert_eq!(account(&e, TicketRoute::Paper).blocked, None);
}

#[tokio::test]
async fn real_buys_that_came_to_nothing_do_not_count_and_the_limit_survives_a_restart() {
    let d = Desk::new(TicketRoute::Live);
    d.eng().hand_set_day_rules(buys(1)).unwrap();
    d.send(d.request(Side::Buy, TicketKind::Market, None)).unwrap();
    {
        let mut e = d.eng();
        assert!(e.day_block(TicketRoute::Live).is_some());
        let id = e.inflight.keys().next().unwrap().clone();
        e.apply_live_reject(&id, "unknown symbol");
        assert_eq!(e.day_block(TicketRoute::Live), None);
    }
    d.eng().day_note_buy(TicketRoute::Live, "another");
    let text = serde_json::to_string(&d.eng().hand_saved()).unwrap();
    let mut e = Engine::new();
    e.hand_restore(serde_json::from_str(&text).unwrap());
    assert!(e.day_block(TicketRoute::Live).unwrap().contains("1 buy a day"));
}
