//! Auto plans: rules the user sets that predict nothing. Buy a fixed amount
//! on a schedule, keep a target mix of coins, or trail a stop under a coin
//! already held.
//!
//! A plan never has a way of its own to a venue. Each buy or sell it makes
//! is one hand order: [`Engine::ticket_preview`] checks it like any other
//! (risk limits, the account, the kill switch, the user's limits for real
//! orders by hand), and [`Engine::ticket_confirm`] sends exactly that, saved
//! before it goes out. A trailing stop only moves the stop of a hand position
//! through [`Engine::hand_set_levels`]; the stop itself works as before.
//!
//! On top of the ticket a plan has caps of its own per order, day and month.
//! They count what is bought at the current price, before fees and spread,
//! so a $50 buy fits a $50 cap. The hand limits stay as strict as they are
//! and count the fee too: a plan with real money whose amount and fee do not
//! fit them is refused at its start.
//!
//! A mix trades in two steps: first it sells, and only once the sales are
//! done it buys back, for at most what they brought after fees. An open
//! second step is saved; after a pause, a restart or the kill switch it is
//! not made up but named in the plan's history.
//! A plan with real money needs real orders by hand switched on for its
//! exchange, its caps inside the hand limits and a typed phrase, at its start
//! and at every resume. A restart pauses every plan: what fell due while
//! Chartaurus was closed is not made up. The kill switch holds every plan at once.
//!
//! Strategies that predict stay behind the Strategy Passport (autopilot.rs);
//! nothing here touches them.

use super::euro::Currency;
use super::ticket::{TicketKind, TicketPreview, TicketRequest, TicketRoute};
use super::*;
use chrono::{Datelike, Months, TimeZone};

/// Typed by the user to run one plan with real money, at its start and at
/// every resume.
pub const PLAN_PHRASE: &str = "RUN THIS PLAN WITH REAL MONEY";

const MAX_PLANS: usize = 20;
const MAX_MARKETS: usize = 8;
const MAX_RUNS: usize = 30;
/// Runs per plan in the state sent to the page on every tick; all are saved.
const SHOWN_RUNS: usize = 5;
const DAY: i64 = 86_400_000;
/// A step whose orders were not all answered in this time is given up.
const STEP_MS: i64 = 120_000;
/// How often a trailing stop looks at the price.
const TRAIL_MS: i64 = 60_000;
/// A trailing stop moves only by more than this, so an exchange stop is not
/// replaced on every tick.
const TRAIL_MIN_MOVE: f64 = 0.002;
/// Orders under this are left out of a rebalance.
const MIN_TRADE_USD: f64 = 1.0;
/// Rounding room when an amount is held against a cap.
const CENT: f64 = 0.005;
/// A mix waits this long for its sales before it gives up buying back.
const REBUY_MS: i64 = 10 * 60_000;
/// Kept back when buying back, in bps: the exchange's own fee can be above
/// the cost model's, and the price moves between preview and fill.
const REBUY_ROOM_BPS: f64 = 50.0;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Every {
    Day,
    Week,
    Month,
}

impl Every {
    pub fn per_year(self) -> f64 {
        match self {
            Every::Day => 365.0,
            Every::Week => 52.0,
            Every::Month => 12.0,
        }
    }

    /// One period after `ms`; a month is a calendar month.
    pub fn after(self, ms: i64) -> i64 {
        match self {
            Every::Day => ms + DAY,
            Every::Week => ms + 7 * DAY,
            Every::Month => chrono::Utc
                .timestamp_millis_opt(ms)
                .single()
                .and_then(|d| d.checked_add_months(Months::new(1)))
                .map_or(ms + 30 * DAY, |d| d.timestamp_millis()),
        }
    }

    fn word(self) -> &'static str {
        match self {
            Every::Day => "day",
            Every::Week => "week",
            Every::Month => "month",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Target {
    pub market_id: String,
    /// Share of the mix in percent.
    pub pct: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "camelCase")]
pub enum PlanKind {
    /// Buy `usd` of one market every period.
    #[serde(rename_all = "camelCase")]
    Buy { market_id: String, usd: f64, every: Every },
    /// Keep what is held of these markets in these shares. Checked every
    /// period, traded back when a share is more than `band_pct` points off.
    #[serde(rename_all = "camelCase")]
    Mix { targets: Vec<Target>, band_pct: f64, every: Every },
    /// Keep the stop of a holding `pct` percent below the highest price
    /// since the start.
    #[serde(rename_all = "camelCase")]
    Trail { market_id: String, pct: f64 },
}

impl PlanKind {
    pub(super) fn markets(&self) -> Vec<&str> {
        match self {
            PlanKind::Buy { market_id, .. } | PlanKind::Trail { market_id, .. } => vec![market_id.as_str()],
            PlanKind::Mix { targets, .. } => targets.iter().map(|t| t.market_id.as_str()).collect(),
        }
    }

    fn every(&self) -> Option<Every> {
        match self {
            PlanKind::Buy { every, .. } | PlanKind::Mix { every, .. } => Some(*every),
            PlanKind::Trail { .. } => None,
        }
    }

    fn buys(&self) -> bool {
        !matches!(self, PlanKind::Trail { .. })
    }
}

/// The plan's own caps on what it buys. They only add to every other limit.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PlanCaps {
    pub per_order_usd: f64,
    pub per_day_usd: f64,
    pub per_month_usd: f64,
}

/// What the user asks for.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PlanSpec {
    pub name: String,
    pub kind: PlanKind,
    pub route: TicketRoute,
    pub caps: PlanCaps,
    /// [`PLAN_PHRASE`] for real money; ignored otherwise.
    #[serde(default)]
    pub phrase: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum PlanState {
    Running,
    Paused,
    Ended,
}

/// One thing a plan did or could not do.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PlanRun {
    pub at_ms: i64,
    pub ok: bool,
    pub text: String,
    /// What a buy cost, 0 for anything else.
    #[serde(default)]
    pub usd: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Pending {
    step: u64,
    left: usize,
    since: i64,
    /// Orders of this step that went out.
    sent: usize,
    /// The buys of a mix after its sales.
    back: bool,
}

