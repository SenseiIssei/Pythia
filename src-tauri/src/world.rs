//! Currencies, metals and shares of other countries with the owner's own
//! data key, for the desktop app. The work is in `pythia_core::world`.

use pythia_core::stocks::{ChartBar, MAX_BARS};
use pythia_core::vault;
use pythia_core::world::{self, WorldHit};

fn key(source: &str) -> Result<String, String> {
    world::key_from(|s| vault::get(s)?.remove("key"), source)
}

#[tauri::command]
pub async fn world_search(source: String, query: String) -> Result<Vec<WorldHit>, String> {
    world::search(&source, &key(&source)?, &query).await
}

#[tauri::command]
pub async fn world_bars(source: String, symbol: String, tf: String, before: Option<i64>, count: Option<usize>) -> Result<Vec<ChartBar>, String> {
    world::fetch_bars(&source, &key(&source)?, &symbol, &tf, before, count.unwrap_or(MAX_BARS)).await
}
