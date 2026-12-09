//! The state pushed to the window over `engine://state`.
//!
//! Once per tick and only while the window is on screen: a window in the tray
//! or minimised gets nothing, and the full state the moment it is shown again
//! (see `lib.rs`). The journal and the order list, the two largest parts of
//! the push, are left out when they are the same as in the last tick push and
//! named in `unchanged` instead; the window keeps the ones it has.

use pythia_core::engine::EngineState;
use serde::Serialize;
use std::hash::{DefaultHasher, Hasher};
use tauri::{AppHandle, Emitter, Manager};

#[derive(Clone, Serialize)]
struct Push {
    #[serde(flatten)]
    state: EngineState,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    unchanged: Vec<&'static str>,
}

/// What the last tick push carried, as digests of its journal and orders.
#[derive(Default)]
pub struct Sent {
    journal: Option<u64>,
    orders: Option<u64>,
}

/// A digest of `v` as it goes over the wire, written straight into the hasher.
fn digest<T: Serialize>(v: &T) -> u64 {
    struct W(DefaultHasher);
    impl std::io::Write for W {
        fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
            self.0.write(b);
            Ok(b.len())
        }
        fn flush(&mut self) -> std::io::Result<()> {
            Ok(())
        }
    }
    let mut w = W(DefaultHasher::new());
    let _ = serde_json::to_writer(&mut w, v);
    w.0.finish()
}

/// Whether the main window is on screen (shown and not minimised).
pub fn window_shown(app: &AppHandle) -> bool {
    app.get_webview_window("main")
        .is_some_and(|w| w.is_visible().unwrap_or(true) && !w.is_minimized().unwrap_or(false))
}

impl Sent {
    /// Empties the journal and orders of `state` where they match the last
    /// push, and returns the names of the parts left out.
    fn strip(&mut self, state: &mut EngineState) -> Vec<&'static str> {
        let mut unchanged = Vec::new();
        let j = digest(&state.journal);
        if self.journal == Some(j) {
            state.journal = Vec::new();
            unchanged.push("journal");
        }
        self.journal = Some(j);
        let o = digest(&state.orders);
        if self.orders == Some(o) {
            state.orders = Vec::new();
            unchanged.push("orders");
        }
        self.orders = Some(o);
        unchanged
    }

    /// The tick push: the state, without what the window already has.
    pub fn emit(&mut self, app: &AppHandle, mut state: EngineState) {
        let unchanged = self.strip(&mut state);
        let _ = app.emit("engine://state", Push { state, unchanged });
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use pythia_core::engine::Engine;

    #[test]
    fn journal_and_orders_only_when_changed() {
        let mut e = Engine::new();
        e.tick();
        let mut sent = Sent::default();

        let mut first = e.state();
        let journal = first.journal.len();
        assert!(sent.strip(&mut first).is_empty(), "the first push is whole");
        assert_eq!(first.journal.len(), journal);

        let mut again = e.state();
        assert_eq!(sent.strip(&mut again), vec!["journal", "orders"]);
        assert!(again.journal.is_empty() && again.orders.is_empty());

        // The wire form: the parts left out are named, the rest is as before.
        let wire = serde_json::to_value(Push { state: again, unchanged: vec!["journal", "orders"] }).unwrap();
        assert_eq!(wire["unchanged"], serde_json::json!(["journal", "orders"]));
        assert!(wire.get("portfolio").is_some() && wire.get("forecastStats").is_some());

        // A new journal line (the kill switch writes one) and the journal goes out whole.
        e.toggle_kill();
        let mut changed = e.state();
        let names = sent.strip(&mut changed);
        assert_eq!(names, vec!["orders"], "a changed journal goes out whole");
        assert!(!changed.journal.is_empty());

        // A whole push leaves no `unchanged` key at all.
        let whole = serde_json::to_value(Push { state: e.state(), unchanged: Vec::new() }).unwrap();
        assert!(whole.get("unchanged").is_none());
    }
}
