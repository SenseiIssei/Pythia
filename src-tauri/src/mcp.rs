//! The user's MCP servers in the desktop app. The rules live in
//! `pythia_core::mcp`; here the user may also add and remove servers, sign in
//! at one on the web, and switch on what AI programs may read.

use std::sync::Arc;

use pythia_core::llm::{LlmConfig, Provider};
use pythia_core::mcp::desk::{Desk, DeskView};
use pythia_core::mcp::own::{Assistant, Question, Reply};
use pythia_core::mcp::{Access, Answer, McpHub, McpView, ToolsView};
use tauri::{AppHandle, State};
use tauri_plugin_shell::ShellExt;

pub type Hub = Arc<McpHub>;

#[tauri::command]
pub fn mcp_view(hub: State<'_, Hub>) -> McpView {
    hub.view()
}

#[tauri::command]
pub fn mcp_add(hub: State<'_, Hub>, name: String, command: String, args: Vec<String>) -> Result<(), String> {
    hub.add(&name, &command, args)
}

#[tauri::command]
pub fn mcp_add_web(hub: State<'_, Hub>, name: String, url: String) -> Result<(), String> {
    hub.add_web(&name, &url)
}

/// Opens the server's sign-in page in the user's browser and waits for them.
#[tauri::command]
pub async fn mcp_sign_in(app: AppHandle, hub: State<'_, Hub>, id: String, issuer: String, client: String) -> Result<(), String> {
    // The core only hands out https addresses here.
    #[allow(deprecated)]
    let open = |page: &str| app.shell().open(page, None).map_err(|e| format!("could not open the browser: {e}"));
    hub.sign_in(&id, &issuer, &client, open).await
}

#[tauri::command]
pub fn mcp_sign_in_stop(hub: State<'_, Hub>) {
    hub.sign_in_stop();
}

#[tauri::command]
pub async fn mcp_sign_out(hub: State<'_, Hub>, id: String) -> Result<(), String> {
    hub.sign_out(&id).await
}

#[tauri::command]
pub async fn mcp_remove(hub: State<'_, Hub>, id: String) -> Result<(), String> {
    hub.remove(&id).await
}

#[tauri::command]
pub async fn mcp_tools(hub: State<'_, Hub>, id: String, seen: String) -> Result<ToolsView, String> {
    hub.tools(&id, &seen).await
}

#[tauri::command]
pub async fn mcp_release(hub: State<'_, Hub>, id: String, tool: String, seen: String, on: bool) -> Result<(), String> {
    hub.release(&id, &tool, &seen, on).await
}

#[tauri::command]
pub async fn mcp_call(hub: State<'_, Hub>, id: String, tool: String, arguments: serde_json::Value) -> Result<Answer, String> {
    hub.call(&id, &tool, arguments).await
}

#[tauri::command]
pub fn mcp_desk(desk: State<'_, Arc<Desk>>) -> DeskView {
    desk.view()
}

#[tauri::command]
pub async fn mcp_desk_set(desk: State<'_, Arc<Desk>>, access: Access) -> Result<DeskView, String> {
    desk.set(access).await
}

/// Ask Chartaurus's own assistant. The key comes from the key store.
#[tauri::command]
pub async fn own_ask(own: State<'_, Assistant>, provider: String, model: String, question: Question) -> Result<Reply, String> {
    let p = Provider::parse(&provider).ok_or("unknown provider")?;
    let key = crate::commands::ai_keys().remove(p.id()).unwrap_or_default();
    if p.needs_key() && key.trim().is_empty() {
        return Err("this provider has no key yet. Add one in Settings, under AI providers".into());
    }
    let cfg = LlmConfig::new(p, model, key).with_job("assistant").with_timeout(std::time::Duration::from_secs(120));
    own.ask(cfg, question).await
}

#[tauri::command]
pub fn own_stop(own: State<'_, Assistant>) {
    own.stop();
}
