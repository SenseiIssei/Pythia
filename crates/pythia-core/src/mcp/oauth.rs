//! Signing in at a server on the web (docs/CONNECT.md, 3.6): OAuth 2.1 with
//! PKCE, the way revision 2026-07-28 of the protocol asks for it.
//!
//! The user signs in on the server's own page, in their own browser. Chartaurus
//! asks only for rights that read, whatever the server suggests. The token
//! goes to the operating system's key store and to the server it was made for.

use std::time::Duration;

use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use base64::Engine as _;
use reqwest::{Client, RequestBuilder, Url};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};

use super::http::{is_local, net, read_all};
use super::{plain, policy};

/// The user registers this address with a server that hands out client ids by
/// hand. Everywhere else any free port is taken.
const OWN_PORT: u16 = 47_823;
pub const OWN_REDIRECT: &str = "http://127.0.0.1:47823/callback";
/// How long the user may take on the sign-in page.
pub const SIGN_IN_TIME: Duration = Duration::from_secs(300);
const STEP: Duration = Duration::from_secs(20);
const MAX_DOC: usize = 256 << 10;
const MAX_TOKEN: usize = 12 << 10;
/// A token is renewed this long before it ends.
const EARLY_MS: i64 = 60_000;

/// What a server says when it wants a sign-in.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Challenge {
    /// Where it describes itself.
    metadata: Option<String>,
    scope: Option<String>,
    /// The sign-in is fine but allows too little.
    pub too_little: bool,
}

impl Challenge {
    pub fn read<'a>(headers: impl Iterator<Item = &'a str>) -> Self {
        let mut c = Challenge::default();
        for h in headers {
            for (k, v) in parameters(h) {
                match k.as_str() {
                    "resource_metadata" => c.metadata = Some(v),
                    "scope" => c.scope = Some(v),
                    "error" => c.too_little = v == "insufficient_scope",
                    _ => {}
                }
            }
        }
        c
    }
}

/// The `name=value` and `name="value"` pairs of a header.
fn parameters(h: &str) -> Vec<(String, String)> {
    let mut out = Vec::new();
    let mut name = String::new();
    let mut it = h.chars().peekable();
    while let Some(c) = it.next() {
        match c {
            '=' if !name.is_empty() => {
                let mut v = String::new();
                if it.next_if_eq(&'"').is_some() {
                    while let Some(c) = it.next() {
                        match c {
                            '"' => break,
                            '\\' => v.extend(it.next()),
                            c => v.push(c),
                        }
                    }
                } else {
                    while let Some(c) = it.next_if(|c| !matches!(c, ',' | ' ')) {
                        v.push(c);
                    }
                }
                out.push((std::mem::take(&mut name).to_ascii_lowercase(), v));
            }
            ' ' | ',' | '\t' => name.clear(),
            c => name.push(c),
        }
    }
    out
}

/// Where and how to sign in, read from the server and its sign-in service.
#[derive(Clone)]
pub struct Plan {
    /// What the token will be good for: this server and no other.
    resource: String,
    issuer: String,
    authorize: Url,
    token: Url,
    register: Option<Url>,
    revoke: Option<Url>,
    asks: Vec<String>,
    left_out: Vec<String>,
    /// The service gives out renewals only when asked for them.
    offline: bool,
    /// The answer has to name its issuer.
    names_issuer: bool,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SignInView {
    /// Where the browser will go.
    pub at: String,
    /// Other places that take part and get to see the sign-in.
    pub also: Vec<String>,
    /// Stands for this place; signing in needs it to be unchanged.
    pub issuer: String,
    pub asks: Vec<String>,
    /// Rights the server suggested and Chartaurus does not ask for.
    pub left_out: Vec<String>,
    /// The service takes no new programs by itself: the user has to register
    /// one there, with this address, and give its id.
    pub needs_client: Option<&'static str>,
}

/// A sign-in as it lies in the key store. No `Debug`: it must not be printed.
#[derive(Clone, Serialize, Deserialize)]
pub struct Tokens {
    /// The address this sign-in was made for.
    pub server: String,
    pub resource: String,
    pub issuer: String,
    client: Known,
    token_url: String,
    revoke_url: Option<String>,
    pub access: String,
    refresh: Option<String>,
    /// When `access` ends, in milliseconds since 1970.
    ends: Option<i64>,
    pub scopes: Vec<String>,
}

/// Chartaurus as the sign-in service knows it.
#[derive(Clone, Default, Serialize, Deserialize)]
struct Known {
    id: String,
    secret: Option<String>,
    /// The secret goes into the header instead of the form.
    basic: bool,
}

pub enum Renewal {
    Done,
    /// The service no longer takes it: sign in again.
    Over,
    Later(String),
}

impl Plan {
    pub fn view(&self) -> SignInView {
        SignInView {
            at: host(&self.authorize),
            also: self.also(),
            issuer: self.issuer.clone(),
            asks: self.asks.iter().map(|s| plain(s, 100)).collect(),
            left_out: self.left_out.iter().map(|s| plain(s, 100)).collect(),
            needs_client: self.register.is_none().then_some(OWN_REDIRECT),
        }
    }
    pub fn issuer(&self) -> &str {
        &self.issuer
    }

