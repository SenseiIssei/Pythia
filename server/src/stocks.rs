//! US shares over HTTP: search, a market for the order window, candles and
//! live trades for the chart. All read-only at Alpaca; the key never leaves
//! this process. The work is in `pythia_core::stocks`.

use super::*;
use axum::extract::Query;
use pythia_core::connectors::alpaca::assets::AssetHit;
use pythia_core::stocks::{self, ChartBar, StockEvent, StockLive};

pub(crate) fn routes() -> Router<AppState> {
    Router::new()
        .route("/api/stocks/search", get(search))
        .route("/api/stocks/add", post(add))
        .route("/api/stocks/bars", get(bars))
        .route("/api/stocks/live", get(live))
}

/// The one live line to Alpaca for this server.
fn hub() -> &'static Arc<StockLive> {
    static HUB: OnceLock<Arc<StockLive>> = OnceLock::new();
    HUB.get_or_init(StockLive::new)
}

type Answer<T> = Result<Json<T>, (StatusCode, String)>;

fn bad(why: String) -> (StatusCode, String) {
    (StatusCode::BAD_GATEWAY, why)
}

#[derive(Deserialize)]
struct Q {
    #[serde(default)]
    q: String,
}

async fn search(State(st): State<AppState>, Query(q): Query<Q>) -> Answer<Vec<AssetHit>> {
    let dir = state_file().and_then(|f| f.parent().map(std::path::Path::to_path_buf));
    stocks::search(&st.creds, dir.as_deref(), &q.q).await.map(Json).map_err(bad)
}

#[derive(Deserialize)]
struct Symbol {
    symbol: String,
    /// The window's price alarm markets: those never make room.
    #[serde(default)]
    keep: Vec<String>,
}

async fn add(State(st): State<AppState>, Json(r): Json<Symbol>) -> Answer<String> {
    let (_, _, feed) = alpaca_data_keys(&st.creds);
    let mut keep = r.keep;
    keep.extend(st.alert_files.watch.markets());
    let id = stocks::add_market(&st.engine, &st.creds, &feed, &r.symbol, &keep).await.map_err(bad)?;
    st.tx.send(&st.engine.lock().unwrap().state());
    Ok(Json(id))
}

#[derive(Deserialize)]
struct BarsQ {
    symbol: String,
    tf: String,
    before: Option<i64>,
    count: Option<usize>,
}

async fn bars(State(st): State<AppState>, Query(q): Query<BarsQ>) -> Answer<Vec<ChartBar>> {
    let (_, _, feed) = alpaca_data_keys(&st.creds);
    stocks::fetch_bars(&st.creds, &q.symbol, &q.tf, q.before, q.count.unwrap_or(stocks::MAX_BARS), &feed).await.map(Json).map_err(bad)
}

#[derive(Deserialize)]
struct LiveQ {
    symbol: String,
}

/// `GET /api/stocks/live?symbol=AAPL`: a WebSocket with this share's trades
/// and the line's state, as `StockEvent`s. Ends when the page closes it.
async fn live(State(st): State<AppState>, Query(q): Query<LiveQ>, ws: WebSocketUpgrade) -> impl IntoResponse {
    let keys = stocks::data_keys(&st.creds);
    ws.on_upgrade(move |socket| watch(socket, q.symbol, keys))
}

async fn watch(mut socket: WebSocket, symbol: String, keys: Option<(String, String)>) {
    let say = |ev: &StockEvent| Message::Text(serde_json::to_string(ev).unwrap_or_default());
    let Some((key, secret)) = keys else {
        let _ = socket.send(say(&StockEvent::State { state: "lost".into(), note: Some("Add your Alpaca key in Settings to see US shares".into()) })).await;
        return;
    };
    let (mut rx, _watch) = match hub().watch(&symbol, &key, &secret) {
        Ok(w) => w,
        Err(why) => {
            let _ = socket.send(say(&StockEvent::State { state: "lost".into(), note: Some(why) })).await;
            return;
        }
    };
    let symbol = symbol.trim().to_ascii_uppercase();
    loop {
        tokio::select! {
            ev = rx.recv() => match ev {
                Ok(ev) => {
                    let mine = match &ev { StockEvent::Tick { symbol: s, .. } => *s == symbol, StockEvent::State { .. } => true };
                    if mine && socket.send(say(&ev)).await.is_err() {
                        break;
                    }
                }
                // Fell behind: the newest trades follow.
                Err(tokio::sync::broadcast::error::RecvError::Lagged(_)) => continue,
                Err(_) => break,
            },
            msg = socket.recv() => if !matches!(msg, Some(Ok(_))) { break },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{to_bytes, Body};
    use axum::http::Request;
    use tower::ServiceExt;

    fn app() -> AppState {
        let log = alerts::AlertLog::default();
        AppState {
            engine: Arc::new(Mutex::new(Engine::new())),
            tx: stream::Listeners::default(),
            webhook: Arc::new(Mutex::new(None)),
            alert_sink: None,
            alert_log: log,
            alert_files: Arc::new(AlertFiles::default()),
            creds: Arc::new(credentials_from(&|_| None)),
        }
    }

    async fn call(st: &AppState, req: Request<Body>) -> (StatusCode, String) {
        let resp = routes().with_state(st.clone()).oneshot(req).await.unwrap();
        let code = resp.status();
        (code, String::from_utf8_lossy(&to_bytes(resp.into_body(), 1 << 16).await.unwrap()).into_owned())
    }

    fn add(symbol: &str) -> Request<Body> {
        Request::post("/api/stocks/add").header("content-type", "application/json").body(Body::from(format!("{{\"symbol\":\"{symbol}\"}}"))).unwrap()
    }

    #[tokio::test]
    async fn without_a_key_no_share_is_added_and_no_candles_are_read() {
        let st = app();
        let (code, why) = call(&st, add("PLTR")).await;
        assert_eq!(code, StatusCode::BAD_GATEWAY);
        assert!(why.contains("Alpaca key"), "{why}");
        assert!(!st.engine.lock().unwrap().has_market("alpaca:PLTR"));
        let (code, why) = call(&st, add("BTC/USD")).await;
        assert_eq!(code, StatusCode::BAD_GATEWAY);
        assert!(why.contains("not a US ticker"), "{why}");
        let (code, why) = call(&st, Request::get("/api/stocks/bars?symbol=PLTR&tf=1m").body(Body::empty()).unwrap()).await;
        assert_eq!(code, StatusCode::BAD_GATEWAY);
        assert!(why.contains("Alpaca key"), "{why}");
    }

    #[tokio::test]
    async fn a_share_the_engine_has_is_returned_without_asking_alpaca() {
        let st = app();
        st.engine.lock().unwrap().add_equity_market("PLTR", 30.0, 0.01, &[]).unwrap();
        let (code, body) = call(&st, add("pltr")).await;
        assert_eq!(code, StatusCode::OK, "{body}");
        assert_eq!(body, "\"alpaca:PLTR\"");
    }
}
