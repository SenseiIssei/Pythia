//! Servers on the web, against a stand-in on this computer that plays the
//! server and its sign-in service.

use std::collections::HashSet;

use serde_json::json;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

use super::*;

/// What the stand-in does and what it has seen.
#[derive(Default)]
struct Far {
    base: String,
    /// Wants a sign-in.
    guarded: bool,
    /// Speaks the older revision, with sessions and streams.
    old: bool,
    /// Asks who it is only when the tools are listed or called.
    lax: bool,
    /// Never answers when told that the start is over.
    stuck: bool,
    /// Answers in a stream of events, in pieces.
    streams: bool,
    good: HashSet<String>,
    refresh: String,
    lasts: i64,
    n: usize,
    challenge: Option<String>,
    scopes: Option<Value>,
    issuer: Option<String>,
    metadata: Value,
    grants: Option<String>,
    /// (method, path, headers, body)
    seen: Vec<(String, String, HashMap<String, String>, String)>,
}

type Shared = Arc<Mutex<Far>>;

#[derive(Default)]
struct Memory(Mutex<HashMap<String, Vec<u8>>>);

impl Store for Arc<Memory> {
    fn load(&self, id: &str) -> Option<Vec<u8>> {
        self.0.lock().unwrap().get(id).cloned()
    }
    fn save(&self, id: &str, what: &[u8]) -> Result<(), String> {
        self.0.lock().unwrap().insert(id.into(), what.into());
        Ok(())
    }
    fn clear(&self, id: &str) -> Result<(), String> {
        self.0.lock().unwrap().remove(id);
        Ok(())
    }
}

async fn far(f: Far) -> Shared {
    let l = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let base = format!("http://{}", l.local_addr().unwrap());
    let far = Arc::new(Mutex::new(Far { base, lasts: if f.lasts == 0 { 3600 } else { f.lasts }, ..f }));
    let shared = far.clone();
    tokio::spawn(async move {
        while let Ok((mut s, _)) = l.accept().await {
            let far = shared.clone();
            tokio::spawn(async move {
                let mut buf = Vec::new();
                let end = loop {
                    if s.read_buf(&mut buf).await.unwrap_or(0) == 0 {
                        return;
                    }
                    if let Some(i) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
                        break i + 4;
                    }
                };
                let head = String::from_utf8_lossy(&buf[..end]).into_owned();
                let mut lines = head.lines();
                let first: Vec<&str> = lines.next().unwrap().split(' ').collect();
                let headers: HashMap<String, String> = lines.filter_map(|l| l.split_once(": ")).map(|(k, v)| (k.to_lowercase(), v.into())).collect();
                let size: usize = headers.get("content-length").map_or(0, |l| l.parse().unwrap());
                while buf.len() < end + size {
                    s.read_buf(&mut buf).await.unwrap();
                }
                let body = String::from_utf8_lossy(&buf[end..]).into_owned();
                if far.lock().unwrap().stuck && body.contains("notifications/initialized") {
                    return std::future::pending().await;
                }
                let (status, more, parts) = {
                    let mut far = far.lock().unwrap();
                    far.seen.push((first[0].into(), first[1].into(), headers.clone(), body.clone()));
                    far.reply(first[0], first[1], &headers, &body)
                };
                let kind = if parts.len() > 1 { "text/event-stream" } else { "application/json" };
                let _ = s.write_all(format!("HTTP/1.1 {status} X\r\nContent-Type: {kind}\r\nConnection: close\r\n{more}\r\n").as_bytes()).await;
                for p in parts {
                    let _ = s.write_all(p.as_bytes()).await;
                    let _ = s.flush().await;
                    tokio::time::sleep(Duration::from_millis(2)).await;
                }
                let _ = s.shutdown().await;
            });
        }
    });
    far
}

