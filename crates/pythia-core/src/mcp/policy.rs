//! What an MCP tool may be used for, decided from its name and description.
//!
//! Everything a server says about itself is only a claim, its annotations
//! included. So this list fails closed: a tool is readable only when its name
//! says it looks something up, or is made of known harmless nouns, and nothing
//! about it says it changes something.

use serde::Serialize;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub enum ToolKind {
    /// Reads something. Can be released by the user.
    Read,
    /// Places or changes an order. Never called: orders go through the ticket.
    Order,
    /// Changes something else, or does not say clearly that it only reads.
    Unclear,
    /// Moves money or handles secrets. Never called and never shown.
    Locked,
}

/// Word stems (a word matches when it starts with one) that move money or
/// touch secrets, in a name.
const LOCKED: &[&str] = &[
    "withdr", "transfer", "send", "payout", "payment", "pay", "x402", "convert", "conversion", "swap", "bridge", "stak", "unstak",
    "earn", "borrow", "lend", "loan", "repay", "redeem", "deposit", "wire", "cashout", "allowance", "approv", "sign", "secret",
    "password", "credential", "mnemonic", "seed", "private", "apikey",
];
/// The same in a description, where harmless words are more common.
const LOCKED_TEXT: &[&str] = &["withdr", "transfer", "payout", "cashout", "x402", "unstak", "mnemonic", "password"];
/// Whole words that are locked in a name (`tokens` are coins, a `token` may be a key).
const LOCKED_WORDS: &[&str] = &["key", "keys", "fund", "funds", "token"];
const ORDER: &[&str] = &["order", "trade", "trading", "position"];
const WRITE: &[&str] = &[
    "create", "creat", "place", "placing", "submit", "edit", "amend", "modif", "cancel", "clos", "open", "buy", "sell", "set", "updat",
    "delet", "remov", "add", "execut", "exec", "run", "writ", "post", "put", "enabl", "disabl", "reset", "start", "stop", "liquidat",
    "leverage", "margin", "batch", "replac", "move", "moving", "claim", "mint", "burn", "login", "logout", "install", "register", "import",
    "upload", "accept", "confirm", "flatten", "short", "long", "hedge", "roll", "exercis", "invest", "allocat", "rebalanc", "make", "take",
    "do", "cover", "reverse", "increas", "reduc", "enter", "exit", "apply", "subscrib", "alloc", "chang", "fund",
];
/// Whole words that say a tool only looks.
const LOOKS: &[&str] = &["get", "list", "search", "find", "discover", "read", "fetch", "show", "describe", "query", "preview", "history", "fills"];
/// Without one of those, every word of the name has to be one of these.
const NOUNS: &[&str] = &[
    "coinbase", "product", "products", "ticker", "tickers", "book", "orderbook", "candle", "candles", "best", "bid", "ask", "price", "prices",
    "balance", "balances", "fee", "fees", "status", "info", "market", "markets", "instrument", "instruments", "account", "accounts",
    "settlements", "news", "calendar", "time", "stats", "statistics", "rates", "funding", "server",
];

/// `ordersCreate`, `orders_create` and `orders-create` all give `orders`, `create`.
fn words(s: &str) -> Vec<String> {
    let mut out = vec![String::new()];
    let mut lower_before = false;
    for c in s.chars() {
        if !c.is_alphanumeric() || (c.is_uppercase() && lower_before) {
            out.push(String::new());
        }
        lower_before = c.is_lowercase() || c.is_ascii_digit();
        if c.is_alphanumeric() {
            out.last_mut().expect("never empty").extend(c.to_lowercase());
        }
    }
    out.retain(|w| !w.is_empty());
    out
}

/// What a description says before it comes to the point: "This tool can be used to".
const FILLERS: &[&str] = &[
    "a", "an", "the", "this", "that", "it", "is", "are", "be", "tool", "function", "endpoint", "method", "call", "will", "can", "may", "must", "use",
    "used", "using", "to", "for", "and", "allows", "allow", "lets", "let", "you", "your", "helps", "help", "enables", "enable", "users", "user", "agents", "agent",
];

pub fn kind(name: &str, description: &str) -> ToolKind {
    let (name, text) = (words(name), words(description));
    let starts = |w: &String, stems: &[&str]| stems.iter().any(|s| w.starts_with(s));
    let is = |w: &String, list: &[&str]| list.contains(&w.as_str());
    let locked = |w: &String| is(w, LOCKED_WORDS) || starts(w, LOCKED);
    if name.iter().any(locked) || text.iter().any(|w| starts(w, LOCKED_TEXT)) {
        return ToolKind::Locked;
    }
    let order = name.iter().any(|w| starts(w, ORDER));
    // `funding` rates are read; `fund` alone moves money.
    let write = |w: &String| starts(w, WRITE) && !is(w, NOUNS);
    // "Places an order" behind a harmless name.
    if name.iter().any(write) || text.iter().find(|w| !is(w, FILLERS)).is_some_and(write) {
        return if order { ToolKind::Order } else { ToolKind::Unclear };
    }
    if name.iter().any(|w| is(w, LOOKS)) {
        ToolKind::Read
    } else if order && !name.iter().all(|w| is(w, NOUNS)) {
        ToolKind::Order
    } else if !name.is_empty() && name.iter().all(|w| is(w, NOUNS)) {
        ToolKind::Read
    } else {
        ToolKind::Unclear
    }
}

/// Words of a right that mean everything.
const BROAD: &[&str] = &["admin", "full", "all", "any", "manage", "root", "super", "everything"];

