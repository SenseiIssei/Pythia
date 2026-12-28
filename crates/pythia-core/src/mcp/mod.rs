//! MCP servers the user connects, to read from (docs/CONNECT.md, section 3).
//!
//! A server is a program on this computer, spoken to over its pipes, or one on
//! the web ([`http`]), where the user may have to sign in ([`oauth`]). The user
//! sees the whole command or address before it is used for the first time and
//! releases each tool by hand. Only tools that read can be released ([`policy`]): an order
//! goes through the ticket and nothing else, and tools that move money are
//! not even shown. What a server says is data: it is cleaned, cut and shown,
//! and nothing in Chartaurus acts on it.
//!
//! A program or connection lives only while it is used, and is closed after
//! [`IDLE`].
//!
//! The other direction, an AI program that reads from Chartaurus, is [`serve`]
//! (the protocol) and [`desk`] (what it may have).

mod channel;
pub mod desk;
pub mod own;
mod http;
pub mod oauth;
pub mod policy;
pub mod serve;
mod tree;
pub mod wire;

use std::collections::{BTreeMap, HashMap};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use serde_json::Value;
use sha2::{Digest, Sha256};
use tokio::process::{Child, Command};

use oauth::{Challenge, KeyStore, Renewal, SignInView, Store, Tokens};
use policy::ToolKind;
use tree::Tree;
use wire::{RawTool, Wire, WireError};

/// An unused program is closed after this long.
const IDLE: Duration = Duration::from_secs(120);
/// The tool list is read again before a call when it is older than this.
const LIST_FRESH: Duration = Duration::from_secs(60);
const MAX_SERVERS: usize = 10;
const MAX_ARGS: usize = 20;
const MAX_ARGUMENTS: usize = 16 << 10;
const MAX_ANSWER: usize = 20_000;
const MAX_DESCRIPTION: usize = 2_000;

/// What a started program may see of Chartaurus's environment. Exchange keys and
/// everything else stay out.
const ENV: &[&str] = &[
    "PATH", "PATHEXT", "HOME", "USER", "LOGNAME", "LANG", "TMPDIR", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
    "USERPROFILE", "USERNAME", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC",
    "TEMP", "TMP", "HOMEDRIVE", "HOMEPATH",
];

/// A server offered by name: only what the exchange itself publishes.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Preset {
    pub id: &'static str,
    pub name: &'static str,
    pub command: &'static str,
    pub args: &'static [&'static str],
    /// What the user does once in a terminal of their own before it works.
    pub setup: &'static [&'static str],
    pub needs: &'static str,
    pub source: &'static str,
}

