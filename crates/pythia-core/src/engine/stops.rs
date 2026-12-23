//! Stops that rest at the exchange, for positions bought by hand.
//!
//! A stop Pythia only watches does nothing while Pythia is closed. So the
//! highest stop below a demo or real position is sent to the exchange as a
//! stop sell for as long as nothing else of the user's is in that market. It
//! is an order like any other ([`InFlight`]), sent through `route_fill_in`,
//! saved, asked for and booked the same way.
//!
//! The rules that keep it from selling twice:
//!
//! - One order per market and book. Everything else that wants to trade the
//!   position (an order of the user's, the target, a changed stop) asks for
//!   the stop to be cancelled and goes out only after the exchange said it is
//!   gone and what it sold until then is booked.
//! - While it rests, Pythia does not act on the same price itself. Only when
//!   the price has been through the stop for [`GRACE_MS`] and nothing was
//!   sold does Pythia take it back and sell at the market.
//! - A stop the exchange refuses stays on in Pythia and is offered again
//!   later. One whose fate the exchange never says is removed, loudly:
//!   selling on a guess could sell coins twice.
//!
//! Neither the kill switch nor disarming takes a stop down: it only sells.

use super::euro::STOP_SLACK;
use super::ticket::{is_euro_book, is_hand_book, positive, HandOrder, TicketKind, TicketRequest, TicketRoute};
use super::*;
use crate::connectors::{alpaca::whole_shares, STOP_LIMIT_BAND};

/// How long the price may be through a resting stop before Pythia sells
/// itself.
pub(super) const GRACE_MS: i64 = 10_000;
/// How long a confirmed order waits for the stop to come back.
pub(super) const BACK_MS: i64 = 30_000;
/// Pauses between two tries to place a stop the exchange did not take.
const RETRY_MS: [i64; 4] = [60_000, 5 * 60_000, 15 * 60_000, 60 * 60_000];
/// How long a stop stays away for another book's order.
const LIFTED_MS: i64 = 15_000;

/// What is only true for this run.
#[derive(Debug, Default)]
pub(super) struct StopState {
    /// Per position: no new try before this time, how many failed, and why.
    wait: HashMap<String, (i64, usize, String)>,
    /// Per position: since when the price is through its resting stop.
    through: HashMap<String, i64>,
    /// Taken back to make way for another book.
    lifted: HashSet<String>,
}

impl StopState {
    pub(super) fn forget(&mut self, key: &str) {
        self.wait.remove(key);
    }
}

/// How a resting stop holds back the exits Pythia watches itself.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Resting {
    /// The stop is the exchange's job; the target may still take it back.
    StopOnly,
    /// Nothing could be sold right now anyway, so it stays where it is.
    AndNothingSells,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum StopPlace {
    /// It rests at the exchange and works while Pythia is closed.
    Exchange,
    /// On its way there, or on its way back.
    Moving,
    /// It was sent there, and the exchange does not say how it stands.
    Unclear,
    /// Pythia watches it, and only while it runs.
    Pythia,
}

/// The stop of one position, as the UI sees it.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HandStop {
    /// The position.
    pub key: String,
    pub price: f64,
    pub qty: f64,
    pub place: StopPlace,
    /// The order at the exchange; hand it to `ticket_cancel` to remove the stop.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub id: Option<String>,
    /// The waiting stop order it belongs to, when it is not the stop-loss.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub held_id: Option<String>,
    /// The broker keeps it only until the end of the trading day.
    pub until_close: bool,
    /// It sells down to this price, not at any.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub limit: Option<f64>,
    /// Why it is not at the exchange.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

/// The stop a position should have at the exchange.
struct Wanted {
    price: f64,
    qty: f64,
    held: Option<String>,
}

fn is_stop(f: &InFlight) -> bool {
    f.hand.as_ref().is_some_and(|h| h.stop.is_some())
}

fn route_of(p: &PositionInternal) -> TicketRoute {
    if p.demo {
        TicketRoute::Demo
    } else {
        TicketRoute::Live
    }
}

/// Only these reach an exchange.
fn at_a_venue(p: &PositionInternal) -> bool {
    is_hand_book(&p.book) && p.qty > 0.0 && (p.live || p.demo)
}

