//! Secrets vault. API keys are stored in the OS keychain (Windows Credential
//! Manager / macOS Keychain / libsecret) — never in files, never in the app
//! state, never logged. One entry per venue holds a JSON blob of that venue's
//! fields. Secret values are only ever read back by the connectors that need
//! them (Phase 2); they are NEVER returned to the UI.

use keyring::Entry;
use std::collections::BTreeMap;
use std::sync::{Mutex, MutexGuard, PoisonError};

const SERVICE: &str = "com.senseiissei.pythia";

/// Alpaca issues **separate** keys for the paper and live accounts, and each
/// pair only authenticates against its own endpoint. Storing one pair and
/// flipping the endpoint just produces a 401, so both live here side by side and
/// the connector picks by which endpoint is selected.
pub const ALPACA_PAPER: &str = "alpaca";
pub const ALPACA_LIVE: &str = "alpaca-live";

/// Venue-level credential slots (one per `connectors::Venue`, plus the
/// separate Alpaca live-account slot).
pub const VENUES: [&str; 4] = ["polymarket", "crypto", ALPACA_PAPER, ALPACA_LIVE];

/// The vault slot holding the credentials for one Alpaca endpoint.
pub fn alpaca_slot(paper: bool) -> &'static str {
    if paper {
        ALPACA_PAPER
    } else {
        ALPACA_LIVE
    }
}

/// Where a crypto exchange's key/secret/passphrase lives. One slot per venue
/// so switching exchanges never sends a Kraken key to Binance.
pub fn exchange_slot(exchange_id: &str) -> String {
    format!("exchange:{exchange_id}")
}

/// Where a crypto exchange's DEMO key/secret/passphrase lives. A slot of its
/// own, never the live one: a demo key saved over a live key (or the reverse)
/// would either break live trading or send demo orders with real money.
pub fn exchange_demo_slot(exchange_id: &str) -> String {
    format!("exchange-demo:{exchange_id}")
}

/// The slot for one exchange in one environment.
pub fn exchange_slot_for(exchange_id: &str, env: crate::connectors::Environment) -> String {
    match env {
        crate::connectors::Environment::Live => exchange_slot(exchange_id),
        crate::connectors::Environment::Demo => exchange_demo_slot(exchange_id),
    }
}

/// Which exchange the demo route uses, stored under the `crypto` slot as the
/// field `demoExchange`. Independent of the live choice: Kraken has no demo,
/// so someone trading Kraken live may well demo-trade on Bybit.
pub const DEMO_EXCHANGE_FIELD: &str = "demoExchange";

/// The slot holding watch-only on-chain addresses (a JSON array under
/// `addresses`). Deliberately never holds a private key — see `wallets.rs`.
pub const WALLETS: &str = "wallets";

/// Which crypto exchange `Venue::Crypto` routes through, stored under the
/// `crypto` venue slot as the field `exchange`.
pub fn selected_exchange() -> Option<String> {
    get("crypto")?.get("exchange").cloned()
}

/// Every slot that currently holds something, for the settings UI. Values are
/// never included — only whether a slot is populated.
pub fn status(exchange_ids: &[&str]) -> Vec<(String, bool)> {
    let mut out: Vec<(String, bool)> = VENUES.iter().map(|v| (v.to_string(), has_keys(v))).collect();
    for id in exchange_ids {
        for slot in [exchange_slot(id), exchange_demo_slot(id)] {
            let present = has_keys(&slot);
            out.push((slot, present));
        }
    }
    out.push((WALLETS.to_string(), has_keys(WALLETS)));
    out.extend(crate::world::SLOTS.map(|s| (s.to_string(), has_keys(s))));
    out
}

/// One at a time: Windows' key store sometimes says that an entry is not there
/// while another one is being written. A sign-in or key would look lost.
fn alone() -> MutexGuard<'static, ()> {
    static ONE: Mutex<()> = Mutex::new(());
    ONE.lock().unwrap_or_else(PoisonError::into_inner)
}

fn entry(venue: &str) -> Result<Entry, String> {
    Entry::new(SERVICE, &format!("venue:{venue}")).map_err(|e| e.to_string())
}

/// Store a venue's fields. Overwrites any existing entry.
pub fn save(venue: &str, fields: &BTreeMap<String, String>) -> Result<(), String> {
    let json = serde_json::to_string(fields).map_err(|e| e.to_string())?;
    let _one = alone();
    entry(venue)?.set_password(&json).map_err(|e| e.to_string())
}

/// True if a (non-empty) credential exists for this venue.
pub fn has_keys(venue: &str) -> bool {
    let _one = alone();
    match entry(venue) {
        Ok(e) => matches!(e.get_password(), Ok(p) if !p.is_empty()),
        Err(_) => false,
    }
}

/// Remove a venue's credential. Missing entry is treated as success.
pub fn clear(venue: &str) -> Result<(), String> {
    let _one = alone();
    let e = entry(venue)?;
    match e.delete_credential() {
        Ok(()) => Ok(()),
        Err(keyring::Error::NoEntry) => Ok(()),
        Err(err) => Err(err.to_string()),
    }
}