/// The second step of a mix: what was sold, and what is to be bought back
/// once the sales are done.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Rebuy {
    pub since_ms: i64,
    /// Markets sold.
    pub sold: Vec<String>,
    /// What to buy back: market and dollars wanted.
    pub buys: Vec<(String, f64)>,
    /// What the sales brought after fees, once they are done.
    #[serde(default)]
    pub proceeds: f64,
    /// Of that, what is not spent yet on buying back.
    #[serde(default)]
    pub left: f64,
    #[serde(default)]
    pub buying: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AutoPlan {
    pub id: String,
    pub name: String,
    pub kind: PlanKind,
    pub route: TicketRoute,
    pub caps: PlanCaps,
    pub state: PlanState,
    pub created_ms: i64,
    /// When it runs next, while running.
    pub next_ms: i64,
    /// Why it is paused or ended.
    #[serde(default)]
    pub note: String,
    /// The highest price a trailing stop has seen.
    #[serde(default)]
    pub peak: f64,
    #[serde(default)]
    pub runs: Vec<PlanRun>,
    /// Buys sent: (time, USD), the last 32 days.
    #[serde(default)]
    pub spent: Vec<(i64, f64)>,
    /// A mix's buys after its sales, saved while open.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub rebuy: Option<Rebuy>,
    #[serde(skip)]
    pending: Option<Pending>,
}

/// One order a plan wants sent: preview it like a hand order and hand the
/// preview to [`Engine::auto_send`].
#[derive(Debug, Clone)]
pub struct AutoStep {
    pub plan_id: String,
    pub step: u64,
    pub request: TicketRequest,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct AutoSaved {
    pub plans: Vec<AutoPlan>,
}

#[derive(Debug, Default)]
pub(super) struct AutoState {
    pub(super) plans: Vec<AutoPlan>,
    step: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PlanView {
    #[serde(flatten)]
    pub plan: AutoPlan,
    pub spent_today_usd: f64,
    pub spent_month_usd: f64,
}

/// The plans as the UI sees them.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct AutoStatus {
    pub plans: Vec<PlanView>,
    /// The kill switch holds every plan.
    pub held: bool,
    pub phrase: String,
}

fn day_of(ms: i64) -> i64 {
    ms.div_euclid(DAY)
}

fn month_of(ms: i64) -> i32 {
    chrono::Utc.timestamp_millis_opt(ms).single().map_or(0, |d| d.year() * 12 + d.month() as i32)
}

fn usd(x: f64) -> String {
    format!("${x:.2}")
}

fn finite_pos(x: f64) -> bool {
    x.is_finite() && x > 0.0
}

impl AutoPlan {
    pub(super) fn record(&mut self, at_ms: i64, ok: bool, text: String, usd: f64) {
        self.runs.push(PlanRun { at_ms, ok, text, usd });
        if self.runs.len() > MAX_RUNS {
            let extra = self.runs.len() - MAX_RUNS;
            self.runs.drain(0..extra);
        }
    }

    fn spent_on(&self, now: i64) -> (f64, f64) {
        let (d, m) = (day_of(now), month_of(now));
        let day = self.spent.iter().filter(|(t, _)| day_of(*t) == d).map(|x| x.1).sum();
        let month = self.spent.iter().filter(|(t, _)| month_of(*t) == m).map(|x| x.1).sum();
        (day, month)
    }

    /// The first slot after `now`, counted on from the last one: what fell due
    /// meanwhile is skipped, never made up.
    fn advance(&mut self, now: i64) {
        match self.kind.every() {
            Some(every) => {
                let mut t = self.next_ms;
                while t <= now {
                    t = every.after(t);
                }
                self.next_ms = t;
            }
            None => self.next_ms = now + TRAIL_MS,
        }
    }
}

impl Engine {
    // ── setting plans up ───────────────────────────────────────────────────

    /// Start a plan. It runs for the first time on the next pass.
    pub fn auto_create(&mut self, s: PlanSpec) -> Result<String, String> {
        if self.auto.plans.iter().filter(|p| p.state != PlanState::Ended).count() >= MAX_PLANS {
            return Err(format!("at most {MAX_PLANS} plans at a time"));
        }
        self.auto_check_spec(&s)?;
        if s.route == TicketRoute::Live {
            self.auto_live_gate(&s.kind, &s.caps, &s.phrase)?;
        }
        let now = self.now();
        let id = self.next_id("plan");
        let name = if s.name.trim().is_empty() { self.auto_default_name(&s.kind) } else { s.name.trim().chars().take(40).collect() };
        let mut p = AutoPlan {
            id: id.clone(),
            name,
            kind: s.kind,
            route: s.route,
            caps: s.caps,
            state: PlanState::Running,
            created_ms: now,
            next_ms: now,
            note: String::new(),
            peak: 0.0,
            runs: Vec::new(),
            spent: Vec::new(),
            rebuy: None,
            pending: None,
        };
        p.record(now, true, format!("Started on the {} route", route_word(p.route)), 0.0);
        let line = format!("Plan {} started ({}): {}", p.name, route_word(p.route), self.auto_describe(&p.kind));
        self.auto.plans.push(p);
        self.hand.save_due = true;
        self.log(JournalKind::System, line, Some("auto".into()), None);
        Ok(id)
    }

    pub fn auto_pause(&mut self, id: &str) -> Result<(), String> {
        let now = self.now();
        if self.auto_plan(id)?.state != PlanState::Running {
            return Err("this plan is not running".into());
        }
        let i = self.auto.plans.iter().position(|p| p.id == id).ok_or("no such plan")?;
        let p = &mut self.auto.plans[i];
        p.state = PlanState::Paused;
        p.note = "Paused by you.".into();
        p.pending = None;
        p.record(now, true, "Paused by you".into(), 0.0);
        self.auto_drop_rebuy(i, now, "paused by you");
        let p = &self.auto.plans[i];
        let line = format!("Plan {} paused", p.name);
        self.hand.save_due = true;
        self.log(JournalKind::System, line, Some("auto".into()), None);
        Ok(())
    }

    /// Run a paused plan again. Nothing that fell due while it was paused is
    /// made up: it runs at its next slot.
    pub fn auto_resume(&mut self, id: &str, phrase: &str) -> Result<String, String> {
        let p = self.auto_plan(id)?.clone();
        if p.state != PlanState::Paused {
            return Err("this plan is not paused".into());
        }
        if self.limits.kill_switch {
            return Err("the kill switch is on. Release it first".into());
        }
        if p.route == TicketRoute::Live {
            self.auto_live_gate(&p.kind, &p.caps, phrase)?;
        }
        let now = self.now();
        let p = self.auto_plan_mut(id)?;
        p.state = PlanState::Running;
        p.note.clear();
        let before = p.next_ms;
        p.advance(now);
        let missed = p.kind.every().is_some() && before < now;
        let next = p.next_ms;
        let text = if missed {
            format!("Resumed. What fell due while it was paused is not made up; next run {}", fmt_time(next))
        } else {
            "Resumed".into()
        };
        p.record(now, true, text.clone(), 0.0);
        let line = format!("Plan {}: {text}", p.name);
        self.hand.save_due = true;
        self.log(JournalKind::System, line, Some("auto".into()), None);
        Ok(text)
    }

