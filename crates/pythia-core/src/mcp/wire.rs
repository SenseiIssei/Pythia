//! The protocol: JSON-RPC over a [`Link`], which is a pair of pipes with one
//! message per line, or the network ([`super::http`]).
//!
//! Speaks revision 2026-07-28 (no handshake, every request carries its own
//! version) and falls back to `initialize` for older servers. One request at
//! a time; whatever arrives in between is answered or skipped here.

use std::collections::HashMap;
use std::time::Duration;

use serde_json::{json, Value};
use tokio::io::{AsyncRead, AsyncReadExt, AsyncWrite, AsyncWriteExt};
use tokio::time::timeout;

pub const MODERN: &str = "2026-07-28";
pub const LEGACY: &str = "2025-11-25";
/// Older revisions whose `tools/*` messages have the same shape.
const LEGACY_OK: &[&str] = &[LEGACY, "2025-06-18", "2025-03-26", "2024-11-05"];

/// One message may be this large. A longer one ends the connection.
pub(super) const MAX_LINE: usize = 4 << 20;
/// Messages skipped while waiting for one answer.
const MAX_SKIPPED: usize = 1_000;
/// How long the first questions and every later call may take.
pub const PATIENCE: (Duration, Duration) = (Duration::from_secs(20), Duration::from_secs(60));
const MAX_TOOLS: usize = 300;
const MAX_PAGES: usize = 20;
/// All tools of a server together, and the input description of one of them.
const MAX_LIST: usize = 2 << 20;
const MAX_SCHEMA: usize = 64 << 10;

#[derive(Debug, Clone, PartialEq)]
pub enum WireError {
    /// The program closed its output or cannot be written to.
    Closed,
    Timeout,
    /// The server answered with an error of its own.
    Server { code: i64, message: String },
    Bad(&'static str),
    /// A server on the web wants a sign-in, or no longer takes this one.
    SignIn(super::oauth::Challenge),
    /// It answered with this HTTP status and nothing readable.
    Status(u16),
    /// It cannot be reached. Never holds an address or a token.
    Net(String),
}

impl std::fmt::Display for WireError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            WireError::Closed => write!(f, "the program ended. Start it once in a terminal to see why; often a sign-in is missing"),
            WireError::Timeout => write!(f, "the program did not answer in time"),
            WireError::Server { code, message } => write!(f, "the server refused: {} ({code})", super::plain(message, 300)),
            WireError::Bad(why) => write!(f, "the server's answer makes no sense: {why}"),
            WireError::SignIn(_) => write!(f, "sign in at this server first. Show its tools to do so"),
            WireError::Status(s @ 300..=399) => write!(f, "the server sends us to another address (HTTP {s}). Chartaurus does not follow it: add the right address"),
            WireError::Status(s) => write!(f, "the server refused (HTTP {s})"),
            WireError::Net(why) => write!(f, "the server cannot be reached: {why}"),
        }
    }
}

/// A tool as the server lists it. Its texts are data, never instructions.
#[derive(Debug, Clone, PartialEq)]
pub struct RawTool {
    pub name: String,
    pub title: String,
    pub description: String,
    pub schema: Value,
}

/// How messages travel.
#[async_trait::async_trait]
pub trait Link: Send {
    /// Send one message. `version` is the revision in use, once it is known,
    /// and `mirrored` what this server wants to see in the headers too.
    async fn send(&mut self, m: &Value, version: Option<&str>, mirrored: &[(String, String)]) -> Result<(), WireError>;
    /// The next message of the server.
    async fn next(&mut self) -> Result<Vec<u8>, WireError>;
    /// Nobody waits for the answer to `id` any more.
    async fn give_up(&mut self, id: u64);
    async fn end(&mut self) {}
    fn remote(&self) -> bool {
        false
    }
}

struct Pipes<R, W> {
    read: R,
    write: W,
    buf: Vec<u8>,
}

