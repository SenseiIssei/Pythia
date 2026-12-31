//! Tauri command surface. The frontend's `TauriEngineClient` calls these; each
//! mutation applies to the engine and immediately pushes fresh state so the UI
//! updates without waiting for the next tick.

use crate::state::AppState;
use pythia_core::connectors::cex::{self, Exchange, ExchangeInfo};
use pythia_core::connectors::alpaca::AlpacaAccount;
use pythia_core::connectors::{Environment, Side, Venue};
use pythia_core::costs::CostVenue;
use pythia_core::engine::autopilot::{AutopilotConfig, AutopilotMode, AutopilotUpdate, VenueCash};
use pythia_core::engine::{
    AiPolicy, AiView, BrokerStatus, EngineState, LiveConfig, MarketDiag, RiskLimits, StrategyConfig,
    StrategyState,
};
use pythia_core::execution::{self, Credentials};
use pythia_core::forecast::ForecastConfig;
use pythia_core::llm::{self, LlmConfig, Provider, ProviderInfo, Signal};
use pythia_core::predict::{self, EnsembleKeys, EnsembleRun};
use pythia_core::prefs::{self, Prefs};
use pythia_core::research::{self, backtest::BacktestConfig, SweepReport, WalkForwardConfig};
use pythia_core::validation::{self, Passport};
use pythia_core::vault;
use pythia_core::wallets::{self, WalletSources, WalletsSnapshot, WatchedAddress};
use std::collections::BTreeMap;
use std::sync::Arc;
use tauri::{AppHandle, Manager, State};

/// The whole state, at once: after a command and when the window is shown again.
pub(crate) fn push_state(app: &AppHandle) {
    if let Some(state) = app.try_state::<AppState>() {
        let dto = {
            let e = state.engine.lock().unwrap();
            // An order the command made goes out now, not with the next tick.
            e.wake_host();
            e.state()
        };
        crate::push::whole(app, dto);
    }
}

/// Assemble venue credentials from the OS keychain.
///
/// Alpaca paper keys live under the `alpaca` slot and live keys under
/// `alpaca-live` (see `vault::alpaca_slot`): each pair only authenticates
/// against its own endpoint, so they are never merged or swapped. The crypto
/// exchange's *choice* lives under `crypto` (field `exchange`) while its keys
/// live in a per-exchange slot, so switching exchanges cannot send one venue's
/// key to another.
fn credentials_from_vault() -> Credentials {
    let alpaca_pair = |slot: &str| {
        vault::get(slot).and_then(|f| {
            let k = f.get("keyId")?.trim().to_string();
            let s = f.get("secret")?.trim().to_string();
            (!k.is_empty() && !s.is_empty()).then_some((k, s))
        })
    };
    let alpaca = alpaca_pair(vault::alpaca_slot(true));
    let alpaca_live = alpaca_pair(vault::alpaca_slot(false));

    let crypto = vault::get("crypto").unwrap_or_default();
    let exchange = crypto
        .get("exchange")
        .and_then(|id| Exchange::parse(id))
        .and_then(|ex| {
            let f = vault::get(&vault::exchange_slot(ex.id()))?;
            let k = f.get("key")?.trim().to_string();
            let s = f.get("secret")?.trim().to_string();
            (!k.is_empty() && !s.is_empty())
                .then(|| (ex, k, s, f.get("passphrase").cloned().unwrap_or_default()))
        });

    // The demo route's exchange choice and its keys, from their own slot: a
    // live key is never read for demo, nor a demo key for live.
    let exchange_demo = crypto
        .get(vault::DEMO_EXCHANGE_FIELD)
        .and_then(|id| Exchange::parse(id))
        .and_then(|ex| {
            let f = vault::get(&vault::exchange_demo_slot(ex.id()))?;
            let k = f.get("key")?.trim().to_string();
            let s = f.get("secret")?.trim().to_string();
            (!k.is_empty() && !s.is_empty())
                .then(|| (ex, k, s, f.get("passphrase").cloned().unwrap_or_default()))
        });

    let flag = |m: &BTreeMap<String, String>, k: &str| {
        matches!(m.get(k).map(String::as_str), Some("1" | "true" | "on"))
    };
    // Extended hours is an arm-time choice on the Live page (it lives in the
    // engine's LiveConfig), not a stored key flag. Shorts stay a stored flag.
    let alpaca_fields = vault::get(vault::alpaca_slot(true)).unwrap_or_default();
    Credentials {
        alpaca,
        alpaca_live,
        exchange,
        exchange_demo,
        // Crypto demo on the Alpaca paper account is a backend option for
        // now (PYTHIA_DEMO_EXCHANGE=alpaca): it needs the daily crypto list
        // that only the server reads.
        crypto_demo_alpaca: false,
        alpaca_slippage_bps: None,
        alpaca_allow_shorts: flag(&alpaca_fields, "allowShorts"),
        // Perps demo (the lab's M4 book) is a backend option: its keys live
        // in the server's root-only env file (docs/KRAKEN-FUTURES-DEMO.md).
        perps_demo: None,
    }
}

/// Market-data credentials: the key pair for whichever endpoint is selected,
/// falling back to the other if that slot is empty.
///
/// The fallback is safe *here* and only here — `data.alpaca.markets` is
/// read-only and shared by both accounts, so borrowing the other pair fetches
/// quotes rather than touching an account. The order path deliberately has no
/// such fallback.
pub fn alpaca_data_keys(creds: &Credentials, paper: bool) -> (String, String) {
    creds
        .alpaca_keys(paper)
        .or_else(|| creds.alpaca_keys(!paper))
        .cloned()
        .unwrap_or_default()
}

/// Watch-only on-chain addresses, stored as a JSON array under the `wallets`
/// slot. Never contains a private key — see `pythia_core::wallets`.
fn watched_addresses() -> Vec<WatchedAddress> {
    vault::get(vault::WALLETS)
        .and_then(|f| f.get("addresses").cloned())
        .and_then(|raw| serde_json::from_str::<Vec<WatchedAddress>>(&raw).ok())
        .unwrap_or_default()
}

