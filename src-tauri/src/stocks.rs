//! US shares for the desktop app: the calls the server offers over HTTP.
//! All read-only at Alpaca; the key stays in this process. The work is in
//! `pythia_core::stocks`.

use crate::commands::{credentials, get_prefs, push_state};
use crate::state::AppState;
use pythia_core::connectors::alpaca::assets::AssetHit;
use pythia_core::stocks::{self, ChartBar, StockLive, Watch};
use std::sync::{Arc, Mutex, OnceLock};
use tauri::{AppHandle, Emitter, Manager};

/// The one live line to Alpaca for this app.
fn hub() -> &'static Arc<StockLive> {
    static HUB: OnceLock<Arc<StockLive>> = OnceLock::new();
    HUB.get_or_init(StockLive::new)
}

/// The shares the window watches now and the task that passes their trades on.
static WATCHING: Mutex<Option<(Vec<Watch>, tauri::async_runtime::JoinHandle<()>)>> = Mutex::new(None);

#[tauri::command]
pub async fn stock_search(app: AppHandle, query: String) -> Result<Vec<AssetHit>, String> {
    let creds = credentials(app.state::<AppState>().inner());
    let dir = app.path().app_data_dir().ok();
    stocks::search(&creds, dir.as_deref(), &query).await
}

#[tauri::command]
pub async fn stock_add(app: AppHandle, symbol: String, keep: Option<Vec<String>>) -> Result<String, String> {
    let (engine, creds) = {
        let st = app.state::<AppState>();
        (st.engine.clone(), credentials(st.inner()))
    };
    let id = stocks::add_market(&engine, &creds, &get_prefs().alpaca_feed, &symbol, &keep.unwrap_or_default()).await?;
    push_state(&app);
    Ok(id)
}

#[tauri::command]
pub async fn stock_bars(app: AppHandle, symbol: String, tf: String, before: Option<i64>, count: Option<usize>) -> Result<Vec<ChartBar>, String> {
    let creds = credentials(app.state::<AppState>().inner());
    stocks::fetch_bars(&creds, &symbol, &tf, before, count.unwrap_or(stocks::MAX_BARS), &get_prefs().alpaca_feed).await
}

/// Watch these shares live; an empty list watches none. Their trades and the
/// line's state come as `stocks://event` events; the window keeps what it
/// asked for.
#[tauri::command]
pub fn stock_live(app: AppHandle, symbols: Vec<String>) -> Result<(), String> {
    let old = WATCHING.lock().unwrap().take();
    if symbols.is_empty() {
        if let Some((_, task)) = old {
            task.abort();
        }
        return Ok(());
    }
    let creds = credentials(app.state::<AppState>().inner());
    let (key, secret) = stocks::data_keys(&creds).ok_or("Add your Alpaca key in Settings to see US shares")?;
    let mut watches = Vec::new();
    let mut rx = None;
    for s in symbols.iter().take(20) {
        let (r, w) = hub().watch(s, &key, &secret)?;
        watches.push(w);
        rx.get_or_insert(r);
    }
    // The new watches are in place before the old ones go: the line stays open.
    if let Some((_, task)) = old {
        task.abort();
    }
    let Some(mut rx) = rx else { return Ok(()) };
    let task = tauri::async_runtime::spawn(async move {
        loop {
            match rx.recv().await {
                Ok(ev) => {
                    let _ = app.emit("stocks://event", &ev);
                }
                Err(tokio::sync::broadcast::error::RecvError::Lagged(_)) => continue,
                Err(_) => break,
            }
        }
    });
    *WATCHING.lock().unwrap() = Some((watches, task));
    Ok(())
}
