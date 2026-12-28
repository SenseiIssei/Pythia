//! Orders by hand in euros: what is typed and sent is in euros, what is
//! booked is in dollars, and nothing is counted twice or in the wrong money.

use super::euro::*;
use super::stops::StopPlace;
use super::stops_tests::Desk;
use super::ticket::*;
use super::*;
use crate::connectors::BrokerOrderStatus;

const BTC: &str = "crypto:BTC/USD";
const RATE: f64 = 1.10;

fn near(a: f64, b: f64) -> bool {
    (a - b).abs() < 1e-6 * b.abs().max(1.0)
}

fn desk(route: TicketRoute) -> Desk {
    Desk::paid_in(route, Currency::Eur)
}

fn market_buy(d: &Desk) -> TicketRequest {
    d.request(Side::Buy, TicketKind::Market, None)
}

fn why_not(d: &Desk, r: TicketRequest) -> String {
    d.eng().ticket_preview(r).blocked.expect("must be refused")
}

#[tokio::test]
async fn a_buy_in_euros_goes_to_the_euro_pair_and_is_booked_in_dollars() {
    for route in [TicketRoute::Demo, TicketRoute::Live] {
        let d = desk(route);
        let r = TicketRequest { stop_loss: Some(49_000.0), take_profit: Some(55_000.0), ..market_buy(&d) };
        let p = d.eng().ticket_preview(r.clone());
        assert_eq!((p.symbol.as_str(), p.currency), ("BTC/EUR", Currency::Eur));
        assert!(near(p.price, 50_000.0), "{}", p.price);
        assert!(p.notional > 89.9 && p.notional < 90.2 && p.total > 89.0 && p.total < 92.0, "{} {}", p.notional, p.total);
        assert_eq!(p.free_cash, Some(50_000.0));
        d.send(r).unwrap();
        d.turns(3).await;

        {
            let b = d.book();
            let (_, sent) = &b.orders[0];
            assert_eq!(sent.symbol, "BTC/EUR");
            assert!(sent.ref_price.is_some_and(|x| near(x, 50_000.0)), "the reference is in euros too");
            assert_eq!(b.stops()[0].0, 49_000.0, "the stop is sent as typed");
            assert_eq!(b.orders[1].1.symbol, "BTC/EUR");
        }
        let e = d.eng();
        let pos = &e.positions[&d.key()];
        assert!(is_euro_book(&pos.book) && near(pos.avg_price, 50_000.0 * RATE), "{}", pos.avg_price);
        assert!(near(pos.stop, 49_000.0 * RATE) && near(pos.target, 55_000.0 * RATE));
        let s = e.state().hand;
        assert_eq!(s.stops[0].price, 49_000.0);
        let eur = s.euro.unwrap();
        assert!(near(eur.paid[&d.key()], 50_000.0) && eur.rate == RATE);
        let row = e.orders.iter().find(|o| o.stop_price.is_some()).unwrap();
        assert!(near(row.stop_price.unwrap(), 49_000.0 * RATE), "the order list is in dollars");
    }
}

#[tokio::test]
async fn the_trade_record_keeps_the_euros() {
    let d = desk(TicketRoute::Live);
    d.send(market_buy(&d)).unwrap();
    d.turns(2).await;
    d.price(60_000.0);
    d.sell_all().unwrap();
    d.turns(3).await;
    d.flat();
    let e = d.eng();
    let r = &e.fill_records;
    assert_eq!(r.len(), 2);
    assert!(r.iter().all(|f| f.symbol == "BTC/EUR" && f.eur_usd == Some(RATE)));
    assert!(near(r[0].price, 50_000.0) && near(r[1].price, 60_000.0));
    let sum = crate::tax::fifo_summary(r);
    let made: f64 = sum.years.iter().map(|y| y.short_term).sum();
    let gain = r[0].qty * 10_000.0 * RATE;
    assert!(near(made, gain), "{made} against {gain}, in dollars");
    let csv = crate::tax::cointracking_csv(r, "");
    assert!(csv.contains("EUR") && !csv.contains("USD"), "{csv}");
    assert!(!e.state().hand.euro.unwrap().paid.contains_key(&d.key()) || e.positions.contains_key(&d.key()));
}