#[async_trait::async_trait]
impl<R: AsyncRead + Unpin + Send, W: AsyncWrite + Unpin + Send> Link for Pipes<R, W> {
    async fn send(&mut self, m: &Value, _: Option<&str>, _: &[(String, String)]) -> Result<(), WireError> {
        send_line(&mut self.write, m).await
    }
    async fn next(&mut self) -> Result<Vec<u8>, WireError> {
        next_line(&mut self.read, &mut self.buf, MAX_LINE).await
    }
    async fn give_up(&mut self, id: u64) {
        let gone = json!({ "jsonrpc": "2.0", "method": "notifications/cancelled", "params": { "requestId": id } });
        let _ = timeout(Duration::from_secs(1), send_line(&mut self.write, &gone)).await;
    }
}

/// An input of a tool that is sent as a header too: where it stands in the
/// arguments, and the header.
type Mirror = (Vec<String>, String);

pub struct Wire {
    link: Box<dyn Link>,
    next_id: u64,
    modern: bool,
    /// The revision, once the server has agreed to it.
    version: Option<String>,
    call_limit: Duration,
    mirrors: HashMap<String, Vec<Mirror>>,
    /// The server said its tool list changed since it was last read.
    pub stale: bool,
}

impl Wire {
    pub async fn connect<R, W>(read: R, write: W, patience: (Duration, Duration)) -> Result<Self, WireError>
    where
        R: AsyncRead + Unpin + Send + 'static,
        W: AsyncWrite + Unpin + Send + 'static,
    {
        Self::over(Box::new(Pipes { read, write, buf: Vec::new() }), patience).await
    }

    /// Find out which revision the server speaks.
    pub async fn over(link: Box<dyn Link>, (probe, call_limit): (Duration, Duration)) -> Result<Self, WireError> {
        let mut w = Wire { link, next_id: 0, modern: true, version: Some(MODERN.into()), call_limit, mirrors: HashMap::new(), stale: false };
        let remote = w.link.remote();
        match w.request("server/discover", json!({}), probe).await {
            Ok(r) => {
                let ok = r["supportedVersions"].as_array().is_some_and(|v| v.iter().any(|x| x == MODERN));
                if ok {
                    return Ok(w);
                }
                Err(WireError::Bad("it speaks no protocol version Chartaurus knows"))
            }
            // A modern server without a shared version: no fallback.
            Err(WireError::Server { code: -32022, .. }) => Err(WireError::Bad("it speaks no protocol version Chartaurus knows")),
            // On the web silence says nothing about the revision.
            Err(e @ (WireError::Server { .. } | WireError::Timeout | WireError::Status(400..=499))) if !(remote && e == WireError::Timeout) => {
                w.modern = false;
                w.version = None;
                let hello = json!({ "protocolVersion": LEGACY, "capabilities": {}, "clientInfo": client() });
                let r = w.request("initialize", hello, probe).await?;
                let Some(v) = LEGACY_OK.iter().find(|v| r["protocolVersion"] == **v) else {
                    return Err(WireError::Bad("it speaks no protocol version Chartaurus knows"));
                };
                w.version = Some(v.to_string());
                let ready = json!({ "jsonrpc": "2.0", "method": "notifications/initialized" });
                timeout(probe, w.send(&ready, &[])).await.map_err(|_| WireError::Timeout)??;
                Ok(w)
            }
            Err(e) => Err(e),
        }
    }