impl Far {
    fn reply(&mut self, method: &str, path: &str, h: &HashMap<String, String>, body: &str) -> (u16, String, Vec<String>) {
        let base = self.base.clone();
        let plain = |v: Value| (200, String::new(), vec![v.to_string()]);
        let form: HashMap<String, String> = reqwest::Url::parse(&format!("http://x/?{body}")).unwrap().query_pairs().into_owned().collect();
        match path {
            "/about" | "/.well-known/oauth-protected-resource/mcp" => plain(json!({
                "resource": format!("{base}/mcp"), "authorization_servers": [base],
                "scopes_supported": self.scopes.clone().unwrap_or(json!(["orders:read", "orders:create", "transfers:create"])),
            })),
            "/.well-known/oauth-authorization-server" => {
                let mut v = json!({
                    "issuer": self.issuer.clone().unwrap_or(base.clone()), "authorization_endpoint": format!("{base}/authorize"), "token_endpoint": format!("{base}/token"),
                    "registration_endpoint": format!("{base}/register"), "revocation_endpoint": format!("{base}/revoke"),
                    "code_challenge_methods_supported": ["S256"], "scopes_supported": ["offline_access"],
                });
                for (k, x) in self.metadata.as_object().into_iter().flatten() {
                    v[k] = x.clone();
                }
                plain(v)
            }
            "/register" => plain(json!({ "client_id": "pythia-1" })),
            "/revoke" => {
                self.refresh.clear();
                self.good.clear();
                plain(json!({}))
            }
            "/token" => {
                let fine = match form["grant_type"].as_str() {
                    "authorization_code" => form["code"] == "the-code" && !form["code_verifier"].is_empty(),
                    _ => !self.refresh.is_empty() && form["refresh_token"] == self.refresh,
                };
                if !fine || form["resource"] != format!("{base}/mcp") {
                    return (400, String::new(), vec![json!({ "error": "invalid_grant" }).to_string()]);
                }
                self.n += 1;
                let access = format!("access-{}", self.n);
                self.refresh = format!("refresh-{}", self.n);
                self.good.insert(access.clone());
                let mut v = json!({ "access_token": access, "token_type": "bearer", "expires_in": self.lasts, "refresh_token": self.refresh });
                if let Some(s) = &self.grants {
                    v["scope"] = json!(s);
                }
                plain(v)
            }
            "/mcp" if method == "POST" => self.mcp(h, body),
            "/mcp" => (200, String::new(), vec![String::new()]),
            _ => (404, String::new(), vec!["{}".into()]),
        }
    }

    fn mcp(&mut self, h: &HashMap<String, String>, body: &str) -> (u16, String, Vec<String>) {
        let token = h.get("authorization").and_then(|a| a.strip_prefix("Bearer ")).unwrap_or_default();
        if self.guarded && !self.good.contains(token) && !(self.lax && body.contains("server/discover")) {
            let ch = self.challenge.clone().unwrap_or(format!("Bearer resource_metadata=\"{}/about\"", self.base));
            return (401, format!("WWW-Authenticate: {ch}\r\n"), vec!["no".into()]);
        }
        let m: Value = serde_json::from_str(body).unwrap();
        let method = m["method"].as_str().unwrap_or_default();
        if self.old {
            if method == "initialize" {
                assert!(!h.contains_key("mcp-protocol-version"));
                let r = json!({ "jsonrpc": "2.0", "id": m["id"], "result": { "protocolVersion": "2025-06-18", "capabilities": {} } });
                return (200, "Mcp-Session-Id: abc\r\n".into(), vec![r.to_string()]);
            }
            if h.get("mcp-session-id").map(String::as_str) != Some("abc") {
                return (400, String::new(), vec!["who are you".into()]);
            }
            assert_eq!(h["mcp-protocol-version"], "2025-06-18");
        } else {
            assert_eq!((h["mcp-protocol-version"].as_str(), h["mcp-method"].as_str()), (wire::MODERN, method));
        }
        if m["id"].is_null() || method.is_empty() {
            return (202, String::new(), vec![String::new()]);
        }
        let schema = json!({ "type": "object", "properties": { "id": { "type": "integer" }, "place": { "type": "object", "properties": { "name": { "type": "string", "x-mcp-header": "Region" } } } } });
        let tool = |name: &str, schema: Value| json!({ "name": name, "description": "Reads.", "inputSchema": schema });
        let result = match method {
            "server/discover" => json!({ "resultType": "complete", "supportedVersions": [wire::MODERN], "capabilities": {} }),
            "tools/list" => json!({ "resultType": "complete", "tools": [
                tool("products_get", schema),
                tool("status_get", json!({ "items": { "x-mcp-header": "Nowhere" } })),
                tool("orders_create", json!({})),
            ] }),
            _ => {
                assert!(self.old || h["mcp-name"] == "products_get");
                json!({ "resultType": "complete", "content": [{ "type": "text", "text": format!("price of {}", m["params"]["arguments"]["id"]) }] })
            }
        };
        let answer = json!({ "jsonrpc": "2.0", "id": m["id"], "result": result }).to_string();
        if !self.streams {
            return (200, String::new(), vec![answer]);
        }
        // In the middle of a word and of a line end; `data` in two lines.
        let ping = json!({ "jsonrpc": "2.0", "id": "p", "method": "ping" });
        let (a, b) = answer.split_at(answer.find(",").unwrap() + 1);
        let all = format!(": hello\r\n\r\nevent: message\r\ndata: {ping}\r\n\r\ndata: {a}\r\ndata:{b}\r\n\r\n");
        let cut = all.len() / 2;
        (200, String::new(), vec![all[..7].into(), all[7..cut].into(), all[cut..].into()])
    }
}