#[tokio::test]
async fn a_stop_in_euros_stays_put_when_the_rate_moves() {
    let d = Desk::with_stop_in(TicketRoute::Live, Currency::Eur, 49_000.0).await;
    let sent = d.book().orders.len();
    // The euro gains 2 %: in dollars the stop moves along, in euros it does not.
    d.eng().note_euro_rate(RATE * 1.02);
    d.price(50_000.0);
    d.turns(5).await;
    assert_eq!(d.book().orders.len(), sent, "nothing is sent again because of the rate");
    assert_eq!(d.stop().place, StopPlace::Exchange);
    assert!(near(d.eng().positions[&d.key()].stop, 49_000.0 * RATE * 1.02));
    // The coin falls in dollars only as far as the euro does: no exit.
    d.eng().note_euro_rate(RATE * 0.995);
    d.price(49_900.0);
    d.turns(3).await;
    assert!(d.held() > 0.0);
    d.price(48_900.0);
    d.turns(3).await;
    d.flat();
    assert_eq!(d.book().sales(), 0, "the exchange's own stop sold");
}

/// The reports of one order count up. A second rate would book the difference
/// between the two as a fee.
#[test]
fn one_order_keeps_one_rate_from_its_first_fill() {
    let d = desk(TicketRoute::Live);
    d.send(market_buy(&d)).unwrap();
    let mut e = d.eng();
    let (id, qty) = e.inflight.iter().map(|(k, f)| (k.clone(), f.qty)).next().unwrap();
    let report = |part: f64, status| LiveUpdate {
        status,
        filled_qty: qty * part,
        avg_price: Some(50_000.0),
        fee: 1.0 * part,
        ..LiveUpdate::from(crate::connectors::BrokerOrder::acknowledged("x", None))
    };
    e.note_euro_rate(1.11);
    e.apply_live_update(&id, report(0.5, BrokerOrderStatus::PartiallyFilled));
    e.note_euro_rate(1.13);
    e.apply_live_update(&id, report(1.0, BrokerOrderStatus::Filled));
    let p = &e.positions[&d.key()];
    assert!(near(p.avg_price, 50_000.0 * 1.11), "{}", p.avg_price);
    let fees: f64 = e.fill_records.iter().map(|f| f.fee).sum();
    assert!(near(fees, 1.0), "one euro of fees, not {fees}");
    assert!(near(e.state().hand.euro.unwrap().paid[&d.key()], 50_000.0));
}

#[test]
fn what_is_missing_is_said_in_the_right_money() {
    let d = desk(TicketRoute::Live);
    let stamp = d.eng().hand_stamp();
    let mut dollars = market_buy(&d);
    dollars.currency = Currency::Usd;
    let why = why_not(&d, dollars.clone());
    assert!(why.contains("$0.00 is free") && why.contains("switch this order to euros"), "{why}");
    assert!(d.eng().ticket_preview(market_buy(&d)).blocked.is_none());

    d.eng().note_hand_cash(Venue::Crypto, false, HandCash { usd: 500.0, eur: 20.0 }, stamp);
    let why = why_not(&d, market_buy(&d));
    assert!(why.contains("€20.00 is free") && why.contains("switch this order to dollars"), "{why}");
    assert!(d.eng().ticket_preview(dollars).blocked.is_none());
    d.eng().note_hand_cash(Venue::Crypto, false, HandCash { usd: 50.0, eur: 20.0 }, stamp);
    assert!(!why_not(&d, market_buy(&d)).contains("switch"));
}

#[test]
fn the_euro_pair_must_exist_and_be_in_line() {
    let d = desk(TicketRoute::Live);
    let quote = |q: Option<f64>| d.eng().note_hand_quote(false, BTC, q.map(|p| PairQuote { bid: p, ask: p }));
    quote(None);
    let why = why_not(&d, market_buy(&d));
    assert!(why.contains("there is no BTC/EUR"), "{why}");
    quote(Some(52_000.0));
    let why = why_not(&d, market_buy(&d));
    assert!(why.contains("52,000.00") && why.contains("4.0% away"), "{why}");
    // A little dearer is what the order will really cost.
    quote(Some(50_400.0));
    let p = d.eng().ticket_preview(TicketRequest { notional: Some(50.0), ..market_buy(&d) });
    assert!(p.blocked.is_none() && p.est_price >= 50_400.0 - 0.01, "{:?} {}", p.blocked, p.est_price);
    // An old reading does not count.
    d.eng().advance_clock_for_test(QUOTE_MS + 1_000);
    d.eng().fresh_crypto_prices_for_test();
    assert!(d.eng().ticket_preview(market_buy(&d)).blocked.is_some());
}