/// Re-read credentials from the keychain, cache them, and tell the engine which
/// venues are actually reachable. Call after any key change. Either Alpaca
/// slot counts as connected, otherwise someone who saved only live keys would
/// see "not connected" and a readiness checklist stuck on step one.
pub fn refresh_connected(st: &AppState) {
    let creds = Arc::new(credentials_from_vault());
    // An OKX account of the EEA lives on its own host. One person, one region.
    let okx = [vault::exchange_slot("okx"), vault::exchange_demo_slot("okx")];
    let region = okx.iter().find_map(|s| vault::get(s)?.get("region").cloned());
    cex::set_okx_eea(region.is_some_and(|r| cex::okx_region_is_eea(&r)));
    let mut connected = creds.connected_venues();
    // Polymarket has no order path, but its odds are keyless — show the badge
    // if the user stored something there.
    if vault::has_keys("polymarket") {
        connected.insert(Venue::Polymarket);
    }
    // Costs follow the exchange the user selected, keys or not: a paper fill
    // should pay what that venue would charge.
    let selected = vault::get("crypto")
        .and_then(|f| f.get("exchange").and_then(|id| Exchange::parse(id)))
        .map(CostVenue::for_exchange);
    let demo_ex = creds.demo_exchange();
    {
        let mut e = st.engine.lock().unwrap();
        e.set_connected(connected);
        e.set_crypto_cost_venue(selected);
        // Perhaps another account: real orders by hand need switching on again.
        e.hand_keys_changed(Venue::Crypto);
        e.hand_keys_changed(Venue::Alpaca);
        e.set_demo_venues(
            creds.demo_venues(),
            demo_ex.map(CostVenue::for_exchange),
            demo_ex.and_then(|x| x.demo()).is_some_and(|d| d.real_prices),
        );
    }
    *st.creds.lock().unwrap() = creds;
}

/// The cached credential set, for the daemon.
pub fn credentials(st: &AppState) -> Arc<Credentials> {
    st.creds.lock().unwrap().clone()
}

/// Reload the cached webhook URL from the vault.
pub fn refresh_webhook(st: &AppState) {
    *st.webhook.lock().unwrap() = vault::get("alerts").and_then(|m| m.get("webhook").cloned());
}

#[tauri::command]
pub fn get_state(state: State<AppState>) -> EngineState {
    crate::push::whole_next();
    state.engine.lock().unwrap().state()
}

#[tauri::command]
pub fn toggle_kill(app: AppHandle, app_state: State<AppState>) {
    app_state.engine.lock().unwrap().toggle_kill();
    push_state(&app);
}

#[tauri::command]
pub fn set_kill(app: AppHandle, app_state: State<AppState>, on: bool) {
    app_state.engine.lock().unwrap().set_kill(on);
    push_state(&app);
}

#[tauri::command]
pub fn set_limits(app: AppHandle, app_state: State<AppState>, patch: RiskLimits) {
    app_state.engine.lock().unwrap().set_limits(patch);
    push_state(&app);
}

/// Live is refused until the strategy's passport shows gates 1 to 7 green; the
/// error is the plain-language reason, for the UI to show.
#[tauri::command]
pub fn set_strategy_state(
    app: AppHandle,
    app_state: State<AppState>,
    id: String,
    state: StrategyState,
) -> Result<(), String> {
    let result = app_state.engine.lock().unwrap().set_strategy_state(&id, state);
    push_state(&app);
    result
}

#[tauri::command]
pub fn set_strategy_param(app: AppHandle, app_state: State<AppState>, id: String, key: String, value: f64) {
    app_state.engine.lock().unwrap().set_strategy_param(&id, &key, value);
    push_state(&app);
}

#[tauri::command]
pub fn add_strategy(app: AppHandle, app_state: State<AppState>, cfg: StrategyConfig) {
    app_state.engine.lock().unwrap().add_strategy(cfg);
    push_state(&app);
}

#[tauri::command]
pub fn manual_order(app: AppHandle, app_state: State<AppState>, market_id: String, side: Side, notional: f64) {
    app_state.engine.lock().unwrap().manual_order(&market_id, side, notional);
    push_state(&app);
}

#[tauri::command]
pub fn flatten(app: AppHandle, app_state: State<AppState>, market_id: String) {
    app_state.engine.lock().unwrap().flatten(&market_id);
    push_state(&app);
}

/// Let the execution policy rest orders inside the spread and learn from what
/// they cost. Off by default — a passive order that does not fill is a signal
/// acted on late or not at all, and that trade-off is the operator's to make.
#[tauri::command]
pub fn set_adaptive_execution(app: AppHandle, app_state: State<AppState>, on: bool) {
    app_state.engine.lock().unwrap().set_adaptive_execution(on);
    push_state(&app);
}

// ── autopilot ───────────────────────────────────────────────────────────────

/// Give an amount to an autopilot. Live reads the venue's free cash first (no
/// engine lock across the network) and needs the owner's typed `confirm`.
/// Refusals come back as plain sentences. Returns the autopilot's id.
#[tauri::command]
pub async fn autopilot_start(app: AppHandle, config: AutopilotConfig, confirm: Option<bool>) -> Result<String, String> {
    let (engine, creds) = {
        let st = app.state::<AppState>();
        (st.engine.clone(), credentials(st.inner()))
    };
    let paper_account = engine.lock().unwrap().autopilot_needs_paper_equity(Some(&config), None);
    let cash = if config.mode == AutopilotMode::Live {
        let paper = engine.lock().unwrap().live_config().paper;
        match wallets::available_cash(&creds, &config.venue, paper).await {
            Ok(c) => VenueCash::Read(c),
            Err(why) => VenueCash::Failed(why),
        }
    } else if paper_account {
        // Demo autopilots on the Alpaca paper account share it.
        match wallets::paper_account_equity(&creds).await {
            Ok(c) => VenueCash::Read(c),
            Err(why) => VenueCash::Failed(why),
        }
    } else {
        VenueCash::NotRead
    };
    let id = engine.lock().unwrap().autopilot_start(config, confirm.unwrap_or(false), cash)?;
    push_state(&app);
    Ok(id)
}

/// Stop an autopilot; `flatten` overrides its own `flattenOnStop`.
#[tauri::command]
pub fn autopilot_stop(app: AppHandle, app_state: State<AppState>, id: String, flatten: Option<bool>) -> Result<(), String> {
    let result = app_state.engine.lock().unwrap().autopilot_stop(&id, flatten);
    push_state(&app);
    result
}

#[tauri::command]
pub fn autopilot_pause(app: AppHandle, app_state: State<AppState>, id: String) -> Result<(), String> {
    let result = app_state.engine.lock().unwrap().autopilot_pause(&id);
    push_state(&app);
    result
}

