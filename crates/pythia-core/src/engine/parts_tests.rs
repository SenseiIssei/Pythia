//! Selling in parts at several targets, against the same stand-in for an
//! exchange as the stops. After every step there: never two orders at once,
//! never more offered than is held.

use super::euro::{Currency, HandCash};
use super::parts::*;
use super::stops::StopPlace;
use super::stops_tests::Desk;
use super::ticket::*;
use super::*;
use crate::connectors::SizeRules;

const BTC: &str = "crypto:BTC/USD";

fn at(price: f64, pct: f64) -> TargetPart {
    TargetPart { price, pct }
}

fn thirds() -> Vec<TargetPart> {
    vec![at(51_000.0, 30.0), at(52_000.0, 30.0), at(53_000.0, 40.0)]
}

fn with(d: &Desk, targets: Vec<TargetPart>) -> TicketRequest {
    TicketRequest { stop_loss: Some(49_000.0), targets, ..d.request(Side::Buy, TicketKind::Market, None) }
}

async fn bought(route: TicketRoute, currency: Currency, targets: Vec<TargetPart>) -> (Desk, f64) {
    let d = Desk::paid_in(route, currency);
    d.send(with(&d, targets)).unwrap();
    d.turns(3).await;
    let all = d.held();
    covered(&d, all);
    (d, all)
}

fn close(a: f64, b: f64) -> bool {
    (a - b).abs() < 2e-8
}

/// `held` is there, and one stop at the exchange covers exactly that.
fn covered(d: &Desk, held: f64) {
    let stops = d.book().stops();
    assert!(close(d.held(), held), "{} held, not {held}", d.held());
    assert!(stops.len() == 1 && close(stops[0].1, held), "{stops:?} for {held}");
    assert_eq!(d.book().open().count(), 1);
}

fn targets(d: &Desk) -> Vec<TargetPart> {
    d.eng().state().hand.levels[0].targets.clone()
}

#[tokio::test]
async fn each_target_sells_its_part_and_the_stop_covers_the_rest() {
    for (route, currency) in [(TicketRoute::Live, Currency::Usd), (TicketRoute::Live, Currency::Eur), (TicketRoute::Demo, Currency::Usd)] {
        let (d, all) = bought(route, currency, thirds()).await;
        assert!(d.book().pairs().is_empty(), "the stop alone: no exchange shares it between targets");
        d.price(51_010.0);
        d.turns(4).await;
        covered(&d, all * 0.7);
        d.price(50_500.0);
        d.turns(3).await;
        assert_eq!(d.book().sales(), 1, "one part, once");
        let left = targets(&d);
        assert!(left.len() == 2 && (left[0].pct - 300.0 / 7.0).abs() < 0.01, "a bigger share of less: {left:?}");
        d.price(52_010.0);
        d.turns(4).await;
        covered(&d, all * 0.4);
        // One target for all that is left is an ordinary one.
        let l = d.eng().state().hand.levels[0].clone();
        assert!(l.targets.is_empty() && l.take_profit == 53_000.0, "{l:?}");
        assert_eq!(d.book().pairs().len(), if route == TicketRoute::Live { 1 } else { 0 });
        d.price(53_010.0);
        d.turns(4).await;
        d.flat();
        assert_eq!(d.book().sales(), if route == TicketRoute::Live { 2 } else { 3 });
        assert!(d.eng().state().hand.levels.is_empty());
    }
}

