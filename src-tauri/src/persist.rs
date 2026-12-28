//! State persistence. Saves the engine to `state.json` in the OS app-data dir
//! so the daemon resumes exactly where it left off.

use crate::state::AppState;
use std::fs;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{AppHandle, Manager};

fn state_file(app: &AppHandle) -> Option<PathBuf> {
    let dir = app.path().app_data_dir().ok()?;
    let _ = fs::create_dir_all(&dir);
    Some(dir.join("state.json"))
}

/// The saved state is there but cannot be read, not even moved aside. Saving
/// now would replace the only copy with an empty book.
static KEEP_OFF: AtomicBool = AtomicBool::new(false);

/// Atomic: a crash mid-save leaves the previous file, not a truncated one
/// (see `pythia_core::persist`). A failure goes to the journal.
pub fn save(app: &AppHandle) {
    if KEEP_OFF.load(Ordering::Relaxed) {
        return;
    }
    let Some(path) = state_file(app) else { return };
    let Some(st) = app.try_state::<AppState>() else { return };
    let _ = pythia_core::persist::save_engine(&path, &st.engine);
}

/// A file that does not parse is moved aside (`state.json.unreadable-<time>`)
/// before the app starts fresh, so the next save cannot overwrite it. Either
/// way the person hears of it: positions and stops are in there.
pub fn load(app: &AppHandle) {
    use pythia_core::persist::Loaded;
    let Some(path) = state_file(app) else { return };
    match pythia_core::persist::load(&path) {
        Loaded::Missing => {}
        Loaded::Restored(data) => {
            if let Some(st) = app.try_state::<AppState>() {
                st.engine.lock().unwrap().apply_persisted(*data);
            }
        }
        Loaded::Unreadable { error, moved_to: Some(to) } => tell(
            app,
            format!(
                "The saved state could not be read, so Chartaurus starts empty. Look at your exchange for open orders and positions: Chartaurus does not know them any more.\n\nThe old file is kept as {}\n\n{error}",
                to.display()
            ),
            false,
        ),
        Loaded::Unreadable { error, moved_to: None } => {
            KEEP_OFF.store(true, Ordering::Relaxed);
            tell(app, format!("The saved state is in use or locked, so Chartaurus closes without touching it. Start it again in a moment.\n\n{}\n\n{error}", path.display()), true);
        }
    }
}

fn tell(app: &AppHandle, text: String, close: bool) {
    use tauri_plugin_dialog::{DialogExt, MessageDialogKind};
    let handle = app.clone();
    app.dialog().message(text).title("Chartaurus").kind(MessageDialogKind::Error).show(move |_| {
        if close {
            handle.exit(1);
        }
    });
}
