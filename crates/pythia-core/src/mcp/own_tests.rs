use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

use super::*;
use crate::engine::Engine;
use crate::llm::Provider;
use crate::mcp::serve::Host;

const BTC: &str = "crypto:BTC/USD";

/// A stand-in for a model: answers with `script`, one after the other, and
/// keeps what it was sent. The last answer repeats.
async fn model(script: Vec<Value>) -> (String, Arc<Mutex<Vec<Value>>>) {
    let l = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let base = format!("http://{}", l.local_addr().unwrap());
    let got: Arc<Mutex<Vec<Value>>> = Default::default();
    let rec = got.clone();
    tokio::spawn(async move {
        loop {
            let (mut c, _) = l.accept().await.unwrap();
            let mut buf = Vec::new();
            let body = loop {
                let mut chunk = [0u8; 8192];
                let n = c.read(&mut chunk).await.unwrap();
                assert!(n > 0);
                buf.extend_from_slice(&chunk[..n]);
                let Some(end) = buf.windows(4).position(|w| w == b"\r\n\r\n") else { continue };
                let head = String::from_utf8_lossy(&buf[..end]).to_lowercase();
                let len: usize = head.lines().find_map(|l| l.strip_prefix("content-length:")).unwrap().trim().parse().unwrap();
                if buf.len() >= end + 4 + len {
                    break serde_json::from_slice::<Value>(&buf[end + 4..end + 4 + len]).unwrap();
                }
            };
            let say = {
                let mut r = rec.lock().unwrap();
                r.push(body);
                script[(r.len() - 1).min(script.len() - 1)].clone()
            };
            if say.is_null() {
                // Never answers.
                std::mem::forget(c);
                continue;
            }
            if say["late"] == true {
                tokio::time::sleep(Duration::from_millis(400)).await;
            }
            let say = say.to_string();
            let _ = c.write_all(format!("HTTP/1.1 200 OK\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{say}", say.len()).as_bytes()).await;
        }
    });
    (base, got)
}

fn says(text: &str) -> Value {
    json!({ "model": "m", "stop_reason": "end_turn", "content": [{ "type": "text", "text": text }], "usage": { "input_tokens": 100, "output_tokens": 10 } })
}

fn wants(calls: &[(&str, Value)]) -> Value {
    let mut content = vec![json!({ "type": "thinking", "thinking": "", "signature": "sig" })];
    content.extend(calls.iter().enumerate().map(|(i, c)| json!({ "type": "tool_use", "id": format!("t{i}"), "name": c.0, "input": c.1 })));
    json!({ "model": "m", "stop_reason": "tool_use", "content": content, "usage": { "input_tokens": 100, "output_tokens": 10 } })
}

struct Room {
    a: Arc<Assistant>,
    hub: Arc<McpHub>,
    engine: Arc<Mutex<Engine>>,
}

fn room() -> Room {
    let mut e = Engine::new();
    e.fresh_crypto_prices_for_test();
    let engine = Arc::new(Mutex::new(e));
    let hub = crate::mcp::tests::hub();
    // Never listens: nothing here switches it on.
    let desk = Desk::new(engine.clone(), hub.clone(), Host::Test(900_000));
    let budget: &'static Budget = Box::leak(Box::new(Budget::open(None, "test")));
    Room { a: Arc::new(Assistant::new(desk, hub.clone(), budget)), hub, engine }
}

fn cfg(base: &str) -> LlmConfig {
    LlmConfig::new(Provider::Anthropic, "", "test-key").with_base_url(base).with_job("assistant")
}

fn q(text: &str) -> Question {
    Question { text: text.into(), ..Question::default() }
}

fn names(body: &Value) -> Vec<String> {
    body["tools"].as_array().unwrap().iter().map(|t| t["name"].as_str().unwrap().into()).collect()
}

fn draft() -> Value {
    json!({ "market": BTC, "side": "buy", "usd": 50, "reason": "you asked for it" })
}

#[tokio::test]
async fn it_looks_things_up_and_shows_what_it_read() {
    let r = room();
    let (base, got) = model(vec![wants(&[("markets", json!({ "search": "btc" })), ("strategies", json!({}))]), says("Bitcoin is there.")]).await;
    let a = r.a.ask(cfg(&base), q("Is there Bitcoin?")).await.unwrap();
    assert_eq!(a.text, "Bitcoin is there.");
    assert_eq!((a.input_tokens, a.output_tokens), (200, 20));
    assert!(a.cost_usd.unwrap() > 0.0 && r.a.budget.recent(5).len() == 2, "both calls are in the ledger");
    assert_eq!(a.steps.iter().map(|s| (s.tool.as_str(), s.failed)).collect::<Vec<_>>(), [("markets", false), ("strategies", false)]);
    assert!(a.steps[0].result.contains(BTC));
    let got = got.lock().unwrap();
    // The second time everything goes along: what it thought, and both results in one message.
    let m = got[1]["messages"].as_array().unwrap();
    assert_eq!((m.len(), &m[1]["content"][0]["type"]), (3, &json!("thinking")));
    assert_eq!(m[2]["content"].as_array().unwrap().iter().map(|x| x["tool_use_id"].as_str().unwrap()).collect::<Vec<_>>(), ["t0", "t1"]);
}