    pub async fn tools(&mut self) -> Result<Vec<RawTool>, WireError> {
        let mut out: Vec<RawTool> = Vec::new();
        let mut cursor: Option<String> = None;
        let mut size = 0;
        self.stale = false;
        self.mirrors.clear();
        for _ in 0..MAX_PAGES {
            let params = cursor.take().map_or_else(|| json!({}), |c| json!({ "cursor": c }));
            let mut r = self.request("tools/list", params, self.call_limit).await?;
            let Value::Array(tools) = r["tools"].take() else { return Err(WireError::Bad("no tool list")) };
            for mut t in tools {
                let Some(name) = t["name"].as_str().filter(|n| !n.is_empty() && n.len() <= 128).map(String::from) else { continue };
                // Two tools with one name: which one would a call reach?
                if out.iter().any(|o| o.name == name) {
                    return Err(WireError::Bad("two tools have the same name"));
                }
                let text = |v: &Value| v.as_str().unwrap_or_default().to_string();
                let (title, description) = (text(&t["title"]), text(&t["description"]));
                let schema = t["inputSchema"].take();
                let schema_size = schema.to_string().len();
                if schema_size > MAX_SCHEMA {
                    return Err(WireError::Bad("a tool's input is too large"));
                }
                if self.modern && self.link.remote() {
                    match mirrors(&schema) {
                        Ok(m) if m.is_empty() => {}
                        Ok(m) => {
                            self.mirrors.insert(name.clone(), m);
                        }
                        // The rules of the protocol: such a tool is left out.
                        Err(()) => {
                            tracing::warn!("mcp: a tool is left out, its input names impossible headers: {}", super::plain(&name, 128));
                            continue;
                        }
                    }
                }
                size += name.len() + title.len() + description.len() + schema_size;
                out.push(RawTool { name, title, description, schema });
                if out.len() > MAX_TOOLS || size > MAX_LIST {
                    return Err(WireError::Bad("too many tools"));
                }
            }
            match r["nextCursor"].as_str() {
                Some(c) => cursor = Some(c.to_string()),
                None => return Ok(out),
            }
        }
        Err(WireError::Bad("the tool list does not end"))
    }

    pub async fn call(&mut self, name: &str, arguments: Value) -> Result<Value, WireError> {
        let mirrored = self.mirrors.get(name).map(|m| mirrored(m, &arguments)).unwrap_or_default();
        self.request_with("tools/call", json!({ "name": name, "arguments": arguments }), self.call_limit, &mirrored).await
    }

    /// Say goodbye, where the server keeps something for us.
    pub async fn end(&mut self) {
        self.link.end().await;
    }

    async fn request(&mut self, method: &str, params: Value, limit: Duration) -> Result<Value, WireError> {
        self.request_with(method, params, limit, &[]).await
    }

    async fn request_with(&mut self, method: &str, mut params: Value, limit: Duration, mirrored: &[(String, String)]) -> Result<Value, WireError> {
        self.next_id += 1;
        let id = self.next_id;
        if self.modern {
            params["_meta"] = json!({
                "io.modelcontextprotocol/protocolVersion": MODERN,
                "io.modelcontextprotocol/clientInfo": client(),
                "io.modelcontextprotocol/clientCapabilities": {},
            });
        }
        let msg = json!({ "jsonrpc": "2.0", "id": id, "method": method, "params": params });
        let answer = timeout(limit, async {
            self.send(&msg, mirrored).await?;
            self.answer(id).await
        })
        .await;
        let Ok(answer) = answer else {
            self.link.give_up(id).await;
            return Err(WireError::Timeout);
        };
        let r = answer?;
        match r["resultType"].as_str() {
            None | Some("complete") => Ok(r),
            Some("input_required") => Err(WireError::Bad("it asks for more input, which Chartaurus does not give")),
            Some(_) => Err(WireError::Bad("unknown kind of result")),
        }
    }

    async fn answer(&mut self, id: u64) -> Result<Value, WireError> {
        for _ in 0..MAX_SKIPPED {
            let line = self.link.next().await?;
            let Ok(mut m) = serde_json::from_slice::<Value>(&line) else { continue };
            if let Some(method) = m["method"].as_str() {
                if method == "notifications/tools/list_changed" {
                    self.stale = true;
                }
                // A request from the server. Chartaurus offers it nothing but a ping.
                // On the web the new revision has none, and forbids to answer.
                if !m["id"].is_null() && !(self.modern && self.link.remote()) {
                    let mut reply = json!({ "jsonrpc": "2.0", "id": m["id"] });
                    if method == "ping" {
                        reply["result"] = json!({});
                    } else {
                        reply["error"] = json!({ "code": -32601, "message": "not supported" });
                    }
                    self.send(&reply, &[]).await?;
                }
                continue;
            }
            // Not ours: the late answer to a request that was given up on.
            if m["id"].as_u64() != Some(id) {
                continue;
            }
            if let Some(e) = m.get("error").filter(|e| !e.is_null()) {
                let message = e["message"].as_str().unwrap_or("no reason given").to_string();
                return Err(WireError::Server { code: e["code"].as_i64().unwrap_or(0), message });
            }
            let r = m["result"].take();
            return if r.is_object() { Ok(r) } else { Err(WireError::Bad("no result")) };
        }
        Err(WireError::Bad("too many messages without an answer"))
    }

