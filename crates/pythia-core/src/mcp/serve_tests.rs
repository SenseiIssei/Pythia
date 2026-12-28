use super::super::wire::Wire;
use super::*;

fn meta(version: &str) -> Value {
    json!({
        "io.modelcontextprotocol/protocolVersion": version,
        "io.modelcontextprotocol/clientInfo": { "name": "Some assistant" },
        "io.modelcontextprotocol/clientCapabilities": {},
    })
}

fn reply(t: &mut Talk, m: Value) -> Value {
    match t.step(&m) {
        Step::Reply(r) => r,
        other => panic!("no reply but {other:?}"),
    }
}

/// Answers with what was asked, or not at all.
async fn echo(a: Ask) -> Said {
    if a.arguments["search"] == "forever" {
        std::future::pending::<()>().await;
    }
    Said { text: format!("{} {} {}", a.tool, a.arguments, a.client), failed: false }
}

#[tokio::test]
async fn pythias_own_client_reads_from_it() {
    let (near, far) = tokio::io::duplex(1 << 16);
    let (r, w) = tokio::io::split(far);
    tokio::spawn(serve(r, w, echo));
    let (r, w) = tokio::io::split(near);
    let mut c = Wire::connect(r, w, (Duration::from_secs(5), Duration::from_secs(5))).await.unwrap();
    let names: Vec<String> = c.tools().await.unwrap().into_iter().map(|t| t.name).collect();
    assert_eq!(names.len(), 8);
    let a = c.call("markets", json!({ "search": "btc" })).await.unwrap();
    assert_eq!(a["content"][0]["text"], r#"markets {"search":"btc"} chartaurus"#);
    assert_eq!(a["isError"], false);
}

#[test]
fn a_modern_request_carries_its_version() {
    let mut t = Talk::default();
    let r = reply(&mut t, json!({ "jsonrpc": "2.0", "id": "a", "method": "server/discover", "params": { "_meta": meta(MODERN) } }));
    assert_eq!(r["id"], "a");
    let x = &r["result"];
    assert_eq!((&x["resultType"], &x["supportedVersions"], &x["cacheScope"]), (&json!("complete"), &json!([MODERN]), &json!("public")));
    assert!(x["ttlMs"].is_number() && x["capabilities"]["tools"].is_object());

    let r = reply(&mut t, json!({ "id": 1, "method": "tools/list", "params": { "_meta": meta("2031-01-01") } }));
    assert_eq!((r["error"]["code"].as_i64(), &r["error"]["data"]), (Some(-32022), &json!({ "supported": [MODERN], "requested": "2031-01-01" })));
    let r = reply(&mut t, json!({ "id": 1, "method": "tools/list" }));
    assert_eq!(r["error"]["code"], -32602);
    let mut m = meta(MODERN);
    m.as_object_mut().unwrap().remove("io.modelcontextprotocol/clientCapabilities");
    let r = reply(&mut t, json!({ "id": 1, "method": "tools/list", "params": { "_meta": m } }));
    assert_eq!(r["error"]["code"], -32602);
}

#[test]
fn the_older_handshake_works_too() {
    let mut t = Talk::default();
    for (asked, given) in [("2025-06-18", "2025-06-18"), ("2025-11-25", LEGACY), ("1999-01-01", LEGACY)] {
        let r = reply(&mut t, json!({ "id": 0, "method": "initialize", "params": { "protocolVersion": asked, "capabilities": {}, "clientInfo": { "name": "Old one" } } }));
        assert_eq!(r["result"]["protocolVersion"], given);
        assert_eq!(r["result"]["serverInfo"]["name"], "chartaurus");
    }
    assert_eq!(t.step(&json!({ "method": "notifications/initialized" })), Step::Nothing);
    assert_eq!(reply(&mut t, json!({ "id": 1, "method": "ping" }))["result"], json!({}));
    let r = reply(&mut t, json!({ "id": 2, "method": "tools/list" }));
    assert!(r["result"]["tools"].is_array() && r["result"].get("ttlMs").is_none());
    let Step::Call { ask, modern, .. } = t.step(&json!({ "id": 3, "method": "tools/call", "params": { "name": "account" } })) else { panic!() };
    assert_eq!((ask.client.as_str(), modern, ask.arguments), ("Old one", false, json!({})));
}

#[test]
fn nonsense_is_refused_and_never_carried() {
    let mut t = Talk { greeted: Some("x".into()) };
    for (m, code) in [
        (json!([1]), -32600),
        (json!({ "id": 1 }), -32600),
        (json!({ "id": null, "method": "ping" }), -32600),
        (json!({ "id": 1.5, "method": "ping" }), -32600),
        (json!({ "id": 1, "method": "resources/list" }), -32601),
        (json!({ "id": 1, "method": "tools/call", "params": { "name": "ticket_confirm" } }), -32602),
        (json!({ "id": 1, "method": "tools/call", "params": { "name": "markets", "arguments": [] } }), -32602),
    ] {
        assert_eq!(reply(&mut t, m.clone())["error"]["code"], code, "{m}");
    }
    assert_eq!(t.step(&json!({ "id": 1, "result": {} })), Step::Nothing);
}

#[tokio::test]
async fn calls_run_side_by_side_and_can_be_cancelled() {
    let (near, far) = tokio::io::duplex(1 << 16);
    let (r, w) = tokio::io::split(far);
    let served = tokio::spawn(serve(r, w, echo));
    let (mut r, mut w) = tokio::io::split(near);
    let call = |id: u32, search: &str| json!({ "id": id, "method": "tools/call", "params": { "name": "markets", "arguments": { "search": search }, "_meta": meta(MODERN) } });
    let mut buf = Vec::new();
    let mut said = Vec::new();
    for m in [call(1, "forever"), call(2, "b"), json!({ "method": "notifications/cancelled", "params": { "requestId": 1 } }), call(3, "c")] {
        send_line(&mut w, &m).await.unwrap();
    }
    for _ in 0..2 {
        let l = timeout(Duration::from_secs(5), next_line(&mut r, &mut buf, 1 << 20)).await.unwrap().unwrap();
        said.push(serde_json::from_slice::<Value>(&l).unwrap()["id"].as_u64().unwrap());
    }
    said.sort();
    assert_eq!(said, [2, 3]);
    drop((r, w));
    // It ends with its client; the cancelled call does not hold it.
    timeout(Duration::from_secs(1), served).await.unwrap().unwrap();
}

/// The promise of SAFETY.md, 3i: nothing here sends, confirms, arms or
/// changes anything. A new tool has to be put on this list by hand.
#[test]
fn no_tool_can_trade() {
    let all = tools();
    let names: Vec<&str> = all.as_array().unwrap().iter().map(|t| t["name"].as_str().unwrap()).collect();
    assert_eq!(names, ["markets", "analysis", "candles", "account", "strategies", "backtest", "compare_settings", "draft_order"]);
    for t in all.as_array().unwrap() {
        assert_eq!(t["inputSchema"]["additionalProperties"], false);
        assert_eq!(t["annotations"]["readOnlyHint"], t["name"] != "draft_order");
        assert!(!t.to_string().contains("route"), "a draft cannot choose the account");
    }
}
