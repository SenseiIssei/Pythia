//! "Stop for today": limits a person sets for their own trading by hand.
//!
//! Two of them, both optional: the most to lose in a day and the most buys in
//! a day. They hold here and not only on a page, so an order that waited, a
//! second window and the desktop app all meet them. They only ever refuse a
//! buy. Selling, a stop and a target always go through, and autopilots have
//! limits of their own.
//!
//! Practice money, demo money and real money are counted each for itself. A
//! day runs from 00:00 to 00:00 UTC, like the limit per day.
//!
//! A limit that can be lifted in the moment it hurts is none. So a stricter
//! one holds at once and a looser one from the next day on, unless nothing
//! was traded by hand yet today.

use super::ticket::{book_route, is_hand_book, TicketRoute};
use super::*;

const DAY_MS: i64 = 86_400_000;
const MOST_BUYS: u32 = 500;
const ROUTES: [TicketRoute; 3] = [TicketRoute::Paper, TicketRoute::Demo, TicketRoute::Live];

#[derive(Debug, Clone, Copy, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct DayRules {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub max_loss_usd: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub max_buys: Option<u32>,
}

impl DayRules {
    /// The stricter of two, each limit for itself.
    fn strictest(self, o: DayRules) -> DayRules {
        fn low<T: PartialOrd>(a: Option<T>, b: Option<T>) -> Option<T> {
            match (a, b) {
                (Some(a), Some(b)) => Some(if b < a { b } else { a }),
                (a, b) => a.or(b),
            }
        }
        DayRules { max_loss_usd: low(self.max_loss_usd, o.max_loss_usd), max_buys: low(self.max_buys, o.max_buys) }
    }
}

/// Where one position stands today. Each has its own, so a share without a
/// price at night does not hide what a coin does.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
struct Mark {
    /// What a piece of it counts from today: its price when the day began,
    /// mixed with what was paid for pieces bought today.
    from: f64,
    /// The last fresh price. It stands in while there is none.
    last: f64,
    /// From a real feed. The price Chartaurus starts with never replaces it.
    real: bool,
}

/// What happened in one account today.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
struct Tally {
    /// Buys sent, by order id.
    buys: Vec<String>,
    /// What sales made today against [`Mark::from`], less every fee paid today.
    closed: f64,
    /// The loss limit was reached. That stays, even if prices come back.
    stopped: bool,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub(super) struct DaySaved {
    rules: DayRules,
    /// Looser rules that begin with the next day.
    next: Option<DayRules>,
    day: i64,
    paper: Tally,
    demo: Tally,
    live: Tally,
    /// Everything held that was bought by hand, by position.
    marks: HashMap<String, Mark>,
}

impl DaySaved {
    fn of(&self, r: TicketRoute) -> &Tally {
        match r {
            TicketRoute::Paper => &self.paper,
            TicketRoute::Demo => &self.demo,
            TicketRoute::Live => &self.live,
        }
    }

    fn of_mut(&mut self, r: TicketRoute) -> &mut Tally {
        match r {
            TicketRoute::Paper => &mut self.paper,
            TicketRoute::Demo => &mut self.demo,
            TicketRoute::Live => &mut self.live,
        }
    }