#[tokio::test]
async fn it_has_no_tool_that_sends_an_order_and_drafts_only_when_allowed() {
    let r = room();
    let script = vec![wants(&[("draft_order", draft()), ("orders_create", json!({})), ("ticket_place", json!({}))]), says("Done.")];
    let (base, got) = model(script.clone()).await;
    let a = r.a.ask(cfg(&base), q("Buy!")).await.unwrap();
    assert!(a.steps.is_empty() && r.engine.lock().unwrap().state().hand.drafts.is_empty());
    let offered = names(&got.lock().unwrap()[0]);
    assert_eq!(offered, ["markets", "analysis", "candles", "account", "strategies", "backtest", "compare_settings"]);
    let results = got.lock().unwrap()[1]["messages"][2]["content"].clone();
    assert!(results.as_array().unwrap().iter().all(|x| x["is_error"] == true));

    let (base, got) = model(script).await;
    let a = r.a.ask(cfg(&base), Question { drafts: true, ..q("Draft a buy.") }).await.unwrap();
    assert!(a.steps.len() == 1 && !a.steps[0].failed, "{a:?}");
    assert_eq!(names(&got.lock().unwrap()[0]).last().unwrap(), "draft_order");
    {
        let mut e = r.engine.lock().unwrap();
        let s = e.state();
        assert!(s.hand.drafts.len() == 1 && s.hand.drafts[0].own && s.hand.drafts[0].client.starts_with("Chartaurus's assistant"));
        assert!(s.orders.is_empty() && s.positions.is_empty(), "nothing was sent");
        // Switching off outside programs does not take it away.
        e.drafts_clear();
        assert_eq!(e.state().hand.drafts.len(), 1);
    }
}

#[tokio::test]
async fn from_a_server_it_gets_only_released_tools_and_never_two_servers_at_once() {
    let r = room();
    let line = r.hub.view().servers[0].command_line.clone();
    let v = r.hub.tools("s1", &line).await.unwrap();
    let seen = v.tools.iter().find(|t| t.name == "products_get").unwrap().fingerprint.clone();
    let with = |text: &str| Question { server: Some("s1".into()), ..q(text) };
    let (base, got) = model(vec![wants(&[("x0_products_get", json!({ "id": 7 })), ("x1_orders_create", json!({})), ("status_get", json!({}))]), says("7.")]).await;
    r.a.ask(cfg(&base), with("before")).await.unwrap();
    assert!(!names(&got.lock().unwrap()[0]).iter().any(|n| n.starts_with('x')), "nothing is released");

    r.hub.release("s1", "products_get", &seen, true).await.unwrap();
    let (base, got) = model(vec![wants(&[("x0_products_get", json!({ "id": 7 })), ("x1_orders_create", json!({})), ("status_get", json!({}))]), says("7.")]).await;
    let a = r.a.ask(cfg(&base), with("What does it cost?")).await.unwrap();
    assert_eq!(names(&got.lock().unwrap()[0]).iter().filter(|n| n.starts_with('x')).collect::<Vec<_>>(), ["x0_products_get"]);
    assert_eq!(a.steps.len(), 1);
    assert_eq!((a.steps[0].server.as_deref(), a.steps[0].result.as_str()), (Some("Stand-in"), "price of 7"));

    // The same server: it goes on. Another one, or none: it starts over.
    let count = |got: &Arc<Mutex<Vec<Value>>>| got.lock().unwrap().last().unwrap()["messages"].as_array().unwrap().len();
    let (base, got) = model(vec![says("ok")]).await;
    r.a.ask(cfg(&base), with("And now?")).await.unwrap();
    assert_eq!(count(&got), 5, "two earlier questions go along");
    r.a.ask(cfg(&base), q("Without the server")).await.unwrap();
    assert_eq!(count(&got), 1);
    r.a.ask(cfg(&base), q("Go on")).await.unwrap();
    assert_eq!(count(&got), 3);
    r.a.ask(cfg(&base), Question { fresh: true, ..q("Start over") }).await.unwrap();
    assert_eq!(count(&got), 1);
}

