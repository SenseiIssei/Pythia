//! US shares picked by hand: a market for a stock or ETF outside the seeded
//! universe ([`crate::marketdata::equity_symbols`]), added when someone finds
//! it in the search and wants to see or trade it. Kept across a restart, and
//! read by the quote and candle refresh like the seeded ones.

use super::autopilot::AutopilotState;
use super::{split_key, Engine, JournalKind, Market, MarketKind, OrderStatus, SimParam};
use crate::connectors::Venue;

/// The most shares added by hand. Every one is a symbol more in each quote
/// and candle request. When all are taken, the one looked at longest ago
/// makes room, unless something still needs it ([`Engine::equity_needed`]).
pub const MAX_ADDED: usize = 40;

/// A plain US ticker: 1 to 10 of A-Z, 0-9 and `.`, starting with a letter.
pub fn valid_ticker(s: &str) -> bool {
    (1..=10).contains(&s.len()) && s.starts_with(|c: char| c.is_ascii_uppercase()) && s.chars().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit() || c == '.')
}

fn is_share(m: &Market) -> bool {
    m.venue == Venue::Alpaca && m.kind == MarketKind::Equity
}

impl Engine {
    /// Is there a market with this id?
    pub fn has_market(&self, id: &str) -> bool {
        self.markets.iter().any(|m| m.id == id)
    }

    /// Every US share the engine has a market for, seeded or added: what the
    /// quote and candle refresh ask Alpaca for.
    pub fn alpaca_equity_symbols(&self) -> Vec<String> {
        self.markets.iter().filter(|m| is_share(m)).map(|m| m.symbol.clone()).collect()
    }

    /// The shares added by hand, for the save.
    pub(super) fn added_equities(&self) -> Vec<String> {
        let seeded = crate::marketdata::equity_symbols();
        self.markets.iter().filter(|m| is_share(m) && !seeded.contains(&m.symbol)).map(|m| m.symbol.clone()).collect()
    }

    fn push_equity(&mut self, symbol: &str, price: f64, change24h: f64, at: i64) -> String {
        let id = format!("alpaca:{symbol}");
        self.markets.push(Market {
            id: id.clone(),
            venue: Venue::Alpaca,
            symbol: symbol.to_string(),
            kind: MarketKind::Equity,
            price,
            change24h,
            model_prob: None,
            liquidity: Some(1_000_000.0),
            regime: None,
            trend_strength: None,
            no_price: None,
            resolves_at: None,
            updated_at: at,
        });
        // Never moved by the simulator: its price is the feed's or none.
        self.sim.insert(id.clone(), SimParam { drift: 0.0, vol: 0.0, base: price });
        self.real_ids.insert(id.clone());
        id
    }

    /// The share was looked at just now: it is the last to make room.
    /// Returns whether the engine has a market for it.
    pub fn touch_equity(&mut self, id: &str) -> bool {
        if !self.has_market(id) {
            return false;
        }
        let now = self.now();
        self.equity_seen.insert(id.to_string(), now);
        true
    }