pub const PRESETS: &[Preset] = &[Preset {
    id: "coinbase",
    name: "Coinbase",
    command: "coinbase",
    args: &["mcp"],
    setup: &["npm install -g @coinbase/coinbase-cli", "coinbase env live --login"],
    needs: "Node.js 22 or newer",
    source: "https://docs.cdp.coinbase.com/coinbase-for-agents/overview",
}];

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
struct Server {
    id: String,
    name: String,
    command: String,
    args: Vec<String>,
    /// The address of a server on the web. It then has no command.
    #[serde(skip_serializing_if = "String::is_empty")]
    url: String,
    /// The user is signed in there. The sign-in itself is in the key store.
    #[serde(skip_serializing_if = "Option::is_none")]
    signed_in: Option<SignedIn>,
    /// The command line or address the user has seen and allowed.
    allowed: String,
    /// Released tools: name to [`fingerprint`].
    released: BTreeMap<String, String>,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct SignedIn {
    /// Where the user signed in.
    pub at: String,
    /// The service gave rights that do more than read, though Chartaurus did not
    /// ask for them.
    pub wide: bool,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
struct Saved {
    servers: Vec<Server>,
    /// Counts up. An id is never given out twice.
    last_id: u64,
    /// What AI programs may do here ([`desk`]). All off until the user says so.
    assistant: Access,
}

/// What an AI program on this computer may do with Chartaurus.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Access {
    /// Read markets, tests and the practice account.
    pub read: bool,
    /// Hand in order drafts. Nothing without `read`.
    pub drafts: bool,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ServerView {
    pub id: String,
    pub name: String,
    /// The whole command, as it would run.
    pub command_line: String,
    /// The file that would run; empty when it is not installed.
    pub program: String,
    /// It is on the web, and `command_line` is its address.
    pub remote: bool,
    pub signed_in: Option<SignedIn>,
    /// The user has allowed exactly this command.
    pub allowed: bool,
    pub released: usize,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct McpView {
    /// Servers can be added here. Not over HTTP: a command is only taken from
    /// the user's own hands or from the backend's own file.
    pub can_edit: bool,
    pub servers: Vec<ServerView>,
    pub presets: &'static [Preset],
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ToolView {
    pub name: String,
    pub title: String,
    pub description: String,
    pub kind: ToolKind,
    /// The input fields, from the tool's schema.
    pub schema: Value,
    pub fingerprint: String,
    pub released: bool,
    /// It was released, but the server describes it differently now.
    pub changed: bool,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ToolsView {
    pub tools: Vec<ToolView>,
    /// Tools that move money or handle secrets: counted, not shown.
    pub locked: usize,
    /// The server wants the user to sign in before it shows anything.
    pub sign_in: Option<SignInView>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Answer {
    pub text: String,
    /// The tool itself reports a failure.
    pub failed: bool,
    pub cut: bool,
}

struct Session {
    wire: Wire,
    /// The program, for one on this computer.
    child: Option<(Child, Tree)>,
    /// The command that was started, or the address.
    line: String,
    /// When the sign-in it uses has to be renewed.
    fresh: Option<Tokens>,
    tools: Vec<RawTool>,
    listed: Instant,
    used: Instant,
}

impl Session {
    fn new(wire: Wire, child: Option<(Child, Tree)>, line: String, fresh: Option<Tokens>) -> Self {
        Session { wire, child, line, fresh, tools: Vec::new(), listed: Instant::now(), used: Instant::now() }
    }

    fn usable(&mut self) -> bool {
        self.child.as_mut().is_none_or(|(c, _)| matches!(c.try_wait(), Ok(None))) && self.fresh.as_ref().is_none_or(Tokens::fresh)
    }
}

/// Tell the service to forget a sign-in, if it can be reached.
async fn revoke(server: &Server, t: &Tokens) {
    if let Ok(web) = http::web_address(&server.url).and_then(|u| http::client(&u)) {
        t.revoke(&web).await;
    }
}

/// Why there is no session.
enum Fail {
    SignIn(Challenge),
    Say(String),
}

impl From<Fail> for String {
    fn from(f: Fail) -> String {
        match f {
            Fail::SignIn(c) => WireError::SignIn(c).to_string(),
            Fail::Say(s) => s,
        }
    }
}

type Slot = Arc<tokio::sync::Mutex<Option<Session>>>;

pub struct McpHub {
    path: Option<PathBuf>,
    can_edit: bool,
    saved: Mutex<Saved>,
    open: Mutex<HashMap<String, Slot>>,
    store: Box<dyn Store>,
    /// Where to sign in, as the user was last shown it.
    plans: Mutex<HashMap<String, oauth::Plan>>,
    /// The sign-in that waits for the browser. Dropping this ends the wait.
    waiting: Mutex<Option<(String, tokio::sync::oneshot::Sender<()>)>>,
}

impl McpHub {
    /// `path` holds the servers and releases, never a secret. Without
    /// `can_edit` the servers in it are fixed and only releases change.
    pub fn new(path: Option<PathBuf>, can_edit: bool) -> Self {
        let saved = path.as_deref().and_then(|p| Some((p, std::fs::read(p).ok()?))).and_then(|(p, b)| {
            let read = serde_json::from_slice(&b).ok();
            if read.is_none() {
                // Kept for a person to look at; the next change would write over it.
                let _ = std::fs::rename(p, p.with_extension("json.unreadable"));
            }
            read
        });
        let saved = saved.unwrap_or_default();
        let (open, plans, waiting) = Default::default();
        McpHub { path, can_edit, saved: Mutex::new(saved), open, store: Box::new(KeyStore), plans, waiting }
    }

    pub fn view(&self) -> McpView {
        let saved = self.saved.lock().unwrap();
        let servers = saved.servers.iter().map(|s| {
            let command_line = command_line(s);
            ServerView { id: s.id.clone(), name: s.name.clone(), allowed: s.allowed == command_line, command_line, program: program_of(s), released: s.released.len(), remote: !s.url.is_empty(), signed_in: s.signed_in.clone() }
        });
        McpView { can_edit: self.can_edit, servers: servers.collect(), presets: PRESETS }
    }

    /// Remember a server. Nothing runs yet.
    pub fn add(&self, name: &str, command: &str, args: Vec<String>) -> Result<(), String> {
        self.editable()?;
        let (name, command) = (plain(name, 40).trim().to_string(), command.trim().to_string());
        if name.is_empty() || command.is_empty() {
            return Err("a name and a command are needed".into());
        }
        if args.len() > MAX_ARGS || command.len() + args.iter().map(String::len).sum::<usize>() > 1_000 {
            return Err("the command is too long".into());
        }
        // What the user is shown has to be what runs.
        if std::iter::once(&command).chain(&args).any(|p| plain(p, 1_000) != *p || p.contains(['\n', '\t'])) {
            return Err("the command contains invisible characters".into());
        }
        self.push(Server { name, command, args, ..Server::default() })
    }

    /// Remember a server on the web. Nothing is asked of it yet.
    pub fn add_web(&self, name: &str, url: &str) -> Result<(), String> {
        self.editable()?;
        let (name, url) = (plain(name, 40).trim().to_string(), http::web_address(url)?.to_string());
        if name.is_empty() {
            return Err("a name is needed".into());
        }
        self.push(Server { name, url, ..Server::default() })
    }

    fn push(&self, server: Server) -> Result<(), String> {
        self.change(|s| {
            if s.servers.len() >= MAX_SERVERS {
                return Err(format!("{MAX_SERVERS} servers is the most"));
            }
            s.last_id += 1;
            s.servers.push(Server { id: format!("s{}", s.last_id), ..server });
            Ok(())
        })
    }

    pub async fn remove(&self, id: &str) -> Result<(), String> {
        self.editable()?;
        let server = self.server(id)?;
        // First: a sign-in must not outlive the entry that shows it.
        self.sign_out(id).await?;
        self.change(|s| {
            s.servers.retain(|x| x.id != id);
            Ok(())
        })?;
        let slot = self.open.lock().unwrap().remove(id);
        if let Some(slot) = slot {
            let mut held = slot.lock().await;
            if let Some(s) = held.take() {
                close(s).await;
            }
            // One that was finished in between.
            if let Some(t) = self.tokens(&server) {
                self.store.clear(id)?;
                revoke(&server, &t).await;
            }
        }
        Ok(())
    }

    /// Sign in at a server on the web. `issuer` is the place the user was
    /// shown, `own_client` an id the user got there, and `open` shows a page in
    /// the user's browser. Waits until the user is done there.
    pub async fn sign_in(&self, id: &str, issuer: &str, own_client: &str, open: impl FnOnce(&str) -> Result<(), String>) -> Result<(), String> {
        self.editable()?;
        let server = self.server(id)?;
        let plan = self.plans.lock().unwrap().get(id).cloned().filter(|p| p.issuer() == issuer).ok_or("show the tools again and look where the sign-in happens")?;
        if server.allowed != command_line(&server) {
            return Err("look at the address and allow it first".into());
        }
        let url = http::web_address(&server.url)?;
        let web = http::client(&url)?;
        let (stop, stopped) = tokio::sync::oneshot::channel();
        // Only one at a time: this ends one that still waits.
        *self.waiting.lock().unwrap() = Some((id.into(), stop));
        let tokens = tokio::select! {
            t = oauth::sign_in(&web, &url, &plan, own_client, open) => t?,
            _ = stopped => return Err("the sign-in was stopped".into()),
        };
        let slot = self.slot(id);
        let mut held = slot.lock().await;
        if let Some(s) = held.take() {
            close(s).await;
        }
        let at = plan.view().at;
        // Not for an entry that was removed while the browser was open.
        let kept = self.server(id).and_then(|_| self.keep(id, &tokens)).and_then(|()| {
            self.change(|s| {
                let x = s.servers.iter_mut().find(|x| x.id == id).ok_or("unknown server")?;
                x.signed_in = Some(SignedIn { at, wide: tokens.wide() });
                Ok(())
            })
        });
        if kept.is_err() {
            let _ = self.store.clear(id);
            tokens.revoke(&web).await;
        }
        self.plans.lock().unwrap().remove(id);
        kept
    }

    /// Stop waiting for the browser.
    pub fn sign_in_stop(&self) {
        *self.waiting.lock().unwrap() = None;
    }

    /// Forget a sign-in, here and at the service.
    pub async fn sign_out(&self, id: &str) -> Result<(), String> {
        self.editable()?;
        let server = self.server(id)?;
        if server.url.is_empty() {
            return Ok(());
        }
        self.waiting.lock().unwrap().take_if(|(w, _)| w == id);
        self.plans.lock().unwrap().remove(id);
        let slot = self.slot(id);
        let mut held = slot.lock().await;
        if let Some(s) = held.take() {
            close(s).await;
        }
        let old = self.tokens(&server);
        self.store.clear(id)?;
        self.change(|s| {
            s.servers.iter_mut().filter(|x| x.id == id).for_each(|x| x.signed_in = None);
            Ok(())
        })?;
        if let Some(t) = old {
            revoke(&server, &t).await;
        }
        Ok(())
    }

    /// The server turned a sign-in away: it is renewed before the next use.
    /// `false` when there is none.
    fn expire(&self, server: &Server) -> bool {
        let Some(mut t) = self.tokens(server) else { return false };
        t.expire();
        self.keep(&server.id, &t).is_ok()
    }

    /// Shown as signed out, since that is what it is.
    fn forget(&self, server: &Server) {
        if server.signed_in.is_some() {
            let _ = self.store.clear(&server.id);
            let _ = self.change(|s| {
                s.servers.iter_mut().filter(|x| x.id == server.id).for_each(|x| x.signed_in = None);
                Ok(())
            });
        }
    }

    fn keep(&self, id: &str, t: &Tokens) -> Result<(), String> {
        let v = serde_json::to_vec(t).map_err(|_| "could not save the sign-in")?;
        self.store.save(id, &v).map_err(|e| format!("could not save the sign-in in the key store: {e}"))
    }

    /// The sign-in for exactly this server and address.
    fn tokens(&self, server: &Server) -> Option<Tokens> {
        if !self.can_edit {
            return None;
        }
        let t: Tokens = serde_json::from_slice(&self.store.load(&server.id)?).ok()?;
        (t.server == server.url).then_some(t)
    }

    /// Start the server if needed and list its tools. `seen` is the command
    /// line the user was shown; the first run needs it to match.
    pub async fn tools(&self, id: &str, seen: &str) -> Result<ToolsView, String> {
        let server = self.server(id)?;
        let line = command_line(&server);
        if server.allowed != line {
            if seen != line {
                return Err("look at the command and allow it first".into());
            }
            self.change(|s| {
                let x = s.servers.iter_mut().find(|x| x.id == id).ok_or("unknown server")?;
                x.allowed = line.clone();
                Ok(())
            })?;
        }
        let slot = self.slot(id);
        let mut held = slot.lock().await;
        let s = match self.session(id, &slot, &mut held, Duration::ZERO).await {
            Ok(s) => s,
            Err(Fail::SignIn(ch)) if self.can_edit => {
                let url = http::web_address(&server.url)?;
                let plan = oauth::discover(&http::client(&url)?, &url, &ch).await?;
                let sign_in = Some(plan.view());
                self.plans.lock().unwrap().insert(id.into(), plan);
                return Ok(ToolsView { tools: Vec::new(), locked: 0, sign_in });
            }
            Err(Fail::SignIn(_)) => return Err("this server wants a sign-in, which only the desktop app can do".into()),
            Err(Fail::Say(why)) => return Err(why),
        };
        let released = self.server(id)?.released;
        let mut locked = 0;
        let mut tools = Vec::with_capacity(s.tools.len());
        for t in &s.tools {
            let kind = policy::kind(&t.name, &t.description);
            if kind == ToolKind::Locked {
                locked += 1;
                continue;
            }
            let fingerprint = fingerprint(t);
            let released = released.get(&t.name);
            tools.push(ToolView {
                name: plain(&t.name, 128),
                title: plain(&t.title, 120),
                description: plain(&t.description, MAX_DESCRIPTION),
                kind,
                schema: if kind == ToolKind::Read { clean(&t.schema) } else { Value::Null },
                released: released == Some(&fingerprint),
                changed: released.is_some_and(|r| *r != fingerprint),
                fingerprint,
            });
        }
        Ok(ToolsView { tools, locked, sign_in: None })
    }

    /// Release a tool, or take the release back. `seen` is the fingerprint of
    /// what the user was shown.
    pub async fn release(&self, id: &str, tool: &str, seen: &str, on: bool) -> Result<(), String> {
        self.server(id)?;
        if on {
            let slot = self.slot(id);
            let mut held = slot.lock().await;
            let s = self.session(id, &slot, &mut held, LIST_FRESH).await?;
            let t = s.tools.iter().find(|t| t.name == tool).ok_or("the server no longer has this tool")?;
            if policy::kind(&t.name, &t.description) != ToolKind::Read {
                return Err("only tools that read can be released".into());
            }
            if fingerprint(t) != seen {
                return Err("the tool changed since you looked at it. List the tools again".into());
            }
        }
        self.change(|s| {
            let x = s.servers.iter_mut().find(|x| x.id == id).ok_or("unknown server")?;
            if on {
                x.released.insert(tool.into(), seen.into());
            } else {
                x.released.remove(tool);
            }
            Ok(())
        })
    }

    /// The server's name and the tools the user released, as they are now:
    /// what changed since is left out. Its text is cleaned.
    async fn released_tools(&self, id: &str) -> Result<(String, Vec<RawTool>), String> {
        let slot = self.slot(id);
        let mut held = slot.lock().await;
        let s = self.session(id, &slot, &mut held, LIST_FRESH).await?;
        let server = self.server(id)?;
        let ok = |t: &&RawTool| policy::kind(&t.name, &t.description) == ToolKind::Read && server.released.get(&t.name) == Some(&fingerprint(t));
        let shown = |t: &RawTool| RawTool { description: plain(&t.description, MAX_DESCRIPTION), schema: clean(&t.schema), ..t.clone() };
        Ok((plain(&server.name, 60), s.tools.iter().filter(ok).map(shown).collect()))
    }

    /// Call a released tool that reads.
    pub async fn call(&self, id: &str, tool: &str, arguments: Value) -> Result<Answer, String> {
        if !arguments.is_object() || arguments.to_string().len() > MAX_ARGUMENTS {
            return Err("the input is not usable".into());
        }
        let server = self.server(id)?;
        let slot = self.slot(id);
        let mut held = slot.lock().await;
        let mut again = true;
        loop {
            let s = self.session(id, &slot, &mut held, LIST_FRESH).await?;
            let t = s.tools.iter().find(|t| t.name == tool).ok_or("the server no longer has this tool")?;
            // Read again: the release may have been taken back while this waited.
            let released = self.server(id)?.released.get(tool).cloned();
            if policy::kind(&t.name, &t.description) != ToolKind::Read || released.is_none() {
                return Err("this tool is not released".into());
            }
            if released != Some(fingerprint(t)) {
                return Err("the server changed this tool. Look at it and release it again".into());
            }
            match s.wire.call(tool, arguments.clone()).await {
                Ok(r) => return Ok(answer(&r)),
                // The sign-in ended early and nothing was done yet: once more,
                // with a new session that renews it.
                Err(WireError::SignIn(c)) => {
                    held.take();
                    if !again || !self.expire(&server) {
                        self.forget(&server);
                        return Err(Fail::SignIn(c).into());
                    }
                    again = false;
                }
                Err(e) => return Err(failed(&mut held, e).await),
            }
        }
    }

    /// The running program with a tool list no older than `fresh`. Every way
    /// to a program goes through here, so the check that the user allowed its
    /// command does too, with what is saved now and not before the wait.
    async fn session<'a>(&self, id: &str, slot: &Slot, held: &'a mut Option<Session>, fresh: Duration) -> Result<&'a mut Session, Fail> {
        let server = self.server(id).map_err(Fail::Say)?;
        let line = command_line(&server);
        if server.allowed != line {
            return Err(Fail::Say("look at the command and allow it first".into()));
        }
        if held.as_mut().is_some_and(|s| s.line != line || !s.usable()) {
            *held = None;
        }
        let mut again = true;
        loop {
            let new = held.is_none();
            if new {
                let line = line.clone();
                *held = Some(if server.url.is_empty() { start(&server, line).await.map_err(Fail::Say)? } else { self.reach(&server, line).await? });
                // At once: whatever goes wrong from here on, it will be closed.
                tokio::spawn(close_when_idle(Arc::downgrade(slot)));
                tracing::info!("mcp: server {id} started");
            }
            let s = held.as_mut().expect("just set");
            s.used = Instant::now();
            if !new && !s.wire.stale && s.listed.elapsed() < fresh {
                break;
            }
            match s.wire.tools().await {
                Ok(t) => {
                    s.tools = t;
                    s.listed = Instant::now();
                    break;
                }
                // Some let anybody in and ask only here who it is.
                Err(WireError::SignIn(c)) => {
                    held.take();
                    if !again || !self.expire(&server) {
                        self.forget(&server);
                        return Err(Fail::SignIn(c));
                    }
                    again = false;
                }
                Err(e) => return Err(Fail::Say(failed(held, e).await)),
            }
        }
        Ok(held.as_mut().expect("still there"))
    }

    /// Connect to a server on the web, with the user's sign-in if there is one.
    async fn reach(&self, server: &Server, line: String) -> Result<Session, Fail> {
        let url = http::web_address(&server.url).map_err(Fail::Say)?;
        let web = http::client(&url).map_err(Fail::Say)?;
        let mut tokens = self.tokens(server);
        let mut renewed = false;
        loop {
            if let Some(t) = tokens.as_mut().filter(|t| renewed || !t.fresh()) {
                match t.renew(&web).await {
                    // Kept before it is used: the old one is void by now.
                    Renewal::Done => self.keep(&server.id, t).map_err(Fail::Say)?,
                    Renewal::Over => tokens = None,
                    Renewal::Later(why) => return Err(Fail::Say(why)),
                }
                renewed = true;
            }
            let link = http::Http::new(web.clone(), url.clone(), tokens.as_ref().and_then(|t| http::bearer(&t.access)));
            match Wire::over(Box::new(link), wire::PATIENCE).await {
                Ok(wire) => return Ok(Session::new(wire, None, line, tokens)),
                Err(WireError::SignIn(_)) if tokens.is_some() && !renewed => renewed = true,
                Err(WireError::SignIn(c)) => {
                    self.forget(server);
                    return Err(Fail::SignIn(c));
                }
                Err(e) => return Err(Fail::Say(e.to_string())),
            }
        }
    }

    /// What AI programs may do. A backend has no login, so whoever reaches it
    /// could confirm a draft: it takes none.
    pub fn access(&self) -> Access {
        let a = self.saved.lock().unwrap().assistant;
        Access { read: a.read, drafts: a.read && a.drafts && self.can_draft() }
    }

    pub fn can_draft(&self) -> bool {
        self.can_edit || cfg!(feature = "mock-venue")
    }

    pub fn can_edit(&self) -> bool {
        self.can_edit
    }

    fn set_access(&self, a: Access) -> Result<(), String> {
        if !self.can_edit {
            return Err("a backend takes this only from its own file (PYTHIA_MCP_FILE)".into());
        }
        self.change(|s| {
            s.assistant = Access { read: a.read, drafts: a.read && a.drafts };
            Ok(())
        })
    }

    fn slot(&self, id: &str) -> Slot {
        self.open.lock().unwrap().entry(id.to_string()).or_default().clone()
    }

    fn server(&self, id: &str) -> Result<Server, String> {
        self.saved.lock().unwrap().servers.iter().find(|s| s.id == id).cloned().ok_or_else(|| "unknown server".into())
    }

    fn editable(&self) -> Result<(), String> {
        if self.can_edit {
            return Ok(());
        }
        Err("a backend takes its MCP servers only from its own file (PYTHIA_MCP_FILE)".into())
    }

    /// Change what is saved: on disk first, so memory never claims more.
    fn change(&self, f: impl FnOnce(&mut Saved) -> Result<(), String>) -> Result<(), String> {
        let mut held = self.saved.lock().unwrap();
        let mut next = held.clone();
        f(&mut next)?;
        if let Some(p) = &self.path {
            write(p, &next).map_err(|e| format!("could not save: {e}"))?;
        }
        *held = next;
        Ok(())
    }
}

fn write(path: &Path, s: &Saved) -> std::io::Result<()> {
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir)?;
    }
    let tmp = path.with_extension("tmp");
    std::fs::write(&tmp, serde_json::to_vec_pretty(s)?)?;
    std::fs::rename(&tmp, path)
}

/// After an error the connection is only kept when the server itself said no:
/// after anything else its state is unknown.
async fn failed(held: &mut Option<Session>, e: WireError) -> String {
    if !matches!(e, WireError::Server { .. }) {
        if let Some(s) = held.take() {
            close(s).await;
        }
    }
    e.to_string()
}

async fn close_when_idle(slot: std::sync::Weak<tokio::sync::Mutex<Option<Session>>>) {
    let mut wait = IDLE;
    loop {
        tokio::time::sleep(wait).await;
        let Some(slot) = slot.upgrade() else { return };
        let mut held = slot.lock().await;
        let Some(s) = held.as_ref() else { return };
        wait = IDLE.saturating_sub(s.used.elapsed());
        if wait.is_zero() {
            if let Some(s) = held.take() {
                close(s).await;
            }
            return;
        }
    }
}

async fn start(server: &Server, line: String) -> Result<Session, String> {
    let program = find_program(&server.command)?;
    let mut cmd = Command::new(&program);
    // Not Chartaurus's folder: a backend keeps its keys in a file there, and what
    // else lies there is none of the program's business.
    if let Some(dir) = program.parent() {
        cmd.current_dir(dir);
    }
    cmd.args(&server.args).env_clear().stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).kill_on_drop(true);
    cmd.envs(std::env::vars_os().filter(|(k, _)| k.to_str().is_some_and(|k| ENV.iter().any(|e| e.eq_ignore_ascii_case(k)))));
    // No console window, and a script finds its programs in the PATH only.
    #[cfg(windows)]
    cmd.creation_flags(0x0800_0000).env("NoDefaultCurrentDirectoryInExePath", "1");
    let mut child = cmd.spawn().map_err(|e| format!("could not start {}: {e}", server.command))?;
    let tree = Tree::hold(&child).map_err(|e| format!("could not start {}: {e}", server.command))?;
    let (Some(out), Some(input)) = (child.stdout.take(), child.stdin.take()) else { return Err("could not start the program".into()) };
    match Wire::connect(out, input, wire::PATIENCE).await {
        Ok(wire) => Ok(Session::new(wire, Some((child, tree)), line, None)),
        Err(e) => {
            end(child, tree).await;
            Err(e.to_string())
        }
    }
}

/// Close its input, give it a moment, then end it and all it started.
async fn close(mut s: Session) {
    s.wire.end().await;
    drop(s.wire);
    if let Some((child, tree)) = s.child {
        end(child, tree).await;
    }
}

async fn end(mut child: Child, tree: Tree) {
    if tokio::time::timeout(Duration::from_secs(3), child.wait()).await.is_err() {
        let _ = child.kill().await;
    }
    drop(tree);
}

/// The full path of `command`. Looked up here so that a file of the same name
/// in the current folder is never what runs.
fn find_program(command: &str) -> Result<PathBuf, String> {
    let p = Path::new(command);
    if p.is_absolute() {
        return if p.is_file() { Ok(p.into()) } else { Err(format!("{command} does not exist")) };
    }
    if p.components().count() != 1 {
        return Err("give the program's name or its full path".into());
    }
    let exts: &[&str] = if !cfg!(windows) || p.extension().is_some() { &[""] } else { &[".exe", ".cmd", ".bat"] };
    let path = std::env::var_os("PATH").unwrap_or_default();
    std::env::split_paths(&path)
        .filter(|d| d.is_absolute())
        .flat_map(|d| exts.iter().map(move |e| d.join(format!("{command}{e}"))))
        .find(|f| f.is_file())
        .ok_or_else(|| format!("{command} is not installed, or not in the PATH"))
}

fn program_of(s: &Server) -> String {
    if !s.url.is_empty() {
        return String::new();
    }
    find_program(&s.command).map(|p| p.to_string_lossy().into_owned()).unwrap_or_default()
}

/// The command as one line, with quotes where an argument has a space, or the
/// address of a server on the web.
fn command_line(s: &Server) -> String {
    if !s.url.is_empty() {
        return s.url.clone();
    }
    let quote = |a: &String| if a.is_empty() || a.contains([' ', '"']) { format!("{a:?}") } else { a.clone() };
    std::iter::once(&s.command).chain(&s.args).map(quote).collect::<Vec<_>>().join(" ")
}

/// Stands for everything the user sees of a tool. Any change of it locks the
/// tool until it is released again.
fn fingerprint(t: &RawTool) -> String {
    // The maps of `serde_json` are sorted, so the order of fields plays no part.
    let all = serde_json::json!([t.name, t.title, t.description, t.schema]).to_string();
    hex::encode(Sha256::digest(all.as_bytes()))
}

/// Text from outside, safe to show: no control characters, none that are
/// invisible or turn the reading direction, and not longer than `max`.
pub(crate) fn plain(s: &str, max: usize) -> String {
    let hidden = |c: char| {
        matches!(c, '\u{200b}'..='\u{200f}' | '\u{202a}'..='\u{202e}' | '\u{2060}'..='\u{206f}' | '\u{feff}' | '\u{ad}' | '\u{e0000}'..='\u{e007f}')
    };
    s.chars().filter(|c| matches!(c, '\n' | '\t') || !(c.is_control() || hidden(*c))).take(max).collect()
}

/// A schema with every text in it made safe to show.
fn clean(v: &Value) -> Value {
    match v {
        Value::String(s) => Value::String(plain(s, 200)),
        Value::Array(a) => a.iter().take(200).map(clean).collect(),
        Value::Object(o) => o.iter().take(200).map(|(k, v)| (plain(k, 100), clean(v))).collect(),
        other => other.clone(),
    }
}

fn answer(r: &Value) -> Answer {
    let mut text = String::new();
    for item in r["content"].as_array().into_iter().flatten() {
        if !text.is_empty() {
            text.push('\n');
        }
        match (item["type"].as_str(), item["text"].as_str()) {
            (Some("text"), Some(t)) => text.push_str(t),
            (kind, _) => text.push_str(&format!("[{} not shown]", kind.unwrap_or("something"))),
        }
    }
    if text.is_empty() && !r["structuredContent"].is_null() {
        text = serde_json::to_string_pretty(&r["structuredContent"]).unwrap_or_default();
    }
    let shown = plain(&text, MAX_ANSWER);
    Answer { cut: text.chars().count() > MAX_ANSWER, text: shown, failed: r["isError"].as_bool().unwrap_or(false) }
}

#[cfg(test)]
mod tests;

#[cfg(test)]
mod web_tests;
