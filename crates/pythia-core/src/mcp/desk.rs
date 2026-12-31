//! What an AI program gets from the running Chartaurus ([`super::serve`] carries
//! its calls here). Off until the user switches it on; order drafts have a
//! switch of their own.
//!
//! The rules are here and in `engine::assistant`, not in the program that
//! carries the calls: anyone may write to the channel.

use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde::{de::DeserializeOwned, Deserialize, Serialize};
use serde_json::{json, Value};
use tokio::io::AsyncReadExt;
use tokio::task::{JoinHandle, JoinSet};
use tokio::time::timeout;

use super::channel::{Host, Listener, Stream};
use super::serve::{Ask, Said};
use super::wire::{next_line, send_line};
use super::{plain, Access, McpHub};
use crate::engine::assistant::{self, draft_from, DraftOrder};
use crate::engine::Engine;
use crate::research::{self, Universe};

const MAX_ASK: usize = 64 << 10;
const MAX_TEXT: usize = 100_000;
/// Calls at the same time, from all programs together.
const MAX_OPEN: usize = 8;
const PER_MINUTE: u32 = 120;
/// Each of these loads two years of candles from the exchange.
const TESTS_PER_MINUTE: u32 = 6;
/// Each asks the exchange once.
const DAILY_PER_MINUTE: u32 = 30;
const SLOW: Duration = Duration::from_secs(5);
const SHORT: &str = "There are too few candles for a test.";

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DeskView {
    pub read: bool,
    pub drafts: bool,
    /// The switches work here. On a backend they stand in its file.
    pub can_edit: bool,
    pub can_draft: bool,
    /// It is on, but could not start, and why.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub problem: Option<String>,
    /// What an AI program has to start.
    pub command: String,
    pub args: [&'static str; 1],
    #[serde(skip_serializing_if = "Option::is_none")]
    pub last: Option<LastUse>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct LastUse {
    /// What the program calls itself.
    pub client: String,
    pub tool: String,
    pub at_ms: i64,
}

#[derive(Default)]
struct Inside {
    problem: Option<String>,
    last: Option<LastUse>,
    calls: PerMinute,
    tests: PerMinute,
    daily: PerMinute,
    /// Backtested configurations since the start. The best of many looks good by luck.
    tried: usize,
}

#[derive(Default)]
struct PerMinute(Option<(Instant, u32)>);

impl PerMinute {
    fn take(&mut self, most: u32) -> bool {
        let (since, n) = self.0.filter(|(s, _)| s.elapsed() < Duration::from_secs(60)).unwrap_or((Instant::now(), 0));
        self.0 = Some((since, n + 1));
        n < most
    }
}

pub struct Desk {
    engine: Arc<Mutex<Engine>>,
    hub: Arc<McpHub>,
    host: Host,
    inside: Mutex<Inside>,
    running: tokio::sync::Mutex<Option<JoinHandle<()>>>,
    /// One test at a time, so that the engine keeps its processor.
    testing: Arc<tokio::sync::Mutex<()>>,
}

impl Desk {
    pub fn new(engine: Arc<Mutex<Engine>>, hub: Arc<McpHub>, host: Host) -> Arc<Self> {
        Arc::new(Desk { engine, hub, host, inside: Mutex::default(), running: Default::default(), testing: Default::default() })
    }

    pub fn view(&self) -> DeskView {
        let Access { read, drafts } = self.hub.access();
        let i = self.inside.lock().unwrap();
        // An AppImage runs from a folder that is gone tomorrow.
        let program = std::env::var_os("APPIMAGE").map(Into::into).or_else(|| std::env::current_exe().ok()).unwrap_or_default();
        DeskView {
            read,
            drafts,
            can_edit: self.hub.can_edit(),
            can_draft: self.hub.can_draft(),
            problem: i.problem.clone(),
            command: program.to_string_lossy().into_owned(),
            args: ["mcp"],
            last: i.last.clone(),
        }
    }

    /// Change what AI programs may do.
    pub async fn set(self: &Arc<Self>, access: Access) -> Result<DeskView, String> {
        self.hub.set_access(access)?;
        if !access.drafts || !access.read {
            self.engine.lock().unwrap().drafts_clear();
        }
        self.apply().await;
        Ok(self.view())
    }

    /// Listen, or stop listening, as the switch says. Switching off ends open
    /// calls too. Needs a Tokio runtime, which is why it is `async`.
    pub async fn apply(self: &Arc<Self>) {
        let mut running = self.running.lock().await;
        // Read under the lock: of two switches at once the last one counts.
        if !self.hub.access().read {
            if let Some(h) = running.take() {
                h.abort();
                let _ = h.await;
            }
            self.problem(None);
            return;
        }
        if running.as_ref().is_some_and(|h| !h.is_finished()) {
            return;
        }
        // Switched off and on again: a last call may still be closing.
        let mut tries = 0;
        let bound = loop {
            match Listener::bind(self.host) {
                Err(_) if tries < 10 => tries += 1,
                other => break other,
            }
            tokio::time::sleep(Duration::from_millis(100)).await;
        };
        let desk = self.clone();
        *running = Some(match bound {
            Ok(l) => {
                self.problem(None);
                tokio::spawn(listen(desk, l))
            }
            Err(e) => {
                tracing::warn!("mcp: AI programs cannot connect: {e}");
                self.problem(Some(format!("AI programs cannot connect, probably because a second Chartaurus is running. Chartaurus tries again every 30 seconds. ({e})")));
                tokio::spawn(async move {
                    let l = loop {
                        tokio::time::sleep(Duration::from_secs(30)).await;
                        if let Ok(l) = Listener::bind(desk.host) {
                            break l;
                        }
                    };
                    desk.problem(None);
                    listen(desk, l).await;
                })
            }
        });
    }

    fn problem(&self, p: Option<String>) {
        self.inside.lock().unwrap().problem = p;
    }

    async fn answer(&self, ask: Ask) -> Said {
        said(self.tool(ask, None).await)
    }

    /// The same tools for Chartaurus's own assistant ([`super::own`]). The user
    /// asks it in Chartaurus, so the switches for other programs do not count.
    pub(super) async fn own(&self, tool: &str, arguments: Value, drafts: bool, client: &str) -> Said {
        said(self.tool(Ask { tool: tool.into(), arguments, client: client.into() }, Some(drafts)).await)
    }

    /// `own`: Chartaurus's assistant asks, and whether it may draft.
    async fn tool(&self, ask: Ask, own: Option<bool>) -> Result<String, String> {
        let access = own.map_or_else(|| self.hub.access(), |drafts| Access { read: true, drafts });
        if !access.read {
            return Err("The user has switched off access for AI programs.".into());
        }
        let client = Some(plain(&ask.client, 60).replace(['\n', '\t'], " ").trim().to_string()).filter(|c| !c.is_empty()).unwrap_or_else(|| "An AI program".into());
        if own.is_none() {
            let mut i = self.inside.lock().unwrap();
            if !i.calls.take(PER_MINUTE) {
                return Err("Too many calls. Wait a minute.".into());
            }
            i.last = Some(LastUse { client: client.clone(), tool: plain(&ask.tool, 40), at_ms: chrono::Utc::now().timestamp_millis() });
        }
        let args = ask.arguments;
        let engine = || self.engine.lock().unwrap();
        let v = match ask.tool.as_str() {
            "markets" => {
                let a: Markets = read(args)?;
                engine().assistant_markets(a.search.as_deref().unwrap_or_default(), a.sort, a.limit.unwrap_or(30).clamp(1, 100))
            }
            "analysis" => {
                let a: Analysis = read(args)?;
                let ids: Vec<String> = a.markets.into_iter().chain(a.market).take(10).collect();
                let e = engine();
                let briefs: Vec<Option<String>> = ids.iter().map(|m| e.market_brief(m)).collect();
                drop(e);
                if briefs.iter().all(Option::is_none) {
                    return Err("Unknown market, or it has too few candles yet.".into());
                }
                let one = |(m, b): (&String, Option<String>)| b.unwrap_or_else(|| format!("{}: unknown, or it has too few candles yet.\n", plain(m, 100)));
                return Ok(ids.iter().zip(briefs).map(one).collect::<Vec<_>>().join("\n"));
            }
            "candles" => {
                let a: Candles = read(args)?;
                let limit = a.limit.unwrap_or(100).clamp(1, 300);
                if a.every == Every::Day {
                    if !self.inside.lock().unwrap().daily.take(DAILY_PER_MINUTE) {
                        return Err("Too many daily candles. Wait a minute.".into());
                    }
                    let s = crate::marketdata::fetch_kraken_series(&a.market, 1440).await.ok_or("There are no daily candles for this market, or the exchange did not answer. Only crypto has them.")?;
                    assistant::candles(&a.market, 1440, &s.bars, limit)
                } else {
                    engine().assistant_candles(&a.market, limit)?
                }
            }
            "account" => {
                read::<Nothing>(args)?;
                engine().assistant_account()
            }
            "strategies" => engine().assistant_strategies(read::<MaybeStrategy>(args)?.strategy.as_deref())?,
            "backtest" => {
                let a: Backtest = read(args)?;
                self.test(a.strategy, a.market, false).await?
            }
            "compare_settings" => self.test(read::<Strategy>(args)?.strategy, None, true).await?,
            "draft_order" => {
                if !access.drafts {
                    return Err("The user has not allowed order drafts from AI programs. They can switch it on in Chartaurus under Connect, in the advanced view.".into());
                }
                let mut d = draft_from(client, read::<DraftOrder>(args)?)?;
                d.own = own.is_some();
                let mut e = engine();
                // Switched off meanwhile: `set` clears the drafts under this lock.
                if own.is_none() && !self.hub.access().drafts {
                    return Err("The user has switched off drafts.".into());
                }
                e.draft_add(d)?;
                return Ok("The draft waits on Chartaurus's Orders page. Nothing was sent. The user can open it, see the costs and decide; it disappears after 30 minutes.".into());
            }
            _ => return Err("Unknown tool.".into()),
        };
        Ok(v.to_string())
    }

    /// A backtest, or the whole grid of settings, on daily candles.
    async fn test(&self, id: String, market: Option<String>, grid: bool) -> Result<Value, String> {
        let (mut cfg, bt) = {
            let e = self.engine.lock().unwrap();
            let cfg = e.strategy_config(&id).ok_or("Unknown strategy.")?;
            let bt = e.research_bt(&cfg);
            (cfg, bt)
        };
        if cfg.venue_class != crate::connectors::Venue::Crypto || !research::is_validatable(cfg.kind) {
            return Err("This strategy cannot be tested here: only rules on a single crypto market can.".into());
        }
        if let Some(m) = market {
            if !cfg.universe.contains(&m) {
                return Err("The strategy does not trade this market.".into());
            }
            cfg.universe = vec![m];
        }
        let one = self.testing.clone().try_lock_owned().map_err(|_| "Another test is running. Try again when it is done.")?;
        if !self.inside.lock().unwrap().tests.take(TESTS_PER_MINUTE) {
            return Err("Too many tests. Wait a minute.".into());
        }
        let universe = research::fetch_daily_universe(&cfg, None).await?;
        // The lock goes along: the calculation runs on when its caller is gone.
        let (mut v, tried) = tokio::task::spawn_blocking(move || {
            let _one = one;
            if grid { sweep(&cfg, &universe, &bt) } else { backtest(&cfg, &universe, &bt) }
        })
        .await
        .map_err(|_| "The test failed.")??;
        let mut i = self.inside.lock().unwrap();
        i.tried += tried;
        v["note"] = json!(format!(
            "Past results, not a forecast. {} configurations were tested through AI programs since Chartaurus started; the best of many looks good by luck alone.",
            i.tried
        ));
        Ok(v)
    }
}

fn said(r: Result<String, String>) -> Said {
    let failed = r.is_err();
    let mut text = r.unwrap_or_else(|e| e);
    if text.len() > MAX_TEXT {
        text = plain(&text, MAX_TEXT) + "\n[cut]";
    }
    Said { text, failed }
}

fn backtest(cfg: &crate::engine::StrategyConfig, universe: &Universe, bt: &research::backtest::BacktestConfig) -> Result<(Value, usize), String> {
    // The rule is tested, not its switch: a paused strategy would never trade.
    let cfg = &research::with_params(cfg, &[]);
    let windows = research::align(universe);
    let r = research::run_pooled(cfg, &windows, bt);
    if r.returns.is_empty() {
        return Err(SHORT.into());
    }
    // Held over the same days, equal parts, without costs.
    let held: Vec<f64> = windows.iter().filter_map(|(_, _, b)| Some(b.last()?.close / b.get(r.first_bar)?.close - 1.0)).filter(|x| x.is_finite()).collect();
    let day = |i: usize| windows.first().and_then(|w| w.2.get(i)).and_then(|b| chrono::DateTime::from_timestamp_millis(b.ts)).map(|t| t.format("%Y-%m-%d").to_string());
    let v = json!({
        "strategy": cfg.id,
        "markets": windows.iter().map(|w| w.0).collect::<Vec<_>>(),
        "from": day(r.first_bar),
        "to": windows.first().and_then(|w| day(w.2.len().saturating_sub(1))),
        "netReturnPct": pct(r.pnl.net),
        "beforeCostsPct": pct(r.pnl.gross),
        "costsPct": pct(r.pnl.costs),
        "justHoldingPct": pct(research::metrics::mean(&held)),
        "sharpe": round(r.stats.sharpe),
        "worstDrawdownPct": pct(r.stats.max_drawdown),
        "trades": r.stats.trades,
        "winRatePct": pct(r.stats.win_rate),
    });
    Ok((v, 1))
}

fn sweep(cfg: &crate::engine::StrategyConfig, universe: &Universe, bt: &research::backtest::BacktestConfig) -> Result<(Value, usize), String> {
    let r = research::sweep(cfg, universe, bt, 0.6);
    if r.rows.iter().all(|x| x.is.bars == 0 || x.oos.bars == 0) {
        return Err(SHORT.into());
    }
    let window = |w: &research::WindowSummary| json!({ "netReturnPct": pct(w.total_return), "sharpe": round(w.sharpe), "trades": w.trades });
    let rows: Vec<Value> = r
        .rows
        .iter()
        .take(12)
        .map(|x| {
            json!({
                "settings": x.params.iter().map(|(k, v)| (k.clone(), json!(v))).collect::<serde_json::Map<_, _>>(),
                "older60Pct": window(&x.is),
                "newer40Pct": window(&x.oos),
                "chanceItIsLuck": round(x.p_value),
            })
        })
        .collect();
    Ok((json!({ "strategy": cfg.id, "tried": r.trials, "sortedBy": "the older part, as a careless search would", "best": rows }), r.trials))
}

fn pct(x: f64) -> f64 {
    round(x * 100.0)
}

fn round(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

async fn listen(desk: Arc<Desk>, mut l: Listener) {
    let mut open = JoinSet::new();
    loop {
        tokio::select! {
            Some(_) = open.join_next() => {}
            c = l.accept(), if open.len() < MAX_OPEN => match c {
                Ok(c) => { open.spawn(one(desk.clone(), c)); }
                Err(e) => {
                    tracing::warn!("mcp: {e}");
                    tokio::time::sleep(Duration::from_secs(1)).await;
                }
            },
        }
    }
}

/// One question, one answer.
async fn one(desk: Arc<Desk>, mut c: impl Stream) {
    let Ok(Ok(line)) = timeout(SLOW, next_line(&mut c, &mut Vec::new(), MAX_ASK)).await else { return };
    let said = match serde_json::from_slice::<Ask>(&line) {
        Ok(ask) => desk.answer(ask).await,
        Err(_) => Said { text: "Chartaurus did not understand the question.".into(), failed: true },
    };
    let _ = timeout(SLOW, async {
        send_line(&mut c, &json!(said)).await.ok()?;
        // Closing before the other side has read would lose the answer on Windows.
        c.read(&mut [0]).await.ok()
    })
    .await;
}

fn read<T: DeserializeOwned>(v: Value) -> Result<T, String> {
    serde_json::from_value(v).map_err(|e| format!("The input does not fit: {}", plain(&e.to_string(), 200)))
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Nothing {}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Markets {
    search: Option<String>,
    sort: Option<assistant::Sort>,
    limit: Option<usize>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Analysis {
    #[serde(default)]
    markets: Vec<String>,
    /// The name this input had before there could be several.
    market: Option<String>,
}

#[derive(Default, PartialEq, Deserialize)]
#[serde(rename_all = "lowercase")]
enum Every {
    #[default]
    Short,
    Day,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Candles {
    market: String,
    #[serde(default)]
    every: Every,
    limit: Option<usize>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Strategy {
    strategy: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MaybeStrategy {
    strategy: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Backtest {
    strategy: String,
    market: Option<String>,
}

#[cfg(test)]
#[path = "desk_tests.rs"]
mod tests;