impl Engine {
    /// The stop of this position that is out at the exchange.
    pub(super) fn stop_out(&self, key: &str) -> Option<(&String, &InFlight)> {
        self.inflight.iter().find(|(_, f)| is_stop(f) && pos_key(&f.book, &f.market_id) == key)
    }

    /// Keep the stops for everything bought by hand in Pythia, or let them
    /// rest at the exchange (the default).
    pub fn hand_set_stops_here(&mut self, here: bool) {
        if self.hand.saved.stops_here == here {
            return;
        }
        self.hand.saved.stops_here = here;
        self.hand.stops.wait.clear();
        let text = if here {
            "Stops of positions bought by hand are watched by Pythia from now on and only work while it runs. The ones at the exchange are taken back"
        } else {
            "Stops of positions bought by hand go to the exchange from now on, where it takes them"
        };
        self.log(JournalKind::Risk, text.into(), Some("manual".into()), None);
    }

    /// The highest stop below this position: its stop-loss or a waiting stop
    /// sell. The others are watched here until it is their turn.
    fn stop_wanted(&self, key: &str, p: &PositionInternal) -> Option<Wanted> {
        let level = self.hand.saved.levels.get(key).map(|l| l.0).filter(|s| *s > 0.0);
        let level = level.map(|price| Wanted { price, qty: p.qty, held: None });
        let out = self.stop_out(key).map(|(id, _)| id);
        let held = self
            .hand
            .saved
            .held
            .iter()
            .filter(|t| {
                let r = &t.request;
                r.kind == TicketKind::Stop && r.side == Side::Sell && r.book() == p.book && r.market_id == p.market
            })
            // One that already went out as a sale is not a stop any more.
            .filter(|t| t.out.is_none() || t.out.as_ref() == out)
            .filter_map(|t| Some(Wanted { price: positive(t.request.price)?, qty: t.qty.min(p.qty), held: Some(t.id.clone()) }));
        level.into_iter().chain(held).reduce(|a, b| if b.price > a.price { b } else { a })
    }

    /// Why this stop cannot be at the exchange, in words for the user.
    fn stop_blocked(&self, p: &PositionInternal, m: &Market, w: &Wanted) -> Option<String> {
        if self.hand.saved.stops_here {
            return Some("you chose to keep stops in Pythia".into());
        }
        if let Some(why) = self.sends_nothing(&p.book, p.demo, m) {
            return Some(why);
        }
        let c = Self::book_currency(&p.book);
        let least = self.venue_min_order(&self.market_in(m, c), Self::exit_intent(p));
        (w.qty * w.price < least).then(|| format!("the exchange takes no order under about {}{least:.2}", c.sign()))
    }

    /// Why Pythia cannot send any order for this book to its exchange. An
    /// exit would be booked as practice then, not sold.
    fn sends_nothing(&self, book: &str, demo: bool, m: &Market) -> Option<String> {
        if let Some(why) = self.hand_elsewhere(book, m) {
            return Some(why);
        }
        if demo {
            return self.demo_block_reason(m);
        }
        if !self.live_routable(m.venue) {
            return Some("live trading is not armed, so Pythia can send nothing to the exchange".into());
        }
        (self.live.paper || self.live.dry_run).then(|| "live trading is armed for the paper endpoint or as a dry run".into())
    }

    fn share_market_closed(&self, m: &Market) -> bool {
        let open = || self.broker.as_ref().is_some_and(|b| b.market_open || self.live.extended_hours && b.extended_open);
        m.venue == Venue::Alpaca && m.kind != MarketKind::Crypto && !open()
    }

    /// Nothing can be sold in this market right now, so a resting stop is
    /// the only thing that protects the position and stays where it is.
    fn nothing_sells(&self, book: &str, m: &Market, demo: bool) -> bool {
        self.share_market_closed(m) || self.backing_off(m, demo, book) || self.sends_nothing(book, demo, m).is_some()
    }

    /// Positions whose stop is the exchange's job right now.
    pub(super) fn hand_stops_resting(&self) -> HashMap<String, Resting> {
        self.inflight
            .values()
            .filter(|f| f.hand.as_ref().is_some_and(|h| h.stop.is_some() && h.cancel.is_none()))
            .map(|f| {
                let shut = self.markets.iter().find(|m| m.id == f.market_id).is_some_and(|m| self.nothing_sells(&f.book, m, f.demo));
                (pos_key(&f.book, &f.market_id), if shut { Resting::AndNothingSells } else { Resting::StopOnly })
            })
            .collect()
    }