/// Change a running or paused autopilot in place. A higher amount for a live
/// one reads the venue's free cash first, like a start. Returns what changed,
/// in one sentence.
#[tauri::command]
pub async fn autopilot_update(app: AppHandle, id: String, update: AutopilotUpdate, confirm: Option<bool>) -> Result<String, String> {
    let (engine, creds) = {
        let st = app.state::<AppState>();
        (st.engine.clone(), credentials(st.inner()))
    };
    let live = engine.lock().unwrap().autopilot_config(&id).filter(|c| c.mode == AutopilotMode::Live);
    let paper_account = update.capital_usd.is_some() && engine.lock().unwrap().autopilot_needs_paper_equity(None, Some(&id));
    let cash = match live {
        Some(c) if update.capital_usd.is_some() => {
            let paper = engine.lock().unwrap().live_config().paper;
            match wallets::available_cash(&creds, &c.venue, paper).await {
                Ok(c) => VenueCash::Read(c),
                Err(why) => VenueCash::Failed(why),
            }
        }
        _ if paper_account => match wallets::paper_account_equity(&creds).await {
            Ok(c) => VenueCash::Read(c),
            Err(why) => VenueCash::Failed(why),
        },
        _ => VenueCash::NotRead,
    };
    let msg = engine.lock().unwrap().autopilot_update(&id, update, confirm.unwrap_or(false), cash)?;
    push_state(&app);
    Ok(msg)
}

#[tauri::command]
pub fn autopilot_resume(app: AppHandle, app_state: State<AppState>, id: String) -> Result<(), String> {
    let result = app_state.engine.lock().unwrap().autopilot_resume(&id);
    push_state(&app);
    result
}

// ── secrets vault ───────────────────────────────────────────────────────────
// Keys go into the OS keychain and are never read back to the UI. `venue_status`
// only reports whether each venue *has* keys, not what they are.

#[tauri::command]
pub fn save_venue_keys(
    app: AppHandle,
    app_state: State<AppState>,
    venue: String,
    fields: BTreeMap<String, String>,
) -> Result<(), String> {
    // ignore empty fields so a blank save can't "connect" a venue
    let fields: BTreeMap<String, String> =
        fields.into_iter().filter(|(_, v)| !v.trim().is_empty()).collect();
    if fields.is_empty() {
        return Err("no values provided".into());
    }
    vault::save(&venue, &fields)?;
    refresh_connected(app_state.inner());
    if venue == "alerts" {
        refresh_webhook(app_state.inner());
    }
    push_state(&app);
    Ok(())
}

#[tauri::command]
pub fn clear_venue_keys(app: AppHandle, app_state: State<AppState>, venue: String) -> Result<(), String> {
    vault::clear(&venue)?;
    refresh_connected(app_state.inner());
    if venue == "alerts" {
        refresh_webhook(app_state.inner());
    }
    push_state(&app);
    Ok(())
}

/// Send a test message to the configured webhook.
#[tauri::command]
pub async fn test_alert(app_state: State<'_, AppState>) -> Result<(), String> {
    let url = app_state.webhook.lock().unwrap().clone();
    match url {
        Some(u) if !u.is_empty() => {
            pythia_core::alerts::post(&u, "Chartaurus test alert ✅ — webhook connected. You'll get fills, exits & risk trips here.").await
        }
        _ => Err("no webhook configured".into()),
    }
}

/// Chart patterns on closed candles, oldest first, as columns. The window asks
/// for the chart it shows and for the scanner's markets, once per closed candle.
/// `measured` is the candle length of the lab's numbers for coins, else empty.
#[tauri::command]
pub async fn chart_patterns(columns: [Vec<f64>; 5], measured: String, ended: usize) -> Result<pythia_core::engine::chart_patterns::Scan, String> {
    use pythia_core::engine::chart_patterns::{scan, ChartParams};
    let [t, o, h, l, c] = columns;
    if t.len() > 1000 || [&o, &h, &l, &c].iter().any(|x| x.len() != t.len()) {
        return Err("up to 1000 candles in five columns of the same length".into());
    }
    let bars: Vec<_> = (0..t.len())
        .map(|i| pythia_core::marketdata::Ohlc { ts: t[i] as i64, open: o[i], high: h[i], low: l[i], close: c[i], volume: 0.0 })
        .collect();
    let market = if measured.is_empty() { "" } else { "crypto" };
    Ok(scan(&bars, &ChartParams { ended: ended.min(50), market, tf: &measured }))
}

/// The newest reports of one company from the SEC, for the chart of its share.
/// `contact` is the address the person typed in for the SEC; it goes nowhere else.
#[tauri::command]
pub async fn company_filings(cik: u32, contact: String) -> Result<std::sync::Arc<Vec<pythia_core::filings::Filing>>, String> {
    pythia_core::filings::recent(cik, &contact).await.map_err(|e| e.to_string())
}

/// An alert set on the chart or in the scanner went off: numbers and fixed
/// words from the window, worded here and sent to the saved webhook.
#[tauri::command]
pub async fn chart_alert(app_state: State<'_, AppState>, alert: pythia_core::alerts::ChartAlert) -> Result<(), String> {
    alert.check()?;
    let url = app_state.webhook.lock().unwrap().clone().filter(|u| !u.is_empty()).ok_or("no webhook configured")?;
    if !app_state.chart_gate.lock().unwrap().allow(alert.is_scan(), chrono::Utc::now().timestamp_millis()) {
        return Err("too many chart alerts this hour".into());
    }
    let lang = pythia_core::alerts::Lang::from_env().unwrap_or_default();
    pythia_core::alerts::post(&url, &format!("📍 {}", alert.text(lang))).await
}

/// Which credential slots are populated — venues, exchanges and the wallet
/// address list. Values are never returned, only presence.
#[tauri::command]
pub fn venue_status() -> Vec<(String, bool)> {
    let ids: Vec<&str> = Exchange::ALL.iter().map(|e| e.id()).collect();
    vault::status(&ids)
}

// ── LLM providers (multi-provider AI signals) ────────────────────────────────
// Every provider's key lives in ONE vault blob under the "ai" pseudo-venue,
// keyed by provider id. Keys are merged/removed individually and, like all
// vault entries, never read back to the UI.

pub(crate) fn ai_keys() -> BTreeMap<String, String> {
    vault::get("ai").unwrap_or_default()
}

