//! The user's MCP servers over HTTP. This port has no login, so no command is
//! ever taken from it: the servers are the ones in the file `PYTHIA_MCP_FILE`
//! names. The rules live in `pythia_core::mcp`.

use super::*;
use pythia_core::mcp::{Answer, McpHub, McpView, ToolsView};

type Hub = State<Arc<McpHub>>;
type Reply<T> = Result<Json<T>, (StatusCode, String)>;

pub(crate) fn routes() -> Router<AppState> {
    let hub = Arc::new(McpHub::new(env_str("PYTHIA_MCP_FILE").map(Into::into), false));
    Router::new()
        .route("/api/mcp", get(|State(h): Hub| async move { Json::<McpView>(h.view()) }))
        .route("/api/mcp/tools", post(tools))
        .route("/api/mcp/release", post(release))
        .route("/api/mcp/call", post(call))
        .with_state(hub)
}

fn reply<T>(r: Result<T, String>) -> Reply<T> {
    r.map(Json).map_err(|why| (StatusCode::CONFLICT, why))
}

#[derive(Deserialize)]
struct Tools {
    id: String,
    #[serde(default)]
    seen: String,
}

async fn tools(State(h): Hub, Json(r): Json<Tools>) -> Reply<ToolsView> {
    reply(h.tools(&r.id, &r.seen).await)
}

#[derive(Deserialize)]
struct Release {
    id: String,
    tool: String,
    #[serde(default)]
    seen: String,
    on: bool,
}

async fn release(State(h): Hub, Json(r): Json<Release>) -> Reply<()> {
    reply(h.release(&r.id, &r.tool, &r.seen, r.on).await)
}

#[derive(Deserialize)]
struct Call {
    id: String,
    tool: String,
    arguments: serde_json::Value,
}

async fn call(State(h): Hub, Json(r): Json<Call>) -> Reply<Answer> {
    reply(h.call(&r.id, &r.tool, r.arguments).await)
}