    /// Hand positions at a venue worth so little that no exchange sells them:
    /// what rounding to its steps left over.
    pub(super) fn hand_too_small(&self) -> HashSet<String> {
        let small = |(key, p): (&String, &PositionInternal)| {
            let m = self.markets.iter().find(|m| m.id == p.market)?;
            let value = p.qty * m.price;
            (value < 1.0 && value < self.venue_min_order(m, Self::exit_intent(p))).then(|| key.clone())
        };
        self.positions.iter().filter(|(_, p)| at_a_venue(p)).filter_map(small).collect()
    }

    /// How often to ask for a resting stop: often when it may have gone off,
    /// once a minute when the price is far away.
    pub(super) fn stop_poll_every(&self, at: f64, book: &str, market: &str) -> i64 {
        let price = self.hand_price(book, market);
        if price <= at {
            1_000
        } else if price <= at * 1.01 {
            10_000
        } else {
            60_000
        }
    }

    /// Once per tick, after everything that sells: put stops where they
    /// belong and take back the ones that do not any more.
    pub(super) fn hand_keep_stops(&mut self, now: i64) {
        let mut keys: Vec<String> = self.positions.iter().filter(|(_, p)| at_a_venue(p)).map(|(k, _)| k.clone()).collect();
        for f in self.inflight.values().filter(|f| is_stop(f)) {
            let key = pos_key(&f.book, &f.market_id);
            if !keys.contains(&key) {
                keys.push(key);
            }
        }
        for key in keys {
            self.hand_keep_stop(&key, now);
        }
    }

    fn hand_keep_stop(&mut self, key: &str, now: i64) {
        let p = self.positions.get(key).filter(|p| at_a_venue(p)).cloned();
        let want = p.as_ref().and_then(|p| self.stop_wanted(key, p));
        let (book, market) = split_key(key);
        let (book, market) = (book.to_string(), market.to_string());
        // In the money of the stop.
        let price = self.hand_price(&book, &market);
        let fresh = price > 0.0 && self.exit_price_stale(&market, now).is_none();
        let Some(m) = self.markets.iter().find(|m| m.id == market).cloned() else { return };

        if let Some((id, f)) = self.stop_out(key) {
            let (id, demo, left, touched) = (id.clone(), f.demo, f.qty - f.booked_qty, f.booked_qty > 0.0);
            let Some(h) = f.hand.as_ref().filter(|h| h.cancel.is_none()) else { return };
            let at = h.stop.unwrap_or(0.0);
            let shut = self.nothing_sells(&book, &m, demo);
            // An old stop is better than none: it only makes way when the new
            // one can follow.
            let can_follow = |w: &Wanted| !shut && p.as_ref().is_some_and(|p| self.stop_blocked(p, &m, w).is_none());
            let mut why = match &want {
                None => Some("there is no stop for this position any more"),
                Some(_) if self.hand.saved.stops_here => (!shut).then_some("Pythia watches it from now on"),
                Some(w) if !can_follow(w) => None,
                Some(w) if w.price != at => Some("the stop changed"),
                Some(w) if !touched && (w.qty < left * (1.0 - 1e-6) || (w.qty - left) * price > 1.0) => Some("the amount changed"),
                _ => None,
            };
            // The exchange gets its seconds once it can sell at all.
            // In euros only the pair's own price counts for that: a converted
            // one can be off by more than the stop is away.
            let euro = is_euro_book(&book);
            let slack = if euro { STOP_SLACK } else { 0.0 };
            let sure = !euro || self.pair_quote(&book, &market).is_some();
            if fresh && sure && price <= at * (1.0 - slack) && !shut {
                let since = *self.hand.stops.through.entry(key.to_string()).or_insert(now);
                if now - since >= GRACE_MS {
                    why = why.or(Some("the price is through the stop and the exchange has not sold, so Pythia sells"));
                }
            } else if fresh || shut {
                self.hand.stops.through.remove(key);
            }
            if let Some(why) = why {
                self.hand_take_back(&id, why);
            }
            return;
        }
        self.hand.stops.through.remove(key);

        let (Some(p), Some(w)) = (p, want) else { return };
        let ours_waits = |t: &ticket::HeldTicket| t.after_stop.is_some() && t.request.key() == key;
        if self.in_flight_markets.contains(key)
            || self.hand.saved.held.iter().any(ours_waits)
            || self.hand.stops.wait.get(key).is_some_and(|x| now < x.0)
            // Below the stop Pythia sells itself, and the exchange would
            // refuse it or take it for a target.
            || !fresh
            || price <= w.price
        {
            return;
        }
        if self.backing_off(&m, p.demo, &book) || self.stop_blocked(&p, &m, &w).is_some() {
            return;
        }
        let idx = self.ensure_manual_strategy();
        self.hand.next = Some(HandOrder { stop: Some(w.price), ..HandOrder::default() });
        self.route_fill_in(&book, idx, &m, Side::Sell, w.qty, m.price, Self::exit_intent(&p));
        self.hand.next = None;
        let sent = self.stop_out(key).map(|(id, _)| id.clone());
        match (sent, w.held) {
            (None, _) => self.hand.stops.wait_for(key, now + LIFTED_MS),
            (Some(id), Some(held)) => {
                if let Some(t) = self.hand.saved.held.iter_mut().find(|t| t.id == held) {
                    t.out = Some(id);
                }
            }
            _ => {}
        }
    }

