//! Price alarms this server watches while the person's devices are off: the
//! list on disk, its routes, and the task that looks after each closed candle.
//! The rules live in `pythia_core::engine::alarms`.
//!
//! The task sleeps until the next candle of a watched market can be there, and
//! without an alarm until one is set. It asks no exchange for anything.

use std::path::{Path, PathBuf};

use super::*;
use pythia_core::engine::alarms::{self, Alarm, Book, Claim, Hit, NewAlarm};

/// A candle that should be there and is not: looked for again after this.
const AGAIN: i64 = 30_000;
/// The feeds read once a minute, so a candle is there a little after its close.
const LONGEST_NAP: i64 = 3_600_000;
/// How far the list was looked at is written at most this often.
const SAVE_SEEN: i64 = 3_600_000;

/// The list and where it is kept.
#[derive(Debug, Default)]
pub(crate) struct Desk {
    book: Mutex<Book>,
    /// Next to the engine's state file. `None`: nowhere, so nothing can be set.
    path: Option<PathBuf>,
    changed: tokio::sync::Notify,
}

impl Desk {
    /// Reads the list kept beside the engine's state file.
    pub(crate) fn open(state_file: Option<PathBuf>) -> Arc<Self> {
        let path = state_file.map(|p| p.with_extension("alarms.json"));
        let book = path.as_deref().map(read).unwrap_or_default();
        Arc::new(Self { book: Mutex::new(book), path, changed: Default::default() })
    }

    /// Change the list and write it. When it cannot be written nothing changes.
    fn change<T>(&self, f: impl FnOnce(&mut Book) -> Result<T, String>) -> Result<T, (StatusCode, String)> {
        let mut book = self.book.lock().unwrap();
        let mut next = book.clone();
        let out = f(&mut next).map_err(|why| (StatusCode::BAD_REQUEST, why))?;
        if let Some(p) = &self.path {
            write(p, &next).map_err(|e| {
                tracing::warn!("price alarms not saved to {}: {e}", p.display());
                (StatusCode::INTERNAL_SERVER_ERROR, "the server could not save it".to_string())
            })?;
        }
        *book = next;
        drop(book);
        self.changed.notify_one();
        Ok(out)
    }

    /// The markets of every alarm kept here, as the window names them.
    pub(crate) fn markets(&self) -> Vec<String> {
        self.book.lock().unwrap().alarms.iter().map(|a| a.market.clone()).collect()
    }

    fn save(&self, book: &Book) {
        if let Some(Err(e)) = self.path.as_deref().map(|p| write(p, book)) {
            tracing::warn!("price alarms not saved: {e}");
        }
    }
}

fn read(path: &Path) -> Book {
    let bytes = match std::fs::read(path) {
        Ok(b) => b,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Book::default(),
        Err(e) => {
            tracing::warn!("price alarms not read from {}: {e}", path.display());
            return Book::default();
        }
    };
    serde_json::from_slice(&bytes).unwrap_or_else(|e| {
        // Kept, so the next save does not destroy it.
        let aside = path.with_extension(format!("json.unreadable-{}", now_ms()));
        let _ = std::fs::rename(path, &aside);
        tracing::warn!("price alarms unreadable, starting without; the old file is {}: {e}", aside.display());
        Book::default()
    })
}

fn write(path: &Path, book: &Book) -> std::io::Result<()> {
    use std::io::Write;
    if let Some(dir) = path.parent().filter(|d| !d.as_os_str().is_empty()) {
        std::fs::create_dir_all(dir)?;
    }
    let tmp = path.with_extension("json.tmp");
    let mut f = std::fs::File::create(&tmp)?;
    f.write_all(&serde_json::to_vec(book).map_err(std::io::Error::other)?)?;
    f.sync_all()?;
    drop(f);
    std::fs::rename(&tmp, path)
}

pub(crate) fn routes() -> Router<AppState> {
    Router::new()
        .route("/api/alerts/watch", get(view).post(set))
        .route("/api/alerts/watch/remove", post(remove))
        .route("/api/alerts/watch/fired", post(fired))
}

/// Why this server can watch nothing, if so.
fn not_ready(st: &AppState) -> Option<&'static str> {
    if st.alert_sink.is_none() {
        return Some("chat");
    }
    st.alert_files.watch.path.is_none().then_some("file")
}

/// The list, and what can be set here.
async fn view(State(st): State<AppState>) -> impl IntoResponse {
    let (base, markets) = {
        let e = st.engine.lock().unwrap();
        (e.candle_ms(), e.alarm_markets())
    };
    let list = st.alert_files.watch.book.lock().unwrap().alarms.clone();
    Json(serde_json::json!({
        "missing": not_ready(&st),
        "max": alarms::MAX_ON,
        "candleMin": base / 60_000,
        "markets": markets,
        "frames": alarms::frames(base),
        "alarms": list,
    }))
}

