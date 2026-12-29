//! Selling a position opened by hand in parts: up to three targets, each with
//! its own price and share.
//!
//! No exchange here has a stop that several targets share, and none documents
//! for spot that several stop and target pairs may rest side by side for one
//! holding. Binance takes five triggers per pair, three pairs would need six.
//! So the stop rests at the exchange for everything still held
//! ([`super::stops`]), and Chartaurus watches the targets. When one is
//! reached, the stop is taken back, the part is sold, and a new stop goes out
//! for the rest. Once a single target is left that sells all of it, it is an
//! ordinary target again and goes to the exchange with the stop, where the
//! exchange takes both.
//!
//! That keeps every rule against selling twice as it is: one order per market
//! and book, and nothing is sold before the exchange said that the stop is
//! gone and what it sold is booked.
//!
//! A share is one of what is held now. Whatever else happens to the position
//! (a buy, a sale by the user, a stop that sold a part) leaves the shares as
//! they are, so the parts together are never more than what is there.

use super::euro::Currency;
use super::ticket::{HandOrder, TicketRequest, TicketRoute};
use super::*;
use crate::connectors::sign::trim_decimals;
use crate::connectors::SizeRules;

pub const MAX_TARGETS: usize = 3;
/// Shares that miss 100 by less than this are all of it.
const ALL: f64 = 100.0 - 0.01;
/// Pauses after a part that was not sold.
const RETRY_MS: [i64; 4] = [60_000, 5 * 60_000, 15 * 60_000, 60 * 60_000];

/// Sell this share of the position at this price.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TargetPart {
    /// In the money of the order.
    pub price: f64,
    /// Percent of what is held.
    pub pct: f64,
}

/// The open targets of one position, the nearest first.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub(super) struct Parts {
    pub(super) list: Vec<TargetPart>,
    /// Together they sell everything, so the last one takes what is left.
    pub(super) all: bool,
}

/// One target in the preview.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AtTarget {
    pub price: f64,
    pub pct: f64,
    pub qty: f64,
    /// The fee of this sale.
    pub fee: f64,
    /// What this part brings, fees of both ways included.
    pub result: f64,
}

fn coins(x: f64) -> String {
    trim_decimals(x, 8)
}

fn down(x: f64, step: f64) -> f64 {
    if step > 0.0 {
        ((x / step) * (1.0 + 1e-12) + 1e-9).floor() * step
    } else {
        x
    }
}

impl Parts {
    pub(super) fn of(targets: &[TargetPart]) -> Parts {
        let mut list = targets.to_vec();
        list.sort_by(|a, b| a.price.total_cmp(&b.price));
        let all = list.iter().map(|t| t.pct).sum::<f64>() >= ALL;
        Parts { list, all }
    }

    /// What each target sells of `held`, on the exchange's steps. The last one
    /// of a full split takes what the steps left of the others.
    pub(super) fn split(&self, held: f64, step: f64) -> Vec<f64> {
        let mut left = held;
        let last = self.list.len().saturating_sub(1);
        self.list
            .iter()
            .enumerate()
            .map(|(i, t)| {
                let q = if self.all && i == last { left } else { down(held * t.pct / 100.0, step).min(left) };
                left -= q;
                down(q, step)
            })
            .collect()
    }

    /// `sold` of `held` went at the targets up to `to`. The others keep their
    /// amount, which is a bigger share of what is left.
    fn sold(&mut self, held: f64, sold: f64, to: f64) {
        let after = held - sold;
        if after <= held * 1e-9 {
            return;
        }
        let mut left = sold;
        for t in &mut self.list {
            let mut q = held * t.pct / 100.0;
            if t.price <= to {
                let take = q.min(left);
                q -= take;
                left -= take;
            }
            t.pct = (q / after * 100.0).min(100.0);
        }
    }
}