    /// Ask for one resting stop to be cancelled.
    fn hand_take_back(&mut self, id: &str, why: &str) {
        let Some(f) = self.inflight.get_mut(id) else { return };
        let Some(h) = f.hand.as_mut().filter(|h| h.cancel.is_none()) else { return };
        h.cancel = Some(why.into());
        let (symbol, market) = (f.symbol.clone(), f.market_id.clone());
        self.log(
            JournalKind::Order,
            format!("The stop of {symbol} is taken back from the exchange: {why}"),
            Some("manual".into()),
            Some(market),
        );
    }

    /// Sell from this hand position once its stop is back from the exchange,
    /// for the places that sell without a preview ("Flatten", a trim). False
    /// when no stop is in the way and the caller goes on as usual.
    pub(super) fn hand_sell_after_stop(&mut self, key: &str, qty: f64) -> bool {
        let Some((_, f)) = self.stop_out(key) else { return false };
        let (symbol, market, demo, book) = (f.symbol.clone(), f.market_id.clone(), f.demo, f.book.clone());
        let Some(m) = self.markets.iter().find(|m| m.id == market).cloned() else { return false };
        let currency = Self::book_currency(&book);
        let waiting = |t: &ticket::HeldTicket| t.after_stop.is_some() && t.request.key() == key;
        let text = if self.hand.saved.held.iter().any(waiting) {
            return true;
        } else if self.nothing_sells(&book, &m, demo) {
            format!("{symbol} is not sold: nothing can be sold there right now. Its stop stays at the exchange")
        } else {
            let (now, id) = (self.now(), self.next_id("hold"));
            let account = Some(self.hand_account(&m, demo));
            self.hand.saved.held.push(ticket::HeldTicket {
                id,
                created_ms: now,
                symbol: symbol.clone(),
                qty,
                request: TicketRequest {
                    market_id: market.clone(),
                    side: Side::Sell,
                    kind: TicketKind::Market,
                    route: if demo { TicketRoute::Demo } else { TicketRoute::Live },
                    currency,
                    qty: None,
                    notional: None,
                    price: None,
                    stop_loss: None,
                    take_profit: None,
                    accept_unchecked_key: false,
                },
                due_ms: now,
                account,
                out: None,
                after_stop: Some(self.hand_price(&book, &market)),
            });
            self.hand_stand_down(&book, &market, demo, "it is being sold");
            format!("{symbol} is sold as soon as its stop is back from the exchange")
        };
        self.log(JournalKind::System, text, Some("manual".into()), Some(market));
        true
    }

    /// A waiting stop order still has to learn what became of this order.
    pub(super) fn hand_follows(&self, id: &str) -> bool {
        self.hand.saved.held.iter().any(|t| t.out.as_deref() == Some(id))
    }

    /// A resting stop that cannot be filling: seen a moment ago, untouched,
    /// and the price is well above it.
    pub(super) fn hand_stop_calm(&self, f: &InFlight) -> bool {
        let Some(h) = f.hand.as_ref() else { return false };
        let seen = chrono::Utc::now().timestamp_millis() - h.seen_ms < 150_000;
        h.stop.is_some_and(|at| self.hand_price(&f.book, &f.market_id) > at * 1.01) && seen && h.cancel.is_none() && f.booked_qty == 0.0
    }

