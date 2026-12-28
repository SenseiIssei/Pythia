//! A server on the web: every message is its own POST, the answer is one JSON
//! object or a stream of events (docs/CONNECT.md, 3.6).
//!
//! No redirect is followed, so a token only ever reaches the address the user
//! has seen. Addresses and tokens stay out of every error text.

use std::net::IpAddr;
use std::sync::Arc;
use std::time::Duration;

use base64::Engine as _;
use reqwest::dns::{Addrs, Name, Resolve, Resolving};
use reqwest::header::{HeaderMap, HeaderValue, ACCEPT, AUTHORIZATION, CONTENT_TYPE, WWW_AUTHENTICATE};
use reqwest::{Client, Response, Url};
use serde_json::Value;

use super::oauth::Challenge;
use super::wire::{Link, WireError, MAX_LINE};

const SESSION: &str = "mcp-session-id";
/// What is read of an error's body.
const MAX_ERROR: usize = 64 << 10;

/// An address a server may have: https, or this computer. Nothing hidden in
/// it: no name, password, query or fragment.
pub fn web_address(s: &str) -> Result<Url, String> {
    let u = Url::parse(s.trim()).map_err(|_| "this is no web address. It starts with https://")?;
    if u.scheme() != "https" && !(u.scheme() == "http" && is_local(&u)) {
        return Err("the address has to start with https://".into());
    }
    if u.host_str().is_none() || u.as_str().len() > 500 {
        return Err("this is no usable web address".into());
    }
    if !u.username().is_empty() || u.password().is_some() || u.query().is_some() || u.fragment().is_some() {
        return Err("put no name, password, key or question mark into the address".into());
    }
    Ok(u)
}

/// Whether an address is this computer itself.
pub fn is_local(u: &Url) -> bool {
    matches!(u.host_str(), Some("127.0.0.1" | "localhost" | "[::1]"))
}

/// One for each session: nothing stays in memory while no server is used.
pub fn client(server: &Url) -> Result<Client, String> {
    let b = Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .connect_timeout(Duration::from_secs(10))
        .pool_max_idle_per_host(1)
        .user_agent(concat!("pythia/", env!("CARGO_PKG_VERSION")));
    let b = if is_local(server) {
        b.no_proxy()
    } else {
        b.https_only(true).dns_resolver(Arc::new(Outside { but: server.host_str().unwrap_or_default().into() }))
    };
    b.build().map_err(|e| net(e).to_string())
}

/// Looks names up and leaves out addresses in the user's own network. The
/// server the user typed in may be there, a place it names may not.
struct Outside {
    but: String,
}

impl Resolve for Outside {
    fn resolve(&self, name: Name) -> Resolving {
        let any = name.as_str().eq_ignore_ascii_case(&self.but);
        Box::pin(look_up(name, any))
    }
}

async fn look_up(name: Name, any: bool) -> Result<Addrs, Box<dyn std::error::Error + Send + Sync>> {
    let found: Vec<_> = tokio::net::lookup_host((name.as_str(), 0)).await?.filter(|a| any || is_outside(a.ip())).collect();
    if found.is_empty() {
        return Err("no address on the web".into());
    }
    Ok(Box::new(found.into_iter()))
}

fn is_outside(ip: IpAddr) -> bool {
    match ip.to_canonical() {
        IpAddr::V4(a) => {
            let shared = a.octets()[0] == 100 && a.octets()[1] & 0xc0 == 64;
            !(a.is_private() || a.is_loopback() || a.is_link_local() || a.is_unspecified() || a.is_broadcast() || a.is_multicast() || shared)
        }
        IpAddr::V6(a) => {
            let first = a.segments()[0];
            !(a.is_loopback() || a.is_unspecified() || a.is_multicast() || first & 0xfe00 == 0xfc00 || first & 0xffc0 == 0xfe80)
        }
    }
}

/// Why a request failed, in words that name no address.
pub fn net(e: reqwest::Error) -> WireError {
    WireError::Net(if e.is_timeout() {
        "it did not answer in time".into()
    } else if e.is_connect() {
        "no connection".into()
    } else {
        super::plain(&e.without_url().to_string(), 200)
    })
}

