//! US shares picked by hand: a market for a stock or ETF outside the seeded
//! universe ([`crate::marketdata::equity_symbols`]), added when someone finds
//! it in the search and wants to see or trade it. Kept across a restart, and
//! read by the quote and candle refresh like the seeded ones.

use super::{Engine, JournalKind, Market, MarketKind, SimParam};
use crate::connectors::Venue;

/// The most shares added by hand. Every one is a symbol more in each quote
/// and candle request.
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

    /// Add a market for `symbol` at the price Alpaca just quoted, or find the
    /// one there is. Returns its id. The price must be real: a market without
    /// one would be traded at a made-up number.
    pub fn add_equity_market(&mut self, symbol: &str, price: f64, change24h: f64) -> Result<String, String> {
        let symbol = symbol.trim().to_ascii_uppercase();
        if !valid_ticker(&symbol) {
            return Err(format!("\"{symbol}\" is not a US ticker"));
        }
        let id = format!("alpaca:{symbol}");
        if self.markets.iter().any(|m| m.id == id) {
            return Ok(id);
        }
        if !(price.is_finite() && price > 0.0) {
            return Err(format!("Alpaca has no price for {symbol} just now"));
        }
        if self.added_equities().len() >= MAX_ADDED {
            return Err(format!("at most {MAX_ADDED} shares can be added; remove one you no longer follow"));
        }
        let now = self.now();
        let id = self.push_equity(&symbol, price, if change24h.is_finite() { change24h } else { 0.0 }, now);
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
