//! The watched price alarms against a mock webhook on 127.0.0.1.

use super::*;
use axum::body::{to_bytes, Body};
use axum::http::Request;
use pythia_core::marketdata::{BarSeries, Ohlc};
use serde_json::{json, Value};
use tower::ServiceExt;

const M5: i64 = 300_000;

type Got = Arc<Mutex<Vec<Value>>>;

async fn hook() -> (String, Got) {
    let got: Got = Default::default();
    let rec = got.clone();
    let app = Router::new().route(
        "/hook",
        post(move |Json(v): Json<Value>| {
            rec.lock().unwrap().push(v);
            async { StatusCode::NO_CONTENT }
        }),
    );
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}/hook", listener.local_addr().unwrap());
    tokio::spawn(async move { axum::serve(listener, app).await.unwrap() });
    (url, got)
}

/// A folder of its own per test; the state file's path in it.
fn state_path(name: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("pythia-alarms-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d.join("state.json")
}

/// A server with 60 flat five-minute candles of Bitcoin at 100, all closed.
fn server(url: Option<&str>, file: Option<PathBuf>) -> AppState {
    let log = alerts::AlertLog::default();
    log.set_settings(alerts::AlertSettings { quiet_hours: alerts::QuietHours { enabled: false, ..Default::default() }, ..Default::default() });
    let st = AppState {
        engine: Arc::new(Mutex::new(Engine::new())),
        tx: broadcast::channel(4).0,
        webhook: Default::default(),
        alert_sink: url.map(|u| {
            let mut c = alerts::AlertConfig::new(u, alerts::AlertFormat::Discord);
            c.batch_wait = Duration::from_millis(20);
            alerts::AlertSink::spawn_with_log(c, log.clone())
        }),
        alert_log: log,
        alert_files: Arc::new(AlertFiles { watch: Desk::open(file), ..Default::default() }),
        creds: Arc::new(credentials_from(&|_| None)),
    };
    candles(&st, &[]);
    st
}

/// The open time of the candle that runs now.
fn running() -> i64 {
    now_ms() / M5 * M5
}

/// 60 flat candles, then `next` (high, close), as if they closed after now.
fn candles(st: &AppState, next: &[(f64, f64)]) {
    let start = running() - 60 * M5;
    let mut bars: Vec<Ohlc> = (0..60).map(|i| Ohlc { ts: start + i * M5, open: 100.0, high: 100.0, low: 100.0, close: 100.0, volume: 1.0 }).collect();
    for (i, &(high, close)) in next.iter().enumerate() {
        bars.push(Ohlc { ts: running() + i as i64 * M5, open: 100.0, high, low: 100.0, close, volume: 1.0 });
    }
    // The engine drops the last one, which still runs.
    bars.push(*bars.last().unwrap());
    st.engine.lock().unwrap().apply_bars(&[BarSeries { id: "crypto:BTC/USD".into(), bars }]);
}

async fn call(st: &AppState, uri: &str, body: Option<Value>) -> (StatusCode, Value) {
    let req = Request::builder().method(if body.is_some() { "POST" } else { "GET" }).uri(uri).header("content-type", "application/json");
    let body = body.map_or(Body::empty(), |b| Body::from(b.to_string()));
    let r = alert_routes().with_state(st.clone()).oneshot(req.body(body).unwrap()).await.unwrap();
    let code = r.status();
    (code, serde_json::from_slice(&to_bytes(r.into_body(), 1 << 20).await.unwrap()).unwrap_or(Value::Null))
}

fn level(id: &str, level: f64) -> Value {
    json!({ "id": id, "market": "binance:BTCUSDT", "rule": { "kind": "price", "up": true, "level": level } })
}
fn from_device(id: &str, at: i64) -> Value {
    json!({ "key": format!("{id}:{}", at / 60_000), "market": "BTC/USDT", "what": { "kind": "price", "up": true, "level": 110, "price": 111 } })
}

/// What reached the chat: waits for `n` messages, however busy the computer is, and then for one too many.
async fn messages(got: &Got, n: usize) -> Vec<String> {
    for _ in 0..500 {
        if got.lock().unwrap().len() >= n {
            break;
        }
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    tokio::time::sleep(Duration::from_millis(150)).await;
    got.lock().unwrap().iter().map(|v| v["content"].as_str().unwrap().to_string()).collect()
}

#[tokio::test]
async fn it_tells_with_every_device_off_once_and_keeps_that_over_a_restart() {
    let (url, got) = hook().await;
    let file = state_path("restart");
    let st = server(Some(&url), Some(file.clone()));
    assert_eq!(call(&st, "/api/alerts/watch", Some(level("a1", 110.0))).await, (StatusCode::OK, json!({ "set": true })));
    assert!(look(&st, now_ms(), &mut now_ms()).is_some());
    assert_eq!(messages(&got, 0).await, Vec::<String>::new());

    // Restarted before the price got there.
    let st = server(Some(&url), Some(file.clone()));
    candles(&st, &[(100.0, 100.0), (112.0, 111.0)]);
    assert_eq!(look(&st, now_ms(), &mut now_ms()), None, "nothing left to watch");
    let m = messages(&got, 1).await;
    assert_eq!(m.len(), 1);
    assert!(m[0].contains("BTC/USDT above $110.00"), "{}", m[0]);

    // And after another restart it is still told.
    let st = server(Some(&url), Some(file));
    candles(&st, &[(100.0, 100.0), (112.0, 111.0)]);
    assert_eq!(look(&st, now_ms(), &mut now_ms()), None);
    assert_eq!(messages(&got, 1).await.len(), 1);
    let (_, v) = call(&st, "/api/alerts/watch", None).await;
    assert_eq!((&v["alarms"][0]["on"], &v["alarms"][0]["last"]["sent"]), (&json!(false), &json!("sent")));
    assert_eq!(v["alarms"][0]["last"]["what"], json!({ "kind": "price", "up": true, "level": 110.0, "price": 111.0 }));
}

#[tokio::test]
async fn an_open_device_and_the_server_send_one_message_between_them() {
    let (url, got) = hook().await;
    let st = server(Some(&url), Some(state_path("once")));
    // The device first.
    call(&st, "/api/alerts/watch", Some(level("a1", 110.0))).await;
    let (code, v) = call(&st, "/api/alerts/watch/fired", Some(from_device("a1", now_ms()))).await;
    assert_eq!((code, &v["queued"]), (StatusCode::ACCEPTED, &json!(true)));
    candles(&st, &[(112.0, 111.0)]);
    assert_eq!(look(&st, now_ms(), &mut now_ms()), None);
    assert_eq!(messages(&got, 1).await.len(), 1);

    // The server first, the device a while later and on another minute.
    call(&st, "/api/alerts/watch", Some(level("a2", 110.0))).await;
    look(&st, now_ms(), &mut now_ms());
    assert_eq!(messages(&got, 2).await.len(), 2);
    let (code, v) = call(&st, "/api/alerts/watch/fired", Some(from_device("a2", now_ms() - 7 * 60_000))).await;
    assert_eq!((code, &v["queued"], &v["already"]), (StatusCode::OK, &json!(true), &json!(true)));
    assert_eq!(messages(&got, 2).await.len(), 2);

    // One this server does not know goes out like any other.
    call(&st, "/api/alerts/watch/fired", Some(from_device("zz", now_ms()))).await;
    assert_eq!(messages(&got, 3).await.len(), 3);
}

#[tokio::test]
async fn a_full_hour_keeps_it_open_and_the_switch_and_quiet_hours_count() {
    let (url, got) = hook().await;
    let st = server(Some(&url), Some(state_path("limits")));
    call(&st, "/api/alerts/watch", Some(level("a1", 110.0))).await;
    candles(&st, &[(112.0, 111.0)]);
    let now = now_ms();
    {
        let mut gate = st.alert_files.chart_gate.lock().unwrap();
        while gate.allow(false, now) {}
    }
    // The device's message is refused as well, and gives it back.
    assert_eq!(call(&st, "/api/alerts/watch/fired", Some(from_device("a1", now))).await.0, StatusCode::TOO_MANY_REQUESTS);
    assert!(look(&st, now, &mut now_ms()).is_some_and(|at| at > now), "still open");
    assert_eq!(messages(&got, 0).await.len(), 0);
    assert_eq!(look(&st, now + 3_600_001, &mut now_ms()), None);
    assert_eq!(messages(&got, 1).await.len(), 1);

    let last = || st.alert_files.watch.book.lock().unwrap().alarms.last().unwrap().last.clone().unwrap().sent;
    let quiet = alerts::QuietHours { enabled: true, start: "00:00".into(), end: "23:59".into(), ..Default::default() };
    st.alert_log.set_settings(alerts::AlertSettings { quiet_hours: quiet, ..Default::default() });
    call(&st, "/api/alerts/watch", Some(level("a2", 110.0))).await;
    look(&st, now + 7_200_002, &mut now_ms());
    if last() != "sent" {
        // All but the one minute of the day that is not quiet.
        assert_eq!((last().as_str(), messages(&got, 1).await.len()), ("quiet", 1));
    }

    let mut off = alerts::AlertSettings::default();
    off.categories.insert("chart".into(), false);
    st.alert_log.set_settings(off);
    call(&st, "/api/alerts/watch", Some(level("a3", 110.0))).await;
    look(&st, now + 7_200_003, &mut now_ms());
    assert_eq!(last(), "off");
}

#[tokio::test]
async fn it_says_what_it_can_watch_and_refuses_the_rest() {
    let (url, _) = hook().await;
    let st = server(Some(&url), Some(state_path("view")));
    let (_, v) = call(&st, "/api/alerts/watch", None).await;
    assert_eq!((&v["missing"], &v["candleMin"], &v["markets"], &v["max"]), (&Value::Null, &json!(5), &json!(["binance:BTCUSDT"]), &json!(30)));
    assert_eq!(v["frames"]["rsi"], json!(["5m", "15m", "30m", "1h"]));

    let mut other = level("a", 1.0);
    other["market"] = "binance:ETHUSDT".into();
    let (code, v) = call(&st, "/api/alerts/watch", Some(other)).await;
    assert_eq!((code, v["error"].as_str().unwrap().contains("market")), (StatusCode::BAD_REQUEST, true));
    let mut text = level("a", 1.0);
    text["note"] = "hello".into();
    assert!(call(&st, "/api/alerts/watch", Some(text)).await.0.is_client_error());

    assert_eq!(call(&st, "/api/alerts/watch", Some(level("a", 110.0))).await.0, StatusCode::OK);
    assert_eq!(call(&st, "/api/alerts/watch/remove", Some(json!({ "id": "a" }))).await.1, json!({ "removed": true }));
    assert_eq!(call(&st, "/api/alerts/watch", None).await.1["alarms"], json!([]));

    // Without a chat, or without a place to keep it, it is not taken.
    let mute = server(None, Some(state_path("nochat")));
    assert_eq!(call(&mute, "/api/alerts/watch", None).await.1["missing"], "chat");
    assert_eq!(call(&mute, "/api/alerts/watch", Some(level("a", 1.0))).await.0, StatusCode::CONFLICT);
    let lost = server(Some(&url), None);
    assert_eq!(call(&lost, "/api/alerts/watch", None).await.1["missing"], "file");
    assert_eq!(call(&lost, "/api/alerts/watch", Some(level("a", 1.0))).await.0, StatusCode::CONFLICT);
}

#[tokio::test]
async fn a_damaged_list_is_kept_aside() {
    let file = state_path("damaged");
    let list = file.with_extension("alarms.json");
    std::fs::write(&list, "{ not json").unwrap();
    assert!(Desk::open(Some(file.clone())).book.lock().unwrap().idle());
    let names: Vec<String> = std::fs::read_dir(file.parent().unwrap()).unwrap().map(|e| e.unwrap().file_name().into_string().unwrap()).collect();
    assert!(names.len() == 1 && names[0].starts_with("state.alarms.json.unreadable-"), "{names:?}");
}

#[tokio::test]
async fn the_task_sleeps_without_an_alarm_and_wakes_when_one_is_set() {
    let (url, got) = hook().await;
    let st = server(Some(&url), Some(state_path("task")));
    let task = tokio::spawn(run(st.clone()));
    tokio::time::sleep(Duration::from_millis(50)).await;
    candles(&st, &[(112.0, 111.0)]);
    assert_eq!(messages(&got, 0).await.len(), 0);
    call(&st, "/api/alerts/watch", Some(level("a1", 110.0))).await;
    assert_eq!(messages(&got, 1).await.len(), 1);
    assert!(!task.is_finished());
    task.abort();
}