    /// Every place but the page itself that gets to see the sign-in.
    fn also(&self) -> Vec<String> {
        let issuer = Url::parse(&self.issuer).ok();
        let all = [issuer.as_ref(), Some(&self.token), self.register.as_ref(), self.revoke.as_ref()];
        let mut out: Vec<String> = all.into_iter().flatten().map(host).filter(|h| *h != host(&self.authorize)).collect();
        out.sort();
        out.dedup();
        out
    }
}

fn host(u: &Url) -> String {
    u.host_str().unwrap_or_default().trim_end_matches('.').to_string()
}

/// The last two parts of a name. Too wide for endings like `co.uk`, so other
/// hosts are shown to the user in any case.
fn site(host: &str) -> &str {
    host.rmatch_indices('.').nth(1).map_or(host, |(i, _)| &host[i + 1..])
}

/// Find out where to sign in for `server`.
pub async fn discover(http: &Client, server: &Url, ch: &Challenge) -> Result<Plan, String> {
    let origin = server.origin().ascii_serialization();
    let path = server.path().trim_end_matches('/');
    let places = match &ch.metadata {
        // Its own word, but only about itself: Chartaurus fetches nothing from an
        // address a server picks elsewhere.
        Some(m) => {
            let u = Url::parse(m).ok().filter(|u| u.origin() == server.origin());
            vec![u.ok_or("the server points to another address for its sign-in, which Chartaurus does not follow")?.to_string()]
        }
        None => vec![format!("{origin}/.well-known/oauth-protected-resource{path}"), format!("{origin}/.well-known/oauth-protected-resource")],
    };
    let mut about = None;
    for p in &places {
        about = document(http, p).await?;
        if about.is_some() {
            break;
        }
    }
    let about = about.ok_or("the server wants a sign-in but does not say where")?;
    let resource = about["resource"].as_str().unwrap_or_default();
    if !covers(resource, server) {
        return Err("the server describes another address than its own".into());
    }
    let issuer = about["authorization_servers"][0].as_str().ok_or("the server wants a sign-in but does not say where")?;
    let at = service(issuer, server)?;

    let (base, path) = (at.origin().ascii_serialization(), at.path().trim_end_matches('/'));
    let mut places = vec![format!("{base}/.well-known/oauth-authorization-server{path}"), format!("{base}/.well-known/openid-configuration{path}")];
    if !path.is_empty() {
        places.push(format!("{base}{path}/.well-known/openid-configuration"));
    }
    let mut meta = None;
    for p in &places {
        // One that calls itself by another name is not to be used.
        meta = document(http, p).await?.filter(|d| d["issuer"] == issuer);
        if meta.is_some() {
            break;
        }
    }
    let meta = meta.ok_or("the sign-in service does not describe itself")?;
    let list = |v: &Value| -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|s| s.as_str().map(String::from)).take(100).collect() };
    if !list(&meta["code_challenge_methods_supported"]).iter().any(|m| m == "S256") {
        return Err("the sign-in service lacks a protection (PKCE) that Chartaurus insists on".into());
    }
    let url = |k: &str| meta[k].as_str().map(|u| service(u, server)).transpose();
    let need = |u: Option<Url>| u.ok_or("the sign-in service does not describe itself");

    let offered = ch.scope.as_ref().map_or_else(|| list(&about["scopes_supported"]), |s| s.split_whitespace().take(100).map(String::from).collect());
    let some = !offered.is_empty();
    let (asks, left_out): (Vec<_>, Vec<_>) = offered.into_iter().filter(|s| s != "offline_access").partition(|s| policy::scope_reads(s));
    if some && asks.is_empty() {
        return Err("this server offers no right that only reads, so Chartaurus does not sign in there".into());
    }
    let plan = Plan {
        resource: resource.into(),
        issuer: issuer.into(),
        authorize: need(url("authorization_endpoint")?)?,
        token: need(url("token_endpoint")?)?,
        register: url("registration_endpoint")?,
        revoke: url("revocation_endpoint")?,
        asks,
        left_out,
        offline: list(&meta["scopes_supported"]).iter().any(|s| s == "offline_access"),
        names_issuer: meta["authorization_response_iss_parameter_supported"] == true,
    };
    // A bad service could show the page of an honest one and collect what
    // comes back. Only an answer that names its issuer rules that out.
    let page = host(&plan.authorize);
    if !plan.names_issuer && plan.also().iter().any(|h| site(h) != site(&page)) {
        return Err(format!("the sign-in page is at {}, but the sign-in would go to {}. Chartaurus does not trust that", plain(&page, 100), plain(&plan.also().join(", "), 200)));
    }
    Ok(plan)
}