async fn set(State(st): State<AppState>, Json(new): Json<NewAlarm>) -> axum::response::Response {
    match not_ready(&st) {
        Some("chat") => return api_error(StatusCode::CONFLICT, ALERTS_OFF),
        Some(_) => return api_error(StatusCode::CONFLICT, "the server has nowhere to keep it: set PYTHIA_STATE_FILE and restart the server"),
        None => {}
    }
    let (base, markets) = {
        let e = st.engine.lock().unwrap();
        (e.candle_ms(), e.alarm_markets())
    };
    match st.alert_files.watch.change(|b| b.set(new, base, &markets, now_ms())) {
        Ok(()) => Json(serde_json::json!({ "set": true })).into_response(),
        Err((code, why)) => api_error(code, why),
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Id {
    id: String,
}

async fn remove(State(st): State<AppState>, Json(r): Json<Id>) -> axum::response::Response {
    match st.alert_files.watch.change(|b| Ok(b.remove(&r.id))) {
        Ok(had) => Json(serde_json::json!({ "removed": had })).into_response(),
        Err((code, why)) => api_error(code, why),
    }
}

/// A device saw one of these alarms go off: the body and the answers of
/// `POST /api/alerts/chart`, but told once, whoever saw it first.
async fn fired(state: State<AppState>, Json(alert): Json<alerts::ChartAlert>) -> axum::response::Response {
    let desk = state.0.alert_files.watch.clone();
    let named = alert.key.split_once(':').and_then(|(id, min)| Some((id.to_string(), min.parse::<i64>().ok()?.checked_mul(60_000)?)));
    let Some((id, at)) = named.filter(|(_, at)| alert.check().is_ok() && (0..=now_ms() + 120_000).contains(at)) else {
        return post_alert_chart(state, Json(alert)).await;
    };
    let hit = Hit { at, what: alert.what.clone() };
    let claim = {
        let mut book = desk.book.lock().unwrap();
        let claim = book.claim(&id, &hit);
        if matches!(claim, Claim::Mine(_)) {
            desk.save(&book);
        }
        claim
    };
    match claim {
        Claim::Already(sent) => Json(serde_json::json!({
            "queued": sent != "off", "already": true, "quietNow": sent == "quiet", "muted": sent == "muted",
        }))
        .into_response(),
        Claim::Unknown => post_alert_chart(state, Json(alert)).await,
        Claim::Mine(before) => {
            let r = post_alert_chart(state, Json(alert)).await;
            if !r.status().is_success() {
                let mut book = desk.book.lock().unwrap();
                book.put_back(*before);
                desk.save(&book);
                drop(book);
                desk.changed.notify_one();
            }
            r
        }
    }
}

/// Queue the message. `None`: this hour is used up, it stays open.
fn tell(st: &AppState, alarm: &Alarm, hit: &Hit, now: i64) -> Option<&'static str> {
    let sink = st.alert_sink.as_ref()?;
    let settings = st.alert_log.settings();
    if !settings.enabled(alerts::AlertCategory::Chart) {
        return Some("off");
    }
    if !st.alert_files.chart_gate.lock().unwrap().allow(false, now) {
        return None;
    }
    // The key of the device's own message, so the sender drops a second one too.
    sink.send(alerts::AlertEvent::from_msg(format!("chart:{}", alarm.key(hit.at)), alerts::Msg::Chart(alarm.alert(hit, now))));
    Some(if st.alert_log.muted_until(now) > 0 {
        "muted"
    } else if settings.quiet_hours.contains(now) {
        "quiet"
    } else {
        "sent"
    })
}

/// One look at the candles that closed. Returns when to look again, `None`
/// when no alarm is on. `saved` is when the list was last written.
pub(crate) fn look(st: &AppState, now: i64, saved: &mut i64) -> Option<i64> {
    let desk = &st.alert_files.watch;
    let mut book = desk.book.lock().unwrap();
    if book.idle() {
        return None;
    }
    let (hits, next) = {
        let e = st.engine.lock().unwrap();
        let bars = |id: &str| e.closed_candles(id);
        (book.look(e.candle_ms(), bars), book.next_look(e.candle_ms(), bars))
    };
    let mut told = false;
    for (id, hit) in hits {
        let sent = book.alarms.iter().find(|a| a.id == id).and_then(|a| tell(st, a, &hit, now));
        if let Some(sent) = sent {
            book.told(&id, &hit, sent);
            told = true;
        }
    }
    if told || now - *saved >= SAVE_SEEN {
        desk.save(&book);
        *saved = now;
    }
    if book.idle() {
        return None;
    }
    Some(next.unwrap_or(0).clamp(now + AGAIN, now + LONGEST_NAP))
}

/// Looks after every closed candle for as long as an alarm is on.
pub(crate) async fn run(st: AppState) {
    let mut saved = now_ms();
    loop {
        let changed = st.alert_files.watch.changed.notified();
        let now = now_ms();
        match look(&st, now, &mut saved) {
            None => changed.await,
            Some(at) => {
                let _ = tokio::time::timeout(Duration::from_millis((at - now).max(0) as u64), changed).await;
            }
        }
    }
}

#[cfg(test)]
#[path = "alarms_tests.rs"]
mod tests;