    /// Another book wants to buy at Alpaca, which refuses every buy while a
    /// stop sell of the same symbol rests. The stop makes way for a moment;
    /// Pythia watches it meanwhile. Not for a buy that would be refused anyway.
    pub(super) fn hand_lift_stop(&mut self, m: &Market, demo: bool) {
        if self.hand_account(m, demo) != CostVenue::Alpaca || self.share_market_closed(m) || self.backing_off(m, demo, "") {
            return;
        }
        let market = &m.id;
        let ids: Vec<String> =
            self.inflight.iter().filter(|(_, f)| is_stop(f) && f.market_id == *market && f.demo == demo).map(|(id, _)| id.clone()).collect();
        for id in ids {
            if let Some(f) = self.inflight.get(&id) {
                self.hand.stops.lifted.insert(pos_key(&f.book, &f.market_id));
            }
            self.hand_take_back(&id, "another part of Pythia trades this market, and the broker takes no buy while it rests");
        }
    }

    /// The user removes a stop by the id of its order at the exchange. False
    /// when it is no stop.
    pub(super) fn hand_remove_stop(&mut self, id: &str) -> bool {
        let Some(f) = self.inflight.get(id).filter(|f| is_stop(f)) else { return false };
        let key = pos_key(&f.book, &f.market_id);
        if f.hand.as_ref().is_some_and(|h| h.blind_ms > h.seen_ms) {
            self.hand_lost(id, "you removed the stop while the exchange said nothing about it");
            return true;
        }
        match self.hand.saved.held.iter().position(|t| t.out.as_deref() == Some(id)) {
            Some(i) => self.hand_drop(i, "you removed it"),
            None => self.hand_clear_stop(&key),
        }
        self.hand_take_back(id, "you removed it");
        true
    }

    /// Drop the stop-loss of a position; its target stays.
    fn hand_clear_stop(&mut self, key: &str) {
        if let Some(l) = self.hand.saved.levels.get_mut(key) {
            l.0 = 0.0;
        }
        self.hand_apply_levels(key);
    }

    // ── answers of the exchange ─────────────────────────────────────────────

    /// The exchange did not take a stop, or cannot say how it stands. True
    /// when that is what this is about.
    ///
    /// A refusal here pauses only the stop. The pause a refused order puts on
    /// its market would also hold up the sale that has to replace the stop.
    pub(super) fn hand_stop_refused(&mut self, id: &str, reason: &str) -> bool {
        let Some(f) = self.inflight.get_mut(id).filter(|f| is_stop(f)) else { return false };
        let (symbol, market, key) = (f.symbol.clone(), f.market_id.clone(), pos_key(&f.book, &f.market_id));
        if f.broker_id.is_some() {
            // It is there as far as anybody knows. Giving it up could sell
            // the same coins twice.
            if let Some(h) = f.hand.as_mut() {
                h.blind_ms = chrono::Utc::now().timestamp_millis();
            }
            let (now, noted) = (self.now(), format!("stop:{id}"));
            if self.live_warned_at.get(&noted).is_none_or(|&t| now - t >= 3_600_000) {
                self.live_warned_at.insert(noted, now);
                let text = format!(
                    "The exchange says nothing about the stop of {symbol} ({reason}). Pythia keeps asking and does not sell itself. Look at \
                     the exchange; if the stop is gone there, remove it on the Trade page"
                );
                self.pending_alerts.push(format!("⚠ {text}"));
                self.log(JournalKind::Risk, text, Some("manual".into()), Some(market));
            }
            return true;
        }
        self.inflight.remove(id);
        self.in_flight_markets.remove(&key);
        self.orders.retain(|o| o.id != id);
        let mins = self.hand_stop_wait(&key, reason);
        self.log(
            JournalKind::Risk,
            format!(
                "The exchange did not take the stop of {symbol}: {reason}. Pythia watches it itself while it runs and tries again in {mins} min"
            ),
            Some("manual".into()),
            Some(market),
        );
        true
    }

    /// Wait before the next try, longer each time. Returns the minutes.
    pub(super) fn hand_stop_wait(&mut self, key: &str, why: &str) -> i64 {
        let now = self.now();
        let tries = self.hand.stops.wait.get(key).map_or(0, |x| x.1);
        let pause = RETRY_MS[tries.min(RETRY_MS.len() - 1)];
        self.hand.stops.wait.insert(key.to_string(), (now + pause, tries + 1, why.to_string()));
        pause / 60_000
    }