/// Whether a server that calls itself `resource` is the one at `server`: the
/// same place, and the same path or one above it.
fn covers(resource: &str, server: &Url) -> bool {
    let Ok(r) = Url::parse(resource) else { return false };
    let (whole, part) = (server.path(), r.path().trim_end_matches('/'));
    r.origin() == server.origin()
        && r.query().is_none()
        && r.fragment().is_none()
        && whole.strip_prefix(part).is_some_and(|rest| rest.is_empty() || rest.starts_with('/'))
}

/// An address of the sign-in service. It may be on another machine than the
/// server, but it is a named one on the web, so that no server can send
/// Chartaurus around in the user's own network.
fn service(s: &str, server: &Url) -> Result<Url, String> {
    let u = Url::parse(s).map_err(|_| "the sign-in address is not usable")?;
    let name = u.domain().map(|d| d.trim_end_matches('.'));
    let named = name.is_some_and(|d| d.contains('.') && !d.ends_with(".local") && !d.ends_with(".internal") && !d.ends_with(".localhost"));
    let fine = (u.scheme() == "https" && named) || (is_local(server) && is_local(&u));
    if !fine || !u.username().is_empty() || u.password().is_some() {
        return Err("the sign-in address is not a secure one on the web".into());
    }
    // A question mark could carry rights the page here does not show.
    if u.query().is_some() || u.fragment().is_some() {
        return Err("the sign-in address is not usable".into());
    }
    Ok(u)
}

/// A JSON document, or nothing when it is not there.
async fn document(http: &Client, url: &str) -> Result<Option<Value>, String> {
    let mut r = http.get(url).header("accept", "application/json").timeout(STEP).send().await.map_err(|e| net(e).to_string())?;
    if !r.status().is_success() {
        return Ok(None);
    }
    let body = read_all(&mut r, MAX_DOC).await.map_err(|e| e.to_string())?;
    Ok(serde_json::from_slice(&body).ok())
}

