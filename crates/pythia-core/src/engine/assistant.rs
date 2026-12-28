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

    pub(crate) fn assistant_markets(&self, search: &str, limit: usize) -> Value {
        let search = search.trim().to_lowercase();
        let hit = |m: &&Market| search.is_empty() || m.id.to_lowercase().contains(&search) || m.symbol.to_lowercase().contains(&search);
        let found: Vec<&Market> = self.markets.iter().filter(hit).collect();
        let rows: Vec<Value> = found
            .iter()
            .take(limit)
            .map(|m| {
                json!({
                    "id": m.id,
                    "name": plain(&m.symbol, 200),
                    "price": m.price,
                    "change24hPct": (m.change24h * 10_000.0).round() / 100.0,
                    "realPrice": self.real_ids.contains(&m.id),
                    "byHand": matches!(m.venue, Venue::Crypto | Venue::Alpaca),
                })
            })
            .collect();
        json!({ "found": found.len(), "markets": rows })
    }

    pub(crate) fn assistant_candles(&self, market: &str, limit: usize) -> Result<Value, String> {
        let bars = self.ohlc.get(market).filter(|_| self.bar_backed.contains(market)).ok_or("Unknown market, or there are no real candles for it.")?;
        let rows: Vec<Value> = bars[bars.len().saturating_sub(limit)..]
            .iter()
            .map(|b| {
                let at = chrono::DateTime::from_timestamp_millis(b.ts).map(|t| t.format("%Y-%m-%dT%H:%MZ").to_string());
                json!([at, b.open, b.high, b.low, b.close, b.volume])
            })
            .collect();
        Ok(json!({ "market": market, "columns": ["time", "open", "high", "low", "close", "volume"], "candles": rows }))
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
                    "quantity": p.qty,
                    "boughtAt": p.avg_price,
                    "now": last,
                    "result": (last - p.avg_price) * p.qty,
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
                    "startedWith": a.start_capital,
                    "now": a.equity,
                    "resultPct": a.pnl_pct,
                    "bitcoinOverTheSameTimePct": a.btc_return_pct,
                    "trades": a.trades,
                })
            })
            .collect();
        let mut v = json!({ "positions": positions, "autopilots": autopilots });
        if self.real_money_moved() {
            v["totals"] = json!("not shown, because real orders ran in this Chartaurus");
        } else {
            v["cash"] = json!(self.cash);
            v["equity"] = json!(self.equity());
        }
        v
    }

    fn real_money_moved(&self) -> bool {
        self.live.armed && !self.live.paper
            || self.real_money
            || self.positions.values().any(|p| p.live)
            || self.autopilots.iter().any(|a| a.config.mode == autopilot::AutopilotMode::Live)
    }

    pub(crate) fn assistant_strategies(&self) -> Value {
        let rows: Vec<Value> = self
            .strategies
            .iter()
            .filter(|s| s.id != "manual")
            .map(|s| {
                let p = self.passport_for(s);
                // Gate 8 is judged on real trades, and a reason can quote them.
                let before_live = &p.gates[..p.gates.len().min(7)];
                let open = before_live.iter().find(|g| g.status != validation::GateStatus::Pass);
                let passed = before_live.iter().filter(|g| g.status == validation::GateStatus::Pass).count();
                json!({
                    "id": s.id,
                    "name": plain(&s.name, 80),
                    "kind": s.kind,
                    "markets": s.universe,
                    "settings": s.params.iter().map(|p| (p.key.clone(), json!(p.value))).collect::<serde_json::Map<_, _>>(),
                    "canBeTested": s.venue_class == Venue::Crypto && crate::research::is_validatable(s.kind),
                    "gatesPassed": format!("{passed} of {}", before_live.len()),
                    "nextGate": open.map(|g| &g.name),
                })
            })
            .collect();
        json!({ "strategies": rows })
    }
}