/// The body, up to `max` bytes.
pub async fn read_all(r: &mut Response, max: usize) -> Result<Vec<u8>, WireError> {
    let mut out = Vec::new();
    while let Some(c) = r.chunk().await.map_err(net)? {
        if out.len() + c.len() > max {
            return Err(WireError::Bad("a message is too long"));
        }
        out.extend_from_slice(&c);
    }
    Ok(out)
}

/// A value as a header. What a header cannot hold is written in Base64, in
/// the form the protocol names.
fn header_value(s: &str) -> HeaderValue {
    let safe = s.bytes().all(|b| matches!(b, 0x20..=0x7e)) && s.trim() == s && !(s.starts_with("=?base64?") && s.ends_with("?="));
    let text = if safe { s.to_string() } else { format!("=?base64?{}?=", base64::engine::general_purpose::STANDARD.encode(s)) };
    HeaderValue::from_str(&text).unwrap_or(HeaderValue::from_static(""))
}

/// `Bearer` and the token, marked so that no log prints it.
pub fn bearer(token: &str) -> Option<HeaderValue> {
    let mut v = HeaderValue::from_str(&format!("Bearer {token}")).ok()?;
    v.set_sensitive(true);
    Some(v)
}

struct Body {
    from: Response,
    events: bool,
    buf: Vec<u8>,
    read: usize,
}

pub struct Http {
    client: Client,
    url: Url,
    bearer: Option<HeaderValue>,
    /// Given out by older servers.
    session: Option<HeaderValue>,
    body: Option<Body>,
}

impl Http {
    pub fn new(client: Client, url: Url, bearer: Option<HeaderValue>) -> Self {
        Http { client, url, bearer, session: None, body: None }
    }

    fn headers(&self) -> HeaderMap {
        let mut h = HeaderMap::new();
        if let Some(b) = &self.bearer {
            h.insert(AUTHORIZATION, b.clone());
        }
        if let Some(s) = &self.session {
            h.insert(SESSION, s.clone());
        }
        h
    }
}

#[async_trait::async_trait]
impl Link for Http {
    async fn send(&mut self, m: &Value, version: Option<&str>, mirrored: &[(String, String)]) -> Result<(), WireError> {
        let method = m["method"].as_str();
        let asks = method.is_some() && !m["id"].is_null();
        let mut r = self.client.post(self.url.clone()).headers(self.headers()).header(ACCEPT, "application/json, text/event-stream").json(m);
        if let Some(v) = version {
            r = r.header("MCP-Protocol-Version", v);
        }
        if let Some(v) = method {
            r = r.header("Mcp-Method", header_value(v));
        }
        if let Some(n) = m["params"]["name"].as_str() {
            r = r.header("Mcp-Name", header_value(n));
        }
        for (k, v) in mirrored {
            r = r.header(k.as_str(), header_value(v));
        }
        if asks {
            // An answer nobody read to its end is dropped here.
            self.body = None;
        }
        let mut r = r.send().await.map_err(net)?;
        if let Some(s) = r.headers().get(SESSION).filter(|s| method == Some("initialize") && s.len() <= 1024) {
            let mut s = s.clone();
            s.set_sensitive(true);
            self.session = Some(s);
        }
        let status = r.status();
        if status.as_u16() == 401 || status.as_u16() == 403 {
            let ch = Challenge::read(r.headers().get_all(WWW_AUTHENTICATE).iter().filter_map(|v| v.to_str().ok()));
            if status.as_u16() == 401 {
                return Err(WireError::SignIn(ch));
            }
            if ch.too_little {
                return Err(WireError::Bad("it wants more rights than Chartaurus asks for, which are only those that read"));
            }
        }
        if !status.is_success() {
            let body = read_all(&mut r, MAX_ERROR).await.unwrap_or_default();
            // An error of the protocol comes with a status of its own.
            if let Some(e) = serde_json::from_slice::<Value>(&body).ok().filter(|b| b["error"]["code"].is_i64()) {
                let message = e["error"]["message"].as_str().unwrap_or("no reason given").to_string();
                return Err(WireError::Server { code: e["error"]["code"].as_i64().unwrap_or(0), message });
            }
            return Err(WireError::Status(status.as_u16()));
        }
        if !asks {
            return Ok(());
        }
        let kind = r.headers().get(CONTENT_TYPE).and_then(|v| v.to_str().ok()).unwrap_or_default().to_ascii_lowercase();
        let events = kind.starts_with("text/event-stream");
        if !events && !kind.starts_with("application/json") {
            return Err(WireError::Bad("this address is no MCP server"));
        }
        self.body = Some(Body { from: r, events, buf: Vec::new(), read: 0 });
        Ok(())
    }