/// List providers with a `configured` flag reflecting which keys are in the vault.
#[tauri::command]
pub fn llm_providers() -> Vec<ProviderInfo> {
    let keys = ai_keys();
    let list = llm::providers_with(|p| !p.needs_key() || keys.get(p.id()).is_some_and(|k| !k.trim().is_empty()));
    let own = |i: ProviderInfo| if i.id == Provider::Custom.id() { i.at(keys.get(OWN_URL).cloned()) } else { i };
    list.into_iter().map(|i| { let m = keys.get(&model_key(&i.id)); own(i.with_model(m)) }).collect()
}

/// Where the address of the user's own server is kept, beside its key.
const OWN_URL: &str = "url:custom";

fn model_key(provider: &str) -> String {
    format!("model:{provider}")
}

/// The user's model, ready to be asked: with the key, the address of an own
/// server and, when none is named, the model picked for this provider. A model
/// at home gets more time, since it may have to be loaded first.
pub(crate) fn llm_config(p: Provider, model: String, secs: u64) -> Result<LlmConfig, String> {
    let mut keys = ai_keys();
    let key = keys.remove(p.id()).unwrap_or_default();
    if p.needs_key() && key.trim().is_empty() {
        return Err(format!("{} has no key yet. Add one in Settings, under AI providers", p.id()));
    }
    let model = if model.trim().is_empty() { keys.remove(&model_key(p.id())).unwrap_or_default() } else { model };
    let url = match p {
        Provider::Custom => keys.remove(OWN_URL).ok_or("your own server has no address yet. Add it in Settings, under AI providers")?,
        _ => String::new(),
    };
    let secs = if p.needs_key() { secs } else { secs.max(300) };
    Ok(LlmConfig::new(p, model, key).with_base_url(url).with_timeout(std::time::Duration::from_secs(secs)))
}

/// The models the user's key, or their own server, can use.
#[tauri::command]
pub async fn llm_models(provider: String) -> Result<Vec<String>, String> {
    let p = Provider::parse(&provider).ok_or_else(|| format!("unknown provider: {provider}"))?;
    let cfg = llm_config(p, String::new(), 20)?.with_timeout(std::time::Duration::from_secs(20));
    llm::models::models(&cfg).await.map_err(|e| e.to_string())
}

/// The model to use for a provider wherever none is named. Empty: its default.
#[tauri::command]
pub fn save_llm_model(provider: String, model: String) -> Result<(), String> {
    let p = Provider::parse(&provider).ok_or_else(|| format!("unknown provider: {provider}"))?;
    let model = model.trim();
    if model.len() > 200 || model.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return Err("this is no model name".into());
    }
    change_ai(|keys| set_or_drop(keys, model_key(p.id()), model))
}

/// Set up the user's own server. Without a key the old one stays, but only for
/// the same address: a key never goes to a server it was not entered for.
#[tauri::command]
pub fn save_own_server(url: String, key: String) -> Result<String, String> {
    let url = llm::models::own_address(&url)?;
    change_ai(|keys| {
        let (id, key) = (Provider::Custom.id(), key.trim());
        if keys.get(OWN_URL) != Some(&url) {
            keys.remove(&model_key(id));
            keys.remove(id);
        }
        if !key.is_empty() {
            keys.insert(id.into(), key.into());
        }
        keys.insert(OWN_URL.into(), url.clone());
    })?;
    Ok(url)
}

fn set_or_drop(keys: &mut BTreeMap<String, String>, k: String, v: &str) {
    if v.is_empty() {
        keys.remove(&k);
    } else {
        keys.insert(k, v.into());
    }
}

fn change_ai(f: impl FnOnce(&mut BTreeMap<String, String>)) -> Result<(), String> {
    let mut keys = vault::get_to_change("ai")?;
    f(&mut keys);
    if keys.is_empty() {
        vault::clear("ai")
    } else {
        vault::save("ai", &keys)
    }
}

/// Store (or, on empty, remove) one provider's key, merging into the "ai" blob.
#[tauri::command]
pub fn save_llm_key(provider: String, key: String) -> Result<(), String> {
    let p = Provider::parse(&provider).ok_or_else(|| format!("unknown provider: {provider}"))?;
    change_ai(|keys| set_or_drop(keys, p.id().into(), key.trim()))
}

/// Forget one provider's key, and with it the model picked for it and the
/// address of an own server.
#[tauri::command]
pub fn clear_llm_key(provider: String) -> Result<(), String> {
    let p = Provider::parse(&provider).ok_or_else(|| format!("unknown provider: {provider}"))?;
    change_ai(|keys| {
        keys.remove(p.id());
        keys.remove(&model_key(p.id()));
        if p == Provider::Custom {
            keys.remove(OWN_URL);
        }
    })
}

// ── live execution ───────────────────────────────────────────────────────────

/// Arm/disarm real order routing. Guarded on the frontend by a typed
/// confirmation; the risk manager + kill switch still gate every order.
///
/// Arming refuses unless every requested venue passes a read-only credential
/// check. Finding out a key is wrong when the first signal fires — with the
/// order already gone — is the failure this exists to prevent.
///
/// `cfg.extendedHours` is the opt-in for the pre/post-market session; the
/// engine still only uses it when the broker reports that session running.
#[tauri::command]
pub async fn set_live(app: AppHandle, cfg: LiveConfig) -> Result<(), String> {
    let (engine, creds) = {
        let st = app.state::<AppState>();
        (st.engine.clone(), credentials(st.inner()))
    };

    let rev = engine.lock().unwrap().live_rev();
    if cfg.armed && !cfg.dry_run {
        for venue in &cfg.venues {
            execution::verify(&creds, *venue, cfg.paper)
                .await
                .map_err(|e| format!("cannot arm {venue:?}: {e}"))?;
        }
    }

    {
        let mut e = engine.lock().unwrap();
        if cfg.armed && e.live_rev() != rev {
            return Err("live trading was changed somewhere else in the meantime. Look at it and try again".into());
        }
        e.set_live(cfg);
    }
    push_state(&app);
    // Pick up anything that filled while we were disarmed, and fetch a fresh
    // session check for the endpoint just selected: live Alpaca entries are
    // refused until one arrives.
    execution::reconcile(&engine, &creds).await;
    refresh_broker_status(&app).await;
    push_state(&app);
    Ok(())
}

/// Read-only credential check for any venue. Places no order.
#[tauri::command]
pub async fn live_verify(app: AppHandle, venue: Venue, paper: bool, demo: Option<bool>) -> Result<String, String> {
    let creds = credentials(app.state::<AppState>().inner());
    // `demo` reads the venue's demo account with the demo keys.
    let env = if demo.unwrap_or(false) { Environment::Demo } else { Environment::Live };
    execution::verify_env(&creds, venue, env, paper).await
}