/// What is wrong with the targets as typed, whatever the market says.
pub(super) fn typed_error(entry: f64, targets: &[TargetPart], c: Currency) -> Option<String> {
    if targets.len() > MAX_TARGETS {
        return Some(format!("{MAX_TARGETS} targets at most"));
    }
    for (i, t) in targets.iter().enumerate() {
        let n = i + 1;
        if !(t.price.is_finite() && t.price > 0.0) {
            return Some(format!("enter a price for target {n}"));
        }
        if !(t.pct.is_finite() && t.pct > 0.0 && t.pct <= 100.0) {
            return Some(format!("target {n} needs a share between 0 and 100%"));
        }
        if t.price <= entry {
            return Some(format!("target {n} must be above {}", c.price(entry)));
        }
        if targets[..i].iter().any(|x| x.price == t.price) {
            return Some(format!("two targets are at {}. Make one of them", c.price(t.price)));
        }
    }
    let sum: f64 = targets.iter().map(|t| t.pct).sum();
    (sum > 100.0 + 0.01).then(|| format!("the targets add up to {}%, more than you hold", trim_decimals(sum, 2)))
}

impl TicketRequest {
    /// One target for everything is the ordinary target, however it was typed.
    pub(super) fn one_target(mut self) -> TicketRequest {
        if let ([t], None) = (&self.targets[..], self.take_profit) {
            if t.pct >= ALL && t.pct <= 100.0 {
                self.take_profit = Some(t.price);
                self.targets.clear();
            }
        }
        self
    }
}

impl Engine {
    /// What an order of this size is held against there. `None`: not read yet.
    pub(super) fn size_rules(&self, m: &Market, route: TicketRoute, c: Currency) -> Option<SizeRules> {
        if route == TicketRoute::Paper {
            return Some(SizeRules { min_value: 0.01, ..SizeRules::default() });
        }
        let demo = route == TicketRoute::Demo;
        let mut s = self.hand.sizes.get(&(m.id.clone(), demo, c)).and_then(|x| x.0)?;
        // Kraken's own number is an amount; everywhere else Chartaurus never
        // sends less than its cost model says.
        if self.hand_account(m, demo) != CostVenue::Kraken {
            s.min_value = s.min_value.max(self.venue_min_order(&self.market_in(m, c), route.intent(Side::Sell)));
        }
        Some(s)
    }

    /// A part, or what is left after one, that the exchange would not take.
    pub(super) fn parts_error(&self, m: &Market, route: TicketRoute, c: Currency, held: f64, stop: f64, parts: &Parts) -> Option<String> {
        let Some(s) = self.size_rules(m, route, c) else {
            return Some("the smallest order at the exchange could not be read just now, so the parts cannot be checked. Try again in a moment".into());
        };
        let coin = if m.kind == MarketKind::Crypto { m.symbol.split('/').next().unwrap_or("coins") } else { "shares" };
        let small = |q: f64, at: f64| {
            if q <= 0.0 || q < s.min_qty * (1.0 - 1e-9) {
                Some(format!("the smallest order there is {} {coin}", coins(s.min_qty.max(s.step))))
            } else {
                (q * at < s.min_value * (1.0 - 1e-9)).then(|| format!("the smallest order there is worth {}{:.2}", c.sign(), s.min_value))
            }
        };
        let qty = parts.split(held, s.step);
        for (i, (t, q)) in parts.list.iter().zip(&qty).enumerate() {
            if let Some(why) = small(*q, t.price) {
                let whole = held * t.pct / 100.0;
                return Some(format!(
                    "target {} would sell {} {coin} ({}{:.2}), and {why}. Give it a bigger share or use fewer targets",
                    i + 1,
                    coins(whole),
                    c.sign(),
                    whole * t.price
                ));
            }
        }
        // The stop has to be able to sell what the targets leave.
        let mut left = held;
        for (i, q) in qty.iter().enumerate() {
            left -= q;
            let at = if stop > 0.0 { stop } else { parts.list[i].price };
            if parts.all && i + 1 == qty.len() || left <= held * 1e-9 {
                break;
            }
            if let Some(why) = small(down(left, s.step), at) {
                return Some(format!(
                    "after target {} you would still hold {} {coin} ({}{:.2}{}), and {why}. Nothing could sell that. Let the targets add up to 100% or use fewer",
                    i + 1,
                    coins(left),
                    c.sign(),
                    left * at,
                    if stop > 0.0 { " at the stop" } else { "" }
                ));
            }
        }
        None
    }

