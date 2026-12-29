//! Centralised crypto exchanges — the `Venue::Crypto` execution layer.
//!
//! Chartaurus's crypto markets are exchange-agnostic (`crypto:BTC/USD`). Which
//! exchange actually *executes* is a user setting, so a strategy proven on
//! Kraken can be pointed at Binance without touching the strategy.
//!
//! Every venue here speaks plain REST and signs each private request (see
//! [`super::sign`]): five with an HMAC over a canonical string, Coinbase with
//! a per-request ES256 JWT. They differ in three places, and those three
//! places are all this module has to normalise:
//!
//! | | symbol | market-buy size unit | order id |
//! |---|---|---|---|
//! | Kraken   | `XBTUSD`   | base | `txid` |
//! | Binance  | `BTCUSDT`  | base (`quantity`) | `orderId` |
//! | Bybit    | `BTCUSDT`  | quote *unless* `marketUnit=baseCoin` | `orderId` |
//! | OKX      | `BTC-USDT` | quote *unless* `tgtCcy=base_ccy` | `ordId` |
//! | Coinbase | `BTC-USD`  | base (`base_size`) | `order_id` |
//! | Bitvavo  | `BTC-EUR`  | base (`amount`) | `orderId` |
//!
//! That "market-buy size unit" column is the classic way to spend 10× what you
//! meant to, so each adapter pins it to the base currency explicitly.
//!
//! **Scope:** spot only. Grant the API key *trade* permission — never withdrawal.

mod binance;
mod bitvavo;
mod bybit;
mod coinbase;
pub mod fees;
mod kraken;
mod okx;
mod rights;

/// Kraken's lot decimals and minimum volume per pair, and its minimum order
/// value: what a sale there can and cannot be (see `kraken::PAIRS`).
pub use kraken::{pair_limits as kraken_pair_limits, COST_MIN_USD as KRAKEN_COST_MIN_USD};

use super::{
    num, Balance, BrokerOrder, BrokerPosition, ConnectorError, Environment, FeeRates, KeyRights, MarketConnector, OrderRequest, SizeRules, Venue,
};
use async_trait::async_trait;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

/// Every exchange Chartaurus knows how to route to.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Exchange {
    Kraken,
    Binance,
    Bybit,
    Okx,
    /// Coinbase Advanced Trade. Authenticates with a CDP API key (a key name
    /// plus an EC private key) and an ES256 JWT per request rather than an
    /// HMAC; see `coinbase.rs`.
    Coinbase,
    /// The Dutch exchange: everything in euros, dollars only as USDC and only
    /// for a few coins; see `bitvavo.rs`.
    Bitvavo,
}

impl Exchange {
    pub const ALL: [Exchange; 6] = [
        Exchange::Kraken,
        Exchange::Binance,
        Exchange::Bybit,
        Exchange::Okx,
        Exchange::Coinbase,
        Exchange::Bitvavo,
    ];

    pub fn id(self) -> &'static str {
        match self {
            Exchange::Kraken => "kraken",
            Exchange::Binance => "binance",
            Exchange::Bybit => "bybit",
            Exchange::Okx => "okx",
            Exchange::Coinbase => "coinbase",
            Exchange::Bitvavo => "bitvavo",
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Exchange::Kraken => "Kraken",
            Exchange::Binance => "Binance",
            Exchange::Bybit => "Bybit",
            Exchange::Okx => "OKX",
            Exchange::Coinbase => "Coinbase Advanced",
            Exchange::Bitvavo => "Bitvavo",
        }
    }

    pub fn parse(s: &str) -> Option<Exchange> {
        Exchange::ALL.into_iter().find(|e| e.id() == s.trim().to_ascii_lowercase())
    }

    /// Venues that need a third credential besides key + secret.
    pub fn needs_passphrase(self) -> bool {
        matches!(self, Exchange::Okx)
    }

    /// Whether order routing is implemented for this venue. Every venue in the
    /// registry trades now; a future venue that is listed before its adapter
    /// exists returns false here and is refused by `creds_ok`.
    pub fn can_trade(self) -> bool {
        match self {
            Exchange::Kraken | Exchange::Binance | Exchange::Bybit | Exchange::Okx | Exchange::Coinbase | Exchange::Bitvavo => true,
        }
    }

    /// Whether this venue takes a stop and a target for the same coins over
    /// its API. Bybit and Bitvavo do it in their own apps only
    /// (<https://www.bybit.com/en/help-center/article/One-Cancels-the-Other-OCO-Orders>,
    /// <https://docs.bitvavo.com/docs/rest-api/create-order/>, read 2026-12-24).
    pub fn takes_targets(self) -> bool {
        !matches!(self, Exchange::Bybit | Exchange::Bitvavo)
    }

    /// What this venue calls the two credential fields, for the settings form.
    /// Coinbase's "key" is a key *name* and its "secret" a multi-line PEM.
    pub fn key_labels(self) -> (&'static str, &'static str) {
        match self {
            Exchange::Coinbase => ("API key name", "Private key (PEM)"),
            _ => ("API key", "API secret"),
        }
    }

    /// Plain-language instructions for creating a key with the right
    /// permissions on this venue, shown under its form.
    pub fn key_help(self) -> &'static str {
        match self {
            Exchange::Coinbase => {
                "Create the key at portal.cdp.coinbase.com under API Keys, as a Secret API key. Under \
                 Advanced settings choose ECDSA as the signature algorithm (Ed25519 keys do not work with \
                 Advanced Trade). Give it the View and Trade permissions and NOT Transfer, so it cannot move \
                 money off Coinbase, and add an IP allowlist with the address of the machine Chartaurus runs on. \
                 Paste the key name (organizations/.../apiKeys/...) and the whole private key, including the \
                 BEGIN and END lines."
            }
            Exchange::Okx => {
                "Create a trade-only API key with no withdrawal permission, bound to your IP, and enter the \
                 passphrase you chose for it."
            }
            // https://docs.bitvavo.com/docs/get-started/ and /docs/errors/
            Exchange::Bitvavo => {
                "Log in at bitvavo.com on a computer, open Settings, then API, and request a new API key. Allow \
                 \"View access\" and \"Trade digital assets\", nothing else: with \"Withdraw digital assets\" \
                 or \"Internal transfer\" the key alone could move your coins away, without a second code. \
                 Chartaurus cannot see what a Bitvavo key may do, so look twice. Restrict it to your own IP address."
            }
            _ => "Create a trade-only API key with no withdrawal permission, and restrict it to your IP address.",
        }
    }

    /// This venue's demo environment, or `None` when it has no self-service
    /// one Chartaurus can trade against. The research behind every row, with the
    /// doc each fact comes from, is in `docs/DEMO.md`.
    pub fn demo(self) -> Option<DemoEnv> {
        match self {
            // https://bybit-exchange.github.io/docs/v5/demo
            // "api-demo.bybit.com"; keys are created inside the Demo Trading
            // account (its own user id) on bybit.com; public data identical to
            // mainnet; "Basic trading rules are the same as real trading".
            Exchange::Bybit => Some(DemoEnv {
                base: "https://api-demo.bybit.com",
                real_prices: true,
                key_help: "Log in at bybit.com, switch to Demo Trading (top right, it is a separate account with \
                           its own user id), then avatar > API and create a key there. A key from your real \
                           account does not work on the demo host, and a demo key does not work on the real one.",
                note: "Mainnet prices and trading rules. Demo orders are kept for 7 days; top up virtual funds \
                       in the Demo Trading page.",
            }),
            // https://www.okx.com/docs-v5/en/#overview-demo-trading-services
            // Same REST host as production, plus `x-simulated-trading: 1`
            // and a key created under Trade > Demo Trading. A mismatched key
            // answers 50101 "APIKey does not match current environment".
            Exchange::Okx => Some(DemoEnv {
                base: OKX_HOST,
                real_prices: false,
                key_help: "Log in at okx.com, open Trade > Demo Trading > Personal Center > Demo Trading API and \
                           create a demo key with its own passphrase. Real-account keys are refused in demo mode \
                           (error 50101), and demo keys are refused on the real account.",
                note: "OKX runs its own demo matching engine. Prices follow the market, but OKX does not \
                       document whether its demo book has real depth: compare demo fills against the live book \
                       before trusting them.",
            }),
            // https://developers.binance.com/en/docs/products/spot/demo-mode/general-info
            // Spot Demo Mode, not the older Spot Testnet: "Demo Mode's prices
            // and order books are similar to the live exchange", and its
            // filters and limits are "exactly the same as the live exchange".
            Exchange::Binance => Some(DemoEnv {
                base: "https://demo-api.binance.com",
                real_prices: true,
                key_help: "Log in at binance.com, open Binance Demo Trading and create an API key on its API Key \
                           Management page. Not a Spot Testnet key (testnet.binance.vision): the testnet has its \
                           own unrelated prices and is not what Chartaurus's demo route uses.",
                note: "Spot Demo Mode: prices and books similar to the live exchange, same filters and limits, \
                       balance resettable from the UI. Binance warns that realistic is not real.",
            }),
            // Kraken spot UAT exists only on request through an account
            // manager; the self-service sandbox (demo-futures.kraken.com) is
            // futures only. https://docs.kraken.com/home/guides/quickstart
            Exchange::Kraken => None,
            // The Advanced Trade sandbox answers with "static and
            // pre-defined" responses: no fills worth booking.
            // https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/sandbox
            Exchange::Coinbase => None,
            // The documents name a test system for the FIX interface only.
            // https://docs.bitvavo.com/docs/get-started/
            Exchange::Bitvavo => None,
        }
    }

    /// Why this venue has no demo route, in one sentence for the UI.
    pub fn no_demo_reason(self) -> &'static str {
        match self {
            Exchange::Kraken => {
                "Kraken has no self-service spot demo: its spot test environment is given out on request by an \
                 account manager, and the public sandbox is futures only."
            }
            Exchange::Coinbase => {
                "Coinbase's Advanced Trade sandbox returns fixed, pre-defined responses, so there is no fill in \
                 it worth analysing."
            }
            Exchange::Bitvavo => {
                "Bitvavo has no demo account for its trading interface. Practise with Chartaurus's own practice money \
                 first; it can be counted in euros too."
            }
            _ => "",
        }
    }

    /// The quote asset Chartaurus's `…/USD` markets map to here. Binance and Bybit
    /// have no USD spot book for most pairs; USDT is the liquid equivalent.
    fn usd_quote(self) -> &'static str {
        match self {
            Exchange::Kraken | Exchange::Coinbase => "USD",
            Exchange::Binance | Exchange::Bybit | Exchange::Okx => "USDT",
            Exchange::Bitvavo => "USDC",
        }
    }

    /// The (base, quote) assets of a Chartaurus pair as this venue names them:
    /// `BTC/USD` on Bybit is (`BTC`, `USDT`).
    pub(crate) fn assets(self, pair: &str) -> (String, String) {
        let (base, quote) = split_pair(pair);
        let quote = if quote == "USD" { self.usd_quote().to_string() } else { quote };
        (base, quote)
    }

    /// Map `BTC/USD` onto this venue's symbol.
    pub fn symbol(self, pair: &str) -> String {
        let (base, quote) = split_pair(pair);
        let quote = if quote == "USD" { self.usd_quote() } else { quote.as_str() };
        match self {
            // Kraken still calls Bitcoin XBT.
            Exchange::Kraken => format!("{}{quote}", if base == "BTC" { "XBT" } else { base.as_str() }),
            Exchange::Binance | Exchange::Bybit => format!("{base}{quote}"),
            Exchange::Okx | Exchange::Coinbase | Exchange::Bitvavo => format!("{base}-{quote}"),
        }
    }
}