/// Sign in: `open` shows the page in the user's browser. Ends when the user
/// is done there, or after [`SIGN_IN_TIME`].
pub async fn sign_in(http: &Client, server: &Url, plan: &Plan, own_client: &str, open: impl FnOnce(&str) -> Result<(), String>) -> Result<Tokens, String> {
    let own = own_client.trim();
    if own.is_empty() && plan.register.is_none() {
        return Err("this server needs a client id".into());
    }
    // Before the browser opens: whoever answers has to find us there.
    let port = if own.is_empty() { 0 } else { OWN_PORT };
    let door = TcpListener::bind(("127.0.0.1", port)).await.map_err(|_| format!("port {port} on this computer is taken by another program"))?;
    let redirect = format!("http://127.0.0.1:{}/callback", door.local_addr().map_err(|e| e.to_string())?.port());
    let client = match &plan.register {
        Some(at) if own.is_empty() => register(http, at, plan, &redirect).await?,
        _ => Known { id: own.into(), ..Known::default() },
    };

    let (state, verifier) = (random(), random());
    let mut scopes = plan.asks.clone();
    if plan.offline {
        scopes.push("offline_access".into());
    }
    let mut page = plan.authorize.clone();
    {
        let mut q = page.query_pairs_mut();
        q.append_pair("response_type", "code").append_pair("client_id", &client.id).append_pair("redirect_uri", &redirect);
        q.append_pair("state", &state).append_pair("code_challenge_method", "S256");
        q.append_pair("code_challenge", &URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes())));
        q.append_pair("resource", &plan.resource);
        if !plan.asks.is_empty() {
            q.append_pair("scope", &scopes.join(" "));
        }
        if plan.offline {
            q.append_pair("prompt", "consent");
        }
    }
    open(page.as_str())?;
    let code = tokio::time::timeout(SIGN_IN_TIME, answer(&door, &state, plan)).await.map_err(|_| "nobody signed in within five minutes")??;

    let form = [("grant_type", "authorization_code"), ("code", code.as_str()), ("redirect_uri", &redirect), ("code_verifier", &verifier), ("resource", &plan.resource)];
    let (_, reply) = post(http, plan.token.as_str(), &client, &form).await?;
    let mut t = Tokens {
        server: server.to_string(),
        resource: plan.resource.clone(),
        issuer: plan.issuer.clone(),
        client,
        token_url: plan.token.to_string(),
        revoke_url: plan.revoke.as_ref().map(Url::to_string),
        access: String::new(),
        refresh: None,
        ends: None,
        scopes: plan.asks.clone(),
    };
    t.take(&reply?)?;
    Ok(t)
}

/// Make Chartaurus known to the sign-in service, for this one sign-in.
async fn register(http: &Client, at: &Url, plan: &Plan, redirect: &str) -> Result<Known, String> {
    let me = json!({
        "client_name": "Chartaurus",
        "client_uri": "https://github.com/SenseiIssei/Chartaurus",
        "application_type": "native",
        "redirect_uris": [redirect],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "scope": plan.asks.join(" "),
    });
    let mut r = http.post(at.clone()).json(&me).timeout(STEP).send().await.map_err(|e| net(e).to_string())?;
    let ok = r.status().is_success();
    let v: Value = serde_json::from_slice(&read_all(&mut r, MAX_DOC).await.map_err(|e| e.to_string())?).unwrap_or_default();
    match v["client_id"].as_str().filter(|_| ok) {
        Some(id) => Ok(Known {
            id: id.into(),
            secret: v["client_secret"].as_str().filter(|s| !s.is_empty()).map(String::from),
            basic: v["token_endpoint_auth_method"] != "client_secret_post",
        }),
        None => Err(format!("the sign-in service does not accept Chartaurus{}", reason(&v))),
    }
}

/// `: why`, from an error of the service.
fn reason(v: &Value) -> String {
    let why = v["error_description"].as_str().or(v["error"].as_str()).unwrap_or_default();
    if why.is_empty() { String::new() } else { format!(": {}", plain(why, 200)) }
}

/// Wait for the browser to come back with the code.
async fn answer(door: &TcpListener, state: &str, plan: &Plan) -> Result<String, String> {
    loop {
        let Ok((mut s, _)) = door.accept().await else { continue };
        // Anything on this computer can knock. What does not know the state
        // is sent away, and the wait goes on.
        let Ok(Some(target)) = tokio::time::timeout(Duration::from_secs(5), request(&mut s)).await else { continue };
        let query = Url::parse(&format!("http://127.0.0.1{target}")).ok().filter(|u| u.path() == "/callback");
        let get = |k: &str| query.as_ref().and_then(|u| u.query_pairs().find(|(n, _)| n == k)).map(|(_, v)| v.into_owned());
        if get("state").as_deref() != Some(state) {
            say(&mut s, "404 Not Found", "Nothing here.").await;
            continue;
        }
        // Whose answer is it? A wrong one is not even shown.
        let issuer_fine = get("iss").map_or(!plan.names_issuer, |i| i == plan.issuer);
        let r = match (issuer_fine, get("code").filter(|c| !c.is_empty())) {
            (false, _) => Err("the answer came from another sign-in service and was not used".to_string()),
            (true, Some(code)) if get("error").is_none() => Ok(code),
            (true, _) => {
                let why = get("error_description").or(get("error")).unwrap_or_else(|| "no reason given".into());
                Err(format!("the sign-in was refused: {}", plain(&why, 200)))
            }
        };
        say(&mut s, "200 OK", if r.is_ok() { "Signed in. You can close this page and go back to Chartaurus." } else { "This did not work. Go back to Chartaurus." }).await;
        return r;
    }
}