#[tokio::test]
async fn a_jump_over_two_targets_is_one_sale_and_over_all_of_them_the_end() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.price(52_500.0);
    d.turns(4).await;
    covered(&d, all * 0.4);
    assert_eq!(d.book().sales(), 1);
    let (d, _) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.price(54_000.0);
    d.turns(4).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn what_no_target_sells_keeps_its_stop() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, vec![at(51_000.0, 50.0)]).await;
    d.price(51_010.0);
    d.turns(4).await;
    covered(&d, all * 0.5);
    let l = d.eng().state().hand.levels[0].clone();
    assert!(l.targets.is_empty() && l.take_profit == 0.0 && l.stop_loss == 49_000.0, "{l:?}");
    d.price(60_000.0);
    d.turns(4).await;
    covered(&d, all * 0.5);
    d.price(48_900.0);
    d.turns(3).await;
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn a_restart_between_two_parts_sells_none_of_them_again() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.price(51_010.0);
    d.turns(4).await;
    d.restart();
    d.turns(4).await;
    covered(&d, all * 0.7);
    assert_eq!(d.book().sales(), 1);
    d.price(52_010.0);
    d.turns(4).await;
    covered(&d, all * 0.4);
    assert_eq!(d.book().sales(), 2);
}

#[tokio::test]
async fn a_restart_while_a_part_is_open_books_it_once() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.book().slow = true;
    d.price(51_010.0);
    d.turns(3).await;
    assert!(d.book().sales() == 1 && close(d.held(), all));
    d.restart();
    d.turns(2).await;
    assert_eq!(d.book().sales(), 1, "not sent again");
    d.release();
    d.turns(3).await;
    covered(&d, all * 0.7);
    assert_eq!((d.book().sales(), targets(&d).len()), (1, 2));
}

#[tokio::test]
async fn half_a_part_is_sold_and_the_other_half_follows_after_a_pause() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.book().cut = 0.5;
    d.price(51_010.0);
    d.turns(4).await;
    // The stop is back for all of the rest, and nothing is sent in a hurry.
    covered(&d, all * 0.85);
    d.turns(3).await;
    assert_eq!((d.book().sales(), targets(&d).len()), (1, 3));
    d.eng().advance_clock_for_test(61_000);
    d.price(51_010.0);
    d.turns(4).await;
    covered(&d, all * 0.7);
    assert_eq!((d.book().sales(), targets(&d).len()), (2, 2));
}

#[tokio::test]
async fn a_lost_answer_never_sells_a_part_twice() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    // The next order the exchange gets is the part.
    d.book().lose_answer = true;
    d.price(51_010.0);
    d.turns(6).await;
    assert!(!d.book().lose_answer, "an answer was lost");
    covered(&d, all * 0.7);
    assert_eq!(d.book().sales(), 1);
}

/// How long the position is without a stop there, counted in rounds with the
/// exchange. Each step ends with a call that wakes the host for the next one.
#[tokio::test]
async fn a_part_leaves_the_position_without_a_stop_for_two_rounds_at_most() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    let mut bare = 0;
    d.price(51_010.0);
    for _ in 0..6 {
        d.turn().await;
        bare += usize::from(d.book().stops().is_empty());
    }
    covered(&d, all * 0.7);
    assert!((1..=2).contains(&bare), "{bare} rounds");
}

#[tokio::test]
async fn a_part_nobody_can_find_leaves_no_stop_and_no_target_on_a_guess() {
    let (d, _) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.book().slow = true;
    d.price(51_010.0);
    d.turns(3).await;
    let id = d.eng().inflight.keys().next().unwrap().clone();
    d.eng().hand_lost(&id, "gone");
    d.turns(4).await;
    let l = d.eng().state().hand.levels[0].clone();
    assert!(l.targets.is_empty() && l.stop_loss == 0.0 && l.take_profit == 0.0, "{l:?}");
    assert!(d.journal("has no stop and no target"));
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn the_stop_price_comes_while_a_part_is_open() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.book().slow = true;
    d.price(51_010.0);
    d.turns(3).await;
    assert_eq!(d.book().sales(), 1);
    assert!(d.book().stops().is_empty());
    // The price falls through the stop before the part is through.
    d.price(48_900.0);
    d.turns(3).await;
    assert!(d.book().sales() == 1 && close(d.held(), all), "nothing goes out beside the open sale");
    d.release();
    d.turns(4).await;
    d.flat();
    assert_eq!(d.book().sales(), 2, "the part, then the rest");
}