    /// A new day: everything counts from nothing, what is held from its last
    /// price, and looser rules begin.
    fn roll(&mut self, day: i64) {
        if self.day != day {
            let rules = self.next.unwrap_or(self.rules);
            let mut marks = std::mem::take(&mut self.marks);
            marks.values_mut().for_each(|m| m.from = m.last);
            *self = DaySaved { rules, day, marks, ..DaySaved::default() };
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct DayAccount {
    pub route: TicketRoute,
    /// Today's result in dollars: closed after fees, and what open positions
    /// moved since the day began.
    pub result_usd: f64,
    pub buys: u32,
    /// Why no buy goes out any more today.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub blocked: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct DayStatus {
    pub rules: DayRules,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub next: Option<DayRules>,
    pub accounts: Vec<DayAccount>,
    pub ends_ms: i64,
}

impl Engine {
    /// Set the limits. True when all of it holds at once; otherwise what is
    /// looser begins at 00:00 UTC.
    pub fn hand_set_day_rules(&mut self, r: DayRules) -> Result<bool, String> {
        if r.max_loss_usd.is_some_and(|v| !v.is_finite() || !(1.0..=1_000_000.0).contains(&v)) {
            return Err("the loss limit must be between 1 and 1,000,000 USD".into());
        }
        if r.max_buys.is_some_and(|n| n == 0 || n > MOST_BUYS) {
            return Err(format!("the number of buys must be between 1 and {MOST_BUYS}"));
        }
        self.day_roll();
        let d = &mut self.hand.saved.day;
        let quiet = ROUTES.iter().all(|&x| {
            let t = d.of(x);
            t.buys.is_empty() && t.closed == 0.0 && !t.stopped
        });
        d.rules = if quiet { r } else { d.rules.strictest(r) };
        d.next = (d.rules != r).then_some(r);
        let at_once = d.next.is_none();
        self.hand.save_due = true;
        let loss = r.max_loss_usd.map_or("no loss limit".into(), |v| format!("stop after a loss of ${v}"));
        let buys = r.max_buys.map_or("any number of buys".into(), |n| format!("{n} buys"));
        self.log(
            JournalKind::Risk,
            format!("Your limits for a day of trading by hand: {loss}, {buys}{}", if at_once { "" } else { ". What is looser than before begins at 00:00 UTC" }),
            Some("manual".into()),
            None,
        );
        Ok(at_once)
    }

    /// A price that may count against somebody's day: not an old one, and
    /// after a real one no longer the one Chartaurus starts with.
    fn day_price(&self, market: &str, seen_real: bool) -> Option<f64> {
        let p = self.price_of(market);
        let good = p > 0.0 && p.is_finite() && (!seen_real || self.real_ids.contains(market));
        (good && self.exit_price_stale(market, self.now()).is_none()).then_some(p)
    }

    /// The new day, if one began: what is held counts from its price now, or
    /// from the last one known.
    fn day_roll(&mut self) {
        let day = self.now() / DAY_MS;
        if self.hand.saved.day.day != day {
            self.day_look();
            self.hand.saved.day.roll(day);
        }
    }

    /// Take down the newest price of everything held. A position without a
    /// price says nothing until its first one.
    fn day_look(&mut self) {
        let mut marks = std::mem::take(&mut self.hand.saved.day.marks);
        for (key, p) in self.positions.iter().filter(|(_, p)| is_hand_book(&p.book)) {
            let old = marks.get(key).copied();
            let Some(price) = self.day_price(&p.market, old.is_some_and(|m| m.real)) else { continue };
            let real = self.real_ids.contains(&p.market);
            // The first price at all, or the first real one, is a beginning.
            let from = old.filter(|m| m.real == real).map_or(price, |m| m.from);
            let new = Mark { from, last: price, real };
            match marks.get_mut(key) {
                Some(m) => *m = new,
                None => {
                    marks.insert(key.clone(), new);
                }
            }
        }
        self.hand.saved.day.marks = marks;
    }

    /// Closed today, and what is held against where it stood when the day
    /// began. Without a fresh price a position keeps the result it had.
    fn day_result(&self, route: TicketRoute) -> f64 {
        let d = &self.hand.saved.day;
        let open = |(key, p): (&String, &PositionInternal)| {
            let m = d.marks.get(key)?;
            Some((self.day_price(&p.market, m.real).unwrap_or(m.last) - m.from) * p.qty)
        };
        d.of(route).closed + self.positions.iter().filter(|(_, p)| book_route(&p.book) == Some(route)).filter_map(open).sum::<f64>()
    }

    /// Buys sent today. One the venue refused or gave back empty is none.
    fn day_buys(&self, route: TicketRoute) -> u32 {
        let sent = &self.hand.saved.day.of(route).buys;
        let empty = |id: &String| {
            self.orders.iter().any(|o| {
                &o.id == id && o.filled_qty <= 0.0 && matches!(o.status, OrderStatus::Rejected | OrderStatus::Cancelled)
            })
        };
        sent.iter().filter(|id| !empty(id)).count() as u32
    }

    /// Why this account buys nothing more today.
    pub(super) fn day_block(&self, route: TicketRoute) -> Option<String> {
        let d = &self.hand.saved.day;
        // The first look of a new day may come before its first tick.
        if d.day != self.now() / DAY_MS {
            return None;
        }
        const AGAIN: &str = "Buys open again at 00:00 UTC. Selling always works";
        let max = d.rules.max_loss_usd;
        if d.of(route).stopped || max.is_some_and(|v| self.day_result(route) <= -v) {
            return Some(format!("your own loss limit of ${} for today is reached. {AGAIN}", max.unwrap_or(0.0)));
        }
        let most = d.rules.max_buys?;
        (self.day_buys(route) >= most).then(|| format!("you allow yourself {most} {} a day, and today had that many. {AGAIN}", if most == 1 { "buy" } else { "buys" }))
    }

    /// What the preview says when all is well. Nothing without a limit.
    pub(super) fn day_left(&self, route: TicketRoute) -> Option<String> {
        let d = &self.hand.saved.day;
        let same = d.day == self.now() / DAY_MS;
        let rules = if same { d.rules } else { d.next.unwrap_or(d.rules) };
        let mut said = Vec::new();
        if let Some(n) = rules.max_buys {
            said.push(format!("buy {} of {n}", if same { self.day_buys(route) } else { 0 } + 1));
        }
        if let Some(v) = rules.max_loss_usd {
            let r = if same { self.day_result(route) } else { 0.0 };
            said.push(format!("{}${:.2} today, your limit is \u{2212}${v}", if r < 0.0 { "\u{2212}" } else { "+" }, r.abs()));
        }
        (!said.is_empty()).then(|| said.join(", "))
    }

    /// A buy by hand went out.
    pub(super) fn day_note_buy(&mut self, route: TicketRoute, id: &str) {
        self.day_roll();
        let buys = &mut self.hand.saved.day.of_mut(route).buys;
        if buys.len() < MOST_BUYS as usize * 2 {
            buys.push(id.to_string());
        }
    }

    /// An order by hand filled; the position has changed already. A sale
    /// counts against where its position stood when the day began, a buy from
    /// its own price.
    pub(super) fn day_note_fill(&mut self, book: &str, market: &str, was_qty: f64, signed: f64, price: f64, fee: f64) {
        let Some(route) = book_route(book) else { return };
        let key = pos_key(book, market);
        let real = self.real_ids.contains(market);
        self.day_roll();
        let d = &mut self.hand.saved.day;
        let old = d.marks.get(&key).copied();
        let from = old.filter(|m| was_qty != 0.0 && (m.real || !real)).map_or(price, |m| m.from);
        let (_, from, made) = apply_fill(was_qty, from, signed, price);
        d.of_mut(route).closed += made - fee;
        if self.positions.contains_key(&key) {
            let last = old.filter(|_| was_qty != 0.0).map_or(price, |m| m.last);
            d.marks.insert(key, Mark { from, last, real: real || old.is_some_and(|m| m.real) });
        } else {
            d.marks.remove(&key);
        }
    }

    /// Once per tick: a new day begins, and a loss limit that is reached
    /// takes back the buys that still wait.
    pub(super) fn day_tick(&mut self) {
        self.day_roll();
        self.day_look();
        self.hand.saved.day.marks.retain(|k, _| self.positions.contains_key(k));
        for route in ROUTES {
            let Some(max) = self.hand.saved.day.rules.max_loss_usd else { continue };
            if !self.hand.saved.day.of(route).stopped {
                let r = self.day_result(route);
                if r > -max {
                    continue;
                }
                self.hand.saved.day.of_mut(route).stopped = true;
                self.hand.save_due = true;
                self.log(
                    JournalKind::Risk,
                    format!(
                        "Your own loss limit of ${max} is reached in {}: \u{2212}${:.2} today. No more buys by hand there until 00:00 UTC. \
                         Your holdings, their stops and selling stay as they are",
                        match route {
                            TicketRoute::Paper => "practice",
                            TicketRoute::Demo => "the demo account",
                            TicketRoute::Live => "your real account",
                        },
                        r.abs()
                    ),
                    Some("manual".into()),
                    None,
                );
            }
            self.hand_take_back_buys(route, "your own loss limit for today is reached");
        }
    }

    pub(super) fn day_status(&self) -> DayStatus {
        let d = &self.hand.saved.day;
        let today = self.now() / DAY_MS;
        let same = d.day == today;
        DayStatus {
            rules: if same { d.rules } else { d.next.unwrap_or(d.rules) },
            next: d.next.filter(|_| same),
            accounts: ROUTES
                .into_iter()
                .map(|route| DayAccount {
                    route,
                    result_usd: if same { self.day_result(route) } else { 0.0 },
                    buys: if same { self.day_buys(route) } else { 0 },
                    blocked: self.day_block(route),
                })
                .collect(),
            ends_ms: (today + 1) * DAY_MS,
        }
    }
}