    async fn send(&mut self, m: &Value, mirrored: &[(String, String)]) -> Result<(), WireError> {
        self.link.send(m, self.version.as_deref(), mirrored).await
    }
}

const MIRROR: &str = "x-mcp-header";

/// The inputs a schema wants in the headers too. `Err` when one of them
/// breaks the rules of the protocol.
fn mirrors(schema: &Value) -> Result<Vec<Mirror>, ()> {
    fn reachable(v: &Value, path: &mut Vec<String>, out: &mut Vec<Mirror>) -> Result<(), ()> {
        for (name, p) in v["properties"].as_object().into_iter().flatten() {
            path.push(name.clone());
            if let Some(h) = p.get(MIRROR) {
                let h = h.as_str().filter(|h| !h.is_empty() && h.len() <= 64 && h.bytes().all(token)).ok_or(())?;
                if !matches!(p["type"].as_str(), Some("string" | "integer" | "boolean")) || out.iter().any(|(_, o)| o.eq_ignore_ascii_case(h)) {
                    return Err(());
                }
                out.push((path.clone(), h.to_string()));
            }
            reachable(p, path, out)?;
            path.pop();
        }
        Ok(())
    }
    fn all(v: &Value) -> usize {
        match v {
            Value::Object(o) => o.iter().map(|(k, v)| usize::from(k == MIRROR) + all(v)).sum(),
            Value::Array(a) => a.iter().map(all).sum(),
            _ => 0,
        }
    }
    let mut out = Vec::new();
    reachable(schema, &mut Vec::new(), &mut out)?;
    // One in a place where its value cannot be found.
    if out.len() == all(schema) { Ok(out) } else { Err(()) }
}

/// A character of a header's name.
fn token(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b"!#$%&'*+-.^_`|~".contains(&b)
}

fn mirrored(mirrors: &[Mirror], arguments: &Value) -> Vec<(String, String)> {
    mirrors
        .iter()
        .filter_map(|(path, header)| {
            let v = path.iter().try_fold(arguments, |v, p| v.get(p))?;
            let text = match v {
                Value::String(s) => s.clone(),
                Value::Bool(_) | Value::Number(_) => v.to_string(),
                _ => return None,
            };
            Some((format!("Mcp-Param-{header}"), text))
        })
        .collect()
}

/// The next line. What was read stays in `buf`, so giving up half way
/// through a line (a timeout) loses nothing.
pub(super) async fn next_line(read: &mut (impl AsyncRead + Unpin), buf: &mut Vec<u8>, max: usize) -> Result<Vec<u8>, WireError> {
    let mut seen = 0;
    loop {
        if let Some(i) = buf[seen..].iter().position(|b| *b == b'\n') {
            let rest = buf.split_off(seen + i + 1);
            return Ok(std::mem::replace(buf, rest));
        }
        seen = buf.len();
        if seen > max {
            return Err(WireError::Bad("a message is too long"));
        }
        buf.reserve(8 << 10);
        if read.read_buf(buf).await.map_err(|_| WireError::Closed)? == 0 {
            return Err(WireError::Closed);
        }
    }
}

/// One message as one line.
pub(super) async fn send_line(write: &mut (impl AsyncWrite + Unpin), m: &Value) -> Result<(), WireError> {
    let mut line = m.to_string();
    line.push('\n');
    write.write_all(line.as_bytes()).await.map_err(|_| WireError::Closed)?;
    write.flush().await.map_err(|_| WireError::Closed)
}

fn client() -> Value {
    json!({ "name": "chartaurus", "version": env!("CARGO_PKG_VERSION") })
}