/// OKX's REST host. Production and demo share it; the demo world is chosen by
/// the `x-simulated-trading: 1` header and a demo key. OKX's overview now also
/// lists `https://openapi.okx.com` for both; `www.okx.com` is the host this
/// connector has always used and still serves the v5 API.
pub(crate) const OKX_HOST: &str = "https://www.okx.com";

/// OKX's REST host for accounts of the European Economic Area, live and demo.
/// A key made there does not exist on [`OKX_HOST`], and the other way round
/// (<https://my.okx.com/docs-v5/en/>, read 2026-12-23).
pub(crate) const OKX_HOST_EEA: &str = "https://eea.okx.com";

static OKX_EEA: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// Which OKX site the user's account belongs to. Set by the host from its
/// settings (`okxRegion` in the vault, `PYTHIA_OKX_REGION` on the server);
/// a person has one, so it holds for every OKX connector.
pub fn set_okx_eea(eea: bool) {
    OKX_EEA.store(eea, std::sync::atomic::Ordering::Relaxed);
}

/// `eea`, `eu` or `europe` name the EEA site; anything else the global one.
pub fn okx_region_is_eea(region: &str) -> bool {
    matches!(region.trim().to_ascii_lowercase().as_str(), "eea" | "eu" | "europe")
}

fn okx_host(eea: bool) -> &'static str {
    if eea {
        OKX_HOST_EEA
    } else {
        OKX_HOST
    }
}

/// One venue's demo environment.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct DemoEnv {
    /// REST base URL for the demo world.
    pub base: &'static str,
    /// Whether the venue documents that demo orders trade on real market
    /// prices. `false` means "own demo book, or not documented": demo fills
    /// there say something about the API path and little about the price.
    pub real_prices: bool,
    /// How to get a demo key, in plain language.
    pub key_help: &'static str,
    /// Known differences from the live venue.
    pub note: &'static str,
}

#[cfg(all(feature = "mock-venue", not(debug_assertions)))]
compile_error!("mock-venue is for trying an exchange on a developer's machine and never goes into a release");

/// The local stand-ins (`scripts/mock-bybit.mjs` for Bybit's demo account,
/// `scripts/mock-bitvavo.mjs` for Bitvavo, which has none), read once. Only an
/// address on this machine counts. A variable that is set but wrong leads to a
/// closed port, never to the real exchange.
#[cfg(feature = "mock-venue")]
fn mock_host(exchange: Exchange, env: Environment) -> Option<&'static str> {
    static BYBIT: OnceLock<Option<String>> = OnceLock::new();
    static BITVAVO: OnceLock<Option<String>> = OnceLock::new();
    let (cell, name) = match (exchange, env) {
        (Exchange::Bybit, Environment::Demo) => (&BYBIT, "PYTHIA_MOCK_BYBIT"),
        (Exchange::Bitvavo, Environment::Live) => (&BITVAVO, "PYTHIA_MOCK_BITVAVO"),
        _ => return None,
    };
    cell.get_or_init(|| std::env::var(name).ok().map(mock_address)).as_deref()
}

#[cfg(feature = "mock-venue")]
fn mock_address(host: String) -> String {
    if host.strip_prefix("http://127.0.0.1:").is_some_and(|p| p.parse::<u16>().is_ok()) {
        return host;
    }
    tracing::error!("the stand-in must be http://127.0.0.1:PORT, not {host}: nothing is sent");
    "http://127.0.0.1:1".into()
}

/// The fees of one order, sorted by the asset the venue charged them in.
///
/// Spot venues do not all charge in dollars. On a buy, Bybit, OKX and Binance
/// take the fee out of the coin bought (each adapter cites the doc), so the
/// account receives less coin than the fill size. Booking the fee as dollars
/// and the gross size as the position made fees look near zero and left the
/// book holding coins the account never had; the exit for them would then be
/// refused, again and again. Every adapter therefore folds its fee fields
/// through here: a fee in the quote currency (or a dollar stablecoin) is
/// money, a fee in the base coin is coins kept from the fill and is valued at
/// the fill price, and a fee in any other asset is passed on unpriced. So are
/// dollars on a euro pair and euros on a dollar pair: they are not the same.
#[derive(Debug, Clone, Default, PartialEq)]
pub(crate) struct FeeSplit {
    /// Fees charged in the quote currency or a dollar stablecoin.
    pub quote: f64,
    /// Fees charged in the base coin, in coins.
    pub base: f64,
    /// Fees in another asset, as (asset, amount).
    pub unpriced: Vec<(String, f64)>,
}

impl FeeSplit {
    /// Sort fee legs `(asset, amount paid)` for an order on `base`/`quote`
    /// (as the venue names them). Zero legs are skipped.
    pub(crate) fn fold<S: AsRef<str>>(legs: impl IntoIterator<Item = (S, f64)>, base: &str, quote: &str) -> Self {
        let base = normalize_asset(base);
        let quote = normalize_asset(quote);
        let mut out = FeeSplit::default();
        for (asset, amount) in legs {
            if amount == 0.0 || !amount.is_finite() {
                continue;
            }
            let a = normalize_asset(asset.as_ref());
            if a == base {
                out.base += amount;
            } else if a == quote || quote != "EUR" && a != "EUR" && is_fiat(&a) {
                out.quote += amount;
            } else if let Some(u) = out.unpriced.iter_mut().find(|u| u.0 == a) {
                u.1 += amount;
            } else {
                out.unpriced.push((a, amount));
            }
        }
        out
    }

    /// Write the fees onto an order report: `fee` is the quote fee plus the
    /// coin fee at the order's average fill price, `fee_base` the coins.
    pub(crate) fn apply(self, order: &mut BrokerOrder) {
        order.fee = self.quote + self.base * order.avg_price.unwrap_or(0.0);
        order.fee_base = self.base;
        order.fee_unpriced = self.unpriced;
    }
}

/// Marks the id of a stop and a target that are two orders at the exchange.
/// Their ids follow, separated by colons.
const PAIR_ID: &str = "oco:";

/// The client id of such a pair ends in a `b`, so that a lookup knows where to
/// look: exchanges keep them in lists of their own.
fn is_pair_cid(cid: &str) -> bool {
    cid.ends_with('b')
}

const STEPS_TTL: Duration = Duration::from_secs(24 * 3600);