    /// The targets typed with a buy take the place of what the position had.
    pub(super) fn hand_put_parts(&mut self, key: &str, targets: &[TargetPart]) {
        self.hand.stops.parts.remove(key);
        if targets.is_empty() {
            self.hand.saved.parts.remove(key);
        } else {
            self.hand.saved.parts.insert(key.to_string(), Parts::of(targets));
        }
    }

    /// A part of this position is on its way to be sold.
    pub(super) fn part_out(&self, key: &str) -> bool {
        self.inflight.values().any(|f| f.hand.as_ref().is_some_and(|h| h.sells_to.is_some()) && pos_key(&f.book, &f.market_id) == key)
    }

    /// The last sale of a part did not work, and the next try is not due yet.
    pub(super) fn part_waits(&self, key: &str) -> bool {
        self.hand.stops.parts.get(key).is_some_and(|w| self.now() < w.0)
    }

    /// The price is at a target. Sell the parts that are due and say true; or
    /// say false when the whole position goes, and the caller closes it.
    pub(super) fn hand_sell_part(&mut self, key: &str) -> bool {
        let Some(parts) = self.hand.saved.parts.get(key) else { return false };
        let Some(p) = self.positions.get(key).filter(|p| p.qty > 0.0) else { return true };
        // The same number the caller compared.
        let rate = self.book_rate(&p.book);
        let price = self.hand_price(&p.book, &p.market) * rate;
        let due = parts.list.iter().take_while(|t| price >= t.price * rate).count();
        if due == 0 || self.part_waits(key) {
            return true;
        }
        if parts.all && due == parts.list.len() {
            return false;
        }
        let to = parts.list[due - 1].price;
        let qty = p.qty * parts.list[..due].iter().map(|t| t.pct).sum::<f64>().min(100.0) / 100.0;
        let (book, market, paper, c) = (p.book.clone(), p.market.clone(), !(p.live || p.demo), Self::book_currency(&p.book));
        let intent = Self::exit_intent(p);
        let Some(m) = self.markets.iter().find(|m| m.id == market).cloned() else { return true };
        // The user may have sold some meanwhile. A part nobody would take goes
        // with the rest instead of taking the stop back for nothing.
        let route = super::ticket::book_route(&book).unwrap_or(TicketRoute::Paper);
        let own = self.hand_price(&book, &market);
        let small = match self.size_rules(&m, route, c) {
            Some(s) => down(qty, s.step) <= 0.0 || down(qty, s.step) < s.min_qty * (1.0 - 1e-9) || qty * own < s.min_value,
            None => qty * own < self.venue_min_order(&self.market_in(&m, c), intent),
        };
        if small {
            self.log(
                JournalKind::Risk,
                format!("{}: {} is too small to be sold on its own at the target {}. It stays with the rest", m.symbol, coins(qty), c.price(to)),
                Some("manual".into()),
                Some(market),
            );
            self.hand_part_done(key, to);
            return true;
        }
        let (was, before) = (self.in_flight_markets.contains(key), p_qty(self, key));
        let idx = self.ensure_manual_strategy();
        self.hand.next = (!paper).then(|| HandOrder { sells_to: Some(to), ..HandOrder::default() });
        self.urgent_exit = true;
        self.route_fill_in(&book, idx, &m, Side::Sell, qty, m.price, intent);
        self.urgent_exit = false;
        self.hand.next = None;
        let sold = before - p_qty(self, key);
        if !was && self.in_flight_markets.contains(key) || sold > 0.0 {
            self.log(
                JournalKind::Order,
                format!("Target {} of {} reached: {} is sold, the rest is kept", c.price(to), m.symbol, coins(qty)),
                Some("manual".into()),
                Some(market),
            );
        }
        if sold > 0.0 {
            self.hand_part_sold(key, before, sold, to);
            self.hand_part_done(key, to);
        }
        true
    }

    /// A fill of a part is booked.
    pub(super) fn hand_part_sold(&mut self, key: &str, before: f64, sold: f64, to: f64) {
        if let Some(parts) = self.hand.saved.parts.get_mut(key) {
            parts.sold(before, sold, to);
        }
    }