    async fn next(&mut self) -> Result<Vec<u8>, WireError> {
        const BROKE: WireError = WireError::Bad("it broke off");
        let b = self.body.as_mut().ok_or(BROKE)?;
        if !b.events {
            let all = read_all(&mut b.from, MAX_LINE).await;
            self.body = None;
            return all;
        }
        // One event: its `data` lines up to an empty line. The rest, comments
        // that keep the line open included, means nothing here.
        let mut data: Vec<u8> = Vec::new();
        let mut start = 0;
        loop {
            while let Some(i) = b.buf[start..].iter().position(|c| *c == b'\n') {
                let line = b.buf[start..start + i].strip_suffix(b"\r").unwrap_or(&b.buf[start..start + i]);
                start += i + 1;
                if let Some(d) = line.strip_prefix(b"data:") {
                    if !data.is_empty() {
                        data.push(b'\n');
                    }
                    data.extend_from_slice(d.strip_prefix(b" ").unwrap_or(d));
                } else if line.is_empty() && !data.is_empty() {
                    b.buf.drain(..start);
                    return Ok(data);
                }
            }
            b.buf.drain(..start);
            start = 0;
            let Some(c) = b.from.chunk().await.map_err(net)? else { return Err(BROKE) };
            b.read += c.len();
            if b.read > MAX_LINE {
                return Err(WireError::Bad("a message is too long"));
            }
            b.buf.extend_from_slice(&c);
        }
    }

    /// Closing the stream is what tells the server.
    async fn give_up(&mut self, _: u64) {
        self.body = None;
    }

    async fn end(&mut self) {
        self.body = None;
        if self.session.is_some() {
            let r = self.client.delete(self.url.clone()).headers(self.headers()).timeout(Duration::from_secs(3));
            let _ = r.send().await;
        }
    }

    fn remote(&self) -> bool {
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_own_network_is_not_outside() {
        for a in ["127.0.0.1", "10.1.2.3", "192.168.178.1", "172.16.0.1", "169.254.1.1", "100.64.0.1", "0.0.0.0", "::1", "fd00::1", "fe80::1", "::ffff:192.168.0.1"] {
            assert!(!is_outside(a.parse().unwrap()), "{a}");
        }
        for a in ["1.1.1.1", "100.128.0.1", "2606:4700::1111"] {
            assert!(is_outside(a.parse().unwrap()), "{a}");
        }
    }

    #[test]
    fn only_plain_https_addresses_are_taken() {
        for ok in ["https://agents.coinbase.com/mcp", "http://127.0.0.1:9000/mcp", "http://localhost:1/", "http://[::1]:5/x"] {
            assert!(web_address(ok).is_ok(), "{ok}");
        }
        for bad in [
            "http://example.com/mcp", "http://127.0.0.1.example.com/", "https://key@example.com/", "https://a:b@example.com/", "https://example.com/mcp?key=1",
            "https://example.com/#x", "file:///c:/x", "javascript:alert(1)", "example.com", "",
        ] {
            assert!(web_address(bad).is_err(), "{bad}");
        }
        // Letters that look like others are shown as what they are.
        assert!(web_address("https://c\u{43e}inbase.com/").unwrap().as_str().contains("xn--"));
    }

    #[test]
    fn a_header_holds_any_value() {
        for (v, h) in [
            ("us-west1", "us-west1"),
            (" padded ", "=?base64?IHBhZGRlZCA=?="),
            ("line1\nline2", "=?base64?bGluZTEKbGluZTI=?="),
            ("=?base64?literal?=", "=?base64?PT9iYXNlNjQ/bGl0ZXJhbD89?="),
            ("Hello, \u{4e16}\u{754c}", "=?base64?SGVsbG8sIOS4lueVjA==?="),
        ] {
            assert_eq!(header_value(v), h, "{v:?}");
        }
        assert!(format!("{:?}", bearer("abc")).contains("Sensitive"));
    }
}
