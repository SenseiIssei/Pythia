//! What an AI program sees of the engine, and the order drafts it may hand in
//! (`crate::mcp::desk` decides whether it may).
//!
//! The real account is never in an answer. A draft is text for the user: it
//! has no route, reserves nothing and is never sent. The user opens it in the
//! order window, which starts with practice money, and from there on it is an
//! order by hand like any other ([`super::ticket`]).

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

use super::ticket::TicketKind;
use super::*;
use crate::mcp::plain;

/// Drafts that wait at the same time, and for how long.
const MAX_DRAFTS: usize = 5;
const DRAFT_MS: i64 = 30 * 60_000;
const MAX_REASON: usize = 500;

#[derive(Debug, Clone, Copy, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Sort {
    Up,
    Down,
}

/// Eight digits are more than any price here has; the rest is noise of the
/// calculation, and every digit is read and paid for.
pub(super) fn short(x: f64) -> f64 {
    digits(x, 8)
}

pub(super) fn digits(x: f64, n: i32) -> f64 {
    if x == 0.0 || !x.is_finite() {
        return x;
    }
    let k = 10f64.powi(n - 1 - x.abs().log10().floor() as i32);
    let y = (x * k).round() / k;
    if y.is_finite() { y } else { x }
}

fn cents(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

/// Candles as rows.
pub(crate) fn candles(market: &str, minutes: i64, bars: &[crate::marketdata::Ohlc], limit: usize) -> Value {
    let form = if minutes >= 1440 { "%Y-%m-%d" } else { "%Y-%m-%d %H:%M" };
    let rows: Vec<Value> = bars[bars.len().saturating_sub(limit)..]
        .iter()
        .map(|b| {
            let at = chrono::DateTime::from_timestamp_millis(b.ts).map(|t| t.format(form).to_string());
            json!([at, short(b.open), short(b.high), short(b.low), short(b.close), digits(b.volume, 4)])
        })
        .collect();
    json!({ "market": market, "minutesPerCandle": minutes, "columns": ["utc", "open", "high", "low", "close", "volume"], "rows": rows })
}

/// An order as an AI program describes it.
#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct DraftOrder {
    market: String,
    side: Side,
    #[serde(default = "at_market")]
    kind: TicketKind,
    usd: Option<f64>,
    quantity: Option<f64>,
    price: Option<f64>,
    stop_loss: Option<f64>,
    take_profit: Option<f64>,
    reason: String,
}

fn at_market() -> TicketKind {
    TicketKind::Market
}

/// A draft that waits for the user.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Draft {
    pub id: String,
    pub created_ms: i64,
    /// What the program calls itself. Unchecked, like the reason.
    pub client: String,
    /// Chartaurus's own assistant made it, not another program.
    #[serde(default)]
    pub own: bool,
    pub reason: String,
    pub market_id: String,
    pub symbol: String,
    pub side: Side,
    pub kind: TicketKind,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub notional: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub qty: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub price: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub stop_loss: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub take_profit: Option<f64>,
}

/// Check what can be checked without a market.
pub fn draft_from(client: String, o: DraftOrder) -> Result<Draft, String> {
    if [o.usd, o.quantity, o.price, o.stop_loss, o.take_profit].iter().flatten().any(|x| !(x.is_finite() && *x > 0.0)) {
        return Err("Amounts and prices have to be above 0.".into());
    }
    if o.usd.is_some() == o.quantity.is_some() {
        return Err("Give the amount as usd or as quantity, one of the two.".into());
    }
    if (o.kind == TicketKind::Market) != o.price.is_none() {
        return Err("A limit or stop order needs a price, a market order has none.".into());
    }
    if o.side == Side::Sell && (o.stop_loss.is_some() || o.take_profit.is_some()) {
        return Err("Stop-loss and target only belong to a buy.".into());
    }
    let reason = plain(&o.reason, MAX_REASON).trim().to_string();
    if reason.is_empty() {
        return Err("Say in a sentence why.".into());
    }
    Ok(Draft {
        id: String::new(),
        created_ms: 0,
        client,
        own: false,
        reason,
        market_id: o.market,
        symbol: String::new(),
        side: o.side,
        kind: o.kind,
        notional: o.usd,
        qty: o.quantity,
        price: o.price,
        stop_loss: o.stop_loss,
        take_profit: o.take_profit,
    })
}