    /// The targets up to `to` have done their work.
    pub(super) fn hand_part_done(&mut self, key: &str, to: f64) {
        self.hand.stops.parts.remove(key);
        self.hand.save_due = true;
        let Some(parts) = self.hand.saved.parts.get_mut(key) else { return };
        parts.list.retain(|t| t.price > to);
        let last = match parts.list[..] {
            [] => Some(0.0),
            [t] if parts.all => Some(t.price),
            _ => None,
        };
        if let Some(price) = last {
            self.hand.saved.parts.remove(key);
            self.hand.saved.levels.entry(key.to_string()).or_default().1 = price;
        }
        self.hand_apply_levels(key);
    }

    /// The order of a part has come to its end.
    pub(super) fn hand_part_ended(&mut self, key: &str, to: f64, filled: bool, why: &str) {
        if filled {
            self.hand_part_done(key, to);
        } else {
            self.hand_part_wait(key, why);
        }
        self.hand_part_next(key);
        let now = self.now();
        self.hand_keep_stop(key, now);
        self.wake_host();
    }

    /// Not sold. The stop goes back first; only after a pause it is taken
    /// back again for another try.
    fn hand_part_wait(&mut self, key: &str, why: &str) {
        let now = self.now();
        let tries = self.hand.stops.parts.get(key).map_or(0, |w| w.1);
        let pause = RETRY_MS[tries.min(RETRY_MS.len() - 1)];
        self.hand.stops.parts.insert(key.to_string(), (now + pause, tries + 1));
        let market = split_key(key).1.to_string();
        self.log(
            JournalKind::Risk,
            format!(
                "The part of {} due at its target was not sold: {why}. The stop goes back for all that is held, and Chartaurus tries again in {} min if the price is still there",
                self.symbol_of(&market),
                pause / 60_000
            ),
            Some("manual".into()),
            Some(market),
        );
    }

    /// The exchange turned the sale of a part away. True when this was one.
    /// The market gets no pause: it would keep the stop from going back.
    pub(super) fn hand_part_refused(&mut self, id: &str, reason: &str) -> bool {
        let Some((f, to)) = self.inflight.get(id).filter(|f| f.broker_id.is_none()).and_then(|f| Some((f, f.hand.as_ref()?.sells_to?))) else {
            return false;
        };
        let key = pos_key(&f.book, &f.market_id);
        self.inflight.remove(id);
        self.in_flight_markets.remove(&key);
        if let Some(o) = self.orders.iter_mut().find(|o| o.id == id) {
            o.status = OrderStatus::Rejected;
            o.reject_reason = Some(reason.to_string());
        }
        self.hand_part_ended(&key, to, false, reason);
        true
    }

    /// The stop of a position with targets is back from the exchange: the part
    /// it made way for goes out at once, if the price is still there.
    pub(super) fn hand_part_next(&mut self, key: &str) {
        let own = |t: &super::ticket::HeldTicket| t.after_stop.is_some() && t.request.key() == key;
        if !self.hand.saved.parts.contains_key(key)
            || self.in_flight_markets.contains(key)
            || self.hand.saved.held.iter().any(own)
            || self.exit_price_stale(split_key(key).1, self.now()).is_some()
        {
            return;
        }
        self.hand_sell_part(key);
    }

    /// What the preview says about where several targets work.
    pub(super) fn parts_words(&self, m: &Market, r: &TicketRequest) -> String {
        let demo = r.route == TicketRoute::Demo;
        let stop = r.stop_loss.is_some_and(|s| s > 0.0);
        let here = r.route == TicketRoute::Paper || self.hand.saved.stops_here;
        if here {
            return "Chartaurus watches the targets and sells each part itself: they only work while Chartaurus runs.".into();
        }
        if !stop {
            return "This exchange does not keep several targets for one holding. Chartaurus sells each part itself, and only while it runs.".into();
        }
        let mut s = String::from(
            "This exchange does not keep several targets for one holding: the stop rests there for all you still hold, and Chartaurus sells each part itself, only while it runs. For each part the stop is taken back for a few seconds, then it goes back for the rest.",
        );
        if self.takes_both(m, demo, r.qty.unwrap_or(0.0)) && Parts::of(&r.targets).all {
            s.push_str(" The last target goes to the exchange together with the stop.");
        }
        s
    }
}

fn p_qty(e: &Engine, key: &str) -> f64 {
    e.positions.get(key).map_or(0.0, |p| p.qty)
}