#[tokio::test]
async fn a_stop_that_sells_some_while_it_comes_back_shrinks_the_part() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.book().sold_before_cancel = all / 2.0;
    d.price(51_010.0);
    d.turns(5).await;
    covered(&d, all * 0.5 * 0.7);
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn a_refused_part_gives_the_stop_back_without_a_pause() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.book().refuse_sale = true;
    d.price(51_010.0);
    d.turns(4).await;
    covered(&d, all);
    assert!(d.journal("was not sold: ") && targets(&d).len() == 3);
    d.eng().advance_clock_for_test(61_000);
    d.price(51_010.0);
    d.turns(4).await;
    covered(&d, all * 0.7);
}

#[tokio::test]
async fn the_kill_switch_stops_buys_and_neither_stop_nor_parts() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.eng().limits.kill_switch = true;
    d.turns(3).await;
    covered(&d, all);
    assert!(d.send(with(&d, thirds())).is_err());
    d.price(51_010.0);
    d.turns(4).await;
    covered(&d, all * 0.7);
    d.price(48_900.0);
    d.turns(3).await;
    d.flat();
}

#[tokio::test]
async fn a_moved_stop_keeps_the_targets_and_new_targets_replace_them() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.eng().hand_move_stop(&d.key(), Some(49_500.0)).unwrap();
    d.turns(4).await;
    covered(&d, all);
    assert_eq!((d.stop().price, d.stop().place, targets(&d)), (49_500.0, StopPlace::Exchange, thirds()));
    d.eng().hand_set_targets(&d.key(), Some(49_500.0), &[at(51_500.0, 20.0)]).unwrap();
    assert_eq!(targets(&d), [at(51_500.0, 20.0)]);
    let own = |t: &[TargetPart]| d.eng().hand_set_targets(&d.key(), None, t).unwrap_err();
    assert!(own(&[at(51_500.0, 60.0), at(52_000.0, 60.0)]).contains("more than you hold"));
    assert!(own(&[at(49_900.0, 60.0)]).contains("must be above"));
    d.eng().hand_set_levels(&d.key(), Some(49_000.0), Some(52_000.0)).unwrap();
    d.turns(4).await;
    assert!(targets(&d).is_empty() && d.book().pairs().len() == 1);
    // While a part is out, nobody changes what it belongs to.
    let (d, _) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.book().slow = true;
    d.price(51_010.0);
    d.turns(3).await;
    assert!(d.eng().hand_set_targets(&d.key(), None, &[at(55_000.0, 20.0)]).unwrap_err().contains("being sold"));
}

#[tokio::test]
async fn buying_more_and_selling_some_leave_the_shares_as_they_are() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, thirds()).await;
    d.send(TicketRequest { qty: Some(all / 2.0), ..d.request(Side::Sell, TicketKind::Market, None) }).unwrap();
    d.turns(5).await;
    covered(&d, all / 2.0);
    d.send(d.request(Side::Buy, TicketKind::Market, None)).unwrap();
    d.turns(2).await;
    // The host reads the free cash again before a buy that waited goes out.
    {
        let mut e = d.eng();
        let stamp = e.hand_stamp();
        e.note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 0.0 }, stamp);
    }
    d.turns(6).await;
    let now = d.held();
    assert!(now > all && targets(&d) == thirds(), "{now} of {all}");
    d.price(51_010.0);
    d.turns(4).await;
    covered(&d, now * 0.7);
}