/// Bitvavo trades nearly everything in euros only. The window says so before
/// anything is confirmed, and never for a sale.
#[test]
fn a_coin_without_a_dollar_pair_points_to_euros() {
    let d = desk(TicketRoute::Live);
    let usd = TicketRequest { currency: Currency::Usd, ..market_buy(&d) };
    assert_eq!(d.eng().hand_reads(&usd).1.dollar_pair, None, "only asked where most coins have none");
    d.eng().set_crypto_cost_venue(Some(CostVenue::Bitvavo));
    assert_eq!(d.eng().hand_reads(&usd).1.dollar_pair.as_deref(), Some("BTC/USD"));
    assert_eq!(d.eng().hand_reads(&market_buy(&d)).1.dollar_pair, None);
    let stamp = d.eng().hand_stamp();
    let check = |r: &TicketRequest| {
        let c = d.eng().ticket_preview(r.clone()).checks.into_iter().find(|c| c.label == "Dollar pair");
        c.map(|c| (c.ok, c.detail))
    };
    let price = d.eng().markets.iter().find(|m| m.id == BTC).unwrap().price;
    let quote = |ask: f64| d.eng().note_dollar_pair(BTC, Some(PairQuote { bid: ask * 0.999, ask }), stamp);
    assert!(check(&usd).is_some_and(|c| !c.0 && c.1.contains("could not be read")));
    d.eng().note_dollar_pair(BTC, None, stamp);
    assert!(check(&usd).is_some_and(|c| !c.0 && c.1.contains("Bitvavo does not sell BTC for dollars. Pay in euros")));
    assert!(check(&market_buy(&d)).is_none() && check(&TicketRequest { side: Side::Sell, ..usd.clone() }).is_none());
    assert_eq!(d.eng().hand_reads(&usd).1.dollar_pair, None, "not asked again at once");
    // A thin pair costs more than the usual price says.
    quote(price * 1.03);
    assert!(check(&usd).is_some_and(|c| !c.0 && c.1.contains("3.0% away")));
    quote(price * 1.01);
    assert!(check(&usd).is_some_and(|c| c.0));
    assert!(d.eng().ticket_preview(usd.clone()).est_price >= price * 1.01 - 0.01);
    // Enough dollars are no way out here.
    d.eng().note_hand_cash(Venue::Crypto, false, HandCash { usd: 5_000.0, eur: 1.0 }, stamp);
    let p = d.eng().ticket_preview(market_buy(&d));
    assert!(p.checks.iter().any(|c| c.label == "Free cash" && !c.ok && !c.detail.contains("switch")), "{:?}", p.checks);
}

#[tokio::test]
async fn selling_works_with_an_old_rate_and_without_a_quote_buying_does_not() {
    let d = desk(TicketRoute::Live);
    d.send(market_buy(&d)).unwrap();
    d.turns(2).await;
    d.eng().advance_clock_for_test(RATE_MS + 1_000);
    d.quote(50_000.0);
    let why = why_not(&d, market_buy(&d));
    assert!(why.contains("euro price in dollars could not be read"), "{why}");
    d.eng().note_hand_quote(false, BTC, None);
    d.sell_all().unwrap();
    d.turns(3).await;
    d.flat();
}

#[tokio::test]
async fn dollars_and_euros_are_two_positions() {
    let d = desk(TicketRoute::Demo);
    let stamp = d.eng().hand_stamp();
    d.eng().note_hand_cash(Venue::Crypto, true, HandCash { usd: 1_000.0, eur: 1_000.0 }, stamp);
    let usd = TicketRequest { currency: Currency::Usd, stop_loss: Some(53_000.0), ..market_buy(&d) };
    d.send(usd.clone()).unwrap();
    d.send(TicketRequest { stop_loss: Some(49_000.0), ..market_buy(&d) }).unwrap();
    d.turns(4).await;
    let mut stops: Vec<f64> = d.book().stops().iter().map(|s| s.0).collect();
    stops.sort_by(f64::total_cmp);
    assert_eq!(stops, [49_000.0, 53_000.0], "each in its own money");
    let dollar_key = pos_key("hand-demo", BTC);
    let before = d.eng().positions[&dollar_key].qty;
    d.sell_all().unwrap();
    d.turns(4).await;
    assert_eq!(d.held(), 0.0);
    assert_eq!(d.eng().positions[&dollar_key].qty, before, "the other one is untouched");
    assert_eq!(d.book().stops(), [(53_000.0, before)]);
}

