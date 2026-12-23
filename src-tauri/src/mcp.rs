//! The user's MCP servers in the desktop app. The rules live in
//! `pythia_core::mcp`; here the user may also add and remove servers, and
//! switch on what AI programs may read.

use std::sync::Arc;

use pythia_core::mcp::desk::{Desk, DeskView};
use pythia_core::mcp::{Access, Answer, McpHub, McpView, ToolsView};
use tauri::State;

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
