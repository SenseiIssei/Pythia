use super::super::models::tests::server;
use super::*;

fn cfg(url: &str) -> LlmConfig {
    LlmConfig::new(Provider::Ollama, "small", "").with_base_url(url)
}

fn sent(raw: &str) -> Value {
    serde_json::from_str(raw.split_once("\r\n\r\n").unwrap().1).unwrap()
}

#[tokio::test]
async fn it_gets_room_for_question_and_answer() {
    let said = json!({ "model": "small", "done": true, "done_reason": "stop", "message": { "role": "assistant", "thinking": "hm", "content": "{\"a\":1}" }, "prompt_eval_count": 7, "eval_count": 3 });
    let (url, seen) = server(vec![(200, said)]).await;
    let schema = json!({ "type": "object", "properties": { "a": { "type": "number" } } });
    let b = crate::ai_budget::Budget::open(None, "test");
    let s = object::object_in(&b, &cfg(&url), "short", "question", &schema, 6_000).await.unwrap();
    assert_eq!((s.value, s.input_tokens, s.output_tokens, s.cost_usd), (json!({ "a": 1 }), 7, 3, None));
    let seen = seen.await.unwrap();
    assert!(seen[0].starts_with("POST /api/chat "), "{}", seen[0]);
    let r = sent(&seen[0]);
    assert_eq!((&r["options"]["num_ctx"], &r["options"]["num_predict"], &r["format"], &r["stream"]), (&json!(8_192), &json!(6_000), &schema, &json!(false)));
    assert_eq!(r["messages"][1]["content"], "question");
}

#[test]
fn room_grows_in_steps_with_the_question() {
    let of = |chars: usize, max: u64| room(&json!({ "max_tokens": max, "messages": [{ "content": "x".repeat(chars) }] }));
    assert_eq!([of(10, 300), of(4_000, 6_000), of(5_000, 6_000), of(24_000, 6_000), of(9_000_000, 6_000)], [4_096, 8_192, 16_384, 32_768, 131_072]);
}

#[tokio::test]
async fn tools_go_there_and_back() {
    let call = json!({ "message": { "role": "assistant", "content": "", "tool_calls": [{ "function": { "name": "markets", "arguments": { "search": "btc" } } }] }, "done_reason": "stop" });
    let end = json!({ "message": { "role": "assistant", "content": "Yes." }, "done_reason": "stop" });
    let (url, seen) = server(vec![(200, call), (200, end)]).await;
    let b = crate::ai_budget::Budget::open(None, "test");
    let tools = vec![talk::Tool { name: "markets".into(), description: "lists".into(), schema: json!({ "type": "object" }) }];
    let mut t = talk::Talk::new(cfg(&url), "be brief".into(), &tools);
    t.user("Is there Bitcoin?");
    let one = t.next(&b, 1_000).await.unwrap();
    assert_eq!((one.calls[0].name.as_str(), one.calls[0].id.as_str(), &one.calls[0].arguments), ("markets", "call_0", &json!({ "search": "btc" })));
    t.results(vec![("call_0".into(), "BTC".into(), false)]);
    assert_eq!(t.next(&b, 1_000).await.unwrap().text, "Yes.");
    let r = sent(&seen.await.unwrap()[1]);
    assert_eq!((&r["tools"][0]["function"]["name"], &r["messages"][2]["tool_calls"][0]["function"]["arguments"]["search"]), (&json!("markets"), &json!("btc")));
    assert_eq!((&r["messages"][3]["role"], &r["messages"][3]["tool_call_id"]), (&json!("tool"), &json!("call_0")));
}

#[tokio::test]
async fn what_is_missing_is_said_in_words() {
    let b = crate::ai_budget::Budget::open(None, "test");
    let (url, _seen) = server(vec![(404, json!({ "error": "model 'small' not found" }))]).await;
    let e = object::object_in(&b, &cfg(&url), "", "", &json!({}), 100).await.unwrap_err().to_string();
    assert!(e.contains("ollama pull small"), "{e}");
    let e = object::object_in(&b, &cfg("http://127.0.0.1:1"), "", "", &json!({}), 100).await.unwrap_err().to_string();
    assert!(e.contains("does not answer"), "{e}");
}

#[tokio::test]
async fn another_server_with_too_little_room_is_named_as_the_reason() {
    let b = crate::ai_budget::Budget::open(None, "test");
    let cut = |n: u64| json!({ "choices": [{ "finish_reason": "length", "message": { "content": "{\"a\":" } }], "usage": { "completion_tokens": n } });
    let own = |url: &str| LlmConfig::new(Provider::Custom, "small", "").with_base_url(url);
    let (url, _seen) = server(vec![(200, cut(900))]).await;
    let e = object::object_in(&b, &own(&url), "", "q", &json!({}), 6_000).await.unwrap_err().to_string();
    assert!(e.contains("longer context") && e.contains("8192"), "{e}");
    let (url, _seen) = server(vec![(200, cut(6_000))]).await;
    let e = object::object_in(&b, &own(&url), "", "q", &json!({}), 6_000).await.unwrap_err().to_string();
    assert!(e.contains("too long"), "{e}");
}