#[test]
fn what_an_order_takes_leaves_the_right_purse() {
    let d = desk(TicketRoute::Demo);
    let stamp = d.eng().hand_stamp();
    d.eng().note_hand_cash(Venue::Crypto, true, HandCash { usd: 100.0, eur: 100.0 }, stamp);
    d.send(TicketRequest { kind: TicketKind::Limit, price: Some(49_800.0), ..market_buy(&d) }).unwrap();
    let mut e = d.eng();
    let eur = e.ticket_preview(market_buy(&d)).free_cash.unwrap();
    assert!(eur > 9.0 && eur < 11.0, "90 of 100 euros are taken: {eur}");
    let usd = e.ticket_preview(TicketRequest { currency: Currency::Usd, ..market_buy(&d) }).free_cash.unwrap();
    assert_eq!(usd, 100.0);
}

#[test]
fn practice_money_in_euros_needs_no_account_and_watches_in_euros() {
    let d = desk(TicketRoute::Paper);
    let r = TicketRequest { stop_loss: Some(49_000.0), notional: Some(1_000.0), ..market_buy(&d) };
    let cash = d.eng().cash;
    d.send(r).unwrap();
    let spent = cash - d.eng().cash;
    assert!(spent > 1_000.0 * RATE * 0.99 && spent < 1_000.0 * RATE * 1.02, "1000 euros are {spent} practice dollars");
    let tick = |p: f64| {
        d.quote(p);
        let mut e = d.eng();
        e.check_position_exits();
        e.hand_tick();
    };
    tick(49_100.0);
    assert!(d.held() > 0.0);
    // A limit and a stop of its own, both in euros.
    d.send(TicketRequest { qty: Some(d.held() / 2.0), ..d.request(Side::Sell, TicketKind::Limit, Some(51_000.0)) }).unwrap();
    let whole = d.held();
    tick(50_900.0);
    assert_eq!(d.held(), whole);
    tick(51_050.0);
    assert!(near(d.held(), whole / 2.0));
    tick(48_900.0);
    assert_eq!(d.held(), 0.0);
}

#[test]
fn only_coins_and_only_where_euros_are_traded() {
    let d = desk(TicketRoute::Paper);
    let share = d.eng().markets.iter().find(|m| m.venue == Venue::Alpaca).map(|m| m.id.clone());
    if let Some(id) = share {
        let why = why_not(&d, TicketRequest { market_id: id, ..market_buy(&d) });
        assert!(why.contains("only coins"), "{why}");
    }
    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    let why = e.ticket_preview(market_buy(&d)).blocked.unwrap();
    assert!(why.contains("euro price in dollars"), "{why}");
}

#[test]
fn limits_count_euros_as_dollars_at_the_rate() {
    let d = desk(TicketRoute::Demo);
    let p = d.eng().ticket_preview(TicketRequest { stop_loss: Some(52_000.0), ..market_buy(&d) });
    assert!(p.blocked.unwrap().contains("stop"), "a stop above the price in euros");
    // Below the price in dollars, but far above it in euros.
    assert!(d.eng().hand_set_levels(&d.key(), Some(54_000.0), None).is_err());
    let limit = TicketRequest { kind: TicketKind::Limit, price: Some(60_000.0), ..market_buy(&d) };
    let why = why_not(&d, limit);
    assert!(why.contains("beyond the last price €50,000.00."), "{why}");
}