#[tokio::test]
async fn it_ends() {
    // A model that never stops asking.
    let r = room();
    let many: Vec<(&str, Value)> = (0..5).map(|_| ("strategies", json!({}))).collect();
    let (base, got) = model(vec![wants(&many)]).await;
    let a = r.a.ask(cfg(&base), q("Again")).await.unwrap();
    assert_eq!((got.lock().unwrap().len(), a.steps.len()), (ROUNDS, CALLS));
    assert!(a.text.contains("more than one question allows"));

    // One that never answers: the user stops it, and the next question works.
    let (base, _) = model(vec![Value::Null]).await;
    let ask = tokio::spawn({
        let a = r.a.clone();
        async move { a.ask(cfg(&base), q("Hello?")).await }
    });
    while r.a.memory.try_lock().is_ok() {
        tokio::task::yield_now().await;
    }
    assert!(r.a.ask(cfg("http://127.0.0.1:1"), q("Me too")).await.unwrap_err().contains("last question"));
    while !ask.is_finished() {
        r.a.stop();
        tokio::time::sleep(Duration::from_millis(5)).await;
    }
    assert_eq!(ask.await.unwrap().unwrap_err(), "stopped");
    let (base, _) = model(vec![says("Hi.")]).await;
    assert_eq!(r.a.ask(cfg(&base), q("Hello")).await.unwrap().text, "Hi.");
    assert!(r.a.ask(LlmConfig::new(Provider::Anthropic, "", ""), q("x")).await.unwrap_err().contains("no API key"));
    assert!(r.a.ask(cfg(&base), q("  ")).await.is_err() && r.a.ask(cfg(&base), q(&"x".repeat(MAX_QUESTION + 1))).await.is_err());
}

#[tokio::test]
async fn a_stopped_question_is_paid_for_all_the_same() {
    let r = room();
    let mut late = says("Too late.");
    late["late"] = json!(true);
    let (base, got) = model(vec![late]).await;
    let ask = tokio::spawn({
        let a = r.a.clone();
        async move { a.ask(cfg(&base), q("Hello?")).await }
    });
    while got.lock().unwrap().is_empty() {
        tokio::time::sleep(Duration::from_millis(5)).await;
    }
    r.a.stop();
    assert_eq!(ask.await.unwrap().unwrap_err(), "stopped");
    assert!(r.a.budget.recent(5).is_empty());
    for _ in 0..500 {
        if !r.a.budget.recent(5).is_empty() {
            return;
        }
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
    panic!("the call is missing in the ledger");
}

#[tokio::test]
async fn the_other_dialect_works_too() {
    let r = room();
    let first = json!({ "choices": [{ "finish_reason": "tool_calls", "message": { "role": "assistant", "content": null, "refusal": null, "tool_calls": [
        { "id": "c1", "type": "function", "function": { "name": "markets", "arguments": "{\"search\":\"btc\"}" } },
        { "id": "c2", "type": "function", "function": { "name": "markets", "arguments": "{broken" } },
    ] } }], "usage": { "prompt_tokens": 50, "completion_tokens": 5 } });
    let cut = json!({ "choices": [{ "finish_reason": "length", "message": { "role": "assistant", "content": "Half an ans" } }] });
    let (base, got) = model(vec![first, cut]).await;
    let c = LlmConfig::new(Provider::Custom, "some-model", "").with_base_url(&base);
    let a = r.a.ask(c, q("Is there Bitcoin?")).await.unwrap();
    assert!(a.text.starts_with("Half an ans") && a.text.contains("was cut") && a.cost_usd.is_none());
    assert_eq!(a.steps.iter().map(|s| s.failed).collect::<Vec<_>>(), [false, true]);
    let got = got.lock().unwrap();
    assert_eq!(got[0]["tools"][0]["function"]["name"], "markets");
    let m = got[1]["messages"].as_array().unwrap();
    assert_eq!(m.iter().map(|x| x["role"].as_str().unwrap()).collect::<Vec<_>>(), ["system", "user", "assistant", "tool", "tool"]);
    assert!(m[2].get("refusal").is_none() && m[2]["tool_calls"].is_array() && m[3]["tool_call_id"] == "c1");
}

#[test]
fn an_input_every_provider_takes() {
    assert_eq!(input(Value::Null), json!({ "type": "object", "properties": {} }));
    let s = input(json!({ "type": "object", "properties": { "a": { "anyOf": [] } }, "anyOf": [{ "required": ["a"] }] }));
    assert_eq!(s, json!({ "type": "object", "properties": { "a": { "anyOf": [] } } }));
}