/// Which endpoint the engine is set to right now.
pub fn current_endpoint_is_paper(app: &AppHandle) -> bool {
    app.try_state::<AppState>()
        .map(|st| st.engine.lock().unwrap().live_config().paper)
        .unwrap_or(true)
}

/// Per-market answer to "why hasn't this traded?".
#[tauri::command]
pub fn live_diagnostics(state: State<AppState>) -> Vec<MarketDiag> {
    state.engine.lock().unwrap().live_diagnostics()
}

/// Send one small, deliberate order through the real path.
///
/// Exists because every other route to a first live order runs through a
/// strategy signal that may not fire for hours. This proves the pipeline —
/// risk manager, connector, broker, fill, reconciliation — with a single click
/// and a known outcome, and it is the fastest way to find out that a key or an
/// endpoint is wrong. Still fully gated: the kill switch, every risk limit and
/// the session check all apply, exactly as they would to a strategy order.
#[tauri::command]
pub fn send_test_order(
    app: AppHandle,
    app_state: State<AppState>,
    market_id: String,
    notional: f64,
    demo: Option<bool>,
) -> Result<String, String> {
    let demo = demo.unwrap_or(false);
    let mut e = app_state.engine.lock().unwrap();
    // 0 (what the UI sends) means "the venue's minimum size": this is a
    // connection test, not a strategy, and it should risk as little as it can.
    let notional = if notional > 0.0 {
        notional.clamp(1.0, 5_000.0)
    } else if demo {
        e.demo_test_notional(&market_id)
    } else {
        e.connection_test_notional(&market_id)
    };
    if demo {
        // The demo world: demo keys, virtual money, no live arm needed.
        e.demo_connection_test_order(&market_id, notional)?;
    } else {
        // Armed, venue enabled, nothing in flight, and (for Alpaca) a fresh
        // open session. Otherwise this would only paper-fill, which proves
        // nothing.
        e.connection_test_order(&market_id, notional)?;
    }
    // The engine journals what happened synchronously; surface the newest entry
    // for this market so the caller sees submit-or-reject rather than silence.
    let msg = e
        .state()
        .journal
        .iter()
        .find(|j| j.market_id.as_deref() == Some(market_id.as_str()))
        .map(|j| j.message.clone())
        .unwrap_or_else(|| "order queued".into());
    drop(e);
    push_state(&app);
    Ok(msg)
}

/// A strategy's config, its research backtest settings and its daily candles,
/// fetched without holding the engine lock across the network.
async fn research_inputs(
    app: &AppHandle,
    strategy_id: &str,
) -> Result<(StrategyConfig, BacktestConfig, research::Universe), String> {
    let st = app.state::<AppState>();
    let (cfg, bt, paper) = {
        let e = st.engine.lock().unwrap();
        let cfg = e.strategy_config(strategy_id).ok_or_else(|| format!("unknown strategy {strategy_id}"))?;
        let bt = e.research_bt(&cfg);
        (cfg, bt, e.live_config().paper)
    };
    let creds = credentials(st.inner());
    let (key, secret) = alpaca_data_keys(&creds, paper);
    let alpaca = (!key.is_empty()).then(|| (key, secret, get_prefs().alpaca_feed));
    let universe = research::fetch_daily_universe(&cfg, alpaca).await?;
    Ok((cfg, bt, universe))
}

/// Sweep a strategy's parameter grid on real daily candles, with every
/// result's deflated Sharpe and out-of-sample/in-sample ratio. Backs the
/// Optimizer page.
#[tauri::command]
pub async fn research_sweep(app: AppHandle, strategy_id: String) -> Result<SweepReport, String> {
    let (cfg, bt, universe) = research_inputs(&app, &strategy_id).await?;
    tauri::async_runtime::spawn_blocking(move || research::sweep(&cfg, &universe, &bt, 0.6))
        .await
        .map_err(|e| format!("sweep failed: {e}"))
}

/// Run validation gates 1 to 6 for one strategy on real daily candles, keep
/// the result in the engine, and return the full Strategy Passport.
#[tauri::command]
pub async fn run_validation(app: AppHandle, strategy_id: String) -> Result<Passport, String> {
    let (cfg, bt, universe) = research_inputs(&app, &strategy_id).await?;
    let now = chrono::Utc::now().timestamp_millis();
    let verdict = tauri::async_runtime::spawn_blocking(move || {
        validation::research_gates(&cfg, &universe, &bt, &WalkForwardConfig { bt, ..Default::default() }, now)
    })
    .await
    .map_err(|e| format!("validation failed: {e}"))?;
    let passport = {
        let st = app.state::<AppState>();
        let mut e = st.engine.lock().unwrap();
        e.store_research(verdict);
        e.passport(&strategy_id).ok_or_else(|| format!("unknown strategy {strategy_id}"))?
    };
    push_state(&app);
    Ok(passport)
}

/// Read-only Alpaca account check (buying power, status) for the connection test.
///
/// Each endpoint is tested with its own slot's keys, so a 401 names the slot
/// that is wrong instead of blaming the other account.
#[tauri::command]
pub async fn alpaca_account(app: AppHandle, paper: bool) -> Result<AlpacaAccount, String> {
    let creds = credentials(app.state::<AppState>().inner());
    let conn = creds.alpaca_connector(paper, false).map_err(|_| {
        format!(
            "no {} keys saved: add them in Settings (paper and live accounts have separate keys)",
            if paper { "paper" } else { "live" }
        )
    })?;
    conn.account().await.map_err(|e| e.to_string())
}

// ── exchanges & wallets ──────────────────────────────────────────────────────

/// Every exchange Chartaurus can route to, with a `configured` flag from the vault.
#[tauri::command]
pub fn exchanges() -> Vec<ExchangeInfo> {
    cex::exchanges_with_demo(
        |e| vault::has_keys(&vault::exchange_slot(e.id())),
        |e| vault::has_keys(&vault::exchange_demo_slot(e.id())),
    )
}