#[tokio::test]
async fn a_part_made_too_small_since_stays_with_the_rest() {
    let (d, all) = bought(TicketRoute::Live, Currency::Usd, vec![at(51_000.0, 10.0), at(52_000.0, 90.0)]).await;
    d.send(TicketRequest { qty: Some(all * 0.8), ..d.request(Side::Sell, TicketKind::Market, None) }).unwrap();
    d.turns(5).await;
    let left = d.held();
    assert!(left * 0.1 < 0.00006 && left > 0.0003);
    d.price(51_010.0);
    d.turns(4).await;
    covered(&d, left);
    assert!(d.book().sales() == 1 && d.journal("too small to be sold on its own"));
    d.price(52_010.0);
    d.turns(4).await;
    d.flat();
}

#[tokio::test]
async fn amounts_go_out_on_the_steps_and_the_last_part_takes_what_they_left() {
    let d = Desk::new(TicketRoute::Demo);
    d.sizes(SizeRules { step: 0.0001, min_qty: 0.0001, min_value: 5.0 });
    d.book().step = 0.0001;
    let r = TicketRequest { notional: Some(500.0), ..with(&d, vec![at(51_000.0, 33.0), at(52_000.0, 33.0), at(53_000.0, 34.0)]) };
    let p = d.eng().ticket_preview(TicketRequest { qty: Some(0.01), notional: None, ..r.clone() });
    assert!(p.blocked.is_none(), "{:?}", p.blocked);
    let q: Vec<f64> = p.at_targets.iter().map(|t| t.qty).collect();
    assert!(close(q[0], 0.0033) && close(q[1], 0.0033) && close(q[2], 0.0034), "{q:?}");
    d.send(TicketRequest { qty: Some(0.01), notional: None, ..r }).unwrap();
    d.turns(3).await;
    for (price, left) in [(51_010.0, 0.0067), (52_010.0, 0.0034)] {
        d.price(price);
        d.turns(4).await;
        covered(&d, left);
    }
    d.price(53_010.0);
    d.turns(4).await;
    d.flat();
}

#[test]
fn the_preview_shows_every_part_and_what_it_leaves_out() {
    let d = Desk::new(TicketRoute::Live);
    let p = d.eng().ticket_preview(with(&d, thirds()));
    assert!(p.blocked.is_none() && p.at_target.is_none(), "{p:?}");
    let sum: f64 = p.at_targets.iter().map(|t| t.qty).sum();
    assert!((sum - p.qty).abs() < 1e-7 && p.at_targets.iter().all(|t| t.fee > 0.0));
    // One target for the same amount says the same as the parts together.
    let whole = |target: f64| {
        let r = TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(target), ..d.request(Side::Buy, TicketKind::Market, None) };
        d.eng().ticket_preview(r)
    };
    let one = whole(52_000.0);
    assert!((p.at_targets[1].result - one.at_target.unwrap() * 0.3).abs() < 0.01, "{p:?}");
    assert_eq!(p.at_stop, one.at_stop, "the stop sells all of it");
    assert!(p.warnings.iter().any(|w| w.contains("stop rests there for all you still hold")), "{:?}", p.warnings);
    // One target for everything is the ordinary one, with its pair.
    let single = d.eng().ticket_preview(with(&d, vec![at(52_000.0, 100.0)]));
    assert!(single.at_targets.is_empty() && single.at_target == one.at_target && single.warnings == one.warnings);
}