    /// Remove a plan. What it bought stays held, a stop it set stays where it is.
    pub fn auto_delete(&mut self, id: &str) -> Result<(), String> {
        let i = self.auto.plans.iter().position(|p| p.id == id).ok_or("no such plan")?;
        let p = self.auto.plans.remove(i);
        self.hand.save_due = true;
        let rest = if matches!(p.kind, PlanKind::Trail { .. }) { " The stop stays where it is." } else { " What it bought stays held." };
        self.log(JournalKind::System, format!("Plan {} deleted.{rest}", p.name), Some("auto".into()), None);
        Ok(())
    }

    // ── running them ──────────────────────────────────────────────────────

    /// What is due now. Trailing stops move here; buys and sells come back as
    /// steps for the host to preview like any hand order. Nothing while the
    /// kill switch is on.
    pub fn auto_due(&mut self) -> Vec<AutoStep> {
        if self.auto.plans.is_empty() {
            return Vec::new();
        }
        let now = self.now();
        if self.limits.kill_switch {
            // Nothing runs; a mix that sold and did not buy back yet says so once.
            for i in 0..self.auto.plans.len() {
                if self.auto.plans[i].rebuy.is_some() {
                    self.auto.plans[i].pending = None;
                    self.auto_drop_rebuy(i, now, "the kill switch is on");
                    self.auto.plans[i].advance(now);
                }
            }
            return Vec::new();
        }
        let mut out = Vec::new();
        for i in 0..self.auto.plans.len() {
            let p = &mut self.auto.plans[i];
            if p.state != PlanState::Running {
                continue;
            }
            if let Some(w) = p.pending {
                if now - w.since < STEP_MS {
                    continue;
                }
                p.pending = None;
                if w.back {
                    self.auto_drop_rebuy(i, now, "no answer for an order in time");
                    self.auto.plans[i].advance(now);
                } else if p.rebuy.is_none() {
                    p.record(now, false, "No answer for an order in time. It tries again at the next run".into(), 0.0);
                    p.advance(now);
                }
                // A mix whose sales went out waits for them below.
                continue;
            }
            if p.next_ms > now {
                continue;
            }
            let plan = p.clone();
            let (requests, back) = match &plan.kind {
                PlanKind::Trail { market_id, pct } => {
                    self.auto_trail(i, market_id, *pct, now);
                    continue;
                }
                PlanKind::Buy { market_id, usd, .. } => (vec![auto_request(market_id, plan.route, Side::Buy, None, Some(*usd))], false),
                PlanKind::Mix { .. } if plan.rebuy.is_some() => match self.auto_rebuy(i, now) {
                    Some(r) => (r, true),
                    None => continue,
                },
                PlanKind::Mix { targets, band_pct, .. } => match self.auto_mix(&plan, targets, *band_pct) {
                    Ok((sells, buys)) => {
                        // Sell first; buy back only once the sales are done.
                        if !sells.is_empty() {
                            self.auto.plans[i].rebuy = Some(Rebuy {
                                since_ms: now,
                                sold: sells.iter().map(|r| r.market_id.clone()).collect(),
                                buys,
                                proceeds: 0.0,
                                left: 0.0,
                                buying: false,
                            });
                        }
                        (sells, false)
                    }
                    Err(why) => {
                        let p = &mut self.auto.plans[i];
                        p.record(now, true, why, 0.0);
                        p.advance(now);
                        continue;
                    }
                },
            };
            self.auto.step += 1;
            let step = self.auto.step;
            let p = &mut self.auto.plans[i];
            if requests.is_empty() {
                p.rebuy = None;
                p.advance(now);
                continue;
            }
            p.pending = Some(Pending { step, left: requests.len(), since: now, sent: 0, back });
            out.extend(requests.into_iter().map(|request| AutoStep { plan_id: plan.id.clone(), step, request }));
        }
        out
    }

    /// Send one step whose preview the host made, if the preview and the
    /// plan's caps allow it. The order goes out through
    /// [`Engine::ticket_confirm`] and nowhere else.
    pub fn auto_send(&mut self, s: &AutoStep, preview: TicketPreview) -> Result<String, String> {
        let now = self.now();
        let i = self.auto.plans.iter().position(|p| p.id == s.plan_id).ok_or("the plan is gone")?;
        let r = self.auto_send_in(i, s, preview, now);
        let p = &mut self.auto.plans[i];
        let ours = p.pending.filter(|w| w.step == s.step);
        let r = match r {
            Ok((text, bought)) => {
                p.record(now, true, text.clone(), bought);
                Ok(text)
            }
            Err(why) => {
                let back = match (&p.rebuy, ours) {
                    (Some(b), Some(w)) if w.back => format!(". Sold for the mix, not bought back yet: {} of {} still in cash", usd(b.left), usd(b.proceeds)),
                    _ => String::new(),
                };
                p.record(now, false, format!("Not sent: {why}{back}"), 0.0);
                Err(why)
            }
        };
        if let Some(w) = p.pending.as_mut().filter(|w| w.step == s.step) {
            w.left = w.left.saturating_sub(1);
            w.sent += usize::from(r.is_ok());
            if w.left == 0 {
                let w = *w;
                p.pending = None;
                // A mix whose sales went out waits for them; anything else is done.
                if w.back || w.sent == 0 || p.rebuy.is_none() {
                    p.rebuy = None;
                    p.advance(now);
                }
            }
        }
        self.hand.save_due = true;
        r
    }

    fn auto_send_in(&mut self, i: usize, s: &AutoStep, preview: TicketPreview, now: i64) -> Result<(String, f64), String> {
        let p = &self.auto.plans[i];
        if p.state != PlanState::Running || p.pending.map(|w| w.step) != Some(s.step) {
            return Err("the plan was paused or this step is over".into());
        }
        if self.limits.kill_switch {
            return Err("the kill switch is on".into());
        }
        if let Some(why) = preview.blocked {
            return Err(why);
        }
        let token = preview.token.ok_or("the preview gave nothing to send")?;
        let buy = s.request.side == Side::Buy;
        // What is bought at the current price, before fees and spread: the
        // amount the user typed and the caps count the same thing.
        let amount = (preview.notional - preview.slippage).max(0.0);
        if buy {
            let (day, month) = p.spent_on(now);
            let c = p.caps;
            let over = if amount > c.per_order_usd + CENT {
                Some(format!("{} is over the plan's cap of {} per order", usd(amount), usd(c.per_order_usd)))
            } else if day + amount > c.per_day_usd + CENT {
                Some(format!("with {} the plan would buy for more than {} today", usd(amount), usd(c.per_day_usd)))
            } else if month + amount > c.per_month_usd + CENT {
                Some(format!("with {} the plan would buy for more than {} this month", usd(amount), usd(c.per_month_usd)))
            } else {
                None
            };
            if let Some(why) = over {
                return Err(why);
            }
            // Buying back: at most what the sales brought after fees.
            if let (Some(b), true) = (&p.rebuy, p.pending.is_some_and(|w| w.back)) {
                if preview.total > b.left + CENT {
                    return Err(format!("{} with fees is more than the {} the sale brought", usd(preview.total), usd(b.left)));
                }
            }
        }
        let name = p.name.clone();
        let sent = self.ticket_confirm(&token)?;
        let words = format!("{} {} of {}", if buy { "bought" } else { "sold" }, usd(amount), preview.symbol);
        self.log(JournalKind::Order, format!("Plan {name} {words}"), Some("auto".into()), Some(s.request.market_id.clone()));
        let p = &mut self.auto.plans[i];
        if buy {
            p.spent.push((now, amount));
            p.spent.retain(|(t, _)| now - *t <= 32 * DAY);
            if let Some(b) = p.rebuy.as_mut().filter(|b| b.buying) {
                b.left = (b.left - preview.total).max(0.0);
            }
        }
        let text = format!(
            "{} {} {} plus {} fee and spread ({})",
            if buy { "Bought" } else { "Sold" },
            usd(amount),
            preview.symbol,
            usd(preview.fee + preview.slippage),
            sent.id
        );
        Ok((text, if buy { amount } else { 0.0 }))
    }