/// Store one exchange's credentials and make it the active crypto venue.
///
/// `demo: true` stores DEMO keys in the exchange's demo slot and makes it the
/// demo route's exchange; the live slot and the live choice are untouched.
#[tauri::command]
pub fn save_exchange_keys(
    app: AppHandle,
    app_state: State<AppState>,
    exchange: String,
    fields: BTreeMap<String, String>,
    demo: Option<bool>,
) -> Result<(), String> {
    let ex = Exchange::parse(&exchange).ok_or_else(|| format!("unknown exchange: {exchange}"))?;
    let demo = demo.unwrap_or(false);
    if demo && ex.demo().is_none() {
        return Err(format!("{} has no demo environment. {}", ex.label(), ex.no_demo_reason()));
    }
    let fields: BTreeMap<String, String> =
        fields.into_iter().filter(|(_, v)| !v.trim().is_empty()).collect();
    if !fields.contains_key("key") || !fields.contains_key("secret") {
        return Err("both an API key and a secret are required".into());
    }
    if ex.needs_passphrase() && !fields.contains_key("passphrase") {
        return Err(format!("{} also needs the API passphrase you chose", ex.label()));
    }
    // A Coinbase private key has structure; refuse a broken paste here rather
    // than at the first order. The message never quotes the key.
    cex::check_credentials(ex, &fields["key"], &fields["secret"]).map_err(|e| format!("{}: {e}", ex.label()))?;
    let env = if demo { Environment::Demo } else { Environment::Live };
    // The same key in both slots means it was pasted into the wrong form.
    // Compared here, never echoed.
    let other = vault::get(&vault::exchange_slot_for(
        ex.id(),
        if demo { Environment::Live } else { Environment::Demo },
    ));
    if other.and_then(|f| f.get("key").cloned()).is_some_and(|k| k.trim() == fields["key"].trim()) {
        return Err(format!(
            "this {} key is already saved as the {} key. Live and demo keys are different keys from different accounts",
            ex.label(),
            if demo { "live" } else { "demo" }
        ));
    }
    // Selecting an exchange is a separate slot so the choice survives a key wipe.
    let mut crypto = vault::get_to_change("crypto")?;
    vault::save(&vault::exchange_slot_for(ex.id(), env), &fields)?;
    let field = if demo { vault::DEMO_EXCHANGE_FIELD } else { "exchange" };
    crypto.insert(field.into(), ex.id().into());
    vault::save("crypto", &crypto)?;

    refresh_connected(app_state.inner());
    push_state(&app);
    Ok(())
}

#[tauri::command]
pub fn clear_exchange_keys(
    app: AppHandle,
    app_state: State<AppState>,
    exchange: String,
    demo: Option<bool>,
) -> Result<(), String> {
    let ex = Exchange::parse(&exchange).ok_or_else(|| format!("unknown exchange: {exchange}"))?;
    let env = if demo.unwrap_or(false) { Environment::Demo } else { Environment::Live };
    vault::clear(&vault::exchange_slot_for(ex.id(), env))?;
    refresh_connected(app_state.inner());
    push_state(&app);
    Ok(())
}

/// Read the watch-only address list back (addresses are public data).
#[tauri::command]
pub fn wallet_addresses() -> Vec<WatchedAddress> {
    watched_addresses()
}

/// Replace the watch-only address list. Rejects anything that is not a
/// plausible address, and never accepts a key or seed phrase.
#[tauri::command]
pub fn save_wallet_addresses(list: Vec<WatchedAddress>) -> Result<(), String> {
    for w in &list {
        w.validate().map_err(|e| format!("{}: {e}", w.address))?;
    }
    if list.is_empty() {
        return vault::clear(vault::WALLETS);
    }
    let json = serde_json::to_string(&list).map_err(|e| e.to_string())?;
    let mut fields = BTreeMap::new();
    fields.insert("addresses".to_string(), json);
    vault::save(vault::WALLETS, &fields)
}

/// The append-only record of real fills, in the app's data folder.
pub fn fills_file(app: &AppHandle) -> Option<std::path::PathBuf> {
    app.path().app_data_dir().ok().map(|d| d.join("fills.jsonl"))
}

/// The tax record. `cointracking: true` returns the CSV import file as text,
/// otherwise the FIFO preview as JSON. Read-only.
#[tauri::command]
pub fn tax_export(app: AppHandle, cointracking: bool) -> Result<serde_json::Value, String> {
    let path = fills_file(&app).ok_or("no app data folder")?;
    let (fills, bad) = pythia_core::tax::read_all(&path);
    if cointracking {
        let exchange = std::env::var("PYTHIA_EXCHANGE").unwrap_or_else(|_| "Kraken".into());
        return Ok(serde_json::Value::String(pythia_core::tax::cointracking_csv(&fills, &exchange)));
    }
    let mut v = serde_json::to_value(pythia_core::tax::fifo_summary(&fills)).map_err(|e| e.to_string())?;
    v["damagedLines"] = bad.into();
    Ok(v)
}

/// Write the CoinTracking CSV into the Downloads folder and return its path.
#[tauri::command]
pub fn tax_save_csv(app: AppHandle) -> Result<String, String> {
    let src = fills_file(&app).ok_or("no app data folder")?;
    let (fills, _) = pythia_core::tax::read_all(&src);
    let exchange = std::env::var("PYTHIA_EXCHANGE").unwrap_or_else(|_| "Kraken".into());
    let dir = app.path().download_dir().map_err(|e| e.to_string())?;
    let path = dir.join(format!("pythia-cointracking-{}.csv", chrono::Utc::now().format("%Y-%m-%d")));
    std::fs::write(&path, pythia_core::tax::cointracking_csv(&fills, &exchange)).map_err(|e| e.to_string())?;
    Ok(path.display().to_string())
}

/// The research lab's paper books and reports, from the synced data folder. Read-only.
#[tauri::command]
pub fn lab_status() -> pythia_core::labview::LabStatus {
    pythia_core::labview::status()
}

/// The real money readiness check's risk step (docs/LIVE-READINESS.md).
#[tauri::command]
pub fn readiness_settings() -> pythia_core::readiness::ReadinessSettings {
    pythia_core::readiness::settings()
}

/// Change the readiness check's risk step, 1 (careful) to 5 (bold). It changes
/// what the daily check reports and nothing else; nothing is armed or traded.
#[tauri::command]
pub fn set_readiness_settings(risk_step: u8) -> Result<pythia_core::readiness::ReadinessSettings, String> {
    pythia_core::readiness::set_settings(risk_step)
}

/// The CS2 skins board (prices, predictions, paper portfolio) from the synced data folder. Read-only.
#[tauri::command]
pub fn cs2_board() -> Option<pythia_core::labview::Cs2Board> {
    pythia_core::labview::cs2_board()
}