#[test]
fn a_part_too_small_is_refused_and_explained() {
    let d = Desk::new(TicketRoute::Live);
    let why = |t: Vec<TargetPart>| d.eng().ticket_preview(with(&d, t)).blocked.unwrap_or_default();
    d.sizes(SizeRules { step: 1e-8, min_qty: 0.0005, min_value: 0.5 });
    let w = why(vec![at(51_000.0, 20.0), at(52_000.0, 80.0)]);
    assert!(w.contains("target 1 would sell 0.00035") && w.contains("smallest order there is 0.0005 BTC"), "{w}");
    d.sizes(SizeRules { step: 1e-8, min_qty: 0.0, min_value: 25.0 });
    let w = why(vec![at(51_000.0, 50.0), at(52_000.0, 25.0)]);
    assert!(w.contains("target 2") && w.contains("worth $25.00"), "{w}");
    let w = why(vec![at(51_000.0, 40.0), at(52_000.0, 40.0)]);
    assert!(w.contains("after target 2 you would still hold") && w.contains("at the stop"), "{w}");
    assert_eq!(why(vec![at(51_000.0, 50.0), at(52_000.0, 50.0)]), "");
    // Not read is not fine.
    d.eng().hand.sizes.clear();
    assert!(why(thirds()).contains("could not be read"));
    d.sizes(SizeRules::default());
    for (t, words) in [
        (vec![at(51_000.0, 60.0), at(52_000.0, 60.0)], "add up to 120%"),
        (vec![at(49_000.0, 60.0)], "target 1 must be above"),
        (vec![at(51_000.0, 30.0), at(51_000.0, 30.0)], "two targets"),
        (vec![at(51_000.0, 0.0)], "share between"),
        (vec![at(51_000.0, 20.0), at(52_000.0, 20.0), at(53_000.0, 20.0), at(54_000.0, 20.0)], "at most"),
    ] {
        assert!(why(t).contains(words), "{words}");
    }
    let sell = TicketRequest { targets: thirds(), ..d.request(Side::Sell, TicketKind::Market, None) };
    assert!(d.eng().ticket_preview(sell).blocked.is_some());
}

#[test]
fn practice_money_sells_in_parts_too() {
    for currency in [Currency::Usd, Currency::Eur] {
        let d = Desk::paid_in(TicketRoute::Live, currency);
        let practice = |r: TicketRequest| TicketRequest { route: TicketRoute::Paper, ..r };
        d.send(practice(with(&d, thirds()))).unwrap();
        let key = pos_key(practice(with(&d, vec![])).route.book_in(currency), BTC);
        let held = || d.eng().positions.get(&key).map_or(0.0, |p| p.qty);
        let all = held();
        let to = |p: f64| {
            d.quote(p);
            d.eng().check_levels();
        };
        to(51_010.0);
        assert!(close(held(), all * 0.7), "{}", held());
        to(51_020.0);
        assert!(close(held(), all * 0.7), "once");
        d.eng().hand_tick();
        to(52_010.0);
        assert!(close(held(), all * 0.4));
        to(48_900.0);
        assert_eq!(held(), 0.0, "the stop takes the rest");
        assert!(d.eng().state().hand.levels.is_empty() && d.book().orders.is_empty(), "nothing reached the exchange");
    }
}

#[tokio::test]
async fn a_state_with_one_target_loads_as_it_was() {
    let d = Desk::new(TicketRoute::Live);
    d.send(TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(52_000.0), ..d.request(Side::Buy, TicketKind::Market, None) }).unwrap();
    d.turns(3).await;
    let mut old = serde_json::to_value(d.eng().to_persisted()).unwrap();
    let text = old.to_string();
    assert!(!text.contains("\"targets\"") && !text.contains("sellsTo"), "one target is saved as before");
    // As a version without parts wrote it.
    fn strip(v: &mut serde_json::Value) {
        match v {
            serde_json::Value::Object(o) => {
                o.remove("parts");
                o.values_mut().for_each(strip);
            }
            serde_json::Value::Array(a) => a.iter_mut().for_each(strip),
            _ => {}
        }
    }
    strip(&mut old);
    let mut back = Engine::new();
    back.apply_persisted(serde_json::from_value(old).unwrap());
    let l = back.state().hand.levels[0].clone();
    assert!(l.stop_loss == 49_000.0 && l.take_profit == 52_000.0 && l.targets.is_empty());
    assert_eq!(back.positions.values().next().map(|p| (p.stop, p.target)), Some((49_000.0, 52_000.0)));
}

