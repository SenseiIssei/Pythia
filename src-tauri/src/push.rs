//! The state pushed to the window over `engine://state`.
//!
//! Once per tick and only while the window is on screen: a window in the tray
//! or minimised gets nothing, and the full state the moment it is shown again
//! (see `lib.rs`). A tick push carries the parts of the state that changed
//! since the last one and names the others in `unchanged`
//! (`pythia_core::push`); the window keeps the ones it has.

use pythia_core::engine::EngineState;
use pythia_core::push::Changes;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use tauri::{AppHandle, Emitter, Manager};

/// The window got a whole state between two ticks: the next tick push is whole
/// too, because what it has is no longer what the last tick sent.
static WHOLE_NEXT: AtomicBool = AtomicBool::new(false);

/// What the last tick push carried.
#[derive(Default)]
pub struct Sent(Changes);

/// Whether the main window is on screen (shown and not minimised).
pub fn window_shown(app: &AppHandle) -> bool {
    app.get_webview_window("main")
        .is_some_and(|w| w.is_visible().unwrap_or(true) && !w.is_minimized().unwrap_or(false))
}

/// The page got a state some other way than with a tick.
pub fn whole_next() {
    WHOLE_NEXT.store(true, Relaxed);
}

/// The whole state, at once.
pub fn whole(app: &AppHandle, state: EngineState) {
    whole_next();
    let _ = app.emit("engine://state", state);
}

impl Sent {
    fn next(&mut self, state: &EngineState) -> String {
        if WHOLE_NEXT.swap(false, Relaxed) {
            self.0 = Changes::default();
        }
        self.0.json(state)
    }

    /// The tick push: the state, without what the window already has.
    pub fn emit(&mut self, app: &AppHandle, state: &EngineState) {
        let _ = app.emit_str("engine://state", self.next(state));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use pythia_core::engine::Engine;

    #[test]
    fn a_whole_state_between_two_ticks_makes_the_next_tick_push_whole() {
        let mut e = Engine::new();
        e.tick();
        let mut sent = Sent::default();
        let push = |sent: &mut Sent, e: &Engine| serde_json::from_str::<serde_json::Value>(&sent.next(&e.state())).unwrap();
        assert!(push(&mut sent, &e).get("unchanged").is_none(), "the first push is whole");
        assert!(push(&mut sent, &e).get("journal").is_none(), "the same journal is not sent again");
        WHOLE_NEXT.store(true, Relaxed);
        let next = push(&mut sent, &e);
        assert!(next.get("unchanged").is_none() && next.get("journal").is_some());
    }
}