/// Best bid and ask in an exchange's ticker answer. `Ok(None)`: the exchange
/// says there is no such pair. Anything else it says is an error, so a pair is
/// never called missing because of a hiccup. The fields and the answers for an
/// unknown pair were read from the public endpoints on 2026-12-23.
fn read_quote(exchange: Exchange, v: &serde_json::Value) -> Result<Option<(f64, f64)>, ConnectorError> {
    let text = |p: &str| v.pointer(p).and_then(serde_json::Value::as_str).unwrap_or_default().to_string();
    let (bid, ask, missing) = match exchange {
        Exchange::Kraken => {
            let t = v.get("result").and_then(serde_json::Value::as_object).and_then(|r| r.values().next());
            let side = |k: &str| t.and_then(|t| t.get(k)?.get(0)?.as_str()).unwrap_or_default().to_string();
            (side("b"), side("a"), text("/error/0").contains("Unknown asset pair"))
        }
        Exchange::Binance => (text("/bidPrice"), text("/askPrice"), v["code"] == -1121),
        Exchange::Bybit => {
            let none = v["retCode"] == 10001 && text("/retMsg").to_lowercase().contains("not supported symbol");
            (text("/result/list/0/bid1Price"), text("/result/list/0/ask1Price"), none)
        }
        Exchange::Okx => (text("/data/0/bidPx"), text("/data/0/askPx"), v["code"] == "51001"),
        Exchange::Coinbase => (text("/pricebook/bids/0/price"), text("/pricebook/asks/0/price"), v["error"] == "NOT_FOUND"),
        Exchange::Bitvavo => (text("/bid"), text("/ask"), bitvavo::pair_missing(v)),
    };
    if missing {
        return Ok(None);
    }
    match (bid.parse::<f64>(), ask.parse::<f64>()) {
        (Ok(b), Ok(a)) if b > 0.0 && a >= b && a.is_finite() => Ok(Some((b, a))),
        _ => Err(ConnectorError::Network(format!("{} gave no price", exchange.label()))),
    }
}

/// The price step and the amount step of a pair, as the exchange writes them.
#[derive(Debug, Clone, PartialEq)]
struct Steps {
    price: String,
    qty: String,
    /// The smallest amount and the smallest value of an order, 0 where the
    /// list names none.
    least: (f64, f64),
}

impl Steps {
    /// Binance `exchangeInfo`
    /// (<https://developers.binance.com/docs/binance-spot-api-docs/filters>),
    /// Bybit `instruments-info`
    /// (<https://bybit-exchange.github.io/docs/v5/market/instrument>), OKX
    /// `public/instruments`
    /// (<https://www.okx.com/docs-v5/en/#public-data-rest-api-get-instruments>),
    /// Bitvavo `markets` (<https://docs.bitvavo.com/docs/rest-api/get-markets/>),
    /// which names the decimals of the amount instead of its step.
    fn read(exchange: Exchange, v: &serde_json::Value) -> Option<Steps> {
        let least = |v: Option<&serde_json::Value>| num(v).filter(|x| *x > 0.0).unwrap_or(0.0);
        let (price, qty, least) = match exchange {
            Exchange::Binance => {
                let filters = v.pointer("/symbols/0/filters")?.as_array()?;
                let of = |name: &str, field: &str| filters.iter().find(|f| f["filterType"] == name).and_then(|f| f.get(field)).cloned();
                // Older pairs call it `MIN_NOTIONAL`.
                let value = of("NOTIONAL", "minNotional").or_else(|| of("MIN_NOTIONAL", "minNotional"));
                (of("PRICE_FILTER", "tickSize")?, of("LOT_SIZE", "stepSize")?, (least(of("LOT_SIZE", "minQty").as_ref()), least(value.as_ref())))
            }
            Exchange::Bybit => {
                let i = v.pointer("/result/list/0")?;
                let lot = |f: &str| i.pointer(&format!("/lotSizeFilter/{f}"));
                (i.pointer("/priceFilter/tickSize")?.clone(), lot("basePrecision")?.clone(), (least(lot("minOrderQty")), least(lot("minOrderAmt"))))
            }
            Exchange::Okx => {
                let i = v.pointer("/data/0")?;
                (i.get("tickSz")?.clone(), i.get("lotSz")?.clone(), (least(i.get("minSz")), 0.0))
            }
            Exchange::Bitvavo => {
                let dp = v.get("quantityDecimals")?.as_u64().filter(|d| *d <= 18)? as usize;
                let of = |f: &str| least(v.get(f));
                let least = (of("minOrderInBaseAsset"), of("minOrderInQuoteAsset"));
                (v.get("tickSize")?.clone(), format!("{:.dp$}", 10f64.powi(-(dp as i32))).into(), least)
            }
            _ => return None,
        };
        let step = |v: serde_json::Value| v.as_str().filter(|s| s.parse::<f64>().is_ok_and(|x| x > 0.0)).map(str::to_string);
        Some(Steps { price: step(price)?, qty: step(qty)?, least })
    }
}

/// Split `BTC/USD` into (`BTC`, `USD`); a bare `BTC` is assumed USD-quoted.
fn split_pair(pair: &str) -> (String, String) {
    let up = pair.trim().to_ascii_uppercase();
    match up.split_once('/') {
        Some((b, q)) => (b.to_string(), q.to_string()),
        None => (up, "USD".to_string()),
    }
}

/// Public description of one exchange for the settings UI.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ExchangeInfo {
    pub id: &'static str,
    pub label: &'static str,
    pub needs_passphrase: bool,
    pub can_trade: bool,
    /// Whether credentials for it exist in the vault / env.
    pub configured: bool,
    /// Form labels for the key and secret fields.
    pub key_label: &'static str,
    pub secret_label: &'static str,
    /// The secret is a multi-line PEM block (Coinbase), so the form should
    /// offer a text area rather than a one-line password field.
    pub secret_multiline: bool,
    /// How to create a correctly scoped key, in plain language.
    pub key_help: &'static str,
    /// The venue has a demo environment Chartaurus can route to.
    pub demo_supported: bool,
    /// Demo keys for it exist in the vault / env. Stored apart from the live
    /// keys, in their own slot.
    pub demo_configured: bool,
    /// The venue documents that demo orders trade on real market prices.
    pub demo_real_prices: bool,
    /// Demo base URL, for the settings page to show where demo orders go.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub demo_base: Option<&'static str>,
    /// How to get a demo key, or why there is no demo route.
    pub demo_help: &'static str,
    /// Known differences between the demo and the live venue.
    pub demo_note: &'static str,
}

pub fn exchanges_with(configured: impl Fn(Exchange) -> bool) -> Vec<ExchangeInfo> {
    exchanges_with_demo(configured, |_| false)
}

/// [`exchanges_with`], also reporting which venues have demo keys.
pub fn exchanges_with_demo(
    configured: impl Fn(Exchange) -> bool,
    demo_configured: impl Fn(Exchange) -> bool,
) -> Vec<ExchangeInfo> {
    Exchange::ALL
        .into_iter()
        .map(|e| {
            let (key_label, secret_label) = e.key_labels();
            let demo = e.demo();
            ExchangeInfo {
                demo_supported: demo.is_some(),
                demo_configured: demo.is_some() && demo_configured(e),
                demo_real_prices: demo.is_some_and(|d| d.real_prices),
                demo_base: demo.map(|d| d.base),
                demo_help: demo.map_or(e.no_demo_reason(), |d| d.key_help),
                demo_note: demo.map_or("", |d| d.note),
                id: e.id(),
                label: e.label(),
                needs_passphrase: e.needs_passphrase(),
                can_trade: e.can_trade(),
                configured: configured(e),
                key_label,
                secret_label,
                secret_multiline: e == Exchange::Coinbase,
                key_help: e.key_help(),
            }
        })
        .collect()
}

/// Check a pasted credential set before it is stored, so a wrong paste is
/// caught on the settings page instead of at the first order. Only Coinbase
/// has a secret with structure worth checking (an EC private key); for the
/// HMAC venues any string is a well-formed secret. Errors never quote the key.
pub fn check_credentials(exchange: Exchange, key: &str, secret: &str) -> Result<(), String> {
    if exchange == Exchange::Coinbase {
        if key.trim().contains("BEGIN") {
            return Err("the key name field holds the private key; put the key name \
                        (organizations/.../apiKeys/...) there and the PEM block in the private key field"
                .into());
        }
        super::sign::cdp_signing_key(secret).map(|_| ())?;
    }
    Ok(())
}

/// One HTTP client for every exchange connector of the program. A connector
/// is built per order, and a client of its own would open a new connection,
/// with a new TLS handshake, for every one; this one keeps a connection per
/// host open between orders. A clone shares the same pool.
fn shared_http() -> reqwest::Client {
    static HTTP: OnceLock<reqwest::Client> = OnceLock::new();
    HTTP.get_or_init(|| {
        reqwest::Client::builder()
            .timeout(Duration::from_secs(15))
            .connect_timeout(Duration::from_secs(5))
            .tcp_nodelay(true)
            // Few hosts, few calls at once: a small pool, kept warm between
            // orders a few minutes apart.
            .pool_max_idle_per_host(2)
            .pool_idle_timeout(Duration::from_secs(300))
            .tcp_keepalive(Duration::from_secs(60))
            .build()
            .unwrap_or_default()
    })
    .clone()
}

/// The single `Venue::Crypto` connector, backed by whichever exchange the user
/// selected. Holds credentials for exactly one venue — swapping exchanges means
/// building a new connector, so a key can never be sent to the wrong host.
pub struct CexConnector {
    pub(crate) exchange: Exchange,
    pub(crate) key: String,
    pub(crate) secret: String,
    pub(crate) passphrase: String,
    /// Live or demo. Fixed at construction together with the keys, so the
    /// pairing of key and host cannot change under a running connector.
    pub(crate) env: Environment,
    pub(crate) http: reqwest::Client,
}

impl CexConnector {
    /// A connector for the venue's LIVE environment (real money).
    pub fn new(exchange: Exchange, key: String, secret: String, passphrase: String) -> Self {
        Self::with_env(exchange, key, secret, passphrase, Environment::Live)
    }

    /// A connector for one environment. The keys passed in must be the keys of
    /// that environment: the caller (`execution::Credentials`) keeps live and
    /// demo keys in separate slots and never crosses them.
    pub fn with_env(exchange: Exchange, key: String, secret: String, passphrase: String, env: Environment) -> Self {
        Self {
            exchange,
            key,
            secret,
            passphrase,
            env,
            http: shared_http(),
        }
    }

