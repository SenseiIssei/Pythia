//! What an API key may do, read from each exchange's own answer.
//!
//! Only here do the exchanges' names for the right to move money out appear,
//! so that Chartaurus can refuse such a key. This file reads JSON and nothing
//! else: a test in `engine/autopilot_tests.rs` checks that it holds no
//! request and no address, and that no connector names such a call at all.

use serde_json::Value;

use super::super::KeyRights;

pub(super) fn binance(v: &Value) -> KeyRights {
    let b = |k: &str| v.get(k).and_then(Value::as_bool);
    // A transfer to another account is money out of this one.
    let out = [b("enableWithdrawals"), b("enableInternalTransfer"), b("permitsUniversalTransfer")];
    KeyRights {
        trade: b("enableSpotAndMarginTrading"),
        withdraw: if out.contains(&Some(true)) { Some(true) } else { b("enableWithdrawals") },
        ip_bound: b("ipRestrict"),
    }
}

pub(super) fn bybit(v: &Value) -> KeyRights {
    let perms = v.get("permissions");
    let list = |k: &str| perms.and_then(|p| p.get(k)).and_then(Value::as_array);
    let read_only = v.get("readOnly").and_then(Value::as_i64);
    KeyRights {
        trade: read_only.map(|r| r == 0 && list("Spot").is_some_and(|a| !a.is_empty())),
        // The wallet group holds transfers and withdrawals; listing
        // transfers alone moves nothing.
        withdraw: list("Wallet").map(|a| {
            read_only != Some(1) && a.iter().filter_map(Value::as_str).any(|p| p != "SubMemberTransferList")
        }),
        // An unbound key reports the single address "*".
        ip_bound: v
            .get("ips")
            .and_then(Value::as_array)
            .map(|a| a.iter().filter_map(Value::as_str).any(|ip| !ip.trim().is_empty() && ip != "*")),
    }
}

pub(super) fn coinbase(v: &Value) -> KeyRights {
    let b = |k: &str| v.get(k).and_then(Value::as_bool);
    // Coinbase does not report the key's IP allowlist.
    KeyRights { trade: b("can_trade"), withdraw: b("can_transfer"), ip_bound: None }
}

pub(super) fn kraken(v: &Value) -> KeyRights {
    let list = |k: &str| v.get(k).and_then(Value::as_array);
    let Some(perms) = list("permissions") else { return KeyRights::default() };
    let has = |p: &str| perms.iter().any(|x| x.as_str() == Some(p));
    KeyRights {
        trade: Some(has("modify-trades")),
        // Adding a withdrawal address is half of a withdrawal.
        withdraw: Some(perms.iter().filter_map(Value::as_str).any(|p| p.contains("withdraw"))),
        ip_bound: list("ip_allowlist").map(|a| !a.is_empty()),
    }
}

pub(super) fn okx(v: &Value) -> KeyRights {
    let perm = v.get("perm").and_then(Value::as_str);
    let has = |p: &str| perm.map(|l| l.split(',').any(|x| x.trim() == p));
    KeyRights {
        trade: has("trade"),
        withdraw: has("withdraw"),
        ip_bound: v.get("ip").and_then(Value::as_str).map(|ip| !ip.trim().is_empty()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_binance_key_that_may_move_money_is_seen() {
        let v = |w: bool, t: bool| binance(&serde_json::json!({"ipRestrict": true, "enableReading": true,
            "enableWithdrawals": w, "enableInternalTransfer": false, "permitsUniversalTransfer": t, "enableSpotAndMarginTrading": true}));
        assert_eq!(v(false, false), KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(true) });
        assert_eq!(v(true, false).withdraw, Some(true));
        assert_eq!(v(false, true).withdraw, Some(true), "a transfer to another account counts");
        assert_eq!(binance(&serde_json::json!({})), KeyRights::default());
    }

    #[test]
    fn a_bybit_key_that_may_move_money_is_seen() {
        let v = |ro: i64, wallet: &[&str], ips: &[&str]| bybit(&serde_json::json!({"readOnly": ro, "ips": ips,
            "permissions": {"Spot": ["SpotTrade"], "Wallet": wallet}}));
        assert_eq!(v(0, &[], &["*"]), KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(false) });
        assert_eq!(v(0, &["Withdraw"], &["1.2.3.4"]), KeyRights { trade: Some(true), withdraw: Some(true), ip_bound: Some(true) });
        assert_eq!(v(0, &["AccountTransfer"], &[]).withdraw, Some(true));
        assert_eq!(v(0, &["SubMemberTransferList"], &[]).withdraw, Some(false), "listing moves nothing");
        assert_eq!(v(1, &["Withdraw"], &[]).trade, Some(false));
        assert_eq!(bybit(&serde_json::json!({})), KeyRights::default());
    }

    #[test]
    fn a_coinbase_key_that_may_move_money_is_seen() {
        let r = coinbase(&serde_json::json!({"can_view": true, "can_trade": true, "can_transfer": true}));
        assert_eq!(r, KeyRights { trade: Some(true), withdraw: Some(true), ip_bound: None });
        assert_eq!(coinbase(&serde_json::json!({})), KeyRights::default());
    }

    #[test]
    fn a_kraken_key_that_may_move_money_is_seen() {
        let v = serde_json::json!({"permissions": ["query-funds", "modify-trades"], "ip_allowlist": []});
        assert_eq!(kraken(&v), KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(false) });
        let v = serde_json::json!({"permissions": ["query-funds", "add-withdraw-address"], "ip_allowlist": ["1.2.3.4"]});
        assert_eq!(kraken(&v), KeyRights { trade: Some(false), withdraw: Some(true), ip_bound: Some(true) });
        assert_eq!(kraken(&serde_json::json!({})), KeyRights::default(), "no list: unknown, never fine");
    }

    #[test]
    fn a_okx_key_that_may_move_money_is_seen() {
        let v = |perm: &str, ip: &str| okx(&serde_json::json!({"perm": perm, "ip": ip}));
        assert_eq!(v("read_only,trade", ""), KeyRights { trade: Some(true), withdraw: Some(false), ip_bound: Some(false) });
        assert_eq!(v("read_only,withdraw,trade", "1.2.3.4"), KeyRights { trade: Some(true), withdraw: Some(true), ip_bound: Some(true) });
        assert_eq!(okx(&serde_json::json!({})), KeyRights::default());
    }
}