    /// A stop at the exchange has come to its end; its fills are booked.
    pub(super) fn hand_stop_ended(&mut self, id: &str, f: &InFlight, u: &LiveUpdate) {
        let key = pos_key(&f.book, &f.market_id);
        let asked = f.hand.as_ref().and_then(|h| h.cancel.clone());
        let word = if f.demo { "DEMO" } else { "LIVE" };
        let sold = u.filled_qty;
        if sold <= 0.0 {
            self.orders.retain(|o| o.id != id);
        }
        let (kind, text) = match (&asked, u.status) {
            (_, BrokerOrderStatus::Filled) => {
                self.hand.stops.forget(&key);
                // It has done its work. What rounding left is no reason to
                // sell again.
                if !self.hand.saved.held.iter().any(|t| t.out.as_deref() == Some(id)) {
                    self.hand_clear_stop(&key);
                }
                let px = u.avg_price.unwrap_or(f.arrival);
                let px = f.euro.map_or(px.to_string(), |r| format!("€{:.6}", px / r));
                (JournalKind::Order, format!("the exchange sold {sold} at {px}"))
            }
            (Some(_), _) if sold <= 0.0 => {
                // What follows from here, a new stop included, may go at once.
                self.hand.stops.forget(&key);
                if self.hand.stops.lifted.remove(&key) {
                    let until = self.now() + LIFTED_MS;
                    self.hand.stops.wait_for(&key, until);
                }
                (JournalKind::Order, "it is back from the exchange, nothing was sold".to_string())
            }
            (Some(_), _) => (JournalKind::Risk, format!("it is back from the exchange, {sold} of {} was sold before", f.qty)),
            (None, _) => {
                // A stop that rested for a while was fine; one that ends right
                // away is not worth sending again and again.
                if self.now() - f.submitted_at > RETRY_MS[1] {
                    self.hand.stops.forget(&key);
                }
                let mins = self.hand_stop_wait(&key, &format!("it ended there ({})", u.raw_status));
                (
                    JournalKind::Risk,
                    format!(
                        "it ended at the exchange ({}), {sold} of {} sold. Pythia watches what is left and puts a new one there in {mins} min",
                        u.raw_status, f.qty
                    ),
                )
            }
        };
        self.log(kind, format!("{word} stop of {}: {text}", f.symbol), Some("manual".into()), Some(f.market_id.clone()));
    }

    /// Nobody will ever say what became of this stop. The position keeps no
    /// stop: a sale on a guess could sell the coins twice.
    pub(super) fn hand_stop_lost(&mut self, id: &str) {
        let Some(f) = self.inflight.get(id).filter(|f| is_stop(f)) else { return };
        let (key, symbol, market) = (pos_key(&f.book, &f.market_id), f.symbol.clone(), f.market_id.clone());
        // A waiting stop order is dropped by `hand_follow_stops`.
        if !self.hand.saved.held.iter().any(|t| t.out.as_deref() == Some(id)) {
            self.hand_clear_stop(&key);
        }
        let text = format!("{symbol} has no stop in Pythia any more. Look at your orders at the exchange before you set a new one");
        self.pending_alerts.push(format!("⚠ {text}"));
        self.log(JournalKind::Risk, text, Some("manual".into()), Some(market));
    }

    // ── words for the UI ────────────────────────────────────────────────────

    /// It ends with the trading day: a broken share only takes a day order.
    fn stop_for_the_day(m: &Market, qty: f64) -> bool {
        m.venue == Venue::Alpaca && m.kind != MarketKind::Crypto && !whole_shares(qty)
    }

    /// The venue only takes stops with a limit.
    fn stop_has_limit(&self, m: &Market, demo: bool) -> bool {
        match self.hand_account(m, demo) {
            CostVenue::Coinbase => true,
            CostVenue::Alpaca => m.venue == Venue::Crypto || m.kind == MarketKind::Crypto,
            _ => false,
        }
    }