    pub fn env(&self) -> Environment {
        self.env
    }

    /// The REST base URL for this connector's venue and environment. `live`
    /// is the adapter's own production host. A demo connector on a venue with
    /// no demo environment has no base: `creds_ok` refuses it before any
    /// request is built, and the empty string here could not reach a host.
    pub(crate) fn base(&self, live: &'static str) -> &'static str {
        // OKX runs live and demo on one host per region.
        if self.exchange == Exchange::Okx {
            return okx_host(OKX_EEA.load(std::sync::atomic::Ordering::Relaxed));
        }
        #[cfg(feature = "mock-venue")]
        if let Some(host) = mock_host(self.exchange, self.env) {
            return host;
        }
        match self.env {
            Environment::Live => live,
            Environment::Demo => self.exchange.demo().map_or("", |d| d.base),
        }
    }

    /// Build from a vault/env field map: `exchange`, `key`, `secret`,
    /// `passphrase`. An unknown or missing exchange id defaults to Kraken, the
    /// venue the rest of Chartaurus already pulls prices from.
    pub fn from_fields(get: impl Fn(&str) -> Option<String>) -> Self {
        let exchange = get("exchange")
            .as_deref()
            .and_then(Exchange::parse)
            .unwrap_or(Exchange::Kraken);
        Self::new(
            exchange,
            get("key").unwrap_or_default(),
            get("secret").unwrap_or_default(),
            get("passphrase").unwrap_or_default(),
        )
    }

    pub fn exchange(&self) -> Exchange {
        self.exchange
    }

    /// Put the amount and the prices on the exchange's own steps. Binance,
    /// Bybit, OKX and Bitvavo refuse a number with more decimals than the pair has,
    /// and after a fee taken in the coin a position has all eight. The amount
    /// is rounded down, a limit away from the market, a stop down. Kraken and
    /// Coinbase round in their own files.
    async fn on_steps(&self, mut req: OrderRequest) -> Result<OrderRequest, ConnectorError> {
        if !matches!(self.exchange, Exchange::Binance | Exchange::Bybit | Exchange::Okx | Exchange::Bitvavo) {
            return Ok(req);
        }
        let symbol = self.exchange.symbol(&req.symbol);
        // Without the steps the exchange itself says what it does not take.
        let Some(s) = self.steps(&symbol).await? else { return Ok(req) };
        let on = |v: f64, step: &str, up: bool| coinbase::snap(v, step, up).parse::<f64>().ok().filter(|x| *x > 0.0);
        let Some(qty) = on(req.qty, &s.qty, false) else {
            return Err(ConnectorError::Preflight(format!(
                "{:.8} {} is below the smallest step of {} at {}",
                req.qty,
                req.symbol,
                s.qty,
                self.exchange.label()
            )));
        };
        req.qty = qty;
        req.limit_price = req.limit_price.map(|p| on(p, &s.price, req.side == super::Side::Sell).unwrap_or(p));
        req.stop_price = req.stop_price.map(|p| on(p, &s.price, false).unwrap_or(p));
        req.target_price = req.target_price.map(|p| on(p, &s.price, true).unwrap_or(p));
        Ok(req)
    }

    /// The steps of one pair, from the public instrument list, kept for a day.
    /// `None` when they cannot be read right now, an error when Bitvavo says
    /// that it has no such pair.
    async fn steps(&self, symbol: &str) -> Result<Option<Steps>, ConnectorError> {
        static CACHE: OnceLock<Mutex<HashMap<(Exchange, bool, String), (Instant, Steps)>>> = OnceLock::new();
        let cache = CACHE.get_or_init(Mutex::default);
        let key = (self.exchange, self.env.is_demo(), symbol.to_string());
        if let Some((at, s)) = cache.lock().unwrap().get(&key) {
            if at.elapsed() < STEPS_TTL {
                return Ok(Some(s.clone()));
            }
        }
        let url = match self.exchange {
            Exchange::Binance => binance::instrument_url(self, symbol),
            Exchange::Bybit => bybit::instrument_url(self, symbol),
            Exchange::Okx => okx::instrument_url(self, symbol),
            Exchange::Bitvavo => bitvavo::instrument_url(self, symbol),
            _ => return Ok(None),
        };
        let v = match self.send(self.http.get(url).timeout(Duration::from_secs(5)), "the instrument list").await {
            Ok(v) => v,
            Err(e) if self.exchange == Exchange::Bitvavo && bitvavo::no_market(&e) => {
                return Err(ConnectorError::Preflight(format!("Bitvavo has no pair {symbol}. It trades nearly every coin in euros only")));
            }
            Err(e) => {
                tracing::warn!("steps of {symbol} not read: {e}");
                return Ok(None);
            }
        };
        let s = Steps::read(self.exchange, &v);
        if let Some(s) = &s {
            cache.lock().unwrap().insert(key, (Instant::now(), s.clone()));
        }
        Ok(s)
    }

    fn creds_ok(&self) -> Result<(), ConnectorError> {
        if !self.exchange.can_trade() {
            return Err(ConnectorError::Unimplemented("order routing for this exchange"));
        }
        if self.env.is_demo() && self.exchange.demo().is_none() {
            return Err(ConnectorError::NotConfigured(format!(
                "{} has no demo environment Chartaurus can route to. {}",
                self.exchange.label(),
                self.exchange.no_demo_reason()
            )));
        }
        if self.key.trim().is_empty() || self.secret.trim().is_empty() {
            return Err(ConnectorError::NotConfigured(self.exchange.id().into()));
        }
        if self.exchange.needs_passphrase() && self.passphrase.trim().is_empty() {
            return Err(ConnectorError::NotConfigured(format!(
                "{} needs an API passphrase",
                self.exchange.label()
            )));
        }
        Ok(())
    }

    /// Read a response body, mapping HTTP-level failures. Exchange-level errors
    /// live *inside* a 200 body on most of these venues, so each adapter checks
    /// its own error field afterwards.
    pub(crate) async fn send(
        &self,
        rb: reqwest::RequestBuilder,
        what: &str,
    ) -> Result<serde_json::Value, ConnectorError> {
        let resp = rb.send().await.map_err(super::sent_or_not)?;
        let code = resp.status().as_u16();
        // An answer that broke off says nothing, least of all that an order
        // is not there: it is a lost answer.
        let body = resp
            .text()
            .await
            .map_err(|e| ConnectorError::Network(format!("{} answer to {what} broke off: {e}", self.exchange.label())))?;
        if !(200..300).contains(&code) {
            if let Some(e) = (self.exchange == Exchange::Bitvavo).then(|| bitvavo::refused(code, &body)).flatten() {
                return Err(e);
            }
            let parsed = serde_json::from_str::<serde_json::Value>(&body).ok();
            if parsed.as_ref().is_some_and(|v| not_sent(self.exchange, v)) {
                return Err(ConnectorError::NotSent(format!("{what} {code}: {}", body.trim())));
            }
            return Err(match code {
                401 | 403 => ConnectorError::Auth(format!("{} rejected the key on {what}", self.exchange.label())),
                // 418: Binance has banned the address for a while after too
                // many calls.
                418 | 429 => ConnectorError::NotSent(format!("{} rate limited on {what}", self.exchange.label())),
                408 | 500..=599 => ConnectorError::Network(format!("{} {code} on {what}", self.exchange.label())),
                _ if serde_json::from_str(&body).is_ok_and(|v| unsure(self.exchange, &v)) => {
                    ConnectorError::Network(format!("{what} {code}: {}", body.trim()))
                }
                _ => ConnectorError::Rejected(format!("{what} {code}: {}", body.trim())),
            });
        }
        // Every exchange here answers a call with JSON. An empty answer is
        // one that got lost on the way, never an empty result.
        if body.trim().is_empty() {
            return Err(ConnectorError::Network(format!("{} sent an empty answer to {what}", self.exchange.label())));
        }
        serde_json::from_str(&body).map_err(|e| ConnectorError::Network(format!("bad {what} payload: {e}")))
    }
}

/// A price as it is sent. It is on the pair's tick already (`on_steps`), so
/// nothing may be rounded off here: twelve places hold the finest tick of any
/// coin traded here, where eight rounded a PEPE price to the nearest place and
/// a buy could pay more than the user entered.
///
/// The shortest text that reads back as the same number comes first: twelve
/// fixed places print the binary noise of a large price, 48103.41 went out as
/// 48103.410000000003, and an exchange on a 0.01 tick turns that down. Only a
/// sum like 0.1 + 0.2, whose shortest text is longer, is cut to twelve places.
pub(crate) fn price_text(p: f64) -> String {
    let short = p.to_string();
    match short.split_once('.') {
        Some((_, places)) if places.len() > 12 => super::sign::trim_decimals(p, 12),
        _ => short,
    }
}

/// The exchange turned the call away before looking at it: our clock is out of
/// its window, or we called too often. Nothing was carried out, so this is no
/// refusal of an order or of a key, and the same call may go again later.
///
/// Binance (<https://developers.binance.com/docs/binance-spot-api-docs/errors>):
/// -1021 timestamp outside the receive window, -1003 too many requests. Bybit
/// (<https://bybit-exchange.github.io/docs/v5/error>): 10002 time outside the
/// receive window, 10006 too many visits. OKX
/// (<https://www.okx.com/docs-v5/en/#error-code>): 50102 timestamp expired,
/// 50011 rate limit reached.
pub(crate) fn not_sent(exchange: Exchange, v: &serde_json::Value) -> bool {
    let int = |k: &str| v.get(k).and_then(serde_json::Value::as_i64);
    match exchange {
        Exchange::Binance => matches!(int("code"), Some(-1021 | -1003)),
        Exchange::Bybit => matches!(int("retCode"), Some(10002 | 10006)),
        Exchange::Okx => {
            let inner = v.get("data").and_then(|d| d.get(0)).and_then(|d| d.get("sCode"));
            [v.get("code"), inner].into_iter().flatten().any(|c| matches!(c.as_str(), Some("50102" | "50011")))
        }
        _ => false,
    }
}

/// The exchange answered, and its answer says that it does not know whether it
/// carried the request out. For an order that is a lost answer, not a refusal:
/// it has to be looked up.
///
/// Binance (<https://developers.binance.com/docs/binance-spot-api-docs/errors>):
/// -1006 and -1007 say "execution status unknown", -1000 and -1001 are its own
/// failures. Bybit (<https://bybit-exchange.github.io/docs/v5/error>): 10000
/// server timeout, 10016 internal error. OKX
/// (<https://www.okx.com/docs-v5/en/#error-code>): 50004 timeout, "does not
/// mean that the request was successful or failed", 50001 and 50026 system
/// errors, 51149 order timed out.
pub(crate) fn unsure(exchange: Exchange, v: &serde_json::Value) -> bool {
    let int = |k: &str| v.get(k).and_then(serde_json::Value::as_i64);
    match exchange {
        Exchange::Binance => matches!(int("code"), Some(-1000 | -1001 | -1006 | -1007)),
        Exchange::Bybit => matches!(int("retCode"), Some(10000 | 10016)),
        Exchange::Okx => {
            let inner = v.get("data").and_then(|d| d.get(0)).and_then(|d| d.get("sCode"));
            [v.get("code"), inner].into_iter().flatten().any(|c| matches!(c.as_str(), Some("50001" | "50004" | "50026" | "51149")))
        }
        _ => false,
    }
}

#[async_trait]
impl MarketConnector for CexConnector {
    fn venue(&self) -> Venue {
        Venue::Crypto
    }