    /// The second step of a mix: once nothing of the sales is open any more,
    /// the buys for at most what they brought after fees. None while waiting.
    fn auto_rebuy(&mut self, i: usize, now: i64) -> Option<Vec<TicketRequest>> {
        let p = &self.auto.plans[i];
        let r = p.rebuy.clone()?;
        let route = p.route;
        let book = route.book_in(Currency::Usd);
        if r.sold.iter().any(|id| self.auto_open(book, id)) {
            if now - r.since_ms > REBUY_MS {
                self.auto_drop_rebuy(i, now, "the sale was not done within 10 minutes");
                self.auto.plans[i].advance(now);
            }
            return None;
        }
        let proceeds = self.auto_proceeds(&r, route);
        if proceeds < MIN_TRADE_USD {
            let p = &mut self.auto.plans[i];
            p.rebuy = None;
            p.record(now, false, "Nothing was sold, so nothing is bought back".into(), 0.0);
            p.advance(now);
            return None;
        }
        let want: f64 = r.buys.iter().map(|b| b.1).sum();
        let demo = route == TicketRoute::Demo;
        let mut reqs = Vec::with_capacity(r.buys.len());
        let mut venues = Vec::new();
        for (id, w) in &r.buys {
            let Some(m) = self.markets.iter().find(|m| m.id == *id) else { continue };
            let room = proceeds * w / want.max(f64::MIN_POSITIVE);
            let venue = if demo { self.demo_cost_venue(m) } else { self.cost_venue(m) };
            let c = self.exec_cost_at(m, Side::Buy, venue);
            // Fee and spread come out of what the sale brought, with room to spare.
            let bps = c.model.taker_bps + c.model.slippage_bps(room, c.depth) + REBUY_ROOM_BPS;
            let amount = (room / (1.0 + bps / 1e4)).min(*w);
            if amount >= MIN_TRADE_USD {
                reqs.push(auto_request(id, route, Side::Buy, None, Some(amount)));
                if !venues.contains(&m.venue) {
                    venues.push(m.venue);
                }
            }
        }
        // The account is read again before the buys: the sale's money has to be there.
        if route != TicketRoute::Paper {
            for v in venues {
                self.hand_cash_used(book, v, demo, 0.0);
            }
        }
        let p = &mut self.auto.plans[i];
        if let Some(b) = p.rebuy.as_mut() {
            b.proceeds = proceeds;
            b.left = proceeds;
            b.buying = true;
        }
        p.record(now, true, format!("The sale brought {} after fees; buying back", usd(proceeds)), 0.0);
        Some(reqs)
    }

    /// Is an order of this book in this market still open: out at the
    /// venue (a resting stop aside) or waiting in Chartaurus?
    fn auto_open(&self, book: &str, market_id: &str) -> bool {
        let key = pos_key(book, market_id);
        self.inflight.values().any(|f| pos_key(&f.book, &f.market_id) == key && f.hand.as_ref().is_none_or(|h| h.stop.is_none()))
            || self.hand.saved.held.iter().any(|t| t.request.key() == key)
    }

    /// What the sales of a mix brought after fees, from their fills.
    fn auto_proceeds(&self, r: &Rebuy, route: TicketRoute) -> f64 {
        let fill_route = match route {
            TicketRoute::Paper => FillRoute::Paper,
            TicketRoute::Demo => FillRoute::Demo,
            TicketRoute::Live => FillRoute::Live,
        };
        self.orders
            .iter()
            .filter(|o| o.side == Side::Sell && o.ts >= r.since_ms && o.strategy_id == "manual" && o.route == fill_route && r.sold.contains(&o.market_id))
            .map(|o| {
                let gross = o.filled_qty * o.avg_fill_price.unwrap_or(0.0);
                // A venue that did not say its fee: the cost model's taker fee.
                let fee = o.fee.unwrap_or_else(|| {
                    self.markets.iter().find(|m| m.id == o.market_id).map_or(0.0, |m| {
                        let venue = if route == TicketRoute::Demo { self.demo_cost_venue(m) } else { self.cost_venue(m) };
                        gross * self.exec_cost_at(m, Side::Sell, venue).model.taker_bps / 1e4
                    })
                });
                gross - fee
            })
            .sum::<f64>()
            .max(0.0)
    }

    /// An open second step that will not run: named in the history and the
    /// note, never made up later.
    fn auto_drop_rebuy(&mut self, i: usize, now: i64, why: &str) {
        let Some(r) = self.auto.plans[i].rebuy.clone() else { return };
        let route = self.auto.plans[i].route;
        let coins = r.sold.iter().map(|id| self.symbol_of(id)).collect::<Vec<_>>().join(", ");
        let text = if r.buying {
            format!("Sold {coins} for the mix, not all bought back yet: {} of {} still in cash ({why})", usd(r.left), usd(r.proceeds))
        } else {
            match self.auto_proceeds(&r, route) {
                x if x >= MIN_TRADE_USD => format!("Sold {} of {coins} for the mix, not bought back yet ({why})", usd(x)),
                _ => format!("Sold {coins} for the mix, not bought back yet ({why})"),
            }
        };
        let p = &mut self.auto.plans[i];
        p.rebuy = None;
        p.note = if p.note.is_empty() { format!("{text}.") } else { format!("{} {text}.", p.note) };
        p.record(now, false, text, 0.0);
        self.hand.save_due = true;
    }