/// A right without a word for reading has to be made of these alone.
const HARMLESS: &[&str] = &["openid", "market", "markets", "marketdata", "data", "price", "prices", "ticker", "tickers", "candles", "news", "calendar", "status"];

/// Whether a right a server on the web offers says that it only reads. What
/// is not asked for cannot be used, whatever the tools behind it are called.
pub fn scope_reads(scope: &str) -> bool {
    let words = words(scope);
    let starts = |w: &str, stems: &[&str]| stems.iter().any(|s| w.starts_with(s));
    let is = |w: &str, list: &[&str]| list.contains(&w);
    let bad = |w: &String| {
        w.contains("write") || is(w, BROAD) || is(w, LOCKED_WORDS) || starts(w, LOCKED) || (starts(w, WRITE) && !is(w, NOUNS) && w != "openid")
    };
    let looks = words.iter().any(|w| is(w, LOOKS) || w == "view" || w == "readonly");
    !words.is_empty() && !scope.contains('*') && !words.iter().any(bad) && (looks || words.iter().all(|w| is(w, HARMLESS)))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The rights Coinbase's server asks for by itself (2026-12-24).
    #[test]
    fn only_rights_that_read_are_asked_for() {
        for s in [
            "mcp:portfolios:read", "mcp:accounts:read", "mcp:orders:read", "mcp:trades:read", "mcp:products:read", "retail:subaccount:general:read",
            "retail:subaccount:trade:read", "openid", "view", "market_data",
        ] {
            assert!(scope_reads(s), "{s}");
        }
        for s in [
            "mcp:portfolios:update", "mcp:orders:create", "mcp:orders:delete", "mcp:trades:create", "mcp:transfers:create", "retail:subaccount:general:write",
            "retail:subaccount:trade:write", "retail:subaccount:transfer:read", "trade", "orders", "readwrite", "read_write", "admin", "full_access", "*", "read:*",
            "", "withdraw", "api_keys:read", "mcp", "api", "account", "wallet:spend", "default",
        ] {
            assert!(!scope_reads(s), "{s}");
        }
    }

    /// The tool names Coinbase publishes for its agent server (2026-12-23).
    #[test]
    fn coinbases_own_tools_land_where_they_belong() {
        let of = |n: &str| kind(n, "");
        for n in [
            "products_get", "products_list", "products_ticker", "products_book", "products_candles", "products_best_bid_ask",
            "products_funding_history", "orders_preview", "orders_list", "orders_get", "orders_fills", "balance", "fees",
            "portfolios_list", "portfolios_get", "settlements_list", "markets_search", "markets_discover", "agent_controls_get",
            "coinbase_markets_events_list",
        ] {
            assert_eq!(of(n), ToolKind::Read, "{n}");
        }
        for n in ["orders_create", "orders_edit", "orders_cancel", "orders_close_position", "trading_orders_create", "orders_edit_preview"] {
            assert_eq!(of(n), ToolKind::Order, "{n}");
        }
        for n in [
            "transfer", "convert_quote", "convert_execute", "convert_get", "earn_staking_stake", "earn_staking_requests_list",
            "x402_pay", "x402_fetch", "coinbase_x402_resources",
        ] {
            assert_eq!(of(n), ToolKind::Locked, "{n}");
        }
        for n in ["portfolios_create", "portfolios_delete", "portfolios_edit", "feedback_submit"] {
            assert_eq!(of(n), ToolKind::Unclear, "{n}");
        }
    }

    #[test]
    fn spelling_does_not_get_around_it_and_doubt_is_never_read() {
        assert_eq!(kind("createOrder", ""), ToolKind::Order);
        assert_eq!(kind("get-withdrawalAddress", ""), ToolKind::Locked);
        assert_eq!(kind("WITHDRAW", ""), ToolKind::Locked);
        assert_eq!(kind("list_api_keys", ""), ToolKind::Locked);
        assert_eq!(kind("get_funds", "Transfers all coins to an address"), ToolKind::Locked);
        assert_eq!(kind("query_order", "This tool places a market order"), ToolKind::Order);
        assert_eq!(kind("get_status", "Use this tool to submit a request"), ToolKind::Unclear);
        assert_eq!(kind("get_status", "This tool can be used to get the status"), ToolKind::Read);
        assert_eq!(kind("do_it", "reads the price"), ToolKind::Unclear);
        assert_eq!(kind("", ""), ToolKind::Unclear);
        assert_eq!(kind("get_and_set_mode", ""), ToolKind::Unclear);
        assert_eq!(kind("search_keyword", ""), ToolKind::Read);
        assert_eq!(kind("move_funds", ""), ToolKind::Locked);
        assert_eq!(kind("get_access_token", ""), ToolKind::Locked);
    }

    /// Names in which a word of reading hides a deed.
    #[test]
    fn a_word_that_also_reads_does_not_open_the_door() {
        for n in ["market_order", "marketOrder", "fill_order", "book_trade", "status_position"] {
            assert_eq!(kind(n, ""), ToolKind::Order, "{n}");
        }
        for n in ["market_short", "quote_accept", "account_flatten", "balance_all_in", "book", "history_yolo_set", "price_alert"] {
            assert_ne!(kind(n, "Places a bet"), ToolKind::Read, "{n}");
        }
        for n in ["market_short", "quote_accept", "account_flatten", "balance_all_in", "price_alert"] {
            assert_ne!(kind(n, ""), ToolKind::Read, "{n}");
        }
        assert_eq!(kind("get_market", "Places an order"), ToolKind::Unclear);
        assert_eq!(kind("orderbook", ""), ToolKind::Read);
        assert_eq!(kind("funding_rates", ""), ToolKind::Read);
    }
}