    /// Why a share must keep its market, or `None` when it may go. `keep`:
    /// markets the host knows are needed, such as those of price alarms.
    pub fn equity_needed(&self, id: &str, keep: &[String]) -> Option<&'static str> {
        let now = self.now();
        if self.positions.iter().any(|(key, p)| p.market == id || split_key(key).1 == id) {
            return Some("a position");
        }
        if self.orders.iter().any(|o| o.market_id == id && matches!(o.status, OrderStatus::Pending | OrderStatus::Partial))
            || self.pending_live.iter().any(|o| o.market_id == id)
            || self.inflight.values().any(|f| f.market_id == id)
            || self.in_flight_markets.iter().any(|k| split_key(k).1 == id)
        {
            return Some("an open order");
        }
        if self.hand.saved.alone.keys().any(|k| split_key(k).1 == id) {
            return Some("a stop or target");
        }
        if self.drafts.iter().any(|d| d.market_id == id) || self.hand.quoting(id, now) {
            return Some("an order waiting for your confirmation");
        }
        if self.autopilots.iter().any(|a| {
            matches!(a.state, AutopilotState::Running | AutopilotState::Paused) && (a.owned.contains_key(id) || a.sleeves.iter().any(|s| s.markets.iter().any(|m| m == id)))
        }) {
            return Some("a running autopilot");
        }
        if self.auto.plans.iter().any(|p| p.state != super::auto_plan::PlanState::Ended && p.kind.markets().contains(&id)) {
            return Some("an auto plan");
        }
        if keep.iter().any(|k| k == id) {
            return Some("a price alarm");
        }
        if self.strategies.iter().any(|s| s.universe.iter().any(|m| m == id)) {
            return Some("a strategy's list");
        }
        None
    }

    /// The added share looked at longest ago that nothing needs any more.
    fn equity_to_drop(&self, keep: &[String]) -> Option<String> {
        let seeded = crate::marketdata::equity_symbols();
        // Ties (never looked at since the update) go by the order they came in.
        self.markets
            .iter()
            .enumerate()
            .filter(|(_, m)| is_share(m) && !seeded.contains(&m.symbol))
            .filter(|(_, m)| self.equity_needed(&m.id, keep).is_none())
            .min_by_key(|(i, m)| (self.equity_seen.get(&m.id).copied().unwrap_or(0), *i))
            .map(|(_, m)| m.id.clone())
    }

    /// Take an added share out with everything kept about it: price, candles,
    /// forecasts and views. Only for one nothing needs ([`Self::equity_needed`]).
    fn drop_equity(&mut self, id: &str) {
        self.markets.retain(|m| m.id != id);
        self.sim.remove(id);
        self.real_ids.remove(id);
        self.history.remove(id);
        self.ohlc.remove(id);
        self.bar_backed.remove(id);
        self.last_bar_ts.remove(id);
        self.signalled_bar.remove(id);
        self.ai.remove(id);
        self.books.remove(id);
        self.llm_opinions.remove(id);
        self.actionable.remove(id);
        self.ref_prices.remove(id);
        self.forecasts.retain(|f| f.market_id != id);
        self.equity_seen.remove(id);
    }

    /// Add a market for `symbol` at the price Alpaca just quoted, or find the
    /// one there is. Returns its id. The price must be real: a market without
    /// one would be traded at a made-up number. With all places taken, the
    /// added share looked at longest ago makes room; `keep` names markets the
    /// host knows are needed (price alarms).
    pub fn add_equity_market(&mut self, symbol: &str, price: f64, change24h: f64, keep: &[String]) -> Result<String, String> {
        let symbol = symbol.trim().to_ascii_uppercase();
        if !valid_ticker(&symbol) {
            return Err(format!("\"{symbol}\" is not a US ticker"));
        }
        let id = format!("alpaca:{symbol}");
        if self.touch_equity(&id) {
            return Ok(id);
        }
        if !(price.is_finite() && price > 0.0) {
            return Err(format!("Alpaca has no price for {symbol} just now"));
        }
        if self.added_equities().len() >= MAX_ADDED {
            let Some(old) = self.equity_to_drop(keep) else {
                return Err(format!(
                    "All {MAX_ADDED} places for added shares are in use by positions, orders, alarms, autopilots, auto plans or strategies. Close or remove one of those, then try again."
                ));
            };
            self.drop_equity(&old);
            let gone = old.trim_start_matches("alpaca:").to_string();
            self.log(JournalKind::System, format!("{gone} taken off the list to make room for {symbol}"), None, Some(old));
        }
        let now = self.now();
        let id = self.push_equity(&symbol, price, if change24h.is_finite() { change24h } else { 0.0 }, now);
        self.equity_seen.insert(id.clone(), now);
        self.log(JournalKind::System, format!("{symbol} added from the search"), None, Some(id.clone()));
        Ok(id)
    }

    /// The shares added before a restart, back as markets. Their saved prices
    /// follow (with their own time, so a stale one stays stale), and so does
    /// any market a saved position needs.
    pub(super) fn restore_equities(&mut self, saved: &[String], positions: &[String]) {
        let wanted = saved.iter().cloned().chain(positions.iter().filter_map(|id| id.strip_prefix("alpaca:").map(str::to_string)));
        for symbol in wanted {
            let id = format!("alpaca:{symbol}");
            if valid_ticker(&symbol) && !self.markets.iter().any(|m| m.id == id) {
                // Time 0: no trade on it before a fresh quote came.
                self.push_equity(&symbol, 0.0, 0.0, 0);
                self.real_ids.remove(&id);
                self.sim.insert(id, SimParam { drift: 0.0, vol: 0.0, base: 0.0 });
            }
        }
    }
}