#[test]
fn the_rate_is_read_only_while_euros_are_open_and_never_jumps() {
    let mut e = Engine::new();
    assert!(!e.euro_due() && e.state().hand.euro.is_none());
    for bad in [0.0, -1.0, f64::NAN, 40.0] {
        e.note_euro_rate(bad);
    }
    assert_eq!(e.hand_rate(Currency::Eur), 0.0);
    e.note_euro_rate(1.10);
    e.note_euro_rate(1.20);
    assert_eq!(e.hand_rate(Currency::Eur), 1.10, "nine percent in no time is a bad reading");
    e.advance_clock_for_test(RATE_MS + 1);
    e.note_euro_rate(1.20);
    assert_eq!(e.hand_rate(Currency::Eur), 1.20);
    e.advance_clock_for_test(RATE_MS);
    assert!(!e.euro_due(), "nothing in euros is open");

    let d = desk(TicketRoute::Paper);
    d.send(market_buy(&d)).unwrap();
    assert!(!d.eng().euro_due());
    d.eng().advance_clock_for_test(61_000);
    assert!(d.eng().euro_due());
}

#[test]
fn a_dollar_order_looks_the_same_as_before_when_saved() {
    let d = Desk::paid_in(TicketRoute::Paper, Currency::Usd);
    let v = serde_json::to_value(market_buy(&d)).unwrap();
    assert!(v.get("currency").is_none());
    let r: TicketRequest = serde_json::from_value(v).unwrap();
    assert_eq!(r.currency, Currency::Usd);
    let r: TicketRequest = serde_json::from_value(serde_json::to_value(market_buy(&desk(TicketRoute::Paper))).unwrap()).unwrap();
    assert_eq!(r.currency, Currency::Eur);
}

/// The converted price is through the stop, the pair's own is not.
#[tokio::test]
async fn a_stop_at_the_exchange_stays_when_only_the_converted_price_is_through() {
    let mut d = Desk::with_stop_in(TicketRoute::Live, Currency::Eur, 49_000.0).await;
    let sent = d.book().orders.len();
    d.skew = 0.985;
    let pass = |d: &Desk, quoted: bool| {
        d.price(49_500.0);
        if !quoted {
            d.eng().forget_quotes();
        }
        d.eng().advance_clock_for_test(11_000);
        d.eng().fresh_crypto_prices_for_test();
    };
    for quoted in [true, false] {
        for _ in 0..4 {
            pass(&d, quoted);
            d.turn().await;
        }
        assert_eq!(d.book().orders.len(), sent, "quoted: {quoted}");
        assert_eq!(d.stop().place, StopPlace::Exchange);
    }
    // The pair itself falls through and the exchange does nothing: now Chartaurus sells.
    d.skew = 1.0;
    d.book().asleep = true;
    for _ in 0..6 {
        d.price(48_500.0);
        d.turn().await;
        d.eng().advance_clock_for_test(6_000);
    }
    d.flat();
    assert_eq!(d.book().sales(), 1);
}

#[tokio::test]
async fn a_target_goes_by_the_price_of_the_pair() {
    let mut d = desk(TicketRoute::Demo);
    d.send(TicketRequest { take_profit: Some(51_000.0), ..market_buy(&d) }).unwrap();
    d.turns(3).await;
    d.skew = 1.03;
    d.price(50_000.0);
    d.turns(3).await;
    assert!(d.held() > 0.0, "converted it is at 51500, at the exchange at 50000");
    // A gap in the book does not set it off either.
    d.skew = 1.0;
    d.price(50_000.0);
    d.eng().note_hand_quote(true, BTC, Some(PairQuote { bid: 49_000.0, ask: 60_000.0 }));
    d.turns(3).await;
    assert!(d.held() > 0.0);
    d.skew = 0.99;
    d.price(51_100.0);
    d.turns(3).await;
    d.flat();
}

#[tokio::test]
async fn an_order_in_one_currency_leaves_the_other_ones_orders_alone() {
    let d = Desk::with_stop_in(TicketRoute::Live, Currency::Eur, 49_000.0).await;
    let stamp = d.eng().hand_stamp();
    d.eng().note_hand_cash(Venue::Crypto, false, HandCash { usd: 1_000.0, eur: 1_000.0 }, stamp);
    let limit = TicketRequest { currency: Currency::Usd, kind: TicketKind::Limit, price: Some(54_000.0), notional: Some(50.0), ..market_buy(&d) };
    d.send(limit).unwrap();
    d.turns(3).await;
    let open = |d: &Desk| d.book().orders.iter().filter(|o| o.1.symbol == "BTC/USD" && !o.0.status.is_terminal()).count();
    assert_eq!(open(&d), 1);
    d.sell_all().unwrap();
    d.turns(5).await;
    assert_eq!(d.held(), 0.0);
    assert_eq!(open(&d), 1, "the dollar limit still rests");
}