impl Engine {
    /// Put a draft in front of the user. Changes nothing else.
    pub fn draft_add(&mut self, mut d: Draft) -> Result<(), String> {
        let m = self
            .markets
            .iter()
            .find(|m| m.id == d.market_id && matches!(m.venue, Venue::Crypto | Venue::Alpaca))
            .ok_or("Unknown market, or one that cannot be traded by hand. `markets` lists them.")?;
        // What the user will be shown at the top of the draft has to make sense.
        let entry = d.price.unwrap_or(m.price);
        if d.stop_loss.is_some_and(|s| s >= entry) || d.take_profit.is_some_and(|t| t <= entry) {
            return Err(format!("The stop-loss has to be below and the target above {entry}."));
        }
        d.symbol = m.symbol.clone();
        d.created_ms = self.now();
        self.drafts.retain(|x| d.created_ms - x.created_ms < DRAFT_MS);
        let same = |x: &Draft| Draft { id: String::new(), created_ms: 0, reason: String::new(), ..x.clone() };
        if self.drafts.iter().any(|x| same(x) == same(&d)) {
            return Err("The same draft is waiting already.".into());
        }
        if self.drafts.len() >= MAX_DRAFTS {
            return Err(format!("{MAX_DRAFTS} drafts wait already. The user has to look at them first."));
        }
        d.id = self.next_id("draft");
        // Without the program's own words: this line may go elsewhere.
        let side = if d.side == Side::Buy { "buy" } else { "sell" };
        let who = if d.own { "Chartaurus's assistant" } else { "An AI program" };
        self.log(JournalKind::System, format!("{who} drafted an order: {side} {}. It waits on the Orders page, nothing was sent", d.symbol), None, Some(d.market_id.clone()));
        self.drafts.push(d);
        Ok(())
    }

    /// The user opened the draft in the order window, or does not want it.
    pub fn draft_drop(&mut self, id: &str) -> Result<(), String> {
        let n = self.drafts.len();
        self.drafts.retain(|d| d.id != id);
        if self.drafts.len() == n {
            return Err("this draft is gone already".into());
        }
        Ok(())
    }

    /// Other AI programs may no longer draft.
    pub fn drafts_clear(&mut self) {
        self.drafts.retain(|d| d.own);
    }

    pub(super) fn drafts_waiting(&self) -> Vec<Draft> {
        let now = self.now();
        self.drafts.iter().filter(|d| now - d.created_ms < DRAFT_MS).cloned().collect()
    }

    /// Rows without field names: for a list they are most of its length.
    pub(crate) fn assistant_markets(&self, search: &str, sort: Option<Sort>, limit: usize) -> Value {
        let search = search.trim().to_lowercase();
        let hit = |m: &&Market| search.is_empty() || m.id.to_lowercase().contains(&search) || m.symbol.to_lowercase().contains(&search);
        let mut found: Vec<&Market> = self.markets.iter().filter(hit).collect();
        match sort {
            Some(Sort::Up) => found.sort_by(|a, b| b.change24h.total_cmp(&a.change24h)),
            Some(Sort::Down) => found.sort_by(|a, b| a.change24h.total_cmp(&b.change24h)),
            None => {}
        }
        let rows: Vec<Value> = found
            .iter()
            .take(limit)
            .map(|m| {
                // Only where the id does not say it already.
                let name = if m.id.ends_with(&m.symbol) { Value::Null } else { json!(plain(&m.symbol, 200)) };
                json!([m.id, name, short(m.price), (m.change24h * 10_000.0).round() / 100.0, self.real_ids.contains(&m.id), matches!(m.venue, Venue::Crypto | Venue::Alpaca)])
            })
            .collect();
        json!({ "found": found.len(), "columns": ["id", "name", "price", "change24hPct", "realPrice", "byHand"], "markets": rows })
    }

