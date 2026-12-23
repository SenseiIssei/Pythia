//! The protocol over one pair of pipes: JSON-RPC, one message per line.
//!
//! Speaks revision 2026-07-28 (no handshake, every request carries its own
//! version) and falls back to `initialize` for older servers. One request at
//! a time; whatever arrives in between is answered or skipped here.

use std::time::Duration;

use serde_json::{json, Value};
use tokio::io::{AsyncRead, AsyncReadExt, AsyncWrite, AsyncWriteExt};
use tokio::time::timeout;

pub const MODERN: &str = "2026-07-28";
pub const LEGACY: &str = "2025-11-25";
/// Older revisions whose `tools/*` messages have the same shape.
const LEGACY_OK: &[&str] = &[LEGACY, "2025-06-18", "2025-03-26", "2024-11-05"];

/// One message may be this large. A longer one ends the connection.
const MAX_LINE: usize = 4 << 20;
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
}

impl std::fmt::Display for WireError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            WireError::Closed => write!(f, "the program ended. Start it once in a terminal to see why; often a sign-in is missing"),
            WireError::Timeout => write!(f, "the program did not answer in time"),
            WireError::Server { code, message } => write!(f, "the server refused: {} ({code})", super::plain(message, 300)),
            WireError::Bad(why) => write!(f, "the server's answer makes no sense: {why}"),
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

pub struct Wire<R, W> {
    read: R,
    write: W,
    buf: Vec<u8>,
    next_id: u64,
    modern: bool,
    call_limit: Duration,
    /// The server said its tool list changed since it was last read.
    pub stale: bool,
}

impl<R: AsyncRead + Unpin, W: AsyncWrite + Unpin> Wire<R, W> {
    /// Find out which revision the server speaks.
    pub async fn connect(read: R, write: W, (probe, call_limit): (Duration, Duration)) -> Result<Self, WireError> {
        let mut w = Wire { read, write, buf: Vec::new(), next_id: 0, modern: true, call_limit, stale: false };
        match w.request("server/discover", json!({}), probe).await {
            Ok(r) => {
                let ok = r["supportedVersions"].as_array().is_some_and(|v| v.iter().any(|x| x == MODERN));
                if ok {
                    return Ok(w);
                }
                Err(WireError::Bad("it speaks no protocol version Pythia knows"))
            }
            // A modern server without a shared version: no fallback.
            Err(WireError::Server { code: -32022, .. }) => Err(WireError::Bad("it speaks no protocol version Pythia knows")),
            Err(WireError::Server { .. } | WireError::Timeout) => {
                w.modern = false;
                let hello = json!({ "protocolVersion": LEGACY, "capabilities": {}, "clientInfo": client() });
                let r = w.request("initialize", hello, probe).await?;
                if !LEGACY_OK.iter().any(|v| r["protocolVersion"] == *v) {
                    return Err(WireError::Bad("it speaks no protocol version Pythia knows"));
                }
                w.send(&json!({ "jsonrpc": "2.0", "method": "notifications/initialized" })).await?;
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
        self.request("tools/call", json!({ "name": name, "arguments": arguments }), self.call_limit).await
    }

    async fn request(&mut self, method: &str, mut params: Value, limit: Duration) -> Result<Value, WireError> {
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
            self.send(&msg).await?;
            self.answer(id).await
        })
        .await;
        let Ok(answer) = answer else {
            let gone = json!({ "jsonrpc": "2.0", "method": "notifications/cancelled", "params": { "requestId": id } });
            let _ = timeout(Duration::from_secs(1), self.send(&gone)).await;
            return Err(WireError::Timeout);
        };
        let r = answer?;
        match r["resultType"].as_str() {
            None | Some("complete") => Ok(r),
            Some("input_required") => Err(WireError::Bad("it asks for more input, which Pythia does not give")),
            Some(_) => Err(WireError::Bad("unknown kind of result")),
        }
    }

    async fn answer(&mut self, id: u64) -> Result<Value, WireError> {
        for _ in 0..MAX_SKIPPED {
            let line = self.line().await?;
            let Ok(mut m) = serde_json::from_slice::<Value>(&line) else { continue };
            if let Some(method) = m["method"].as_str() {
                if method == "notifications/tools/list_changed" {
                    self.stale = true;
                }
                // A request from the server. Pythia offers it nothing but a ping.
                if !m["id"].is_null() {
                    let mut reply = json!({ "jsonrpc": "2.0", "id": m["id"] });
                    if method == "ping" {
                        reply["result"] = json!({});
                    } else {
                        reply["error"] = json!({ "code": -32601, "message": "not supported" });
                    }
                    self.send(&reply).await?;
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

    async fn send(&mut self, m: &Value) -> Result<(), WireError> {
        send_line(&mut self.write, m).await
    }

    async fn line(&mut self) -> Result<Vec<u8>, WireError> {
        next_line(&mut self.read, &mut self.buf, MAX_LINE).await
    }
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
    json!({ "name": "pythia", "version": env!("CARGO_PKG_VERSION") })
}