/// The pump.fun wallet page from the synced data folder. Read-only: the limits
/// and the kill switch act on the server, so the desktop app only shows them.
#[tauri::command]
pub async fn pumpfun_live() -> pythia_core::pumpfun_live::LiveView {
    let mut v = pythia_core::pumpfun_live::view();
    v.sol_eur = pythia_core::pumpfun_live::sol_eur(chrono::Utc::now().timestamp_millis()).await;
    v
}

/// Pokemon cards from the lab (prices, forecasts, the paper collection). Read-only.
#[tauri::command]
pub fn pokemon_status() -> pythia_core::labview::PokemonView {
    pythia_core::labview::pokemon()
}

/// Every lab job's `reports/<name>/latest.json`, by the feed convention (docs/LAB-FEEDS.md).
#[tauri::command]
pub fn lab_feeds() -> Vec<pythia_core::labview::LabFeed> {
    pythia_core::labview::feeds()
}

/// The research catalog's live numbers (`reports/catalog/latest.json`), as written; null without the file.
#[tauri::command]
pub fn lab_catalog() -> serde_json::Value {
    pythia_core::labview::catalog()
}

/// The lab's study write-ups (`results/*.md`) from the synced data folder.
#[tauri::command]
pub fn lab_studies() -> Vec<pythia_core::labview::Study> {
    pythia_core::labview::studies()
}

/// The volatility model in shadow mode: forecasts, live score, drift. Read-only.
#[tauri::command]
pub fn ml_status(ml: State<'_, pythia_core::ml::SharedMl>) -> pythia_core::ml::MlStatus {
    ml.read().map(|s| s.clone()).unwrap_or_default()
}

/// The model zoo's daily report from the synced lab folder (None until it has run). Read-only.
#[tauri::command]
pub fn ml_zoo() -> Option<pythia_core::labview::ZooStatus> {
    pythia_core::labview::model_zoo()
}

/// The Claude API budget of this machine: caps, spend, the last calls.
#[tauri::command]
pub fn ai_budget() -> serde_json::Value {
    let mut v = serde_json::to_value(pythia_core::ai_budget::global().view(chrono::Utc::now().timestamp_millis()))
        .unwrap_or_default();
    v["keyConfigured"] = serde_json::json!(ai_keys().get(Provider::Anthropic.id()).is_some_and(|k| !k.trim().is_empty()));
    v["models"] = serde_json::json!({
        "routine": llm::CLAUDE_ROUTINE,
        "review": llm::CLAUDE_REVIEW,
        "deep": llm::CLAUDE_DEEP,
    });
    v
}

/// Change the caps; missing values keep theirs.
#[tauri::command]
pub fn set_ai_budget(
    lifetime_usd: Option<f64>,
    monthly_usd: Option<f64>,
    daily_usd: Option<f64>,
) -> Result<serde_json::Value, String> {
    let b = pythia_core::ai_budget::global();
    let cur = b.caps();
    for v in [lifetime_usd, monthly_usd, daily_usd].into_iter().flatten() {
        if !v.is_finite() || !(0.0..=pythia_core::ai_budget::MAX_CAP_USD).contains(&v) {
            return Err(format!("a cap must be 0 to {} USD", pythia_core::ai_budget::MAX_CAP_USD));
        }
    }
    b.set_caps(pythia_core::ai_budget::Caps {
        lifetime_usd: lifetime_usd.unwrap_or(cur.lifetime_usd),
        monthly_usd: monthly_usd.unwrap_or(cur.monthly_usd),
        daily_usd: daily_usd.unwrap_or(cur.daily_usd),
    })
    .map_err(|e| e.to_string())?;
    Ok(ai_budget())
}

/// The lab's AI brief, its scores and the weekly review, from the synced folder.
#[tauri::command]
pub fn ai_report() -> serde_json::Value {
    pythia_core::labview::ai_report()
}

/// M2 ranks the latest complete day now instead of waiting for the week.
/// Shadow mode: it records the ranking, it never trades.
#[tauri::command]
pub fn ml_picks_run() {
    pythia_core::ml_picks::request_run();
}

/// The unified balance sheet across broker, exchange and watched addresses.
/// Read-only: this command cannot move anything.
#[tauri::command]
pub async fn wallet_snapshot(app: AppHandle) -> WalletsSnapshot {
    let (creds, paper) = {
        let st = app.state::<AppState>();
        let creds = credentials(st.inner());
        let paper = st.engine.lock().unwrap().live_config().paper;
        (creds, paper)
    };
    let sources = WalletSources {
        // The account for the selected endpoint, with that endpoint's own keys.
        alpaca: creds.alpaca_keys(paper).cloned().map(|(k, s)| (k, s, paper)),
        exchanges: creds
            .exchange
            .clone()
            .map(|(ex, k, s, p)| vec![(ex, k, s, p)])
            .unwrap_or_default(),
        addresses: watched_addresses(),
    };
    wallets::snapshot(&sources).await
}

// ── forecasting ──────────────────────────────────────────────────────────────

/// Every provider with a key in the vault, ready for an ensemble run.
fn ensemble_keys() -> EnsembleKeys {
    let keys = ai_keys();
    EnsembleKeys::from_map(|k| keys.get(k).cloned())
}

/// Ask every configured provider about one market, independently, and fold the
/// answers into that market's forecast. One API call per provider — this is the
/// expensive operation in the whole app, so it is always explicit.
#[tauri::command]
pub async fn run_ensemble(app: AppHandle, market_id: String, notes: String) -> Result<EnsembleRun, String> {
    let engine = app.state::<AppState>().engine.clone();
    let run = predict::ensemble_for_market(&engine, &ensemble_keys(), &market_id, &notes).await?;
    push_state(&app);
    Ok(run)
}

/// Update the forecasting tunables (horizon, costs, bootstrap trust, …).
#[tauri::command]
pub fn set_forecast_config(app: AppHandle, app_state: State<AppState>, cfg: ForecastConfig) {
    app_state.engine.lock().unwrap().set_forecast_config(cfg);
    push_state(&app);
}

#[tauri::command]
pub fn forecast_config(app_state: State<AppState>) -> ForecastConfig {
    app_state.engine.lock().unwrap().forecast_config()
}

