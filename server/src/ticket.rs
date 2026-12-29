//! The order ticket over HTTP: preview, confirm, cancel, levels and the
//! switch for real orders by hand. The rules live in
//! `pythia_core::engine::ticket`; nothing here decides anything.

use super::*;
use pythia_core::engine::day_rules::DayRules;
use pythia_core::engine::euro::Currency;
use pythia_core::engine::parts::TargetPart;
use pythia_core::engine::ticket::{HandLimits, TicketPreview, TicketRequest, TicketSent};

pub(crate) fn routes() -> Router<AppState> {
    Router::new()
        .route("/api/ticket/preview", post(preview))
        .route("/api/ticket/confirm", post(confirm))
        .route("/api/ticket/cancel", post(cancel))
        .route("/api/ticket/draft/drop", post(draft_drop))
        .route("/api/ticket/levels", post(levels))
        .route("/api/ticket/live", post(live))
        .route("/api/ticket/limits", post(limits))
        .route("/api/ticket/stops", post(stops))
        .route("/api/ticket/day", post(day))
        .route("/api/account/check", get(check))
        .route("/api/ticket/price", get(price))
        .route("/api/auto/create", post(auto_create))
        .route("/api/auto/pause", post(auto_pause))
        .route("/api/auto/resume", post(auto_resume))
        .route("/api/auto/delete", post(auto_delete))
        .route("/api/auto/forecast", post(auto_forecast))
}

type Answer<T> = Result<Json<T>, (StatusCode, String)>;

/// Run one engine call and send the new state to every open page.
fn act<T>(st: &AppState, f: impl FnOnce(&mut Engine) -> Result<T, String>) -> Answer<T> {
    let mut e = st.engine.lock().unwrap();
    let r = f(&mut e);
    e.wake_host();
    st.tx.send(&e.state());
    r.map(Json).map_err(|why| (StatusCode::CONFLICT, why))
}

async fn preview(State(st): State<AppState>, Json(r): Json<TicketRequest>) -> Json<TicketPreview> {
    Json(execution::ticket_preview(&st.engine, &st.creds, r).await)
}

#[derive(Deserialize)]
struct Token {
    token: String,
}

async fn confirm(State(st): State<AppState>, Json(r): Json<Token>) -> Answer<TicketSent> {
    act(&st, |e| e.ticket_confirm(&r.token))
}

#[derive(Deserialize)]
struct Id {
    id: String,
}

async fn cancel(State(st): State<AppState>, Json(r): Json<Id>) -> Answer<()> {
    act(&st, |e| e.ticket_cancel(&r.id))
}

async fn draft_drop(State(st): State<AppState>, Json(r): Json<Id>) -> Answer<()> {
    act(&st, |e| e.draft_drop(&r.id))
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Levels {
    key: String,
    stop_loss: Option<f64>,
    take_profit: Option<f64>,
    /// Several targets instead of `take_profit`.
    #[serde(default)]
    targets: Vec<TargetPart>,
    /// Only the stop-loss changes.
    #[serde(default)]
    keep_targets: bool,
}

async fn levels(State(st): State<AppState>, Json(r): Json<Levels>) -> Answer<()> {
    act(&st, |e| match (r.keep_targets, &r.targets[..]) {
        (true, _) => e.hand_move_stop(&r.key, r.stop_loss),
        (_, []) => e.hand_set_levels(&r.key, r.stop_loss, r.take_profit),
        (_, t) => e.hand_set_targets(&r.key, r.stop_loss, t),
    })
}

#[derive(Deserialize)]
struct Live {
    venue: Venue,
    on: bool,
    #[serde(default)]
    phrase: String,
}

async fn live(State(st): State<AppState>, Json(r): Json<Live>) -> Answer<()> {
    act(&st, |e| e.hand_set_live(r.venue, r.on, &r.phrase))
}

async fn day(State(st): State<AppState>, Json(r): Json<DayRules>) -> Answer<bool> {
    act(&st, |e| e.hand_set_day_rules(r))
}

async fn limits(State(st): State<AppState>, Json(r): Json<HandLimits>) -> Answer<()> {
    act(&st, |e| e.hand_set_limits(r))
}

#[derive(Deserialize)]
struct Stops {
    /// True: Chartaurus watches the stops itself instead of the exchange.
    here: bool,
}

async fn stops(State(st): State<AppState>, Json(r): Json<Stops>) -> Answer<()> {
    act(&st, |e| {
        e.hand_set_stops_here(r.here);
        Ok(())
    })
}

#[derive(Deserialize)]
struct PriceOf {
    market: String,
    #[serde(default)]
    demo: bool,
    #[serde(default)]
    currency: Currency,
}

async fn price(
    State(st): State<AppState>,
    axum::extract::Query(q): axum::extract::Query<PriceOf>,
) -> Answer<execution::VenuePrice> {
    execution::venue_price(&st.engine, &st.creds, &q.market, q.demo, q.currency).await.map(Json).map_err(|why| (StatusCode::CONFLICT, why))
}

#[derive(Deserialize)]
struct Check {
    venue: Venue,
    #[serde(default)]
    demo: bool,
}

async fn check(
    State(st): State<AppState>,
    axum::extract::Query(q): axum::extract::Query<Check>,
) -> Json<execution::AccountCheck> {
    Json(execution::check_account(&st.creds, q.venue, q.demo).await)
}

// ── auto plans: each order they make is one hand order (engine::auto_plan) ──

use pythia_core::engine::auto_plan::{Forecast, PlanKind, PlanSpec, Series};
use pythia_core::engine::ticket::TicketRoute;

async fn auto_create(State(st): State<AppState>, Json(s): Json<PlanSpec>) -> Answer<String> {
    act(&st, |e| e.auto_create(s))
}

async fn auto_pause(State(st): State<AppState>, Json(r): Json<Id>) -> Answer<()> {
    act(&st, |e| e.auto_pause(&r.id))
}

#[derive(Deserialize)]
struct Resume {
    id: String,
    #[serde(default)]
    phrase: String,
}

async fn auto_resume(State(st): State<AppState>, Json(r): Json<Resume>) -> Answer<String> {
    act(&st, |e| e.auto_resume(&r.id, &r.phrase))
}

async fn auto_delete(State(st): State<AppState>, Json(r): Json<Id>) -> Answer<()> {
    act(&st, |e| e.auto_delete(&r.id))
}

#[derive(Deserialize)]
struct Ask {
    kind: PlanKind,
    route: TicketRoute,
    #[serde(default)]
    amount: f64,
    #[serde(default)]
    series: Vec<Series>,
}

async fn auto_forecast(State(st): State<AppState>, Json(r): Json<Ask>) -> Answer<Forecast> {
    let f = st.engine.lock().unwrap().auto_forecast(&r.kind, r.route, r.amount, &r.series);
    f.map(Json).map_err(|why| (StatusCode::UNPROCESSABLE_ENTITY, why))
}