/// The path of a GET request.
async fn request(s: &mut TcpStream) -> Option<String> {
    let mut buf = Vec::with_capacity(2 << 10);
    while !buf.windows(4).any(|w| w == b"\r\n\r\n") {
        if buf.len() > 32 << 10 || s.read_buf(&mut buf).await.ok()? == 0 {
            return None;
        }
    }
    let line = String::from_utf8_lossy(&buf);
    let mut words = line.lines().next()?.split(' ');
    (words.next() == Some("GET")).then(|| words.next().map(String::from))?
}

async fn say(s: &mut TcpStream, status: &str, text: &str) {
    let page = format!("<!doctype html><meta charset=utf-8><title>Chartaurus</title><body style=\"font:18px system-ui;margin:4em auto;max-width:30em\">{text}");
    let head = format!("HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\n", page.len());
    let _ = s.write_all((head + &page).as_bytes()).await;
    let _ = s.shutdown().await;
}

/// 288 random bits, as text.
fn random() -> String {
    let b: Vec<u8> = (0..3).flat_map(|_| uuid::Uuid::new_v4().into_bytes()).collect();
    URL_SAFE_NO_PAD.encode(b)
}

/// One request to the sign-in service, and what it said: the status, and the
/// document or why not.
async fn post(http: &Client, url: &str, client: &Known, form: &[(&str, &str)]) -> Result<(u16, Result<Value, String>), String> {
    let mut form = form.to_vec();
    let mut r: RequestBuilder = http.post(url).header("accept", "application/json").timeout(STEP);
    match &client.secret {
        Some(secret) if client.basic => {
            // Each part is form-encoded first (RFC 6749, 2.3.1).
            let enc = |s: &str| {
                let mut u = Url::parse("http://x/").expect("constant");
                u.query_pairs_mut().append_pair("", s);
                u.query().unwrap_or_default().trim_start_matches('=').to_string()
            };
            r = r.basic_auth(enc(&client.id), Some(enc(secret)));
        }
        Some(secret) => form.extend([("client_id", client.id.as_str()), ("client_secret", secret)]),
        None => form.push(("client_id", client.id.as_str())),
    }
    let mut r = r.form(&form).send().await.map_err(|e| net(e).to_string())?;
    let status = r.status();
    let body = read_all(&mut r, MAX_DOC).await.map_err(|e| e.to_string())?;
    let v: Value = serde_json::from_slice(&body).unwrap_or_default();
    let v = if status.is_success() { Ok(v) } else { Err(format!("the sign-in service refused (HTTP {}){}", status.as_u16(), reason(&v))) };
    Ok((status.as_u16(), v))
}

fn now() -> i64 {
    chrono::Utc::now().timestamp_millis()
}

impl Tokens {
    fn take(&mut self, v: &Value) -> Result<(), String> {
        let fits = |t: &&str| !t.is_empty() && t.len() <= MAX_TOKEN && t.bytes().all(|b| b.is_ascii_graphic());
        let kind = v["token_type"].as_str().unwrap_or_default();
        let access = v["access_token"].as_str().filter(fits).filter(|_| kind.eq_ignore_ascii_case("bearer"));
        self.access = access.ok_or("the sign-in service gave no usable token")?.into();
        // Each renewal may come with a new one; the old one is then void.
        if let Some(r) = v["refresh_token"].as_str().filter(fits) {
            self.refresh = Some(r.into());
        }
        self.ends = v["expires_in"].as_i64().map(|s| now() + s.clamp(0, 366 * 86_400) * 1000);
        if let Some(s) = v["scope"].as_str().filter(|s| !s.trim().is_empty()) {
            self.scopes = s.split_whitespace().take(100).map(String::from).collect();
        }
        Ok(())
    }