    /// Move a trailing stop up behind the price. It never moves down.
    fn auto_trail(&mut self, i: usize, market_id: &str, pct: f64, now: i64) {
        let route = self.auto.plans[i].route;
        let key = pos_key(route.book_in(Currency::Usd), market_id);
        let held = self
            .positions
            .get(&key)
            .filter(|x| x.qty > 0.0 && x.live == (route == TicketRoute::Live) && x.demo == (route == TicketRoute::Demo))
            .is_some();
        let p = &mut self.auto.plans[i];
        p.next_ms = now + TRAIL_MS;
        if !held {
            p.state = PlanState::Ended;
            p.note = "The holding is gone, so the plan ended.".into();
            p.record(now, true, "Ended: nothing held any more".into(), 0.0);
            self.hand.save_due = true;
            return;
        }
        let Some(m) = self.markets.iter().find(|m| m.id == market_id) else { return };
        let price = m.price;
        let fresh = now - m.updated_at <= self.limits.max_data_staleness_sec as i64 * 1000 && (route == TicketRoute::Paper || self.real_ids.contains(&m.id));
        if !finite_pos(price) || !fresh {
            return;
        }
        let p = &mut self.auto.plans[i];
        p.peak = p.peak.max(price);
        let stop = p.peak * (1.0 - pct / 100.0);
        let (old_stop, target) = self.hand.saved.levels.get(&key).copied().unwrap_or((0.0, 0.0));
        if stop >= price || (old_stop > 0.0 && stop <= old_stop * (1.0 + TRAIL_MIN_MOVE)) {
            return;
        }
        let r = self.hand_set_levels(&key, Some(stop), (target > 0.0).then_some(target));
        let p = &mut self.auto.plans[i];
        match r {
            Ok(()) => p.record(now, true, format!("Stop moved to {stop:.6}"), 0.0),
            Err(why) => {
                // Tried again every minute; the same reason is kept once.
                let text = format!("Stop not moved: {why}");
                if p.runs.last().is_none_or(|l| l.text != text) {
                    p.record(now, false, text, 0.0);
                }
            }
        }
        self.hand.save_due = true;
    }

    /// What brings the holdings back to the target shares: the sales, and the
    /// dollars to buy back once they are done. Nothing while every share is
    /// inside the band.
    fn auto_mix(&self, p: &AutoPlan, targets: &[Target], band_pct: f64) -> Result<(Vec<TicketRequest>, Vec<(String, f64)>), String> {
        let book = p.route.book_in(Currency::Usd);
        let mut rows = Vec::with_capacity(targets.len());
        for t in targets {
            let m = self.markets.iter().find(|m| m.id == t.market_id).ok_or_else(|| format!("unknown market {}", t.market_id))?;
            if !finite_pos(m.price) {
                return Err(format!("no price for {} yet", m.symbol));
            }
            let qty = self
                .positions
                .get(&pos_key(book, &m.id))
                .filter(|x| x.live == (p.route == TicketRoute::Live) && x.demo == (p.route == TicketRoute::Demo))
                .map_or(0.0, |x| x.qty.max(0.0));
            rows.push((t, m.price, qty * m.price));
        }
        let total: f64 = rows.iter().map(|r| r.2).sum();
        if total < MIN_TRADE_USD {
            return Err("Nothing of these coins is held on this route yet. Buy them first, then the plan keeps the mix".into());
        }
        let off = rows.iter().map(|(t, _, v)| (v / total * 100.0 - t.pct).abs()).fold(0.0, f64::max);
        if off <= band_pct {
            return Ok((Vec::new(), Vec::new()));
        }
        let mut over = Vec::new();
        let mut buys = Vec::new();
        for (t, price, value) in rows {
            let delta = total * t.pct / 100.0 - value;
            if delta <= -MIN_TRADE_USD {
                over.push((t.market_id.as_str(), price, -delta));
            } else if delta >= MIN_TRADE_USD {
                buys.push((t.market_id.clone(), delta));
            }
        }
        // Never sell more than may be bought back: neither the caps nor buys
        // too small to send may leave the rest lying in cash. What does not
        // fit follows at the next runs.
        let sold: f64 = over.iter().map(|o| o.2).sum();
        let bought: f64 = buys.iter().map(|b| b.1).sum();
        let largest = buys.iter().map(|b| b.1).fold(0.0, f64::max);
        if sold <= 0.0 || bought <= 0.0 {
            return Err("What is off is too small to trade back".into());
        }
        let (day, month) = p.spent_on(self.now());
        let c = p.caps;
        let fit = (c.per_order_usd / largest).min((c.per_day_usd - day) / bought).min((c.per_month_usd - month) / bought).clamp(0.0, 1.0);
        let around = sold.min(bought * fit);
        let sells: Vec<TicketRequest> = over
            .iter()
            .map(|(id, price, usd)| (id, price, usd * around / sold))
            .filter(|x| x.2 >= MIN_TRADE_USD)
            .map(|(id, price, usd)| auto_request(id, p.route, Side::Sell, Some(usd / price), None))
            .collect();
        buys.iter_mut().for_each(|b| b.1 *= fit);
        if sells.is_empty() || buys.iter().all(|b| b.1 < MIN_TRADE_USD) {
            return Err("The plan's caps leave no room to buy back now, so nothing was sold".into());
        }
        Ok((sells, buys))
    }

    // ── checks ────────────────────────────────────────────────────────────

    fn auto_check_spec(&self, s: &PlanSpec) -> Result<(), String> {
        let c = s.caps;
        if s.kind.buys() && !(finite_pos(c.per_order_usd) && finite_pos(c.per_day_usd) && finite_pos(c.per_month_usd)) {
            return Err("set the plan's caps per order, day and month".into());
        }
        if s.kind.buys() && (c.per_order_usd > c.per_day_usd || c.per_day_usd > c.per_month_usd) {
            return Err("the caps must grow from order to day to month".into());
        }
        let markets = s.kind.markets();
        if markets.is_empty() || markets.len() > MAX_MARKETS {
            return Err(format!("choose 1 to {MAX_MARKETS} markets"));
        }
        let mut seen = HashSet::new();
        for id in &markets {
            if !seen.insert(*id) {
                return Err("a market is in the plan twice".into());
            }
            let m = self.markets.iter().find(|m| m.id == *id).ok_or_else(|| format!("unknown market {id}"))?;
            if m.venue == Venue::Perps || m.kind == MarketKind::Prediction {
                return Err(format!("{} is no spot market. Plans buy and sell spot only", m.symbol));
            }
        }
        match &s.kind {
            PlanKind::Buy { usd, .. } => {
                if !finite_pos(*usd) {
                    return Err("enter an amount".into());
                }
                if *usd > c.per_order_usd {
                    return Err(format!("{} per buy is over the plan's cap of {} per order", self::usd(*usd), self::usd(c.per_order_usd)));
                }
            }
            PlanKind::Mix { targets, band_pct, .. } => {
                if targets.len() < 2 {
                    return Err("a mix needs at least 2 markets".into());
                }
                if targets.iter().any(|t| !finite_pos(t.pct)) {
                    return Err("every share must be above 0".into());
                }
                let sum: f64 = targets.iter().map(|t| t.pct).sum();
                if (sum - 100.0).abs() > 0.01 {
                    return Err(format!("the shares add up to {sum:.2}%, they must make 100%"));
                }
                if !(1.0..=50.0).contains(band_pct) {
                    return Err("trade back at 1 to 50 points off".into());
                }
            }
            PlanKind::Trail { market_id, pct } => {
                if !(1.0..=50.0).contains(pct) {
                    return Err("trail 1% to 50% below the highest price".into());
                }
                let key = pos_key(s.route.book_in(Currency::Usd), market_id);
                let held = self.positions.get(&key).is_some_and(|x| x.qty > 0.0);
                if !held {
                    return Err("a trailing stop needs a holding bought by hand on this route".into());
                }
                if self
                    .auto
                    .plans
                    .iter()
                    .any(|p| p.state != PlanState::Ended && p.route == s.route && matches!(&p.kind, PlanKind::Trail { market_id: m, .. } if m == market_id))
                {
                    return Err("this holding has a trailing stop already".into());
                }
            }
        }
        Ok(())
    }