/// Turn the AI overlay on/off from the cockpit.
#[tauri::command]
pub fn set_ai_policy(
    app: AppHandle,
    app_state: State<AppState>,
    enabled: bool,
    ttl_sec: Option<u64>,
    veto_confidence: Option<f64>,
    max_boost: Option<f64>,
) {
    let d = AiPolicy::default();
    let policy = AiPolicy {
        enabled,
        ttl_sec: ttl_sec.unwrap_or(d.ttl_sec).clamp(30, 86_400),
        veto_confidence: veto_confidence.unwrap_or(d.veto_confidence).clamp(0.0, 1.0),
        // Hard ceiling: an agreeing model may nudge size, never multiply it.
        max_boost: max_boost.unwrap_or(d.max_boost).clamp(1.0, 1.5),
    };
    app_state.engine.lock().unwrap().set_ai_policy(policy);
    push_state(&app);
}

/// Refresh the broker session/account snapshot the engine gates live entries on.
/// Called from the daemon loop; not a Tauri command.
pub async fn refresh_broker_status(app: &AppHandle) {
    let Some(st) = app.try_state::<AppState>() else { return };
    let creds = credentials(st.inner());
    let live = st.engine.lock().unwrap().live_config();
    let paper = execution::broker_status_paper(&live, creds.alpaca_keys(true).is_some(), creds.alpaca_keys(false).is_some());
    // The selected endpoint's own keys; no keys there means no check, and the
    // engine keeps refusing live Alpaca entries, which is the correct outcome.
    let Ok(conn) = creds.alpaca_connector(paper, false) else { return };
    let (session, account) = tokio::join!(conn.session(), conn.account());
    let (Ok((clock, extended_open, session_end)), Ok(account)) = (session, account) else {
        // Deliberately leave the old status to age out — an unreachable broker
        // must never be read as "the market is open".
        return;
    };
    st.engine.lock().unwrap().set_broker_status(BrokerStatus {
        market_open: clock.is_open,
        extended_open,
        session_end,
        next_open: Some(clock.next_open.clone()),
        day_trade_limit_reached: account.day_trade_limit_reached(),
        restricted: account.is_restricted(),
        equity: account.equity_f64(),
        buying_power: account.buying_power_f64(),
        checked_at: chrono::Utc::now().timestamp_millis(),
    });
}

/// One pass of the AI overlay: pick the next market, ask the configured model,
/// feed the view back into the engine. Daemon-driven; not a Tauri command.
///
/// Runs on its own timer rather than inside the tick loop — a model call takes
/// seconds, and nothing about price updates, stop checks or order routing
/// should ever wait on one.
pub async fn ai_overlay_pass(app: &AppHandle, cursor: usize) -> bool {
    let Some(st) = app.try_state::<AppState>() else { return false };
    let (enabled, candidates) = {
        let e = st.engine.lock().unwrap();
        (e.ai_enabled(), e.ai_candidates())
    };
    if !enabled || candidates.is_empty() {
        return false;
    }

    let market_id = candidates[cursor % candidates.len()].clone();
    let Some(context) = ({
        let e = st.engine.lock().unwrap();
        e.ai_context(&market_id)
    }) else {
        return false;
    };

    let saved = get_prefs();
    let provider = saved.provider();
    let cfg = match llm_config(provider, saved.ai_model.clone(), 45) {
        Ok(c) => c.with_job("overlay").with_effort(saved.effort()),
        Err(why) => {
            st.engine.lock().unwrap().record_ai_error(&why);
            return true;
        }
    };

    match llm::signal(&cfg, &context).await {
        Ok(sig) => {
            let view = AiView {
                market_id,
                direction: format!("{:?}", sig.direction).to_lowercase(),
                probability: sig.probability,
                confidence: sig.confidence,
                rationale: sig.rationale,
                model: if sig.served_by.is_empty() { sig.model } else { sig.served_by },
                ts: chrono::Utc::now().timestamp_millis(),
                latency_ms: sig.latency_ms,
            };
            st.engine.lock().unwrap().apply_ai_view(view, sig.input_tokens, sig.output_tokens);
        }
        // A failed call is "no opinion" — never a reason to stop trading.
        Err(e) => st.engine.lock().unwrap().record_ai_error(&e.to_string()),
    }
    push_state(app);
    true
}

// ── preferences ─────────────────────────────────────────────────────────────
// Non-secret settings, stored beside the keys. Unlike credentials these ARE
// returned to the UI — that's the point of a settings page.

/// Load saved preferences, falling back to defaults on a first run.
#[tauri::command]
pub fn get_prefs() -> Prefs {
    vault::get(prefs::VAULT_KEY).map(|m| Prefs::from_map(&m)).unwrap_or_default()
}

/// Persist preferences. Values are sanitized before storage, so a bad entry is
/// corrected once here rather than re-validated everywhere it's read.
#[tauri::command]
pub fn save_prefs(app: AppHandle, next: Prefs) -> Result<Prefs, String> {
    let clean = next.sanitized();
    vault::save(prefs::VAULT_KEY, &clean.to_map())?;
    push_state(&app);
    Ok(clean)
}

/// Verify a stored provider key by asking for one throwaway signal.
///
/// "Saved" and "works" are different claims, and the gap between them is where
/// a typo'd key hides: the Settings page shows a green badge, the overlay logs
/// a 401 nobody reads, and the model silently never has an opinion. This closes
/// it by actually spending one cheap call.
#[tauri::command]
pub async fn test_llm_key(provider: String) -> Result<String, String> {
    let p = Provider::parse(&provider).ok_or_else(|| format!("unknown provider: {provider}"))?;
    let cfg = llm_config(p, String::new(), 30)?.with_job("key-test").with_effort(pythia_core::llm::Effort::Low);

    let sig = llm::signal(
        &cfg,
        "Connectivity check only. Market: TEST. No data provided. \
         Reply with a neutral, zero-confidence signal.",
    )
    .await
    .map_err(|e| e.to_string())?;

    Ok(format!(
        "{} answered in {}ms ({} in / {} out tokens)",
        if sig.served_by.is_empty() { sig.model } else { sig.served_by },
        sig.latency_ms,
        sig.input_tokens,
        sig.output_tokens
    ))
}

/// Ask a provider for a signal on one market. Key comes from the vault; the
/// frontend only ever sends provider/model/context.
#[tauri::command]
pub async fn llm_signal(provider: String, model: String, context: String) -> Result<Signal, String> {
    let p = Provider::parse(&provider).ok_or_else(|| format!("unknown provider: {provider}"))?;
    let cfg = llm_config(p, model, 45)?.with_job("signal");
    llm::signal(&cfg, &context).await.map_err(|e| e.to_string())
}
