//! What the window costs while nobody looks at it.
//!
//! A web view goes on drawing and holds about 270 MB when its window is in the
//! tray, because hiding the window does not tell it. So on Windows:
//!
//! 1. In the tray or minimised, the page is told that it is hidden (its charts
//!    and polls stop by themselves) and the web view gives back what it can.
//! 2. After [`CLOSE_AFTER`] in the tray the page is closed, web view and all,
//!    and opened again where it was when the person comes back. The engine is
//!    not touched by this. A page that still has something to do says so
//!    (`keepOpen.ts`: price alerts, opened tax files, a practice day, a
//!    calculation), and one that says nothing is left alone.
//!
//! Elsewhere the window is left as it is: not tried there.

use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Manager, PhysicalPosition, PhysicalSize, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

/// Long enough for looking away for a moment, and for an alert's message to be sent.
/// Until then the web view keeps about 200 MB; opening it again takes under a second.
pub const CLOSE_AFTER: Duration = Duration::from_secs(2 * 60);

/// What a closed window needs to come back as it was.
struct Left {
    page: String,
    at: Option<PhysicalPosition<i32>>,
    size: Option<PhysicalSize<u32>>,
    maximized: bool,
}

#[derive(Default)]
struct Rest {
    /// Off the screen since.
    away: Option<Instant>,
    /// In the tray since; minimised does not count.
    tray: Option<Instant>,
    /// The page has had nothing to do since; `None` until it says so.
    free: Option<Instant>,
    left: Option<Left>,
}

#[derive(Default)]
pub struct Resting(Mutex<Rest>);

/// Both the tray and the page's "nothing to do" have to be this old.
fn may_close(tray: Option<Instant>, free: Option<Instant>, now: Instant) -> bool {
    match (tray, free) {
        (Some(t), Some(f)) => now.duration_since(t.max(f)) >= CLOSE_AFTER,
        _ => false,
    }
}

/// The page tells whether it may be closed while it is in the tray.
#[tauri::command]
pub fn page_free(resting: tauri::State<'_, Resting>, free: bool) {
    let mut r = resting.0.lock().unwrap();
    r.free = if free { r.free.or_else(|| Some(Instant::now())) } else { None };
}

/// Whether the page is closed and the app lives on in the tray.
pub fn page_closed(app: &AppHandle) -> bool {
    app.state::<Resting>().0.lock().unwrap().left.is_some()
}

/// Looks whether the window is on screen and saves or wakes accordingly. Runs
/// on the main thread, so it cannot cross the person's click on the tray.
pub fn follow(app: &AppHandle) {
    if !cfg!(windows) {
        return;
    }
    let h = app.clone();
    let _ = app.run_on_main_thread(move || look(&h));
}

fn look(app: &AppHandle) {
    let Some(w) = app.get_webview_window("main") else { return };
    let shown = crate::push::window_shown(app);
    let in_tray = !w.is_visible().unwrap_or(true);
    let now = Instant::now();
    let (turned, close) = {
        let resting = app.state::<Resting>();
        let mut r = resting.0.lock().unwrap();
        let turned = r.away.is_some() == shown;
        r.away = if shown { None } else { r.away.or(Some(now)) };
        r.tray = if in_tray { r.tray.or(Some(now)) } else { None };
        (turned, may_close(r.tray, r.free, now))
    };
    if turned {
        let page: &tauri::Webview = w.as_ref();
        let _ = if shown { page.show() } else { page.hide() };
        spare_memory(&w, !shown);
    }
    if close {
        let left = Left {
            page: w.url().ok().and_then(|u| u.query().map(|q| format!("index.html?{q}"))).unwrap_or_else(|| "index.html".into()),
            at: w.outer_position().ok(),
            size: w.inner_size().ok(),
            maximized: w.is_maximized().unwrap_or(false),
        };
        let resting = app.state::<Resting>();
        *resting.0.lock().unwrap() = Rest { left: Some(left), ..Rest::default() };
        if w.destroy().is_err() {
            resting.0.lock().unwrap().left = None;
        }
    }
}

/// Opens a page that was closed in the tray again, where it was. False when none was.
pub fn reopen(app: &AppHandle) -> bool {
    let Some(left) = app.state::<Resting>().0.lock().unwrap().left.take() else { return false };
    let h = app.clone();
    // Not from the event itself: on Windows a window made there can wait for itself.
    tauri::async_runtime::spawn(async move {
        match open(&h, &left) {
            Ok(w) => {
                let _ = w.show();
                let _ = w.set_focus();
                follow(&h);
                crate::commands::push_state(&h);
            }
            Err(e) => {
                eprintln!("the window did not open: {e}");
                h.state::<Resting>().0.lock().unwrap().left = Some(left);
            }
        }
    });
    true
}

fn open(app: &AppHandle, left: &Left) -> tauri::Result<WebviewWindow> {
    let mut config = app.config().app.windows[0].clone();
    config.url = WebviewUrl::App(left.page.clone().into());
    config.visible = false;
    let w = WebviewWindowBuilder::from_config(app, &config)?.build()?;
    if let Some(s) = left.size {
        let _ = w.set_size(s);
    }
    if let Some(p) = left.at {
        let _ = w.set_position(p);
    }
    if left.maximized {
        let _ = w.maximize();
    }
    Ok(w)
}

#[cfg(windows)]
fn spare_memory(w: &WebviewWindow, low: bool) {
    let _ = w.with_webview(move |v| {
        use webview2_com::Microsoft::Web::WebView2::Win32::{
            ICoreWebView2_19, COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW, COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL,
        };
        use windows_core::Interface;
        let level = if low { COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW } else { COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL };
        // An older WebView2 does not know it and simply stays as it is.
        // SAFETY: called on the main thread, where the web view lives.
        let _ = unsafe { v.controller().CoreWebView2() }
            .and_then(|c| c.cast::<ICoreWebView2_19>())
            .and_then(|c| unsafe { c.SetMemoryUsageTargetLevel(level) });
    });
}

#[cfg(not(windows))]
fn spare_memory(_: &WebviewWindow, _: bool) {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn closes_only_a_free_page_that_was_long_in_the_tray() {
        let t = Instant::now();
        let late = t + CLOSE_AFTER;
        assert!(may_close(Some(t), Some(t), late));
        assert!(!may_close(Some(t), Some(t), late - Duration::from_secs(1)));
        // An alert went off just now: its message is still on its way.
        assert!(!may_close(Some(t), Some(late), late));
        // Busy, or a page that never said anything.
        assert!(!may_close(Some(t), None, late + CLOSE_AFTER));
        // On screen or minimised.
        assert!(!may_close(None, Some(t), late + CLOSE_AFTER));
    }
}
