//! What an order by hand pays at each exchange.
//!
//! Two sources, in this order: the account's own fee tier, which every
//! exchange here names through a read-only call, and else the lowest tier of
//! the exchange's own fee page as read on the date below. These numbers serve
//! the order window only. Paper books, the lab and its pre-registrations keep
//! the cost model of `config/costs.json`, whose rates stay as they were
//! registered.

use super::super::{num, sign, ConnectorError, FeeRates};
use super::{CexConnector, Exchange};
use serde_json::Value;

/// The lowest tier of one exchange, without discounts, as its own page said.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ListedFee {
    pub exchange: Exchange,
    /// Fractions of the order's value: 0.004 is 0.40 %.
    pub maker: f64,
    pub taker: f64,
    /// When the page was read.
    pub checked: &'static str,
    pub source: &'static str,
}

/// Read on 2026-12-28. Kraken's tiers changed on 2026-07-09, Coinbase's on
/// 2026-09-16 (its intro tier for the EU, the UK and Canada; the US pays 0.50
/// and 0.90 %). Bybit is the global site the connector talks to (Bybit EU
/// charges 0.25 % both ways). OKX is its regular user with a spot and
/// derivatives account, the same in Europe.
pub const LISTED: [ListedFee; 6] = [
    ListedFee { exchange: Exchange::Kraken, maker: 0.0040, taker: 0.0080, checked: "2026-12-28", source: "https://www.kraken.com/pro/fees" },
    ListedFee {
        exchange: Exchange::Coinbase,
        maker: 0.0025,
        taker: 0.0050,
        checked: "2026-12-28",
        source: "https://www.coinbase.com/blog/were-lowering-fees-for-many-active-traders-on-coinbase-advanced",
    },
    ListedFee { exchange: Exchange::Binance, maker: 0.0010, taker: 0.0010, checked: "2026-12-28", source: "https://www.binance.com/en/fee/trading" },
    ListedFee {
        exchange: Exchange::Bybit,
        maker: 0.0010,
        taker: 0.0010,
        checked: "2026-12-28",
        source: "https://www.bybit.com/en/help-center/article/Trading-Fee-Structure",
    },
    ListedFee { exchange: Exchange::Okx, maker: 0.0008, taker: 0.0010, checked: "2026-12-28", source: "https://www.okx.com/fees" },
    ListedFee { exchange: Exchange::Bitvavo, maker: 0.0015, taker: 0.0025, checked: "2026-12-28", source: "https://bitvavo.com/en/fees" },
];

pub fn listed(exchange: Exchange) -> ListedFee {
    LISTED.iter().copied().find(|f| f.exchange == exchange).unwrap_or(LISTED[0])
}

/// A rate that can be a fee at all: from 0 to 5 %.
fn rate(v: Option<f64>) -> Option<f64> {
    v.filter(|r| r.is_finite() && (0.0..=0.05).contains(r))
}

fn pair(maker: Option<f64>, taker: Option<f64>) -> Option<FeeRates> {
    Some(FeeRates { maker: rate(maker)?, taker: rate(taker)? })
}

/// Coinbase `GET /transaction_summary`: `fee_tier.maker_fee_rate`, fractions.
pub(super) fn coinbase(v: &Value) -> Option<FeeRates> {
    let t = v.get("fee_tier")?;
    pair(num(t.get("maker_fee_rate")), num(t.get("taker_fee_rate")))
}

/// Kraken `TradeVolume` with the pair: `fees.<pair>.fee` and
/// `fees_maker.<pair>.fee`, in percent ("0.4000" is 0.40 %).
pub(super) fn kraken(v: &Value) -> Option<FeeRates> {
    let first = |k: &str| v.get(k)?.as_object()?.values().next()?.get("fee").and_then(|f| num(Some(f))).map(|p| p / 100.0);
    let taker = first("fees")?;
    // A pair without a maker rate charges the taker rate both ways.
    pair(first("fees_maker").or(Some(taker)), Some(taker))
}

/// Binance `GET /sapi/v1/asset/tradeFee?symbol=`: a list, fractions.
pub(super) fn binance(v: &Value) -> Option<FeeRates> {
    let f = v.as_array()?.first()?;
    pair(num(f.get("makerCommission")), num(f.get("takerCommission")))
}

/// Bybit `GET /v5/account/fee-rate?category=spot&symbol=`: fractions.
pub(super) fn bybit(v: &Value) -> Option<FeeRates> {
    let f = v.get("list")?.as_array()?.first()?;
    pair(num(f.get("makerFeeRate")), num(f.get("takerFeeRate")))
}