    /// Real money: the phrase, real orders by hand on for each exchange, the
    /// caps inside the hand limits, no kill switch.
    fn auto_live_gate(&self, kind: &PlanKind, caps: &PlanCaps, phrase: &str) -> Result<(), String> {
        if phrase.trim() != PLAN_PHRASE {
            return Err(format!("type {PLAN_PHRASE} to run this plan with real money"));
        }
        if self.limits.kill_switch {
            return Err("the kill switch is on".into());
        }
        let h = self.hand_status();
        let mut bps: f64 = 0.0;
        for id in kind.markets() {
            let m = self.markets.iter().find(|m| m.id == id).ok_or_else(|| format!("unknown market {id}"))?;
            if !h.live_on.contains(&m.venue) {
                return Err("switch on real orders by hand on the Orders page first".into());
            }
            let c = self.exec_cost_at(m, Side::Buy, self.cost_venue(m));
            bps = bps.max(c.model.taker_bps + c.model.slippage_bps(caps.per_order_usd.max(1.0), c.depth));
        }
        // The hand limits count the fee and the spread too, so the caps have
        // to fit with them.
        let with = |x: f64| x * (1.0 + bps / 1e4);
        if kind.buys() && (with(caps.per_order_usd) > h.limits.per_order_usd + CENT || with(caps.per_day_usd) > h.limits.per_day_usd + CENT) {
            return Err(format!(
                "with fee and spread (about {:.2}%) the plan's caps do not fit your limits for real orders by hand: {} per order, {} per day. A buy of {} costs about {}",
                bps / 100.0,
                usd(h.limits.per_order_usd),
                usd(h.limits.per_day_usd),
                usd(caps.per_order_usd),
                usd(with(caps.per_order_usd))
            ));
        }
        Ok(())
    }

    fn auto_plan(&self, id: &str) -> Result<&AutoPlan, String> {
        self.auto.plans.iter().find(|p| p.id == id).ok_or_else(|| "no such plan".into())
    }

    fn auto_plan_mut(&mut self, id: &str) -> Result<&mut AutoPlan, String> {
        self.auto.plans.iter_mut().find(|p| p.id == id).ok_or_else(|| "no such plan".into())
    }

    fn symbol_of(&self, id: &str) -> String {
        self.markets.iter().find(|m| m.id == id).map_or_else(|| id.to_string(), |m| m.symbol.clone())
    }

    fn auto_describe(&self, k: &PlanKind) -> String {
        match k {
            PlanKind::Buy { market_id, usd, every } => format!("buy {} of {} every {}", self::usd(*usd), self.symbol_of(market_id), every.word()),
            PlanKind::Mix { targets, band_pct, every } => format!(
                "keep {} within {band_pct} points, checked every {}",
                targets.iter().map(|t| format!("{}% {}", t.pct, self.symbol_of(&t.market_id))).collect::<Vec<_>>().join(", "),
                every.word()
            ),
            PlanKind::Trail { market_id, pct } => format!("stop {pct}% under the highest price of {}", self.symbol_of(market_id)),
        }
    }

    fn auto_default_name(&self, k: &PlanKind) -> String {
        match k {
            PlanKind::Buy { market_id, .. } => format!("Buy {}", self.symbol_of(market_id)),
            PlanKind::Mix { .. } => "Mix".into(),
            PlanKind::Trail { market_id, .. } => format!("Trail {}", self.symbol_of(market_id)),
        }
    }

    // ── saving ────────────────────────────────────────────────────────────

    pub(super) fn auto_saved(&self) -> AutoSaved {
        AutoSaved { plans: self.auto.plans.clone() }
    }

    /// After a restart every running plan waits for the user.
    pub(super) fn auto_restore(&mut self, s: AutoSaved) {
        let now = self.now();
        self.auto.plans = s.plans;
        for p in self.auto.plans.iter_mut().filter(|p| p.state == PlanState::Running) {
            p.state = PlanState::Paused;
            p.note = "Paused after a restart. What falls due until you resume is not made up.".into();
            p.record(now, true, "Paused after a restart".into(), 0.0);
        }
        for i in 0..self.auto.plans.len() {
            self.auto_drop_rebuy(i, now, "Chartaurus was restarted");
        }
    }

    pub(super) fn auto_status(&self) -> AutoStatus {
        let now = self.now();
        AutoStatus {
            plans: self
                .auto
                .plans
                .iter()
                .map(|p| {
                    let (d, m) = p.spent_on(now);
                    // Only the last runs, and not the buy list: no copy of what the page never shows.
                    let plan = AutoPlan {
                        id: p.id.clone(),
                        name: p.name.clone(),
                        kind: p.kind.clone(),
                        route: p.route,
                        caps: p.caps,
                        state: p.state,
                        created_ms: p.created_ms,
                        next_ms: p.next_ms,
                        note: p.note.clone(),
                        peak: p.peak,
                        runs: p.runs[p.runs.len().saturating_sub(SHOWN_RUNS)..].to_vec(),
                        spent: Vec::new(),
                        rebuy: p.rebuy.clone(),
                        pending: None,
                    };
                    PlanView { plan, spent_today_usd: d, spent_month_usd: m }
                })
                .collect(),
            held: self.limits.kill_switch,
            phrase: PLAN_PHRASE.into(),
        }
    }

    // ── the honest preview ────────────────────────────────────────────────