    /// The server no longer takes it, whatever its end was said to be.
    pub fn expire(&mut self) {
        self.ends = Some(0);
    }

    /// Whether it still works for a while.
    pub fn fresh(&self) -> bool {
        self.ends.is_none_or(|e| e - now() > EARLY_MS)
    }

    /// The service gave rights that do more than read.
    pub fn wide(&self) -> bool {
        self.scopes.iter().any(|s| s != "offline_access" && !policy::scope_reads(s))
    }

    pub async fn renew(&mut self, http: &Client) -> Renewal {
        let Some(refresh) = self.refresh.clone() else { return Renewal::Over };
        let form = [("grant_type", "refresh_token"), ("refresh_token", refresh.as_str()), ("resource", &self.resource)];
        match post(http, &self.token_url, &self.client, &form).await {
            Ok((_, Ok(v))) => match self.take(&v) {
                Ok(()) => Renewal::Done,
                Err(e) => Renewal::Later(e),
            },
            Ok((400 | 401, Err(_))) => Renewal::Over,
            Ok((_, Err(e))) | Err(e) => Renewal::Later(e),
        }
    }

    /// Tell the service to forget this sign-in, if it can.
    pub async fn revoke(&self, http: &Client) {
        let Some(url) = &self.revoke_url else { return };
        let (token, kind) = self.refresh.as_deref().map_or((self.access.as_str(), "access_token"), |r| (r, "refresh_token"));
        let _ = post(http, url, &self.client, &[("token", token), ("token_type_hint", kind)]).await;
    }
}

/// Where sign-ins are kept.
pub trait Store: Send + Sync {
    fn load(&self, id: &str) -> Option<Vec<u8>>;
    fn save(&self, id: &str, what: &[u8]) -> Result<(), String>;
    fn clear(&self, id: &str) -> Result<(), String>;
}

/// The operating system's key store.
pub struct KeyStore;

fn slot(id: &str) -> String {
    format!("mcp:{id}")
}

impl Store for KeyStore {
    fn load(&self, id: &str) -> Option<Vec<u8>> {
        crate::vault::get_long(&slot(id))
    }
    fn save(&self, id: &str, what: &[u8]) -> Result<(), String> {
        crate::vault::save_long(&slot(id), what)
    }
    fn clear(&self, id: &str) -> Result<(), String> {
        crate::vault::clear_long(&slot(id))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_challenge_is_read_and_not_fooled() {
        let c = Challenge::read([r#"Bearer resource_metadata="https://a.b/x", scope="orders:read orders:create""#].into_iter());
        assert_eq!((c.metadata.as_deref(), c.scope.as_deref(), c.too_little), (Some("https://a.b/x"), Some("orders:read orders:create"), false));
        let c = Challenge::read(["Basic realm=\"x\"", r#"bearer error=insufficient_scope, error_description="say scope=\"all\", scope=all""#].into_iter());
        assert!(c.too_little && c.scope.is_none());
        assert_eq!(Challenge::read(["", "Bearer", "=\"", "a=\""].into_iter()), Challenge::default());
    }

    #[test]
    fn a_sign_in_is_only_for_the_server_itself_and_only_at_a_secure_place() {
        let s = Url::parse("https://a.com/x/mcp").unwrap();
        for ok in ["https://a.com/x/mcp", "https://a.com", "https://a.com/", "https://a.com/x"] {
            assert!(covers(ok, &s), "{ok}");
        }
        for bad in ["https://b.com/x/mcp", "http://a.com/x/mcp", "https://a.com/x/m", "https://a.com/x/mcp/more", "https://a.com:8443/x/mcp", ""] {
            assert!(!covers(bad, &s), "{bad}");
        }
        assert!(service("https://login.a.com/", &s).is_ok());
        for bad in ["http://login.a.com/", "https://127.0.0.1/", "https://192.168.0.1/", "https://[::1]/", "http://localhost/", "https://router/", "https://nas.local/", "https://nas.local./", "https://localhost./", "https://a.com/?scope=all", "ms-settings:x", "https://u:p@a.com/"] {
            assert!(service(bad, &s).is_err(), "{bad}");
        }
    }
}