    pub(super) fn hand_stops(&self) -> Vec<HandStop> {
        let mut out: Vec<HandStop> = self
            .positions
            .iter()
            .filter(|(_, p)| at_a_venue(p))
            .filter_map(|(key, p)| {
                let m = self.markets.iter().find(|m| m.id == p.market)?;
                let order = self.stop_out(key);
                let w = self.stop_wanted(key, p);
                let at = order.and_then(|(_, f)| f.hand.as_ref()).and_then(|h| h.stop);
                let blocked = w.as_ref().and_then(|w| self.stop_blocked(p, m, w));
                let price = match (&w, at) {
                    // The old one stays until a new one can follow.
                    (Some(_), Some(at)) if blocked.is_some() => at,
                    (Some(w), _) => w.price,
                    (None, at) => at?,
                };
                let place = match order {
                    None => StopPlace::Pythia,
                    Some((_, f)) => match f.hand.as_ref() {
                        Some(h) if f.lookup || h.blind_ms > h.seen_ms || self.order_elsewhere(f).is_some() => StopPlace::Unclear,
                        Some(h) if h.cancel.is_none() && h.seen_ms > 0 && at == Some(price) => StopPlace::Exchange,
                        _ => StopPlace::Moving,
                    },
                };
                let qty = order.map(|(_, f)| f.qty - f.booked_qty).or(w.as_ref().map(|w| w.qty)).unwrap_or(p.qty);
                let note = match (order, &w) {
                    (None, _) => blocked.or_else(|| self.hand.stops.wait.get(key).map(|x| x.2.clone())),
                    (Some(_), Some(w)) if w.price != price => blocked.map(|b| format!("the change to {} waits: {b}", w.price)),
                    _ => None,
                };
                Some(HandStop {
                    key: key.clone(),
                    price,
                    qty,
                    place,
                    id: order.map(|(id, _)| id.clone()),
                    held_id: w.and_then(|w| w.held),
                    until_close: Self::stop_for_the_day(m, qty),
                    limit: self.stop_has_limit(m, p.demo).then_some(price * (1.0 - STOP_LIMIT_BAND)),
                    note: note.filter(|n| !n.is_empty()),
                })
            })
            .collect();
        out.sort_by(|a, b| a.key.cmp(&b.key));
        out
    }

    /// What the preview says about a stop on this route.
    pub(super) fn stop_words(&self, m: &Market, r: &TicketRequest) -> String {
        let here = r.route == TicketRoute::Paper || self.hand.saved.stops_here;
        if r.kind == TicketKind::Stop && r.side == Side::Buy {
            return "This stop order waits in Pythia, not at the exchange: it only works while Pythia runs.".into();
        }
        if here {
            return "The stop is watched by Pythia, not by the exchange: it only works while Pythia runs.".into();
        }
        let mut s = String::from("Pythia puts the stop at the exchange, where it also works while Pythia is closed. It sells at the price of that moment, which can be lower than the stop.");
        if self.stop_has_limit(m, r.route == TicketRoute::Demo) {
            s.push_str(&format!(
                " Here it sells down to {:.0}% below the stop; if the price falls faster, it waits and Pythia has to sell.",
                STOP_LIMIT_BAND * 100.0
            ));
        } else if m.venue == Venue::Alpaca {
            s.push_str(" It works in regular trading hours only. For a part of a share it ends with the trading day, and Pythia has to run to renew it.");
        }
        s
    }

    /// The same for the stop-loss and target of a buy.
    pub(super) fn level_words(&self, m: &Market, r: &TicketRequest) -> Vec<String> {
        let here = r.route == TicketRoute::Paper || self.hand.saved.stops_here;
        match (positive(r.stop_loss), positive(r.take_profit)) {
            (Some(_), t) if !here => {
                let mut v = vec![format!("{} It goes there once this buy has filled, so keep Pythia running until then.", self.stop_words(m, r))];
                if t.is_some() {
                    v.push("The target is watched by Pythia: it only works while Pythia runs.".into());
                }
                v
            }
            (Some(_), Some(_)) => vec!["Stop-loss and target are watched by Pythia, not by the exchange: they only work while Pythia runs.".into()],
            (Some(_), None) => vec![self.stop_words(m, r)],
            _ => vec!["The target is watched by Pythia: it only works while Pythia runs.".into()],
        }
    }
}

impl StopState {
    /// Not before `until`, without counting it as a failed try.
    fn wait_for(&mut self, key: &str, until: i64) {
        self.wait.entry(key.to_string()).or_insert((0, 0, String::new())).0 = until;
    }
}