    /// What a plan costs a year and what it would have done on past prices.
    /// `amount_usd` is the money a mix or a trailing stop works on.
    pub fn auto_forecast(&self, kind: &PlanKind, route: TicketRoute, amount_usd: f64, series: &[Series]) -> Result<Forecast, String> {
        let markets = kind.markets();
        let mut bps = 0.0;
        for id in &markets {
            let m = self.markets.iter().find(|m| m.id == *id).ok_or_else(|| format!("unknown market {id}"))?;
            let venue = if route == TicketRoute::Demo { self.demo_cost_venue(m) } else { self.cost_venue(m) };
            let notional = match kind {
                PlanKind::Buy { usd, .. } => *usd,
                PlanKind::Mix { targets, .. } => amount_usd * targets.iter().find(|t| t.market_id == *id).map_or(0.0, |t| t.pct) / 100.0,
                PlanKind::Trail { .. } => amount_usd,
            };
            let c = self.exec_cost_at(m, Side::Buy, venue);
            bps += c.model.taker_bps + c.model.slippage_bps(notional.max(1.0), c.depth);
        }
        bps /= markets.len().max(1) as f64;
        let closes = |id: &str| series.iter().find(|s| s.market_id == id).map(|s| clean(&s.closes)).unwrap_or_default();
        Ok(match kind {
            PlanKind::Buy { market_id, usd, every } => {
                let c = closes(market_id);
                Forecast {
                    runs_per_year: every.per_year(),
                    cost_bps: bps,
                    cost_year_usd: usd * bps / 1e4 * every.per_year(),
                    sim: sim_buy(&c, *usd, *every, bps),
                    worst_year: worst_year(&c, |w| sim_buy(w, *usd, *every, bps).map(|s| s.value_usd / s.paid_usd - 1.0)),
                }
            }
            PlanKind::Mix { targets, band_pct, every } => {
                let all: Vec<Vec<(i64, f64)>> = targets.iter().map(|t| closes(&t.market_id)).collect();
                let rows = align(&all);
                let shares: Vec<f64> = targets.iter().map(|t| t.pct / 100.0).collect();
                let sim = sim_mix(&rows, &shares, band_pct / 100.0, *every, amount_usd, bps);
                let years = sim.as_ref().map_or(0.0, |s| ((s.to_ms - s.from_ms) as f64 / (365.0 * DAY as f64)).max(1.0 / 365.0));
                Forecast {
                    runs_per_year: every.per_year(),
                    cost_bps: bps,
                    cost_year_usd: sim.as_ref().map_or(0.0, |s| s.costs_usd / years),
                    worst_year: worst_rows(&rows, |w| sim_mix(w, &shares, band_pct / 100.0, *every, amount_usd, bps).map(|s| s.value_usd / s.paid_usd - 1.0)),
                    sim,
                }
            }
            PlanKind::Trail { market_id, pct } => {
                let c = closes(market_id);
                Forecast {
                    runs_per_year: 0.0,
                    cost_bps: bps,
                    cost_year_usd: amount_usd * bps / 1e4,
                    sim: sim_trail(&c, *pct / 100.0, amount_usd, bps),
                    worst_year: worst_year(&c, |w| sim_trail(w, *pct / 100.0, amount_usd, bps).map(|s| s.value_usd / s.paid_usd - 1.0)),
                }
            }
        })
    }
}

fn auto_request(market_id: &str, route: TicketRoute, side: Side, qty: Option<f64>, notional: Option<f64>) -> TicketRequest {
    TicketRequest {
        market_id: market_id.to_string(),
        side,
        kind: TicketKind::Market,
        route,
        currency: Currency::Usd,
        qty,
        notional,
        price: None,
        stop_loss: None,
        take_profit: None,
        accept_unchecked_key: false,
    }
}

fn route_word(r: TicketRoute) -> &'static str {
    match r {
        TicketRoute::Paper => "practice",
        TicketRoute::Demo => "demo",
        TicketRoute::Live => "real money",
    }
}

fn fmt_time(ms: i64) -> String {
    chrono::Utc.timestamp_millis_opt(ms).single().map_or_else(String::new, |d| d.format("%Y-%m-%d %H:%M UTC").to_string())
}

// ── past prices ────────────────────────────────────────────────────────────

/// Daily closes of one market, oldest first.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Series {
    pub market_id: String,
    pub closes: Vec<(i64, f64)>,
}

/// What a plan would have done on past prices.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Sim {
    pub from_ms: i64,
    pub to_ms: i64,
    /// Money put in.
    pub paid_usd: f64,
    /// What it was worth at the end.
    pub value_usd: f64,
    pub trades: u32,
    pub costs_usd: f64,
    /// The worst moment: worth this much less than put in (negative).
    pub worst_pct: f64,
    pub worst_ms: i64,
    /// The largest fall from a high, in percent (negative). For regular buys
    /// it is the worth per dollar put in, so new money does not hide a fall.
    pub max_fall_pct: f64,
    /// A mix left alone, or a trailing stop's coin held to the end.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub hold_value_usd: Option<f64>,
    /// When a trailing stop would have sold.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub exit_ms: Option<i64>,
}

/// The worst year to have started in.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Window {
    pub from_ms: i64,
    pub to_ms: i64,
    pub result_pct: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Forecast {
    pub runs_per_year: f64,
    /// Fee and expected spread of one order, in bps.
    pub cost_bps: f64,
    pub cost_year_usd: f64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub sim: Option<Sim>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub worst_year: Option<Window>,
}

fn clean(c: &[(i64, f64)]) -> Vec<(i64, f64)> {
    let mut v: Vec<(i64, f64)> = c.iter().copied().filter(|(_, p)| finite_pos(*p)).collect();
    v.sort_by_key(|x| x.0);
    v.dedup_by_key(|x| day_of(x.0));
    v
}

/// The days every series has, with each one's close.
pub fn align(all: &[Vec<(i64, f64)>]) -> Vec<(i64, Vec<f64>)> {
    let Some(first) = all.first() else { return Vec::new() };
    let maps: Vec<HashMap<i64, f64>> = all.iter().map(|s| s.iter().map(|(t, p)| (day_of(*t), *p)).collect()).collect();
    first
        .iter()
        .filter_map(|(t, _)| {
            let d = day_of(*t);
            let row: Option<Vec<f64>> = maps.iter().map(|m| m.get(&d).copied()).collect();
            row.map(|r| (*t, r))
        })
        .collect()
}

/// Running high and the deepest fall from it.
struct Fall {
    top: f64,
    worst: f64,
}

impl Fall {
    fn new() -> Self {
        Fall { top: 0.0, worst: 0.0 }
    }
    fn see(&mut self, v: f64) {
        self.top = self.top.max(v);
        if self.top > 0.0 {
            self.worst = self.worst.min(v / self.top - 1.0);
        }
    }
}