    fn is_live_ready(&self) -> bool {
        self.creds_ok().is_ok()
    }

    fn label(&self) -> String {
        match self.env {
            Environment::Live => self.exchange.label().to_string(),
            Environment::Demo => format!("{} (demo)", self.exchange.label()),
        }
    }

    /// Spot lot sizes differ per pair and per venue; 8 decimals is inside every
    /// one of them, and dust below 1e-8 is not an order.
    fn round_qty(&self, qty: f64, _symbol: &str) -> f64 {
        let r = (qty * 1e8).trunc() / 1e8;
        if r < 1e-8 {
            0.0
        } else {
            r
        }
    }

    async fn verify(&self) -> Result<String, ConnectorError> {
        self.creds_ok()?;
        let bal = self.balances().await?;
        if self.exchange == Exchange::Bitvavo {
            return Ok(bitvavo::summary(self, &bal).await);
        }
        let usd: f64 = bal.iter().filter_map(|b| b.usd_value).sum();
        let mut summary = format!("{} · {} assets · ≈${usd:.2} priced", self.label(), bal.len());
        // Coinbase publishes the account's fee tier; show it, since it decides
        // whether a strategy's edge survives the fees there.
        if self.exchange == Exchange::Coinbase {
            if let Some((tier, maker, taker)) = coinbase::fee_tier(self).await {
                let tier = if tier.is_empty() { String::new() } else { format!("{tier}, ") };
                summary.push_str(&format!(
                    " · fee tier {tier}maker {:.2} % / taker {:.2} %",
                    maker * 100.0,
                    taker * 100.0
                ));
            }
        }
        Ok(summary)
    }

    async fn preflight(&self, req: &OrderRequest) -> Result<(), ConnectorError> {
        self.creds_ok()?;
        // Coinbase publishes its lot rules (minimum size, step, minimum order
        // value, halted books); refuse what it would refuse before sending.
        if self.exchange == Exchange::Coinbase {
            coinbase::preflight(self, req).await?;
        }
        // Spot cannot go short: selling what you do not hold is not an order,
        // it is a rejection with extra steps.
        if req.side == super::Side::Sell {
            let base = split_pair(&req.symbol).0;
            let held = self
                .balances()
                .await?
                .into_iter()
                .find(|b| b.asset.eq_ignore_ascii_case(&base))
                .map(|b| b.free)
                .unwrap_or(0.0);
            if req.qty > held + 1e-12 {
                return Err(ConnectorError::Preflight(format!(
                    "spot sell of {:.8} {base} but only {:.8} free on {} — spot cannot short",
                    req.qty,
                    held,
                    self.exchange.label()
                )));
            }
        }
        Ok(())
    }

    fn takes_stops(&self) -> bool {
        true
    }

    fn takes_targets(&self) -> bool {
        self.exchange.takes_targets()
    }

    async fn submit_order(&self, req: OrderRequest) -> Result<BrokerOrder, ConnectorError> {
        self.creds_ok()?;
        if req.stop_price.is_some() && req.side != super::Side::Sell {
            return Err(ConnectorError::Preflight("only a stop that sells can rest at the exchange".into()));
        }
        if req.target_price.is_some() && !(req.stop_price.is_some() && self.takes_targets()) {
            return Err(ConnectorError::Preflight(format!("{} takes no target together with a stop", self.exchange.label())));
        }
        let req = self.on_steps(req).await?;
        match self.exchange {
            Exchange::Kraken => kraken::submit(self, req).await,
            Exchange::Binance => binance::submit(self, req).await,
            Exchange::Bybit => bybit::submit(self, req).await,
            Exchange::Okx => okx::submit(self, req).await,
            Exchange::Coinbase => coinbase::submit(self, req).await,
            Exchange::Bitvavo => bitvavo::submit(self, req).await,
        }
    }

    async fn order_status(&self, broker_id: &str, symbol: &str) -> Result<BrokerOrder, ConnectorError> {
        self.creds_ok()?;
        let venue_symbol = self.exchange.symbol(symbol);
        // The pair's assets, so each adapter can tell a fee taken in the coin
        // from one taken in the quote currency.
        let (base, quote) = self.exchange.assets(symbol);
        match self.exchange {
            Exchange::Kraken => kraken::status(self, broker_id).await,
            Exchange::Binance => binance::status(self, broker_id, &venue_symbol, &base, &quote).await,
            Exchange::Bybit => bybit::status(self, broker_id, &venue_symbol, &base, &quote).await,
            Exchange::Okx => okx::status(self, broker_id, &venue_symbol, &base, &quote).await,
            Exchange::Coinbase => coinbase::status(self, broker_id).await,
            Exchange::Bitvavo => bitvavo::status(self, broker_id, &venue_symbol, &base, &quote).await,
        }
    }

    async fn order_by_client_id(&self, client_order_id: &str, symbol: &str) -> Result<Option<BrokerOrder>, ConnectorError> {
        self.creds_ok()?;
        let venue_symbol = self.exchange.symbol(symbol);
        let (base, quote) = self.exchange.assets(symbol);
        match self.exchange {
            Exchange::Bybit => bybit::by_client_id(self, client_order_id, &venue_symbol, &base, &quote).await,
            Exchange::Okx => okx::by_client_id(self, client_order_id, &venue_symbol, &base, &quote).await,
            Exchange::Binance => binance::by_client_id(self, client_order_id, &venue_symbol, &base, &quote).await,
            Exchange::Kraken => kraken::by_client_id(self, client_order_id).await,
            Exchange::Coinbase => coinbase::by_client_id(self, client_order_id, &venue_symbol).await,
            Exchange::Bitvavo => bitvavo::by_client_id(self, client_order_id, &venue_symbol, &base, &quote).await,
        }
    }

    async fn quote(&self, symbol: &str) -> Result<Option<(f64, f64)>, ConnectorError> {
        let pair = self.exchange.symbol(symbol);
        let url = match self.exchange {
            Exchange::Kraken => kraken::quote_url(&pair),
            Exchange::Binance => binance::quote_url(self, &pair),
            Exchange::Bybit => bybit::quote_url(self, &pair),
            Exchange::Okx => okx::quote_url(self, &pair),
            Exchange::Coinbase => coinbase::quote_url(&pair),
            Exchange::Bitvavo => bitvavo::quote_url(self, &pair),
        };
        // Public, no key. The answer for an unknown pair comes with a 4xx at
        // some of them, so the body is read whatever the status is.
        let r = self.http.get(url).timeout(Duration::from_secs(5)).send().await.map_err(|e| ConnectorError::Network(e.to_string()))?;
        let v = r.json::<serde_json::Value>().await.map_err(|e| ConnectorError::Network(e.to_string()))?;
        read_quote(self.exchange, &v)
    }

    async fn fee_rates(&self, symbol: &str) -> Result<Option<FeeRates>, ConnectorError> {
        self.creds_ok()?;
        fees::account(self, symbol).await
    }

    async fn size_rules(&self, symbol: &str) -> Result<Option<SizeRules>, ConnectorError> {
        let pair = self.exchange.symbol(symbol);
        match self.exchange {
            Exchange::Kraken => kraken::size_rules(self, &pair).await.map(Some),
            Exchange::Coinbase => coinbase::size_rules(self, &pair).await.map(Some),
            _ => Ok(self.steps(&pair).await?.map(|s| SizeRules { step: s.qty.parse().unwrap_or(0.0), min_qty: s.least.0, min_value: s.least.1 })),
        }
    }