    pub(crate) fn assistant_candles(&self, market: &str, limit: usize) -> Result<Value, String> {
        let bars = self.ohlc.get(market).filter(|_| self.bar_backed.contains(market)).ok_or("Unknown market, or there are no real candles for it.")?;
        // The usual distance: there are gaps where nothing was traded.
        let mut steps: Vec<i64> = bars.windows(2).map(|w| (w[1].ts - w[0].ts) / 60_000).collect();
        steps.sort_unstable();
        Ok(candles(market, steps.get(steps.len() / 2).copied().unwrap_or(0), bars, limit))
    }

    /// Practice and demo only. Every book draws on one pot of money here, so
    /// once real money has moved in it, its totals say something about the
    /// real account and are left out.
    pub(crate) fn assistant_account(&self) -> Value {
        let positions: Vec<Value> = self
            .positions
            .values()
            .filter(|p| !p.live)
            .map(|p| {
                let last = self.price_of(&p.market);
                json!({
                    "market": p.market,
                    "name": plain(&p.symbol, 200),
                    "quantity": short(p.qty),
                    "boughtAt": short(p.avg_price),
                    "now": short(last),
                    "result": cents((last - p.avg_price) * p.qty),
                    "account": if p.demo { "demo" } else { "practice" },
                })
            })
            .collect();
        let autopilots: Vec<Value> = self
            .autopilot_statuses()
            .iter()
            .filter(|a| a.config.mode != autopilot::AutopilotMode::Live)
            .map(|a| {
                json!({
                    "name": plain(&a.config.name, 80),
                    "state": a.state,
                    "startedWith": cents(a.start_capital),
                    "now": cents(a.equity),
                    "resultPct": cents(a.pnl_pct),
                    "bitcoinOverTheSameTimePct": a.btc_return_pct.map(cents),
                    "trades": a.trades,
                })
            })
            .collect();
        let mut v = json!({ "positions": positions, "autopilots": autopilots });
        if self.real_money_moved() {
            v["totals"] = json!("not shown, because real orders ran in this Chartaurus");
        } else {
            v["cash"] = json!(cents(self.cash));
            v["equity"] = json!(cents(self.equity()));
        }
        v
    }

    fn real_money_moved(&self) -> bool {
        self.live.armed && !self.live.paper
            || self.real_money
            || self.positions.values().any(|p| p.live)
            || self.autopilots.iter().any(|a| a.config.mode == autopilot::AutopilotMode::Live)
    }

    /// All in short, or one with its settings and markets.
    pub(crate) fn assistant_strategies(&self, one: Option<&str>) -> Result<Value, String> {
        let rows: Vec<Value> = self
            .strategies
            .iter()
            .filter(|s| s.id != "manual" && one.is_none_or(|id| s.id == id))
            .map(|s| {
                let p = self.passport_for(s);
                // Gate 8 is judged on real trades, and a reason can quote them.
                let before_live = &p.gates[..p.gates.len().min(7)];
                let open = before_live.iter().find(|g| g.status != validation::GateStatus::Pass);
                let passed = before_live.iter().filter(|g| g.status == validation::GateStatus::Pass).count();
                let mut v = json!({
                    "id": s.id,
                    "name": plain(&s.name, 80),
                    "canBeTested": s.venue_class == Venue::Crypto && crate::research::is_validatable(s.kind),
                    "gatesPassed": format!("{passed} of {}", before_live.len()),
                    "nextGate": open.map(|g| &g.name),
                });
                if one.is_some() {
                    v["kind"] = json!(s.kind);
                    v["markets"] = json!(s.universe);
                    v["settings"] = s.params.iter().map(|p| (p.key.clone(), json!(p.value))).collect::<serde_json::Map<_, _>>().into();
                }
                v
            })
            .collect();
        if rows.is_empty() && one.is_some() {
            return Err("Unknown strategy.".into());
        }
        Ok(json!({ "strategies": rows }))
    }
}