/// Read a venue's fields before changing them. An error is not "nothing
/// saved": writing back after a failed read would delete what is there.
pub fn get_to_change(venue: &str) -> Result<BTreeMap<String, String>, String> {
    let json = {
        let _one = alone();
        match entry(venue)?.get_password() {
            Ok(p) => p,
            Err(keyring::Error::NoEntry) => return Ok(BTreeMap::new()),
            Err(e) => return Err(format!("the key store could not be read, so nothing was changed: {e}")),
        }
    };
    if json.is_empty() {
        return Ok(BTreeMap::new());
    }
    serde_json::from_str(&json).map_err(|_| "the saved keys could not be read, so nothing was changed".to_string())
}

/// Read a venue's fields — for connector use only (Phase 2). Never expose the
/// return value to the frontend.
pub fn get(venue: &str) -> Option<BTreeMap<String, String>> {
    let json = {
        let _one = alone();
        entry(venue).ok()?.get_password().ok()?
    };
    serde_json::from_str(&json).ok()
}

/// Windows takes 2,560 bytes per entry, and a sign-in can be longer.
const PIECE: usize = 2_400;
const MAX_PIECES: usize = 20;

fn piece(slot: &str, i: usize) -> Result<Entry, String> {
    entry(&format!("{slot}:{i}"))
}

/// Store something long, in pieces. The first byte of the first piece says how
/// many there are, and it is written last: what is half written is not there.
pub fn save_long(slot: &str, what: &[u8]) -> Result<(), String> {
    let pieces: Vec<&[u8]> = what.chunks(PIECE).collect();
    if pieces.is_empty() || pieces.len() > MAX_PIECES {
        return Err("too long for the key store".into());
    }
    let _one = alone();
    clear_pieces(slot)?;
    for (i, p) in pieces.iter().enumerate().rev() {
        let mut p = p.to_vec();
        if i == 0 {
            p.insert(0, pieces.len() as u8);
        }
        piece(slot, i)?.set_secret(&p).map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Read it back, for the part of Chartaurus that needs it. Never for the frontend.
pub fn get_long(slot: &str) -> Option<Vec<u8>> {
    let _one = alone();
    let mut out = piece(slot, 0).ok()?.get_secret().ok()?;
    if out.is_empty() {
        return None;
    }
    let n = out.remove(0) as usize;
    for i in 1..n {
        out.extend(piece(slot, i).ok()?.get_secret().ok()?);
    }
    Some(out)
}

/// Remove it, with every piece an earlier, longer one left.
pub fn clear_long(slot: &str) -> Result<(), String> {
    let _one = alone();
    clear_pieces(slot)
}

fn clear_pieces(slot: &str) -> Result<(), String> {
    for i in 0..MAX_PIECES {
        match piece(slot, i)?.delete_credential() {
            Ok(()) => {}
            // The first one goes first, so a gap later means the end.
            Err(keyring::Error::NoEntry) if i > 0 => break,
            Err(keyring::Error::NoEntry) => {}
            Err(e) => return Err(e.to_string()),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn something_long_survives_in_pieces() {
        let slot = "test-ci-throwaway-long";
        let _ = clear_long(slot);
        assert!(get_long(slot).is_none());
        let long: Vec<u8> = (0..6_000u32).map(|i| i as u8).collect();
        save_long(slot, &long).expect("save");
        assert_eq!(get_long(slot).as_deref(), Some(&long[..]));
        save_long(slot, b"short").expect("save");
        assert_eq!(get_long(slot).as_deref(), Some(&b"short"[..]));
        assert!(piece(slot, 1).unwrap().get_secret().is_err(), "nothing of the longer one is left");
        clear_long(slot).expect("clear");
        assert!(get_long(slot).is_none());
        assert!(save_long(slot, &vec![0; PIECE * MAX_PIECES + 1]).is_err());
    }

    #[test]
    fn vault_round_trip() {
        // Uses a throwaway venue name so real credentials are never touched.
        let venue = "test-ci-throwaway";
        let _ = clear(venue);
        assert!(!has_keys(venue), "should start empty");

        let mut fields = BTreeMap::new();
        fields.insert("key".to_string(), "abc123".to_string());
        fields.insert("secret".to_string(), "s3cr3t".to_string());
        save(venue, &fields).expect("save");

        assert!(has_keys(venue), "should report keys after save");
        let got = get(venue).expect("get");
        assert_eq!(got.get("secret").map(String::as_str), Some("s3cr3t"));

        clear(venue).expect("clear");
        assert!(!has_keys(venue), "should be empty after clear");
    }

    #[test]
    fn paper_and_live_alpaca_keys_are_separate_slots() {
        // The failure this prevents: save paper keys, flip the Live page to the
        // live endpoint, and every request 401s because Alpaca issues a
        // different pair per account. One shared slot cannot represent both.
        assert_ne!(alpaca_slot(true), alpaca_slot(false));
        assert!(VENUES.contains(&alpaca_slot(true)));
        assert!(VENUES.contains(&alpaca_slot(false)));
    }

    #[test]
    fn demo_exchange_keys_have_their_own_slot() {
        use crate::connectors::Environment;
        for id in ["bybit", "okx", "binance"] {
            let live = exchange_slot_for(id, Environment::Live);
            let demo = exchange_slot_for(id, Environment::Demo);
            assert_ne!(live, demo, "{id}: a demo key must never overwrite a live one");
            assert_eq!(live, exchange_slot(id));
            assert!(demo.contains("demo"));
        }
    }
}
