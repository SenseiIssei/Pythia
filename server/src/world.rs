//! Currencies, metals and shares of other countries over HTTP, with the
//! owner's own data keys from the environment (`TIINGO_TOKEN`,
//! `ALPHAVANTAGE_KEY`). The work is in `pythia_core::world`.

use super::*;
use axum::extract::Query;
use pythia_core::stocks::{ChartBar, MAX_BARS};
use pythia_core::world::{self, WorldHit};

pub(crate) fn routes() -> Router<AppState> {
    Router::new().route("/api/world/search", get(search)).route("/api/world/bars", get(bars))
}

type Answer<T> = Result<Json<T>, (StatusCode, String)>;

fn bad(why: String) -> (StatusCode, String) {
    (StatusCode::BAD_GATEWAY, why)
}

fn key(source: &str) -> Result<String, (StatusCode, String)> {
    world::key_from(|s| std::env::var(world::env_name(s)).ok(), source).map_err(bad)
}

#[derive(Deserialize)]
struct Q {
    source: String,
    #[serde(default)]
    q: String,
}

async fn search(Query(q): Query<Q>) -> Answer<Vec<WorldHit>> {
    world::search(&q.source, &key(&q.source)?, &q.q).await.map(Json).map_err(bad)
}

#[derive(Deserialize)]
struct BarsQ {
    source: String,
    symbol: String,
    tf: String,
    before: Option<i64>,
    count: Option<usize>,
}

async fn bars(Query(q): Query<BarsQ>) -> Answer<Vec<ChartBar>> {
    world::fetch_bars(&q.source, &key(&q.source)?, &q.symbol, &q.tf, q.before, q.count.unwrap_or(MAX_BARS)).await.map(Json).map_err(bad)
}
