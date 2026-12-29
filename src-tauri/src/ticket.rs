//! The order ticket for the desktop app: the same calls the server offers
//! over HTTP. The rules live in `pythia_core::engine::ticket`.

use crate::commands::{credentials, push_state};
use crate::state::AppState;
use pythia_core::connectors::Venue;
use pythia_core::engine::day_rules::DayRules;
use pythia_core::engine::euro::Currency;
use pythia_core::engine::parts::TargetPart;
use pythia_core::engine::ticket::{HandLimits, TicketPreview, TicketRequest, TicketSent};
use pythia_core::engine::Engine;
use pythia_core::execution::{self, AccountCheck, VenuePrice};
use tauri::{AppHandle, Manager};

fn act<T>(app: &AppHandle, f: impl FnOnce(&mut Engine) -> Result<T, String>) -> Result<T, String> {
    let r = f(&mut app.state::<AppState>().engine.lock().unwrap());
    push_state(app);
    r
}

#[tauri::command]
pub async fn ticket_preview(app: AppHandle, request: TicketRequest) -> Result<TicketPreview, String> {
    let (engine, creds) = {
        let st = app.state::<AppState>();
        (st.engine.clone(), credentials(st.inner()))
    };
    Ok(execution::ticket_preview(&engine, &creds, request).await)
}

#[tauri::command]
pub fn ticket_confirm(app: AppHandle, token: String) -> Result<TicketSent, String> {
    act(&app, |e| e.ticket_confirm(&token))
}

#[tauri::command]
pub fn ticket_cancel(app: AppHandle, id: String) -> Result<(), String> {
    act(&app, |e| e.ticket_cancel(&id))
}

#[tauri::command]
pub fn draft_drop(app: AppHandle, id: String) -> Result<(), String> {
    act(&app, |e| e.draft_drop(&id))
}

#[tauri::command]
pub fn hand_levels(
    app: AppHandle,
    key: String,
    stop_loss: Option<f64>,
    take_profit: Option<f64>,
    targets: Vec<TargetPart>,
    keep_targets: bool,
) -> Result<(), String> {
    act(&app, |e| match (keep_targets, &targets[..]) {
        (true, _) => e.hand_move_stop(&key, stop_loss),
        (_, []) => e.hand_set_levels(&key, stop_loss, take_profit),
        (_, t) => e.hand_set_targets(&key, stop_loss, t),
    })
}

#[tauri::command]
pub fn hand_live(app: AppHandle, venue: Venue, on: bool, phrase: String) -> Result<(), String> {
    act(&app, |e| e.hand_set_live(venue, on, &phrase))
}

#[tauri::command]
pub fn hand_day(app: AppHandle, rules: DayRules) -> Result<bool, String> {
    act(&app, |e| e.hand_set_day_rules(rules))
}

#[tauri::command]
pub fn hand_limits(app: AppHandle, limits: HandLimits) -> Result<(), String> {
    act(&app, |e| e.hand_set_limits(limits))
}

#[tauri::command]
pub fn hand_stops_here(app: AppHandle, here: bool) -> Result<(), String> {
    act(&app, |e| {
        e.hand_set_stops_here(here);
        Ok(())
    })
}

#[tauri::command]
pub async fn ticket_price(app: AppHandle, market: String, demo: bool, currency: Currency) -> Result<VenuePrice, String> {
    let (engine, creds) = {
        let st = app.state::<AppState>();
        (st.engine.clone(), credentials(st.inner()))
    };
    execution::venue_price(&engine, &creds, &market, demo, currency).await
}

#[tauri::command]
pub async fn account_check(app: AppHandle, venue: Venue, demo: bool) -> Result<AccountCheck, String> {
    let creds = credentials(app.state::<AppState>().inner());
    Ok(execution::check_account(&creds, venue, demo).await)
}

// ── auto plans: each order they make is one hand order (engine::auto_plan) ──

use pythia_core::engine::auto_plan::{Forecast, PlanKind, PlanSpec, Series};
use pythia_core::engine::ticket::TicketRoute;

#[tauri::command]
pub fn auto_create(app: AppHandle, spec: PlanSpec) -> Result<String, String> {
    act(&app, |e| e.auto_create(spec))
}

#[tauri::command]
pub fn auto_pause(app: AppHandle, id: String) -> Result<(), String> {
    act(&app, |e| e.auto_pause(&id))
}

#[tauri::command]
pub fn auto_resume(app: AppHandle, id: String, phrase: String) -> Result<String, String> {
    act(&app, |e| e.auto_resume(&id, &phrase))
}

#[tauri::command]
pub fn auto_delete(app: AppHandle, id: String) -> Result<(), String> {
    act(&app, |e| e.auto_delete(&id))
}

#[tauri::command]
pub fn auto_forecast(app: AppHandle, kind: PlanKind, route: TicketRoute, amount: f64, series: Vec<Series>) -> Result<Forecast, String> {
    app.state::<AppState>().engine.lock().unwrap().auto_forecast(&kind, route, amount, &series)
}