#[tokio::test]
async fn a_stop_must_be_below_what_the_pair_pays() {
    let d = desk(TicketRoute::Live);
    d.eng().note_hand_quote(false, BTC, Some(PairQuote { bid: 49_300.0, ask: 49_350.0 }));
    let why = why_not(&d, TicketRequest { stop_loss: Some(49_500.0), ..market_buy(&d) });
    assert!(why.contains("must be below the price of BTC/EUR") && why.contains("€49,300.00"), "{why}");
    d.send(market_buy(&d)).unwrap();
    d.turns(2).await;
    d.eng().note_hand_quote(false, BTC, Some(PairQuote { bid: 49_300.0, ask: 49_350.0 }));
    let why = why_not(&d, d.request(Side::Sell, TicketKind::Stop, Some(49_500.0)));
    assert!(why.contains("must be below"), "{why}");
    assert!(d.eng().hand_set_levels(&d.key(), Some(49_500.0), None).is_err());
    d.eng().hand_set_levels(&d.key(), Some(49_000.0), None).unwrap();
}

#[tokio::test]
async fn sources_that_are_down_are_not_asked_in_every_round() {
    let d = Desk::with_stop_in(TicketRoute::Demo, Currency::Eur, 40_000.0).await;
    let mut e = d.eng();
    e.advance_clock_for_test(61_000);
    assert!(e.euro_due() && !e.euro_due(), "asked once");
    e.advance_clock_for_test(RATE_RETRY_MS);
    assert!(e.euro_due(), "and again half a minute later");
    assert_eq!(e.euro_watch_due(), [(true, BTC.to_string())]);
    assert!(e.euro_watch_due().is_empty());
    e.advance_clock_for_test(6_000);
    assert!(e.euro_watch_due().is_empty(), "far from the stop once a minute is enough");
    e.markets.iter_mut().find(|m| m.id == BTC).unwrap().price = 40_500.0 * RATE;
    assert_eq!(e.euro_watch_due().len(), 1, "near it every few seconds");
}

#[tokio::test]
async fn the_risk_manager_adds_both_currencies_up() {
    let d = desk(TicketRoute::Demo);
    let stamp = d.eng().hand_stamp();
    d.eng().note_hand_cash(Venue::Crypto, true, HandCash { usd: 1_000.0, eur: 1_000.0 }, stamp);
    d.send(market_buy(&d)).unwrap();
    d.send(TicketRequest { currency: Currency::Usd, ..market_buy(&d) }).unwrap();
    d.turns(3).await;
    let e = d.eng();
    let both: f64 = e.positions.values().filter(|p| is_hand_book(&p.book)).map(|p| p.qty * e.price_of(BTC)).sum();
    for book in ["hand-demo", "hand-demo-eur"] {
        let c = e.risk_ctx(book, BTC, "manual", 0.0);
        assert!(near(c.strategy_exposure, both) && both > 180.0, "{book}: {} of {both}", c.strategy_exposure);
        assert_eq!(c.orders_last_min, 2, "{book}");
    }
}

#[test]
fn a_refusal_pauses_only_the_pair_it_came_from() {
    let d = desk(TicketRoute::Live);
    d.send(market_buy(&d)).unwrap();
    let mut e = d.eng();
    let id = e.inflight.keys().next().unwrap().clone();
    e.apply_live_reject(&id, "unknown symbol");
    let m = e.markets.iter().find(|m| m.id == BTC).unwrap().clone();
    assert!(e.backing_off(&m, false, "hand-eur"));
    assert!(!e.backing_off(&m, false, "hand"));
}

#[test]
fn the_price_beside_the_chart_is_the_one_of_the_account_and_the_currency() {
    let d = desk(TicketRoute::Demo);
    let e = d.eng();
    assert_eq!(e.pair_at_venue(BTC, true, Currency::Eur), Some((CostVenue::Bybit, "BTC/EUR".to_string())));
    assert_eq!(e.pair_at_venue(BTC, true, Currency::Usd), Some((CostVenue::Bybit, "BTC/USD".to_string())));
    assert_eq!(e.pair_at_venue(BTC, false, Currency::Usd).unwrap().0, e.crypto_cost_venue());
    assert_eq!(e.pair_at_venue("alpaca:AAPL", false, Currency::Usd), None, "shares have no pair");
}