#[test]
fn the_smallest_order_is_read_for_several_targets_and_once_a_day() {
    for (currency, pair) in [(Currency::Usd, "BTC/USD"), (Currency::Eur, "BTC/EUR")] {
        let d = Desk::paid_in(TicketRoute::Live, currency);
        d.eng().hand.sizes.clear();
        let asks = |r: &TicketRequest| d.eng().hand_reads(r).1.sizes;
        let several = with(&d, thirds());
        assert_eq!(asks(&several).as_deref(), Some(pair));
        assert_eq!(asks(&with(&d, vec![])), None, "nobody waits for it without need");
        assert_eq!(asks(&TicketRequest { route: TicketRoute::Paper, ..several.clone() }), None);
        d.sizes(SizeRules::default());
        assert_eq!(asks(&several), None);
        d.eng().advance_clock_for_test(25 * 3_600_000);
        assert_eq!(asks(&several).as_deref(), Some(pair));
    }
}

/// Prices, restarts, half sales, refusals, lost answers and moved stops in any
/// order. Whatever happens, never more is sold than was due, the books agree
/// with the exchange, and what is left has one stop there.
#[tokio::test]
async fn nothing_in_any_order_sells_more_than_was_due() {
    let sets = [thirds(), vec![at(51_000.0, 50.0), at(52_000.0, 50.0)], vec![at(51_000.0, 25.0), at(52_000.0, 25.0)], vec![at(51_000.0, 60.0)]];
    let runs: u64 = std::env::var("PARTS_RUNS").ok().and_then(|n| n.parse().ok()).unwrap_or(150);
    let first: u64 = std::env::var("PARTS_FIRST").ok().and_then(|n| n.parse().ok()).unwrap_or(1);
    for seed in first..first + runs {
        let mut x = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
        let mut dice = |n: u64| {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            x % n
        };
        let set = &sets[dice(4) as usize];
        let currency = if dice(2) == 0 { Currency::Usd } else { Currency::Eur };
        let (d, all) = bought(TicketRoute::Live, currency, set.clone()).await;
        let due = |p: f64| set.iter().filter(|t| t.price <= p).map(|t| t.pct).sum::<f64>() / 100.0;
        let (mut top, mut steps) = (0.0f64, vec![]);
        for _ in 0..25 {
            let step = dice(13);
            steps.push(step);
            match step {
                0..=4 => {
                    let p = 49_200.0 + dice(4_600) as f64;
                    top = top.max(p);
                    d.price(p);
                }
                5 => d.restart(),
                6 => d.book().slow = true,
                7 => d.release(),
                8 => d.book().cut = 0.1 + dice(9) as f64 / 10.0,
                9 => d.book().refuse_sale = true,
                10 => d.book().lose_answer = true,
                11 => d.eng().advance_clock_for_test(61_000 + dice(20) as i64 * 60_000),
                _ => drop(d.eng().hand_move_stop(&d.key(), Some(48_800.0 + dice(300) as f64))),
            }
            let now = d.market_price();
            d.quote(now);
            d.turns(dice(4) as usize).await;
        }
        // Calm again: what is due is sold, and nothing else.
        {
            let mut b = d.book();
            (b.cut, b.refuse_sale, b.lose_answer) = (0.0, false, false);
        }
        for _ in 0..4 {
            d.release();
            d.eng().advance_clock_for_test(61 * 60_000);
            let now = d.market_price();
            d.quote(now);
            d.turns(5).await;
        }
        let (held, now) = (d.held(), d.market_price());
        let coins = d.book().coins;
        let case = format!("run {seed}: {held} of {all} at {now}, highest {top}, {steps:?}");
        assert!((held - coins).abs() < 1e-7, "the exchange has {coins}, {case}");
        assert!(held >= all * (1.0 - due(top)) - 3e-7, "too much was sold, {case}");
        // The rest of a part may be under the smallest order.
        assert!(held <= all * (1.0 - due(now)) + 2e-4, "a part is missing, {case}");
        if held > 2e-4 {
            covered(&d, held);
        }
    }
}