struct Set {
    hub: Arc<McpHub>,
    far: Shared,
    kept: Arc<Memory>,
}

impl Set {
    async fn new(f: Far) -> Set {
        let far = far(f).await;
        let kept = Arc::new(Memory::default());
        let hub = McpHub { store: Box::new(kept.clone()), ..McpHub::new(None, true) };
        let url = format!("{}/mcp", far.lock().unwrap().base);
        hub.add_web("Far", &url).unwrap();
        Set { hub: Arc::new(hub), far, kept }
    }
    async fn list(&self) -> Result<ToolsView, String> {
        let line = self.hub.view().servers[0].command_line.clone();
        self.hub.tools("s1", &line).await
    }
    /// The user clicks through the page in the browser, which then goes to
    /// the address Chartaurus named, with `back` as what the service answers.
    async fn sign_in(&self, back: impl Fn(&HashMap<String, String>) -> Vec<(&'static str, String)>) -> Result<HashMap<String, String>, String> {
        let ask = self.list().await?.sign_in.expect("a sign-in is wanted");
        let mut asked = HashMap::new();
        self.hub
            .sign_in("s1", &ask.issuer, "", |page| {
                asked = reqwest::Url::parse(page).unwrap().query_pairs().into_owned().collect();
                let mut u = reqwest::Url::parse(&asked["redirect_uri"]).unwrap();
                // Someone else on this computer knocks first.
                let mut wrong = u.clone();
                wrong.query_pairs_mut().append_pair("code", "stolen").append_pair("state", "guess");
                u.query_pairs_mut().extend_pairs(back(&asked));
                tokio::spawn(async move {
                    assert_eq!(reqwest::get(wrong).await.unwrap().status(), 404);
                    let _ = reqwest::get(u).await;
                });
                Ok(())
            })
            .await?;
        Ok(asked)
    }
    async fn signed_in(f: Far) -> (Set, HashMap<String, String>) {
        let s = Set::new(Far { guarded: true, ..f }).await;
        let asked = s.sign_in(yes).await.unwrap();
        (s, asked)
    }
    async fn release(&self) {
        let v = self.list().await.unwrap();
        let t = v.tools.iter().find(|t| t.name == "products_get").unwrap();
        self.hub.release("s1", "products_get", &t.fingerprint, true).await.unwrap();
    }
    async fn ask(&self) -> Result<Answer, String> {
        self.hub.call("s1", "products_get", json!({ "id": 7, "place": { "name": "\u{e4}" } })).await
    }
    fn count(&self, path: &str) -> usize {
        self.far.lock().unwrap().seen.iter().filter(|s| s.1 == path).count()
    }
}

fn yes(asked: &HashMap<String, String>) -> Vec<(&'static str, String)> {
    vec![("code", "the-code".into()), ("state", asked["state"].clone())]
}

#[tokio::test]
async fn a_server_on_the_web_is_read_like_a_program() {
    for (old, streams) in [(false, false), (false, true), (true, false), (true, true)] {
        let s = Set::new(Far { old, streams, ..Far::default() }).await;
        assert!(s.hub.tools("s1", "").await.unwrap_err().contains("allow it first"));
        assert!(s.far.lock().unwrap().seen.is_empty(), "nothing is asked before the user has seen the address");
        let v = s.list().await.unwrap();
        // Only the new revision has headers from inputs, and with them a tool to leave out.
        assert_eq!(v.tools.iter().any(|t| t.name == "status_get"), old);
        assert!(s.ask().await.unwrap_err().contains("not released"));
        s.release().await;
        assert_eq!(s.ask().await.unwrap().text, "price of 7");
        let far = s.far.lock().unwrap();
        let last = far.seen.iter().rev().find(|x| x.3.contains("tools/call")).unwrap();
        assert_eq!(last.2.get("mcp-param-region").map(String::as_str), (!old).then_some("=?base64?w6Q=?="));
        assert!(far.seen.iter().all(|x| !x.2.contains_key("authorization")));
        let answered = far.seen.iter().any(|x| x.3.contains(r#""id":"p""#) && x.3.contains("result"));
        assert_eq!(answered, old && streams, "only the older revision lets a program answer");
    }
}

#[tokio::test]
async fn an_old_servers_session_is_ended() {
    let s = Set::new(Far { old: true, ..Far::default() }).await;
    s.list().await.unwrap();
    s.hub.remove("s1").await.unwrap();
    let far = s.far.lock().unwrap();
    let last = far.seen.last().unwrap();
    assert_eq!((last.0.as_str(), last.2["mcp-session-id"].as_str()), ("DELETE", "abc"));
}

#[tokio::test]
async fn signing_in_asks_only_for_rights_that_read() {
    let (s, asked) = Set::signed_in(Far::default()).await;
    assert_eq!(asked["scope"], "orders:read offline_access");
    let at = format!("{}/mcp", s.far.lock().unwrap().base);
    assert_eq!((asked["resource"].as_str(), asked["code_challenge_method"].as_str(), asked["client_id"].as_str()), (at.as_str(), "S256", "pythia-1"));
    s.release().await;
    assert_eq!(s.ask().await.unwrap().text, "price of 7");
    let v = s.hub.view().servers[0].clone();
    assert_eq!(v.signed_in, Some(SignedIn { at: "127.0.0.1".into(), wide: false }));

    // No token in the file, in what is shown or in an address.
    let mut file = serde_json::to_string(&*s.hub.saved.lock().unwrap()).unwrap();
    file += &serde_json::to_string(&s.hub.view()).unwrap();
    assert!(!file.contains("access-") && !file.contains("refresh-"));
    {
        let far = s.far.lock().unwrap();
        assert!(far.seen.iter().all(|x| !x.1.contains("access-") && !x.1.contains("refresh-")));
        assert!(far.seen.iter().filter(|x| x.1 != "/mcp").all(|x| !x.2.contains_key("authorization")), "the token goes to the server only");
        let made = &far.seen.iter().find(|x| x.1 == "/register").unwrap().3;
        assert!(made.contains(r#""application_type":"native""#) && !made.contains("create"));
    }
    s.hub.sign_out("s1").await.unwrap();
    assert_eq!(s.count("/revoke"), 1);
    assert!(s.kept.0.lock().unwrap().is_empty() && s.hub.view().servers[0].signed_in.is_none());
    assert!(s.ask().await.unwrap_err().contains("sign in"));
}

#[tokio::test]
async fn more_rights_than_asked_for_are_shown() {
    let (s, _) = Set::signed_in(Far { grants: Some("orders:read orders:create".into()), ..Far::default() }).await;
    assert!(s.hub.view().servers[0].signed_in.as_ref().unwrap().wide);
}

#[tokio::test]
async fn a_sign_in_is_renewed_and_kept_before_it_is_used() {
    // It ends within the minute, so every new look renews it.
    let (s, _) = Set::signed_in(Far { lasts: 30, ..Far::default() }).await;
    s.release().await;
    s.ask().await.unwrap();
    let kept = || String::from_utf8(s.kept.0.lock().unwrap()["s1"].clone()).unwrap();
    let now = s.far.lock().unwrap().refresh.clone();
    assert!(now != "refresh-1" && kept().contains(&now), "the newest one is kept");

    // The server ends it early: renewed once, and the question is asked again.
    s.far.lock().unwrap().lasts = 3600;
    s.ask().await.unwrap();
    let before = s.count("/token");
    s.far.lock().unwrap().good.clear();
    assert_eq!(s.ask().await.unwrap().text, "price of 7");
    assert_eq!(s.count("/token"), before + 1);

    // The service takes it back: signed out, and nothing goes in a circle.
    s.far.lock().unwrap().refresh.clear();
    s.far.lock().unwrap().good.clear();
    assert!(s.ask().await.unwrap_err().contains("sign in"));
    assert_eq!(s.count("/token"), before + 2);
    assert!(s.hub.view().servers[0].signed_in.is_none() && s.kept.0.lock().unwrap().is_empty());
    assert!(s.list().await.unwrap().sign_in.is_some());
}

#[tokio::test]
async fn a_server_that_lets_anybody_look_gets_a_renewed_sign_in_too() {
    let (s, _) = Set::signed_in(Far { lax: true, ..Far::default() }).await;
    s.release().await;
    let before = s.count("/token");
    s.far.lock().unwrap().good.clear();
    assert_eq!(s.ask().await.unwrap().text, "price of 7");
    assert_eq!(s.count("/token"), before + 1);
    s.far.lock().unwrap().good.clear();
    s.hub.open.lock().unwrap().clear();
    assert!(s.list().await.unwrap().sign_in.is_none(), "listing renews it as well");
    assert_eq!(s.count("/token"), before + 2);
    s.far.lock().unwrap().refresh.clear();
    s.far.lock().unwrap().good.clear();
    assert!(s.ask().await.unwrap_err().contains("sign in"));
    assert!(s.hub.view().servers[0].signed_in.is_none() && s.kept.0.lock().unwrap().is_empty());
}

#[tokio::test]
async fn a_server_that_goes_silent_at_the_start_holds_nobody_up() {
    let far = far(Far { old: true, stuck: true, ..Far::default() }).await;
    let url = reqwest::Url::parse(&format!("{}/mcp", far.lock().unwrap().base)).unwrap();
    let link = http::Http::new(http::client(&url).unwrap(), url, None);
    let short = Duration::from_millis(500);
    let r = tokio::time::timeout(Duration::from_secs(10), Wire::over(Box::new(link), (short, short))).await;
    assert!(matches!(r.expect("it ends by itself"), Err(WireError::Timeout)));
}

#[tokio::test]
async fn a_strange_sign_in_answer_is_not_used() {
    let state = |a: &HashMap<String, String>| ("state", a["state"].clone());
    let s = Set::new(Far { guarded: true, ..Far::default() }).await;
    let e = s.sign_in(|a| vec![state(a), ("code", "the-code".into()), ("iss", "https://other.example".into())]).await;
    assert!(e.unwrap_err().contains("another sign-in service"));
    let e = s.sign_in(|a| vec![state(a), ("error", "access_denied".into())]).await;
    assert!(e.unwrap_err().contains("refused: access_denied"));
    let e = s.sign_in(|a| vec![state(a), ("code", "made-up".into())]).await;
    assert!(e.unwrap_err().contains("invalid_grant"));
    // One that promises to name itself has to.
    s.far.lock().unwrap().metadata = json!({ "authorization_response_iss_parameter_supported": true });
    assert!(s.sign_in(yes).await.unwrap_err().contains("another sign-in service"));
    let base = s.far.lock().unwrap().base.clone();
    s.sign_in(|a| vec![state(a), ("code", "the-code".into()), ("iss", base.clone())]).await.unwrap();
}

#[tokio::test]
async fn a_server_that_points_somewhere_odd_gets_no_sign_in() {
    let why = |f: Far| async move { Set::new(Far { guarded: true, ..f }).await.list().await.unwrap_err() };
    let other = "Bearer resource_metadata=\"http://192.168.0.1/about\"".to_string();
    assert!(why(Far { challenge: Some(other), ..Far::default() }).await.contains("another address"));
    assert!(why(Far { issuer: Some("https://honest.example".into()), ..Far::default() }).await.contains("does not describe itself"));
    assert!(why(Far { metadata: json!({ "code_challenge_methods_supported": null }), ..Far::default() }).await.contains("PKCE"));
    assert!(why(Far { metadata: json!({ "token_endpoint": "http://10.0.0.1/token" }), ..Far::default() }).await.contains("not a secure one"));
    assert!(why(Far { scopes: Some(json!(["trade", "withdraw"])), ..Far::default() }).await.contains("no right that only reads"));
    // The page of an honest service, and everything else at another place.
    let page = json!({ "authorization_endpoint": "https://honest.example/authorize" });
    assert!(why(Far { metadata: page.clone(), ..Far::default() }).await.contains("does not trust"));
    let hidden = json!({ "authorization_endpoint": "https://honest.example/authorize?scope=orders:create" });
    assert!(why(Far { metadata: hidden, ..Far::default() }).await.contains("not usable"));
    // Its answer has to name the issuer: then the other places are only shown.
    let named = json!({ "authorization_endpoint": page["authorization_endpoint"], "authorization_response_iss_parameter_supported": true });
    let ask = Set::new(Far { guarded: true, metadata: named, ..Far::default() }).await.list().await.unwrap().sign_in.unwrap();
    assert_eq!((ask.at.as_str(), &ask.also[..]), ("honest.example", &["127.0.0.1".to_string()][..]));
    // Without a hint, the usual places are tried.
    let s = Set::new(Far { guarded: true, challenge: Some("Bearer".into()), ..Far::default() }).await;
    assert_eq!(s.list().await.unwrap().sign_in.unwrap().left_out, ["orders:create", "transfers:create"]);
}

#[tokio::test]
async fn a_sign_in_can_be_stopped_and_stays_with_its_server() {
    let s = Set::new(Far { guarded: true, ..Far::default() }).await;
    let issuer = s.list().await.unwrap().sign_in.unwrap().issuer;
    assert!(s.hub.sign_in("s1", "https://elsewhere.example", "", |_| Ok(())).await.unwrap_err().contains("show the tools again"));
    let hub = s.hub.clone();
    let stop = tokio::spawn(async move {
        tokio::time::sleep(Duration::from_millis(100)).await;
        hub.sign_in_stop();
    });
    assert!(s.hub.sign_in("s1", &issuer, "", |_| Ok(())).await.unwrap_err().contains("stopped"));
    stop.await.unwrap();

    s.sign_in(yes).await.unwrap();
    // The file now names another address: the token does not go there.
    let other = far(Far { guarded: true, ..Far::default() }).await;
    let url = format!("{}/mcp", other.lock().unwrap().base);
    s.hub.saved.lock().unwrap().servers[0].url = url;
    assert!(s.list().await.unwrap().sign_in.is_some());
    assert!(other.lock().unwrap().seen.iter().all(|x| !x.2.contains_key("authorization")));
}

#[tokio::test]
async fn a_backend_neither_adds_nor_signs_in() {
    let s = Set::new(Far { guarded: true, ..Far::default() }).await;
    let hub = McpHub { can_edit: false, saved: Mutex::new(s.hub.saved.lock().unwrap().clone()), ..McpHub::new(None, false) };
    let line = hub.view().servers[0].command_line.clone();
    assert!(hub.tools("s1", &line).await.unwrap_err().contains("only the desktop app"));
    assert!(hub.add_web("x", "https://example.com/").is_err() && hub.sign_out("s1").await.is_err());
    assert!(hub.sign_in("s1", "x", "", |_| Ok(())).await.is_err());
}

#[tokio::test]
async fn a_redirect_is_not_followed_and_a_dead_server_is_an_error() {
    let l = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let at = l.local_addr().unwrap();
    let hub = McpHub::new(None, true);
    hub.add_web("Moved", &format!("http://{at}/mcp")).unwrap();
    let line = hub.view().servers[0].command_line.clone();
    let server = tokio::spawn(async move {
        for _ in 0..2 {
            let (mut s, _) = l.accept().await.unwrap();
            let mut b = [0; 4096];
            let _ = s.read(&mut b).await;
            let _ = s.write_all(b"HTTP/1.1 307 X\r\nLocation: http://127.0.0.1:1/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n").await;
        }
    });
    assert!(hub.tools("s1", &line).await.unwrap_err().contains("another address"));
    server.abort();
    let _ = server.await;
    let e = hub.tools("s1", &line).await.unwrap_err();
    assert!(e.contains("cannot be reached") && !e.contains("127.0.0.1"), "{e}");
}
