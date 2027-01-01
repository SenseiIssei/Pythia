use super::*;
use serde_json::json;
use tokio::io::{AsyncReadExt, AsyncWriteExt};

/// A server that gives these answers one after the other and keeps what it was asked.
pub(crate) async fn server(answers: Vec<(u16, Value)>) -> (String, tokio::task::JoinHandle<Vec<String>>) {
    let l = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}/v1", l.local_addr().unwrap());
    let seen = tokio::spawn(async move {
        let mut seen = Vec::new();
        for (status, v) in answers {
            let (mut c, _) = l.accept().await.unwrap();
            let mut got = Vec::new();
            loop {
                let mut b = [0u8; 8192];
                let n = c.read(&mut b).await.unwrap();
                got.extend_from_slice(&b[..n]);
                let t = String::from_utf8_lossy(&got).to_string();
                let Some((head, body)) = t.split_once("\r\n\r\n") else { continue };
                let len = head.lines().find_map(|l| l.to_lowercase().strip_prefix("content-length: ").and_then(|n| n.parse::<usize>().ok())).unwrap_or(0);
                if body.len() >= len {
                    break;
                }
            }
            seen.push(String::from_utf8_lossy(&got).to_string());
            let v = v.to_string();
            let _ = c.write_all(format!("HTTP/1.1 {status} X\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{v}", v.len()).as_bytes()).await;
        }
        seen
    });
    (url, seen)
}

fn own(url: &str, model: &str, key: &str) -> LlmConfig {
    LlmConfig::new(Provider::Custom, model, key).with_base_url(url)
}

#[tokio::test]
async fn the_list_comes_from_the_server_itself() {
    let rows = json!({ "data": [
        { "id": "old", "created": 5 }, { "id": "new", "created": 9 }, { "id": "models/gemini-x", "created": 7 },
        { "id": "text-embedding-3" }, { "id": "whisper-1" }, { "id": "bad name\u{202e}" }, { "id": "" }, { "nope": 1 },
    ] });
    let (url, seen) = server(vec![(200, rows)]).await;
    assert_eq!(models(&own(&url, "", "secret")).await.unwrap(), ["new", "gemini-x", "old"]);
    let seen = seen.await.unwrap()[0].to_lowercase();
    assert!(seen.starts_with("get /v1/models ") && seen.contains("authorization: bearer secret"));
    // Without a key none is sent, and a bare list is fine too.
    let (url, seen) = server(vec![(200, json!([{ "id": "b" }, { "id": "a" }]))]).await;
    assert_eq!(models(&own(&url, "", "")).await.unwrap(), ["a", "b"]);
    assert!(!seen.await.unwrap()[0].to_lowercase().contains("authorization"));
    assert!(matches!(models(&LlmConfig::new(Provider::OpenAI, "", " ")).await, Err(LlmError::NoKey(_))));
}

#[tokio::test]
async fn a_server_that_cannot_force_the_shape_is_asked_without() {
    let said = json!({ "choices": [{ "message": { "content": "<think>maybe {no}</think>\n{\"x\": 1}" } }] });
    let (url, seen) = server(vec![(400, json!({ "error": "unknown field" })), (200, said)]).await;
    let schema = json!({ "type": "object", "properties": { "x": { "type": "number" } } });
    let b = crate::ai_budget::Budget::open(None, "test");
    let r = object::object_in(&b, &own(&url, "tiny", ""), "sys", "user", &schema, 100).await.unwrap();
    assert_eq!((r.value, r.cost_usd), (json!({ "x": 1 }), None));
    let seen = seen.await.unwrap();
    assert!(seen[0].contains("json_schema") && !seen[1].contains("response_format"));
}

#[tokio::test]
async fn a_wrong_key_is_not_asked_twice_and_a_model_has_to_be_chosen() {
    let (url, seen) = server(vec![(401, json!({ "error": "no" }))]).await;
    assert!(matches!(post_json(&own(&url, "m", "k"), json!({ "model": "m" }), None).await, Err(LlmError::Api { status: 401, .. })));
    assert_eq!(seen.await.unwrap().len(), 1);
    assert!(signal(&own(&url, "", ""), "x").await.unwrap_err().to_string().contains("no model is chosen"));
}

#[test]
fn an_own_address_is_made_usable_and_never_sends_a_key_in_the_open() {
    for (typed, used) in [
        ("http://localhost:1234", "http://localhost:1234/v1"),
        (" http://localhost:1234/v1/ ", "http://localhost:1234/v1"),
        ("http://192.168.1.20:8000/v1/chat/completions", "http://192.168.1.20:8000/v1"),
        ("http://nas.local:8080/v1/models", "http://nas.local:8080/v1"),
        ("http://gpu-box:8000", "http://gpu-box:8000/v1"),
        ("http://[::1]:5000", "http://[::1]:5000/v1"),
        ("https://ai.example.com/api/v2", "https://ai.example.com/api/v2"),
    ] {
        assert_eq!(own_address(typed).unwrap(), used);
    }
    for bad in ["", "localhost:1234", "http://ai.example.com/v1", "http://8.8.8.8/v1", "https://u:p@x.com/v1", "https://x.com/v1?key=1", "file:///etc", "ftp://x"] {
        assert!(own_address(bad).is_err(), "{bad}");
    }
    assert!(is_here("http://localhost:1/v1") && is_here("http://127.0.0.1:1/v1") && is_here("http://[::1]:1/v1"));
    assert!(!is_here("http://192.168.1.20:8000/v1") && !is_here("https://localhost.example.com/v1") && !is_here(""));
}

#[test]
fn what_it_thought_is_not_what_it_said() {
    assert_eq!(spoken("<think>a</think>\n b"), "b");
    assert_eq!(spoken("a <think>b</think>"), "a <think>b</think>");
    assert_eq!(spoken("<think>never ends"), "<think>never ends");
}