/// Buy `usd` at the close on the first day and then once a period.
pub fn sim_buy(c: &[(i64, f64)], usd: f64, every: Every, bps: f64) -> Option<Sim> {
    if c.len() < 2 || !finite_pos(usd) {
        return None;
    }
    let rate = bps / 1e4;
    let (mut units, mut paid, mut costs, mut trades) = (0.0, 0.0, 0.0, 0u32);
    let mut next = c[0].0;
    let (mut worst, mut worst_ms) = (0.0f64, c[0].0);
    let mut fall = Fall::new();
    for &(t, price) in c {
        if t >= next {
            units += usd * (1.0 - rate) / price;
            paid += usd;
            costs += usd * rate;
            trades += 1;
            while next <= t {
                next = every.after(next);
            }
        }
        let value = units * price;
        // Per dollar put in: new money must not hide a fall.
        fall.see(value / paid);
        let r = value / paid - 1.0;
        if r < worst {
            worst = r;
            worst_ms = t;
        }
    }
    let last = c[c.len() - 1];
    Some(Sim {
        from_ms: c[0].0,
        to_ms: last.0,
        paid_usd: paid,
        value_usd: units * last.1,
        trades,
        costs_usd: costs,
        worst_pct: worst * 100.0,
        worst_ms,
        max_fall_pct: fall.worst * 100.0,
        hold_value_usd: None,
        exit_ms: None,
    })
}

/// Put `amount` into the shares on the first day; once a period trade every
/// coin back to its share when one is more than `band` off.
pub fn sim_mix(rows: &[(i64, Vec<f64>)], shares: &[f64], band: f64, every: Every, amount: f64, bps: f64) -> Option<Sim> {
    if rows.len() < 2 || shares.is_empty() || rows[0].1.len() != shares.len() || !finite_pos(amount) {
        return None;
    }
    let rate = bps / 1e4;
    let p0 = &rows[0].1;
    let mut units: Vec<f64> = shares.iter().zip(p0).map(|(s, p)| amount * s * (1.0 - rate) / p).collect();
    let hold = units.clone();
    let mut costs = amount * rate;
    let mut trades = shares.len() as u32;
    let mut next = every.after(rows[0].0);
    let (mut worst, mut worst_ms) = (0.0f64, rows[0].0);
    let mut fall = Fall::new();
    for (t, prices) in rows {
        let value: f64 = units.iter().zip(prices).map(|(u, p)| u * p).sum();
        if *t >= next && value > 0.0 {
            let off = units.iter().zip(prices).zip(shares).map(|((u, p), s)| (u * p / value - s).abs()).fold(0.0, f64::max);
            if off > band {
                let traded: f64 = units.iter().zip(prices).zip(shares).map(|((u, p), s)| (u * p - value * s).abs()).sum();
                let cost = traded * rate;
                let left = value - cost;
                units = shares.iter().zip(prices).map(|(s, p)| left * s / p).collect();
                costs += cost;
                trades += units.len() as u32;
            }
            while next <= *t {
                next = every.after(next);
            }
        }
        let value: f64 = units.iter().zip(prices).map(|(u, p)| u * p).sum();
        fall.see(value);
        let r = value / amount - 1.0;
        if r < worst {
            worst = r;
            worst_ms = *t;
        }
    }
    let last = &rows[rows.len() - 1];
    Some(Sim {
        from_ms: rows[0].0,
        to_ms: last.0,
        paid_usd: amount,
        value_usd: units.iter().zip(&last.1).map(|(u, p)| u * p).sum(),
        trades,
        costs_usd: costs,
        worst_pct: worst * 100.0,
        worst_ms,
        max_fall_pct: fall.worst * 100.0,
        hold_value_usd: Some(hold.iter().zip(&last.1).map(|(u, p)| u * p).sum()),
        exit_ms: None,
    })
}

/// Hold `amount` of a coin from the first day and sell at the first close
/// that is `pct` under the highest close so far.
pub fn sim_trail(c: &[(i64, f64)], pct: f64, amount: f64, bps: f64) -> Option<Sim> {
    if c.len() < 2 || !finite_pos(amount) {
        return None;
    }
    let rate = bps / 1e4;
    let units = amount / c[0].1;
    let (mut top, mut exit) = (c[0].1, None);
    let (mut worst, mut worst_ms) = (0.0f64, c[0].0);
    let mut fall = Fall::new();
    for &(t, price) in c {
        top = top.max(price);
        fall.see(price);
        let r = price / c[0].1 - 1.0;
        if r < worst {
            worst = r;
            worst_ms = t;
        }
        if price <= top * (1.0 - pct) {
            exit = Some((t, price));
            break;
        }
    }
    let last = c[c.len() - 1];
    let (value, costs) = match exit {
        Some((_, p)) => (units * p * (1.0 - rate), units * p * rate),
        None => (units * last.1, 0.0),
    };
    Some(Sim {
        from_ms: c[0].0,
        to_ms: exit.map_or(last.0, |e| e.0),
        paid_usd: amount,
        value_usd: value,
        trades: u32::from(exit.is_some()),
        costs_usd: costs,
        worst_pct: worst * 100.0,
        worst_ms,
        max_fall_pct: fall.worst * 100.0,
        hold_value_usd: Some(units * last.1),
        exit_ms: exit.map(|e| e.0),
    })
}

/// The worst result over a year among starts a week apart.
pub fn worst_year(c: &[(i64, f64)], run: impl Fn(&[(i64, f64)]) -> Option<f64>) -> Option<Window> {
    worst_in(c.len(), |i| c[i].0, |a, b| run(&c[a..b]))
}

fn worst_rows(rows: &[(i64, Vec<f64>)], run: impl Fn(&[(i64, Vec<f64>)]) -> Option<f64>) -> Option<Window> {
    worst_in(rows.len(), |i| rows[i].0, |a, b| run(&rows[a..b]))
}

fn worst_in(n: usize, at: impl Fn(usize) -> i64, run: impl Fn(usize, usize) -> Option<f64>) -> Option<Window> {
    if n < 2 {
        return None;
    }
    let mut best: Option<Window> = None;
    let mut a = 0;
    loop {
        let end = at(a) + 365 * DAY;
        let mut b = a + 1;
        while b < n && at(b) <= end {
            b += 1;
        }
        if let Some(r) = run(a, b) {
            if best.as_ref().map_or(true, |w| r * 100.0 < w.result_pct) {
                best = Some(Window { from_ms: at(a), to_ms: at(b - 1), result_pct: r * 100.0 });
            }
        }
        // The last full year is the last start.
        if b >= n {
            break;
        }
        let step = at(a) + 7 * DAY;
        while a < n && at(a) < step {
            a += 1;
        }
        if a >= n - 1 {
            break;
        }
    }
    best
}