    async fn key_rights(&self) -> Result<KeyRights, ConnectorError> {
        self.creds_ok()?;
        // The demo worlds hold no money to withdraw, and not all of them
        // serve the endpoint.
        if self.env.is_demo() {
            return Err(ConnectorError::Unimplemented("reading what a demo key may do"));
        }
        match self.exchange {
            Exchange::Kraken => kraken::key_rights(self).await,
            Exchange::Binance => binance::key_rights(self).await,
            Exchange::Bybit => bybit::key_rights(self).await,
            Exchange::Okx => okx::key_rights(self).await,
            Exchange::Coinbase => coinbase::key_rights(self).await,
            // No call for it in https://docs.bitvavo.com, so the user is asked.
            Exchange::Bitvavo => Err(ConnectorError::Unimplemented("reading what a Bitvavo key may do")),
        }
    }

    async fn cancel_order(&self, broker_id: &str, symbol: &str) -> Result<(), ConnectorError> {
        self.creds_ok()?;
        let venue_symbol = self.exchange.symbol(symbol);
        match self.exchange {
            Exchange::Kraken => kraken::cancel(self, broker_id).await,
            Exchange::Binance => binance::cancel(self, broker_id, &venue_symbol).await,
            Exchange::Bybit => bybit::cancel(self, broker_id, &venue_symbol).await,
            Exchange::Okx => okx::cancel(self, broker_id, &venue_symbol).await,
            Exchange::Coinbase => coinbase::cancel(self, broker_id).await,
            Exchange::Bitvavo => bitvavo::cancel(self, broker_id, &venue_symbol).await,
        }
    }

    /// Spot balances *are* the position set — there is nothing else to hold.
    async fn positions(&self) -> Result<Vec<BrokerPosition>, ConnectorError> {
        Ok(self
            .balances()
            .await?
            .into_iter()
            .filter(|b| b.total > 0.0 && !is_fiat(&b.asset))
            .map(|b| BrokerPosition {
                symbol: format!("{}/USD", b.asset),
                qty: b.total,
                avg_price: 0.0, // spot venues do not report a cost basis
                market_value: b.usd_value.unwrap_or(0.0),
            })
            .collect())
    }