/// OKX `GET /api/v5/account/trade-fee?instType=SPOT&instId=`: fractions with
/// the sign turned round, a fee paid is negative and a rebate positive.
pub(super) fn okx(v: &Value) -> Option<FeeRates> {
    let f = v.as_array()?.first()?;
    let paid = |k: &str| num(f.get(k)).map(|x| -x);
    pair(paid("maker"), paid("taker"))
}

/// Bitvavo `GET /v2/account/fees?market=`: fractions.
pub(super) fn bitvavo(v: &Value) -> Option<FeeRates> {
    let f = v.get("fees").unwrap_or(v);
    pair(num(f.get("maker")), num(f.get("taker")))
}

/// The account's own fees on one pair, by a read-only call. `None` when the
/// answer names none.
pub(super) async fn account(c: &CexConnector, symbol: &str) -> Result<Option<FeeRates>, ConnectorError> {
    let s = c.exchange.symbol(symbol);
    Ok(match c.exchange {
        Exchange::Kraken => kraken(&super::kraken::trade_volume(c, &s).await?),
        Exchange::Coinbase => coinbase(&super::coinbase::transaction_summary(c).await?),
        Exchange::Binance => binance(&super::binance::trade_fee(c, &s).await?),
        Exchange::Bybit => bybit(&super::bybit::fee_rate(c, &s).await?),
        Exchange::Okx => okx(&super::okx::trade_fee(c, &sign::urlencode(&s)).await?),
        Exchange::Bitvavo => bitvavo(&super::bitvavo::market_fees(c, &sign::urlencode(&s)).await?),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_exchange_has_its_lowest_tier_with_a_source() {
        for ex in [Exchange::Kraken, Exchange::Coinbase, Exchange::Binance, Exchange::Bybit, Exchange::Okx, Exchange::Bitvavo] {
            let f = listed(ex);
            assert_eq!(f.exchange, ex);
            assert!(f.maker > 0.0 && f.maker <= f.taker && f.taker < 0.01, "{f:?}");
            assert!(f.source.starts_with("https://") && f.checked.len() == 10, "{f:?}");
        }
        // Kraken's tier 1 since 2026-07-09, not the 0.25 / 0.40 % of before.
        assert_eq!((listed(Exchange::Kraken).maker, listed(Exchange::Kraken).taker), (0.004, 0.008));
    }

    /// The answers as each exchange's documents show them.
    #[test]
    fn the_accounts_own_fees_are_read_in_every_unit() {
        let r = |m: f64, t: f64| Some(FeeRates { maker: m, taker: t });
        assert_eq!(coinbase(&serde_json::json!({"fee_tier": {"pricing_tier": "Intro", "maker_fee_rate": "0.0025", "taker_fee_rate": "0.005"}})), r(0.0025, 0.005));
        let k = serde_json::json!({"currency": "ZUSD", "volume": "0", "fees": {"XXBTZUSD": {"fee": "0.8000"}}, "fees_maker": {"XXBTZUSD": {"fee": "0.4000"}}});
        assert_eq!(kraken(&k), r(0.004, 0.008), "Kraken says percent");
        assert_eq!(binance(&serde_json::json!([{"symbol": "BTCUSDT", "makerCommission": "0.001", "takerCommission": "0.001"}])), r(0.001, 0.001));
        assert_eq!(bybit(&serde_json::json!({"list": [{"symbol": "BTCUSDT", "takerFeeRate": "0.001", "makerFeeRate": "0.001"}]})), r(0.001, 0.001));
        assert_eq!(okx(&serde_json::json!([{"instType": "SPOT", "maker": "-0.0008", "taker": "-0.001"}])), r(0.0008, 0.001), "OKX turns the sign");
        assert_eq!(bitvavo(&serde_json::json!({"tier": 0, "volume": "0.00", "maker": "0.0015", "taker": "0.0025"})), r(0.0015, 0.0025));
        assert_eq!(bitvavo(&serde_json::json!({"fees": {"maker": "0.0015", "taker": "0.0025"}})), r(0.0015, 0.0025));
        assert_eq!(coinbase(&serde_json::json!({})), None, "nothing named is nothing known");
        assert_eq!(okx(&serde_json::json!([{"maker": "0.0002", "taker": "-0.001"}])), None, "a rebate is no fee this window shows");
        assert_eq!(bybit(&serde_json::json!({"list": [{"takerFeeRate": "1.5", "makerFeeRate": "0.001"}]})), None, "150 % is no fee");
    }
}
