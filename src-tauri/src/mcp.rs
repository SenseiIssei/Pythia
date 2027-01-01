//! The user's MCP servers in the desktop app. The rules live in
//! `pythia_core::mcp`; here the user may also add and remove servers, sign in
//! at one on the web, and switch on what AI programs may read.

use std::sync::Arc;

use pythia_core::llm::{LlmConfig, Provider};
use pythia_core::mcp::desk::{Desk, DeskView};
use pythia_core::mcp::own::{Assistant, Question, Reply};
use pythia_core::mcp::{Access, Answer, McpHub, McpView, ToolsView};
use pythia_core::roles::{self, Ask, Entry, Price, Roles, Setup, Step, View};
use tauri::ipc::Channel;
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

/// The user's model with the key from the key store.
fn model_of(provider: &str, model: String, job: &str) -> Result<LlmConfig, String> {
    let p = Provider::parse(provider).ok_or("unknown provider")?;
    Ok(crate::commands::llm_config(p, model, 120)?.with_job(job))
}

/// Ask Chartaurus's own assistant.
#[tauri::command]
pub async fn own_ask(own: State<'_, Assistant>, provider: String, model: String, question: Question) -> Result<Reply, String> {
    own.ask(model_of(&provider, model, "assistant")?, question).await
}

#[tauri::command]
pub fn own_stop(own: State<'_, Assistant>) {
    own.stop();
}

/// Let the four roles weigh a market. `step` hears of each role that is done.
#[tauri::command]
pub async fn roles_ask(roles: State<'_, Roles>, provider: String, model: String, ask: Ask, step: Channel<Step>) -> Result<Entry, String> {
    let on = |s| {
        let _ = step.send(s);
    };
    roles.ask(model_of(&provider, model, "roles")?, ask, on).await
}

#[tauri::command]
pub fn roles_stop(roles: State<'_, Roles>) {
    roles.stop();
}

#[tauri::command]
pub fn roles_price(provider: String, model: String, setup: Setup) -> Option<Price> {
    roles::price(Provider::parse(&provider)?, &model, &setup)
}

#[tauri::command]
pub async fn roles_view(roles: State<'_, Roles>) -> Result<View, String> {
    roles.view()
}

#[tauri::command]
pub async fn roles_settle(roles: State<'_, Roles>, id: u64, end: f64) -> Result<View, String> {
    roles.settle(id, end)
}

#[tauri::command]
pub async fn roles_clear(roles: State<'_, Roles>) -> Result<View, String> {
    roles.clear()
}