    async fn balances(&self) -> Result<Vec<Balance>, ConnectorError> {
        self.creds_ok()?;
        match self.exchange {
            Exchange::Kraken => kraken::balances(self).await,
            Exchange::Binance => binance::balances(self).await,
            Exchange::Bybit => bybit::balances(self).await,
            Exchange::Okx => okx::balances(self).await,
            Exchange::Coinbase => coinbase::balances(self).await,
            Exchange::Bitvavo => bitvavo::balances(self).await,
        }
    }
}

pub(crate) fn is_fiat(asset: &str) -> bool {
    matches!(
        asset.to_ascii_uppercase().as_str(),
        "USD" | "USDT" | "USDC" | "EUR" | "GBP" | "CHF" | "DAI" | "ZUSD" | "ZEUR"
    )
}

/// Kraken decorates asset codes (`XXBT`, `ZUSD`) and everyone spells Bitcoin
/// differently. Normalise so the wallet view does not show BTC three times.
pub(crate) fn normalize_asset(code: &str) -> String {
    let c = code.trim().to_ascii_uppercase();
    let c = c.strip_suffix(".F").unwrap_or(&c).to_string(); // Kraken earn/staked suffix
    let c = match c.as_str() {
        // Kraken's legacy X/Z prefixes on its original listings.
        "XXBT" | "XBT" => "BTC",
        "XETH" => "ETH",
        "XLTC" => "LTC",
        "XXRP" => "XRP",
        "XXDG" => "DOGE",
        "ZUSD" => "USD",
        "ZEUR" => "EUR",
        "ZGBP" => "GBP",
        other => other,
    };
    c.to_string()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::sync::Arc;
    use tokio::io::{AsyncReadExt, AsyncWriteExt};

    /// A stand-in exchange on loopback: every call on a connection gets the
    /// next of `answers` (status line and body, or a body cut off after its
    /// header), and the connections opened are counted.
    async fn stand_in(answers: Vec<(&'static str, &'static str, bool)>) -> (String, Arc<AtomicUsize>) {
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        let opened = Arc::new(AtomicUsize::new(0));
        let next = Arc::new(AtomicUsize::new(0));
        let answers = Arc::new(answers);
        let count = opened.clone();
        tokio::spawn(async move {
            while let Ok((mut sock, _)) = listener.accept().await {
                count.fetch_add(1, Ordering::SeqCst);
                let (answers, next) = (answers.clone(), next.clone());
                tokio::spawn(async move {
                    let mut buf = vec![0u8; 8192];
                    let mut have = Vec::new();
                    loop {
                        let Ok(n) = sock.read(&mut buf).await else { return };
                        if n == 0 {
                            return;
                        }
                        have.extend_from_slice(&buf[..n]);
                        while let Some(end) = have.windows(4).position(|w| w == b"\r\n\r\n") {
                            have.drain(..end + 4);
                            let i = next.fetch_add(1, Ordering::SeqCst);
                            let (status, body, cut) = answers[i.min(answers.len() - 1)];
                            let len = if cut { body.len() + 50 } else { body.len() };
                            let head = format!("HTTP/1.1 {status}\r\ncontent-type: application/json\r\ncontent-length: {len}\r\n\r\n{body}");
                            if sock.write_all(head.as_bytes()).await.is_err() {
                                return;
                            }
                            if cut {
                                return;
                            }
                        }
                    }
                });
            }
        });
        (format!("http://{addr}/"), opened)
    }

    fn connector(exchange: Exchange) -> CexConnector {
        CexConnector::new(exchange, "k".into(), "s".into(), "p".into())
    }

    async fn ask(exchange: Exchange, url: &str) -> Result<serde_json::Value, ConnectorError> {
        let c = connector(exchange);
        c.send(c.http.get(url), "/order").await
    }

    /// A connector is built per order. All of them talk over one connection
    /// that stays open, not a new connection and TLS handshake each.
    #[tokio::test]
    async fn connectors_built_one_after_another_share_one_connection() {
        let (url, opened) = stand_in(vec![("200 OK", "{}", false)]).await;
        for _ in 0..5 {
            assert!(ask(Exchange::Binance, &url).await.is_ok());
        }
        assert_eq!(opened.load(Ordering::SeqCst), 1, "one connection for five connectors");
    }

    /// What a call costs with a client per connector (as before) and with the
    /// one shared client. Run by hand:
    /// `cargo test -p pythia-core --lib connection_cost -- --ignored --nocapture`.
    /// With `PYTHIA_TLS_URL` set to a public https address, the same is
    /// measured over TLS there.
    #[tokio::test]
    #[ignore]
    async fn connection_cost() {
        let (url, opened) = stand_in(vec![("200 OK", "{}", false)]).await;
        let mut urls = vec![url];
        if let Ok(tls) = std::env::var("PYTHIA_TLS_URL") {
            urls.push(tls);
        }
        for url in urls {
            let fresh = || reqwest::Client::builder().timeout(Duration::from_secs(15)).build().unwrap();
            let shared = shared_http();
            shared.get(&url).send().await.unwrap().bytes().await.unwrap();
            for (name, per_call) in [("a client per connector", true), ("one shared client", false)] {
                let before = opened.load(Ordering::SeqCst);
                let mut ms = Vec::new();
                for _ in 0..20 {
                    let client = if per_call { fresh() } else { shared.clone() };
                    let t = Instant::now();
                    client.get(&url).send().await.unwrap().bytes().await.unwrap();
                    ms.push(t.elapsed().as_secs_f64() * 1000.0);
                }
                ms.sort_by(f64::total_cmp);
                println!(
                    "{url} {name}: median {:.2} ms, slowest {:.2} ms, connections {}",
                    ms[ms.len() / 2],
                    ms[ms.len() - 1],
                    opened.load(Ordering::SeqCst) - before
                );
            }
        }
    }

    /// A clock out of the window or too many calls: turned away unseen, so
    /// nothing was sent, and no refusal and no key problem is reported.
    #[tokio::test]
    async fn clock_and_rate_errors_are_not_sent() {
        let (url, _) = stand_in(vec![
            ("400 Bad Request", r#"{"code":-1021,"msg":"Timestamp for this request is outside of the recvWindow."}"#, false),
            ("418 I'm a teapot", r#"{"msg":"banned for a while"}"#, false),
            ("401 Unauthorized", r#"{"code":"50102","msg":"Timestamp request expired"}"#, false),
            ("400 Bad Request", r#"{"code":-2010,"msg":"Account has insufficient balance."}"#, false),
        ])
        .await;
        assert!(matches!(ask(Exchange::Binance, &url).await, Err(ConnectorError::NotSent(_))), "-1021");
        assert!(matches!(ask(Exchange::Binance, &url).await, Err(ConnectorError::NotSent(_))), "418");
        assert!(matches!(ask(Exchange::Okx, &url).await, Err(ConnectorError::NotSent(_))), "50102 is no bad key");
        assert!(matches!(ask(Exchange::Binance, &url).await, Err(ConnectorError::Rejected(_))), "a real refusal stays one");

        let v = |exchange, v: serde_json::Value| not_sent(exchange, &v);
        assert!(v(Exchange::Bybit, serde_json::json!({"retCode": 10002, "retMsg": "invalid request, please check your server timestamp"})));
        assert!(v(Exchange::Bybit, serde_json::json!({"retCode": 10006, "retMsg": "Too many visits!"})));
        assert!(v(Exchange::Okx, serde_json::json!({"code": "1", "data": [{"sCode": "50011", "sMsg": "Rate limit reached"}]})));
        assert!(!v(Exchange::Bybit, serde_json::json!({"retCode": 170131})));
        assert!(!v(Exchange::Kraken, serde_json::json!({"code": -1021})));
    }

    /// An empty answer, or one that broke off, is a lost answer: an order
    /// looked up that way may well be there.
    #[tokio::test]
    async fn an_empty_or_broken_answer_is_a_lost_answer() {
        let (url, _) = stand_in(vec![("200 OK", "", false)]).await;
        let e = ask(Exchange::Bybit, &url).await.unwrap_err();
        assert!(matches!(e, ConnectorError::Network(_)) && e.is_transient(), "{e:?}");
        let (url, _) = stand_in(vec![("200 OK", r#"{"retCode":0,"result":{"list":[{"orderId":"1""#, true)]).await;
        let e = ask(Exchange::Bybit, &url).await.unwrap_err();
        assert!(matches!(e, ConnectorError::Network(_)), "{e:?}");
    }

    #[test]
    fn a_price_on_a_fine_tick_is_sent_as_it_is() {
        assert_eq!(price_text(0.000_012_345_67), "0.00001234567", "eight places made it 0.00001235");
        assert_eq!(price_text(64_123.5), "64123.5");
        assert_eq!(price_text(0.1 + 0.2), "0.3");
        assert_eq!(price_text(48_103.41), "48103.41", "twelve places sent 48103.410000000003");
        assert_eq!(price_text(97_250.0), "97250");
    }

    #[test]
    fn the_steps_of_a_pair_are_read_from_every_instrument_list() {
        let steps = |price: &str, qty: &str, least: (f64, f64)| Some(Steps { price: price.into(), qty: qty.into(), least });
        let binance = serde_json::json!({"symbols": [{"symbol": "BTCUSDT", "filters": [
            {"filterType": "PRICE_FILTER", "minPrice": "0.01", "maxPrice": "1000000.00", "tickSize": "0.01000000"},
            {"filterType": "LOT_SIZE", "minQty": "0.00001000", "maxQty": "9000.0", "stepSize": "0.00001000"},
            {"filterType": "NOTIONAL", "minNotional": "5.00000000", "applyMinToMarket": true}]}]});
        assert_eq!(Steps::read(Exchange::Binance, &binance), steps("0.01000000", "0.00001000", (0.00001, 5.0)));
        let bybit = serde_json::json!({"retCode": 0, "result": {"category": "spot", "list": [{"symbol": "BTCUSDT",
            "lotSizeFilter": {"basePrecision": "0.000001", "minOrderQty": "0.000011", "minOrderAmt": "5"}, "priceFilter": {"tickSize": "0.1"}}]}});
        assert_eq!(Steps::read(Exchange::Bybit, &bybit), steps("0.1", "0.000001", (0.000011, 5.0)));
        let okx = serde_json::json!({"code": "0", "data": [{"instId": "BTC-USDT", "tickSz": "0.1", "lotSz": "0.00000001", "minSz": "0.00001"}]});
        assert_eq!(Steps::read(Exchange::Okx, &okx), steps("0.1", "0.00000001", (0.00001, 0.0)));
        // As https://api.bitvavo.com/v2/markets answered on 2026-12-29.
        let bitvavo = serde_json::json!({"market": "BTC-EUR", "status": "trading", "quantityDecimals": 8, "notionalDecimals": 2,
            "tickSize": "1.00", "minOrderInBaseAsset": "0.00011192", "minOrderInQuoteAsset": "5.00"});
        assert_eq!(Steps::read(Exchange::Bitvavo, &bitvavo), steps("1.00", "0.00000001", (0.00011192, 5.0)));
        let whole = serde_json::json!({"market": "PEPE-EUR", "quantityDecimals": 0, "tickSize": "0.00000000010"});
        assert_eq!(Steps::read(Exchange::Bitvavo, &whole), steps("0.00000000010", "1", (0.0, 0.0)));
        assert_eq!(coinbase::snap(0.000_002_345_67, "0.00000000010", false), "0.0000023456");
        // An empty or broken answer is no step, never a step of zero.
        assert_eq!(Steps::read(Exchange::Okx, &serde_json::json!({"code": "0", "data": []})), None);
        assert_eq!(Steps::read(Exchange::Okx, &serde_json::json!({"data": [{"tickSz": "0", "lotSz": ""}]})), None);
        assert_eq!(coinbase::snap(0.000_999_12, "0.00001000", false), "0.00099");
        assert_eq!(coinbase::snap(48_999.987, "0.1", false), "48999.9");
    }

    #[cfg(feature = "mock-venue")]
    #[test]
    fn a_wrong_address_of_a_stand_in_leads_nowhere() {
        assert_eq!(mock_address("http://127.0.0.1:9378".into()), "http://127.0.0.1:9378");
        for h in ["http://localhost:9378", "https://127.0.0.1:9378", "http://127.0.0.1:9378@api.bitvavo.com", "", "http://127.0.0.1:"] {
            assert_eq!(mock_address(h.into()), "http://127.0.0.1:1", "{h}");
        }
    }

    #[test]
    fn symbols_map_to_each_venues_dialect() {
        assert_eq!(Exchange::Kraken.symbol("BTC/USD"), "XBTUSD", "Kraken calls it XBT");
        assert_eq!(Exchange::Kraken.symbol("ETH/USD"), "ETHUSD");
        // No USD spot book on these — USD maps to the liquid stablecoin.
        assert_eq!(Exchange::Binance.symbol("BTC/USD"), "BTCUSDT");
        assert_eq!(Exchange::Bybit.symbol("SOL/USD"), "SOLUSDT");
        assert_eq!(Exchange::Okx.symbol("BTC/USD"), "BTC-USDT");
        assert_eq!(Exchange::Coinbase.symbol("BTC/USD"), "BTC-USD");
        assert_eq!(Exchange::Bitvavo.symbol("BTC/EUR"), "BTC-EUR");
        assert_eq!(Exchange::Bitvavo.symbol("BTC/USD"), "BTC-USDC", "Bitvavo has no dollars");
        // A non-USD quote is passed through untouched.
        assert_eq!(Exchange::Binance.symbol("ETH/BTC"), "ETHBTC");
    }

    #[test]
    fn an_answer_that_knows_nothing_is_not_a_refusal() {
        use serde_json::json;
        for (e, v) in [
            (Exchange::Binance, json!({"code": -1007, "msg": "Timeout waiting for response from backend server."})),
            (Exchange::Binance, json!({"code": -1006, "msg": "Execution status unknown."})),
            (Exchange::Bybit, json!({"retCode": 10016, "retMsg": "Server error."})),
            (Exchange::Okx, json!({"code": "50004", "msg": "Endpoint request timeout", "data": []})),
            (Exchange::Okx, json!({"code": "1", "data": [{"sCode": "50026", "sMsg": "System error"}]})),
        ] {
            assert!(unsure(e, &v), "{e:?} {v}");
        }
        for (e, v) in [
            (Exchange::Binance, json!({"code": -2010, "msg": "Account has insufficient balance"})),
            (Exchange::Bybit, json!({"retCode": 170131, "retMsg": "Insufficient balance."})),
            (Exchange::Okx, json!({"code": "1", "data": [{"sCode": "51008", "sMsg": "Insufficient balance"}]})),
            (Exchange::Okx, json!({"code": "0", "data": []})),
        ] {
            assert!(!unsure(e, &v), "{e:?} {v}");
        }
    }

    #[test]
    fn pairs_split_with_a_usd_default() {
        assert_eq!(split_pair("btc/usd"), ("BTC".into(), "USD".into()));
        assert_eq!(split_pair("SOL"), ("SOL".into(), "USD".into()));
    }

    #[test]
    fn exchange_ids_round_trip() {
        for e in Exchange::ALL {
            assert_eq!(Exchange::parse(e.id()), Some(e));
            assert_eq!(Exchange::parse(&e.id().to_uppercase()), Some(e));
        }
        assert_eq!(Exchange::parse("mtgox"), None);
    }

    #[test]
    fn asset_codes_normalise_across_venues() {
        assert_eq!(normalize_asset("XXBT"), "BTC");
        assert_eq!(normalize_asset("XBT"), "BTC");
        assert_eq!(normalize_asset("ZUSD"), "USD");
        assert_eq!(normalize_asset("btc"), "BTC");
        assert_eq!(normalize_asset("SOL"), "SOL");
    }

    #[test]
    fn unconfigured_venues_fail_closed() {
        let c = CexConnector::new(Exchange::Kraken, String::new(), String::new(), String::new());
        assert!(!c.is_live_ready());
        // OKX without a passphrase is not ready even with key + secret.
        let okx = CexConnector::new(Exchange::Okx, "k".into(), "s".into(), String::new());
        assert!(!okx.is_live_ready());
        assert!(CexConnector::new(Exchange::Okx, "k".into(), "s".into(), "p".into()).is_live_ready());
        // Coinbase needs a key name and a private key, and no passphrase.
        assert!(!CexConnector::new(Exchange::Coinbase, "k".into(), String::new(), String::new()).is_live_ready());
        assert!(CexConnector::new(Exchange::Coinbase, "k".into(), "pem".into(), String::new()).is_live_ready());
    }

    #[test]
    fn every_listed_exchange_can_trade_and_describes_its_key() {
        let list = exchanges_with(|_| false);
        assert_eq!(list.len(), Exchange::ALL.len());
        for info in &list {
            assert!(info.can_trade, "{} is listed but cannot trade", info.label);
            assert!(!info.key_help.is_empty());
        }
        let cb = list.iter().find(|i| i.id == "coinbase").unwrap();
        assert!(!cb.needs_passphrase, "a CDP key has no passphrase");
        assert!(cb.secret_multiline);
        assert_eq!(cb.key_label, "API key name");
        assert!(cb.key_help.contains("Trade") && cb.key_help.contains("NOT Transfer"));
        assert!(cb.key_help.contains("IP allowlist"));
        let okx = list.iter().find(|i| i.id == "okx").unwrap();
        assert!(okx.needs_passphrase && !okx.secret_multiline);
        let bv = list.iter().find(|i| i.id == "bitvavo").unwrap();
        assert!(bv.key_help.contains("cannot see what a Bitvavo key may do"), "the user has to look");
    }

    #[test]
    fn coinbase_credentials_are_checked_before_they_are_stored() {
        let sk = p256::SecretKey::from_slice(&[0x42u8; 32]).unwrap();
        let pem = sk.to_sec1_pem(Default::default()).unwrap().to_string();
        assert!(check_credentials(Exchange::Coinbase, "organizations/o/apiKeys/k", &pem).is_ok());
        assert!(check_credentials(Exchange::Coinbase, "organizations/o/apiKeys/k", "abc").is_err());
        // Pasted into the wrong field.
        let e = check_credentials(Exchange::Coinbase, &pem, &pem).unwrap_err();
        assert!(e.contains("key name field"), "{e}");
        assert!(!e.contains(pem.lines().nth(1).unwrap()), "never echo the key");
        // HMAC venues accept any non-empty string as a secret.
        assert!(check_credentials(Exchange::Kraken, "k", "s").is_ok());
    }

    #[test]
    fn demo_hosts_are_separate_from_live_ones_and_venues_without_demo_refuse() {
        let demo = |e| CexConnector::with_env(e, "k".into(), "s".into(), "p".into(), Environment::Demo);
        let live = |e| CexConnector::with_env(e, "k".into(), "s".into(), "p".into(), Environment::Live);
        assert_eq!(demo(Exchange::Bybit).base("https://api.bybit.com"), "https://api-demo.bybit.com");
        assert_eq!(live(Exchange::Bybit).base("https://api.bybit.com"), "https://api.bybit.com");
        assert_eq!(demo(Exchange::Binance).base("https://api.binance.com"), "https://demo-api.binance.com");
        assert_eq!(demo(Exchange::Okx).base(OKX_HOST), OKX_HOST, "OKX picks the world by header");
        assert!(demo(Exchange::Bybit).is_live_ready());
        assert_eq!(demo(Exchange::Bybit).label(), "Bybit (demo)");
        // No self-service demo: refused before any request is built.
        for e in [Exchange::Kraken, Exchange::Coinbase, Exchange::Bitvavo] {
            assert!(e.demo().is_none());
            assert!(!demo(e).is_live_ready(), "{e:?} demo must fail closed");
            assert!(live(e).is_live_ready());
            assert!(!e.no_demo_reason().is_empty());
        }
        let info = exchanges_with_demo(|_| true, |e| e == Exchange::Bybit);
        let by = info.iter().find(|i| i.id == "bybit").unwrap();
        assert!(by.demo_supported && by.demo_configured && by.demo_real_prices);
        let kr = info.iter().find(|i| i.id == "kraken").unwrap();
        assert!(!kr.demo_supported && !kr.demo_configured && kr.demo_base.is_none());
        let okx = info.iter().find(|i| i.id == "okx").unwrap();
        assert!(okx.demo_supported && !okx.demo_real_prices, "OKX does not document real demo depth");
    }

    #[test]
    fn fees_are_sorted_by_the_asset_they_were_charged_in() {
        let (base, quote) = Exchange::Bybit.assets("BTC/USD");
        assert_eq!((base.as_str(), quote.as_str()), ("BTC", "USDT"));
        let f = FeeSplit::fold(
            [("BTC", 0.0001), ("USDT", 0.5), ("USDC", 0.25), ("BNB", 0.001), ("BNB", 0.001), ("ETH", 0.0)],
            &base,
            &quote,
        );
        assert_eq!(f.base, 0.0001);
        assert_eq!(f.quote, 0.75, "the quote and any dollar stablecoin are money");
        assert_eq!(f.unpriced, vec![("BNB".to_string(), 0.002)], "zero legs are dropped");
        // Kraken spells the coin XBT; it is still the base.
        let k = FeeSplit::fold([("XXBT", 0.001)], "BTC", "USD");
        assert_eq!(k.base, 0.001);

        let mut o = BrokerOrder::acknowledged("1", None);
        o.avg_price = Some(50_000.0);
        f.apply(&mut o);
        assert!((o.fee - (0.75 + 0.0001 * 50_000.0)).abs() < 1e-9, "{}", o.fee);
        assert_eq!(o.fee_base, 0.0001);
    }

    /// A dollar is no euro: on a euro pair only euros are the pair's money.
    #[test]
    fn a_fee_in_the_other_currency_is_not_counted_as_the_pairs_money() {
        let eur = FeeSplit::fold([("EUR", 0.2), ("USDC", 0.1), ("USDT", 0.3), ("BTC", 0.0001)], "BTC", "EUR");
        assert_eq!((eur.quote, eur.base), (0.2, 0.0001));
        assert_eq!(eur.unpriced, vec![("USDC".to_string(), 0.1), ("USDT".to_string(), 0.3)]);
        let kraken = FeeSplit::fold([("ZEUR", 0.2)], "BTC", "EUR");
        assert_eq!(kraken.quote, 0.2);
        let usd = FeeSplit::fold([("USDT", 0.5), ("EUR", 0.2)], "BTC", "USDT");
        assert_eq!((usd.quote, usd.unpriced), (0.5, vec![("EUR".to_string(), 0.2)]));
    }

    /// The public tickers' answers as they came on 2026-12-23, for BTC/EUR and
    /// for a pair the exchange does not have.
    #[test]
    fn a_pairs_price_is_read_and_a_missing_pair_is_told_from_a_failure() {
        let ok = [
            (Exchange::Kraken, r#"{"error":[],"result":{"XXBTZEUR":{"a":["44020.1","1","1.0"],"b":["44020.0","2","2.0"]}}}"#),
            (Exchange::Binance, r#"{"symbol":"BTCEUR","bidPrice":"44020.0","bidQty":"1","askPrice":"44020.1","askQty":"1"}"#),
            (Exchange::Bybit, r#"{"retCode":0,"retMsg":"OK","result":{"category":"spot","list":[{"symbol":"BTCEUR","bid1Price":"44020.0","ask1Price":"44020.1"}]}}"#),
            (Exchange::Okx, r#"{"code":"0","msg":"","data":[{"instId":"BTC-EUR","askPx":"44020.1","bidPx":"44020.0"}]}"#),
            (Exchange::Coinbase, r#"{"pricebook":{"product_id":"BTC-EUR","bids":[{"price":"44020.0","size":"1"}],"asks":[{"price":"44020.1","size":"1"}]}}"#),
            (Exchange::Bitvavo, r#"{"market":"BTC-EUR","bid":"44020.0","bidSize":"1","ask":"44020.1","askSize":"1"}"#),
        ];
        for (ex, body) in ok {
            let q = read_quote(ex, &serde_json::from_str(body).unwrap()).unwrap();
            assert_eq!(q, Some((44020.0, 44020.1)), "{ex:?}");
        }
        let none = [
            (Exchange::Kraken, r#"{"error":["EQuery:Unknown asset pair"]}"#),
            (Exchange::Binance, r#"{"code":-1121,"msg":"Invalid symbol."}"#),
            (Exchange::Bybit, r#"{"retCode":10001,"retMsg":"Not supported symbols","result":{}}"#),
            (Exchange::Okx, r#"{"code":"51001","msg":"Instrument ID doesn't exist","data":[]}"#),
            (Exchange::Coinbase, r#"{"error":"NOT_FOUND","error_details":"","message":""}"#),
            (Exchange::Bitvavo, r#"{"errorCode":205,"error":"market parameter NOPE-EUR is invalid."}"#),
            (Exchange::Bitvavo, r#"{"errorCode":219,"error":"This market has been delisted."}"#),
        ];
        for (ex, body) in none {
            assert_eq!(read_quote(ex, &serde_json::from_str(body).unwrap()).unwrap(), None, "{ex:?}");
        }
        for ex in Exchange::ALL {
            assert!(read_quote(ex, &serde_json::json!({ "error": ["EService:Unavailable"], "code": 1 })).is_err(), "{ex:?}: a hiccup is no missing pair");
        }
    }

    #[test]
    fn from_fields_defaults_to_kraken() {
        let c = CexConnector::from_fields(|k| match k {
            "key" => Some("a".into()),
            "secret" => Some("b".into()),
            _ => None,
        });
        assert_eq!(c.exchange(), Exchange::Kraken);
    }
}
